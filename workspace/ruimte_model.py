#!/usr/bin/env python3
"""Maakt van een kamerscan een 3D-model (PLY en STL) en een plattegrond met maten (PDF, PNG en FreeCAD)."""
import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from skimage.measure import marching_cubes

from reconstrueer import schrijf_stl
from ruimte_freecad import schrijf_freecad
from ruimte_plattegrond import maak_plattegrond, teken_plattegrond
from ruimte_volgen import RuimteKenmerken, bepaal_standpunten, verklein
from volgen import BASIS, Imu, rot

MAX_DIEPTE = 4000.0                                            # daarboven is de stereodiepte te grof


def schone_diepte(d, b, fB):
    """Corrigeert de vaste stereofout en verwijdert randen en losse vlekjes. NaN = geen meting."""
    disp = np.where(d > 0, fB / np.maximum(d, 1) - b, 0).astype(np.float32)
    laag, hoog = cv2.erode(disp, np.ones((3, 3))), cv2.dilate(disp, np.ones((3, 3)))
    disp[hoog - laag > 1.5] = 0
    vlek = np.clip(disp * 16, 0, 32767).astype(np.int16)
    cv2.filterSpeckles(vlek, 0, 150, 16)
    with np.errstate(divide="ignore"):
        z = np.where(vlek > 0, fB / disp, np.nan)
    z[z > MAX_DIEPTE] = np.nan
    return z.astype(np.float32)


def zelfde_diepte(i, z, poses, K, fB):
    """Houdt alleen metingen over die een buurbeeld bevestigt: echte wanden blijven, ruis verdwijnt."""
    v, u = np.nonzero(np.isfinite(z[i]))
    d = z[i][v, u]
    P = np.column_stack([(u - K[0, 2]) / K[0, 0] * d, (v - K[1, 2]) / K[1, 1] * d, d])
    R, t = poses[i]
    P = (P - t) @ R
    goed = np.zeros(len(P), int)
    for j in (i - 2, i - 1, i + 1, i + 2):
        if not 0 <= j < len(z):
            continue
        Q = P @ poses[j][0].T + poses[j][1]
        diep = np.maximum(Q[:, 2], 1)
        x = np.rint(Q[:, 0] / diep * K[0, 0] + K[0, 2]).clip(-1, z[j].shape[1]).astype(int)
        y = np.rint(Q[:, 1] / diep * K[1, 1] + K[1, 2]).clip(-1, z[j].shape[0]).astype(int)
        ok = (Q[:, 2] > 100) & (x >= 0) & (y >= 0) & (x < z[j].shape[1]) & (y < z[j].shape[0])
        goed[ok] += np.abs(fB / z[j][y[ok], x[ok]] - fB / diep[ok]) < 1.0
    uit = np.full_like(z[i], np.nan)
    ok = goed >= 1
    uit[v[ok], u[ok]] = d[ok]
    return uit


class Ruimte:
    """Voxelvolume (TSDF) met grijswaarde. Assen: som[z, y, x]; f > 0 is lucht."""

    def __init__(self, laag, hoog, voxel):
        self.v, self.laag = voxel, np.asarray(laag, float)
        self.trunc = 4 * voxel
        self.n = np.ceil((np.asarray(hoog) - laag) / voxel).astype(int)     # x, y, z
        vorm = tuple(self.n[::-1])
        self.som, self.gewicht, self.grijs, self.kleurgewicht = (np.zeros(vorm, np.float32) for _ in range(4))
        self.aantal, self.erachter = np.zeros(vorm, np.uint16), np.zeros(vorm, np.uint16)

    def voeg_toe(self, z, grijs, K, R, t, pool):
        # alleen het blok dat de camera kan zien
        h, b = z.shape
        hoeken = np.array([[0, 0], [b, 0], [0, h], [b, h]], float)
        ver = np.nanmax(z) + self.trunc if np.isfinite(z).any() else 0
        P = np.vstack([np.zeros(3), np.column_stack([(hoeken - K[:2, 2]) / [K[0, 0], K[1, 1]], np.ones(4)]) * ver])
        P = (P - t) @ R
        a = np.clip(np.floor((P.min(0) - self.laag) / self.v).astype(int), 0, self.n)
        e = np.clip(np.ceil((P.max(0) - self.laag) / self.v).astype(int), 0, self.n)
        if (e <= a).any():
            return
        x, y, hoogte = (((np.arange(a[i], e[i]) + 0.5) * self.v + self.laag[i]).astype(np.float32) for i in range(3))
        Y, X = np.meshgrid(y, x, indexing="ij")
        R, t = R.astype(np.float32), t.astype(np.float32)
        basis = [R[i, 0] * X + R[i, 1] * Y + t[i] for i in range(3)]
        g = grijs.astype(np.float32)

        def plak(k):
            cx, cy, cz = (basis[i] + R[i, 2] * hoogte[k] for i in range(3))
            veilig = np.maximum(cz, 1)
            u = np.rint(K[0, 0] * cx / veilig + K[0, 2])
            w = np.rint(K[1, 1] * cy / veilig + K[1, 2])
            j, i = np.nonzero((cz > 300) & (u >= 0) & (u < b) & (w >= 0) & (w < h))
            u, w, cz = u[j, i].astype(int), w[j, i].astype(int), cz[j, i]
            sdf = z[w, u] - cz
            m = a[2] + k
            dicht = sdf < -self.trunc                          # ligt verstopt achter een oppervlak
            self.erachter[m, j[dicht] + a[1], i[dicht] + a[0]] += 1
            ok = sdf > -self.trunc
            j, i, sdf, cz, u, w = j[ok], i[ok], sdf[ok], cz[ok], u[ok], w[ok]
            gew = np.minimum((1500 / cz) ** 4, 8)              # ver weg is de diepte veel grover
            j, i = j + a[1], i + a[0]
            self.som[m, j, i] += gew * np.minimum(sdf / self.trunc, 1)
            self.gewicht[m, j, i] += gew
            self.aantal[m, j, i] += 1
            q = sdf < self.trunc
            self.grijs[m, j[q], i[q]] += gew[q] * g[w[q], u[q]]
            self.kleurgewicht[m, j[q], i[q]] += gew[q]
        list(pool.map(plak, range(len(hoogte))))

    def veld(self, min_beelden=3):
        """Afstandsveld (-1..1) en masker van voldoende geziene voxels."""
        # wat meestal verstopt was, is door enkele foute metingen 'gezien'
        gezien = (self.aantal >= min_beelden) & (self.aantal > 0.5 * self.erachter)
        f = np.where(gezien, self.som / np.maximum(self.gewicht, 1e-9), 0).astype(np.float32)
        w = ndimage.gaussian_filter(gezien.astype(np.float32), 0.8)
        return np.where(gezien, ndimage.gaussian_filter(f, 0.8) / np.maximum(w, 1e-3), 1).astype(np.float32), gezien

    def mesh(self, min_vlak_m2=0.03):
        """Oppervlak als (punten, driehoeken, grijswaarden)."""
        f, gezien = self.veld()
        # alleen blokjes waarvan alle acht hoeken gezien zijn, anders krijgt elke wand een achterkant
        m = np.zeros_like(gezien)
        m[:-1, :-1, :-1] = np.logical_and.reduce(
            [gezien[a:gezien.shape[0] - 1 + a, b:gezien.shape[1] - 1 + b, c:gezien.shape[2] - 1 + c]
             for a in (0, 1) for b in (0, 1) for c in (0, 1)])
        if not m.any() or not (f[gezien] < 0).any():
            raise SystemExit("Geen oppervlak gevonden: te weinig bruikbare diepte in de scan.")
        p, vlak, _, _ = marching_cubes(f, 0.0)
        cel = np.floor(p[vlak].mean(1)).astype(int)
        vlak = vlak[m[cel[:, 0], cel[:, 1], cel[:, 2]]]
        g = ndimage.map_coordinates(self.grijs, p.T, order=1) / np.maximum(
            ndimage.map_coordinates(self.kleurgewicht, p.T, order=1), 1e-6)
        xyz = (p[:, ::-1] + 0.5) * self.v + self.laag
        n, opp = normalen(xyz, vlak)
        # normalen moeten naar de lucht wijzen, dus naar hogere f
        c = (xyz[vlak].mean(1) - self.laag) / self.v - 0.5
        s = 0.7
        voor = ndimage.map_coordinates(f, (c + s * n)[:, ::-1].T, order=1, mode="nearest")
        achter = ndimage.map_coordinates(f, (c - s * n)[:, ::-1].T, order=1, mode="nearest")
        if np.sum((voor - achter) * opp) < 0:
            vlak = vlak[:, ::-1]
        # losse snippers weg
        k = coo_matrix((np.ones(2 * len(vlak)), (np.r_[vlak[:, 0], vlak[:, 1]], np.r_[vlak[:, 1], vlak[:, 2]])),
                       (len(xyz), len(xyz)))
        _, groep = connected_components(k, directed=False)
        houd = np.bincount(groep[vlak[:, 0]], opp, groep.max() + 1)[groep[vlak[:, 0]]] > min_vlak_m2 * 1e6
        vlak = vlak[houd]
        gebruikt, vlak = np.unique(vlak, return_inverse=True)
        return xyz[gebruikt], vlak.reshape(-1, 3), np.clip(g[gebruikt], 0, 255)


def normalen(p, vlak):
    a, b, c = (p[vlak[:, i]] for i in range(3))
    n = np.cross(b - a, c - a)
    lengte = np.linalg.norm(n, axis=1)
    return n / np.maximum(lengte, 1e-9)[:, None], lengte / 2


def schrijf_ply(pad, p, vlak, g):
    v = np.zeros(len(p), np.dtype([("p", "<f4", 3), ("k", "u1", 3)]))
    v["p"], v["k"] = p, np.clip(g * 1.25, 0, 255).astype(np.uint8)[:, None]
    f = np.zeros(len(vlak), np.dtype([("n", "u1"), ("i", "<i4", 3)]))
    f["n"], f["i"] = 3, vlak
    with open(pad, "wb") as fh:
        fh.write((f"ply\nformat binary_little_endian 1.0\ncomment maten in mm\nelement vertex {len(v)}\n"
                  "property float x\nproperty float y\nproperty float z\n"
                  "property uchar red\nproperty uchar green\nproperty uchar blue\n"
                  f"element face {len(f)}\nproperty list uchar int vertex_indices\nend_header\n").encode())
        fh.write(v.tobytes() + f.tobytes())


def voeg_samen(z, grijs, poses, K, voxel, pool, tekst):
    """Bouwt het volume rond alles wat goed gemeten is."""
    P = []
    for d, (R, t) in zip(z, poses):
        v, u = np.nonzero(np.isfinite(d[::12, ::12]))
        q = d[::12, ::12][v, u]
        P.append((np.column_stack([(u * 12 - K[0, 2]) / K[0, 0] * q, (v * 12 - K[1, 2]) / K[1, 1] * q, q]) - t) @ R)
    P = np.vstack(P)
    laag, hoog = np.percentile(P, 0.3, axis=0) - 250, np.percentile(P, 99.7, axis=0) + 250
    if np.prod((hoog - laag) / voxel) > 1.2e8:
        raise SystemExit(f"De scan is te groot voor --voxel {voxel:.0f}: kies een grotere waarde.")
    vol = Ruimte(laag, hoog, voxel)
    for i, (d, g, (R, t)) in enumerate(zip(z, grijs, poses)):
        vol.voeg_toe(d, g, K, R, t, pool)
        print(f"\r{tekst} {i + 1}/{len(poses)}", end="", flush=True)
    print()
    return vol


def zet_recht(p, vlak, omhoog):
    """Draaiing en verschuiving (S, s) die de vloer op z = 0 legt en de wanden langs x en y."""
    n, opp = normalen(p, vlak)
    c = p[vlak].mean(1)
    # vloer: laagste grote vlak met de normaal omhoog
    for grens in (25, 10, 5):
        k = n @ omhoog > np.cos(np.radians(grens))
        if opp[k].sum() < 2e5:
            raise SystemExit("Geen vloer gevonden. Neem de vloer mee in de scan.")
        h = c[k] @ omhoog
        som, rand = np.histogram(h, np.arange(h.min() - 20, h.max() + 41, 20), weights=opp[k])
        som = np.convolve(som, [1, 1, 1], "same")
        i = np.flatnonzero(som > 0.35 * som.max())[0]
        i = i + int(np.argmax(som[i:i + 5]))
        vloer = np.flatnonzero(k)[np.abs(h - rand[i] - 10) < 50]
        w = opp[vloer]
        m = np.average(c[vloer], axis=0, weights=w)
        omhoog2 = np.linalg.svd((c[vloer] - m) * np.sqrt(w)[:, None], full_matrices=False)[2][2]
        omhoog = omhoog2 * np.sign(omhoog2 @ omhoog)
    x = np.cross([0, 1.0, 0] if abs(omhoog[1]) < 0.9 else [1.0, 0, 0], omhoog)
    x /= np.linalg.norm(x)
    S = np.stack([x, np.cross(omhoog, x), omhoog])
    q = n @ S.T
    w = (np.abs(q[:, 2]) < 0.2) & ((c - m) @ omhoog > 300)     # wanden, boven de plinten
    hoek = np.arctan2(q[w, 1], q[w, 0])
    a = np.angle(np.sum(opp[w] * np.exp(4j * hoek))) / 4
    # nog eens met alleen de wanden die daar al bij horen
    r = (hoek - a + np.pi / 4) % (np.pi / 2) - np.pi / 4
    k = np.abs(r) < np.radians(8)
    if k.any():
        a += np.average(r[k], weights=opp[w][k])
    S = rot([0, 0, -a]) @ S
    return S, -S @ m


def maak_model(map_, uit=None, voxel=20.0, schaal=1.0, met_imu=True):
    map_ = Path(map_)
    uit = str(uit or map_)
    info = json.loads((map_ / "scan.json").read_text())
    if info.get("modus") != "ruimte":
        raise SystemExit("Dit is geen kamerscan. Neem die op met ruimte_scannen.py.")
    K0, beelden = np.array(info["K"]), info["beelden"]
    poses, tijden = [(np.array(q["R"]), np.array(q["t"])) for q in beelden], [q["tijd"] for q in beelden]
    imu = Imu(info["imu"], info["R_ic"]) if met_imu and len(info["imu"]) > 100 else None

    pool = ThreadPoolExecutor(min(8, os.cpu_count() or 1))

    def lees(i):
        g = cv2.imread(str(map_ / f"{i:04d}_grijs.png"), cv2.IMREAD_GRAYSCALE)
        d = cv2.imread(str(map_ / f"{i:04d}_diepte.png"), cv2.IMREAD_UNCHANGED)
        return RuimteKenmerken(g, d, K0), *verklein(g, d, K0)
    print(f"{len(beelden)} beelden lezen")
    eerste = lees(0)                                           # maakt de SIFT-zoeker één keer aan
    ken, grijs, diepte, ks = zip(eerste, *pool.map(lees, range(1, len(beelden))))
    K = ks[0]
    houd, poses, delta, omhoog = bepaal_standpunten(ken, tijden, poses, K0, imu)
    grijs, diepte = [grijs[i] for i in houd], [diepte[i] for i in houd]
    fB = K[0, 0] * BASIS
    b = delta * K[0, 0] / K0[0, 0]
    z = list(pool.map(lambda d: schone_diepte(d, b, fB), diepte))
    z = list(pool.map(lambda i: zelfde_diepte(i, z, poses, K, fB), range(len(z))))

    # eerst grof, om de vloer en de richting van de wanden te vinden
    p, vlak, _ = voeg_samen(z, grijs, poses, K, 3 * voxel, pool, "Vloer en wanden zoeken").mesh()
    S, s = zet_recht(p, vlak, omhoog)
    poses = [(R @ S.T, schaal * (t - R @ S.T @ s)) for R, t in poses]
    z = [d * schaal for d in z]
    vol = voeg_samen(z, grijs, poses, K, voxel, pool, "Samenvoegen")
    p, vlak, g = vol.mesh()
    schrijf_ply(uit + ".ply", p, vlak, g)
    schrijf_stl(uit + ".stl", p, vlak)
    print(f"{uit}.ply en {uit}.stl: {len(vlak)} driehoeken")

    camera = np.array([-R.T @ t for R, t in poses])
    plan = maak_plattegrond(p, vlak, *vol.veld(), vol.laag, voxel, camera)
    if plan is None:
        print("LET OP: geen gesloten ruimte gevonden, dus geen plattegrond. Scan alle wanden, "
              "ook boven de meubels.")
    else:
        teken_plattegrond(plan, uit + "_plattegrond", map_.name)
        schrijf_freecad(plan, uit + "_plattegrond.FCStd", map_.name)
        hoogte = f", plafond op {plan.hoogte / 1000:.2f} m" if plan.hoogte else ""
        print(f"{uit}_plattegrond.pdf, .png en .FCStd: {plan.vorm.area / 1e6:.1f} m2{hoogte}")
    return p, vlak, plan, houd, poses, (S, s)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("map", help="map van de opname")
    ap.add_argument("-o", "--uit", help="naam van de uitvoer, zonder extensie")
    ap.add_argument("--voxel", type=float, default=20, help="resolutie in mm (kleiner = langzamer)")
    ap.add_argument("--schaal", type=float, default=1, help="nagemeten maat gedeeld door maat op de plattegrond")
    ap.add_argument("--zonder-imu", action="store_true", help="IMU-metingen niet gebruiken")
    x = ap.parse_args()
    maak_model(x.map.rstrip("/"), x.uit, x.voxel, x.schaal, not x.zonder_imu)
