#!/usr/bin/env python3
"""Maakt van een opname een gesloten STL (maten in mm)."""
import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage
from scipy.optimize import least_squares
from scipy.sparse import lil_matrix
from skimage.measure import marching_cubes

import meerbeeld
from mat import (MATTEN, VEL_B, VEL_H, bepaal_pose, detecteer,
                 herstel_midden, laad_schaal, maak_detector, marker_dieptes)


def kalibreer_mat(poses, K, mat, max_beelden=40):
    """Meet uit de beelden hoe de vellen werkelijk liggen (kieren, scheef geplakt)."""
    if mat.vellen == 1:
        return
    poses = [poses[i] for i in np.linspace(0, len(poses) - 1, min(len(poses), max_beelden)).astype(int)]
    vellen = np.concatenate([p.ids // mat.per_vel for p in poses])
    telling = np.bincount(vellen, minlength=mat.vellen)
    vast = int(np.argmax(telling))
    vrij = [v for v in range(mat.vellen) if v != vast and telling[v] >= 10]
    beeld = np.concatenate([np.full(len(p.ids), i) for i, p in enumerate(poses)])
    lokaal = np.concatenate([[mat.hoeken_geprint(i % mat.per_vel) for i in p.ids] for p in poses])
    midden = np.array([mat.velmidden(v) for v in vellen])[:, None]
    draai = np.array([mat.velhoek(v) for v in vellen])
    gemeten = np.concatenate([p.hoeken for p in poses])
    nv = 3 * len(vrij)

    def rest(x):
        c = np.zeros((mat.vellen, 3))
        c[vrij] = x[:nv].reshape(-1, 3) * (1, 1, 0.01)
        cx, sx = np.cos(c[vellen, 2] + draai)[:, None], np.sin(c[vellen, 2] + draai)[:, None]
        X = np.stack([cx * lokaal[..., 0] - sx * lokaal[..., 1],
                      sx * lokaal[..., 0] + cx * lokaal[..., 1]], -1) + midden + c[vellen, None, :2]
        v = x[nv:].reshape(-1, 6)
        R = np.stack([cv2.Rodrigues(r)[0] for r in v[:, :3]])[beeld]
        P = np.einsum("nij,nkj->nki", R[:, :, :2], X) + v[beeld, None, 3:]
        uv = np.stack([K[0, 0] * P[..., 0] / P[..., 2] + K[0, 2],
                       K[1, 1] * P[..., 1] / P[..., 2] + K[1, 2]], -1)
        return (uv - gemeten).ravel()

    x0 = np.concatenate([np.zeros(nv)] + [np.r_[cv2.Rodrigues(p.R)[0].ravel(), p.t] for p in poses])
    J = lil_matrix((gemeten.size, len(x0)), dtype=np.uint8)
    for n in range(len(vellen)):
        if vellen[n] in vrij:
            i = 3 * vrij.index(vellen[n])
            J[8 * n:8 * n + 8, i:i + 3] = 1
        i = nv + 6 * beeld[n]
        J[8 * n:8 * n + 8, i:i + 6] = 1
    r = least_squares(rest, x0, jac_sparsity=J, loss="soft_l1", f_scale=0.5, x_scale="jac", max_nfev=30)
    mat.correctie[vrij] = r.x[:nv].reshape(-1, 3) * (1, 1, 0.01)


def printschaal(mat):
    """Hoeveel kleiner de mat geprint is dan bedoeld (1 = goed).

    De vellen liggen met de randen tegen elkaar. Is de mat verkleind geprint, dan lijken alle
    vellen in beide richtingen naar verhouding even ver uit elkaar te liggen. Bij gewone kieren
    is dat niet zo.
    """
    breed, hoog = [], []
    for v in range(mat.vellen):
        r, k = divmod(v, mat.kolommen)
        gemeten = mat.velmidden(v) + mat.correctie[v, :2]
        if k:
            breed.append((gemeten[0] - mat.velmidden(v - 1)[0] - mat.correctie[v - 1, 0]) / VEL_B)
        if r:
            o = v - mat.kolommen
            hoog.append((mat.velmidden(o)[1] + mat.correctie[o, 1] - gemeten[1]) / VEL_H)
    if not breed or not hoog:
        return 1.0
    b, h = np.median(breed), np.median(hoog)
    if min(b, h) < 1.04 or abs(b - h) > 0.015:
        return 1.0
    return float(2 / (b + h))


def corrigeer_diepte(poses, dieptes, mat):
    """Vaste stereofout: 1/gemeten = a/werkelijk + b. Geeft (a, b, fout voor, fout na)."""
    p = np.vstack([marker_dieptes(q, d, mat) for q, d in zip(poses, dieptes)])
    if len(p) < 100:
        print("LET OP: te weinig diepte op de markers, diepte wordt niet gecorrigeerd")
        return 1.0, 0.0
    p = p[np.abs(p[:, 1] / p[:, 0] - np.median(p[:, 1] / p[:, 0])) < 0.05]
    x, y = 1 / p[:, 0], 1 / p[:, 1]
    ok = np.ones(len(x), bool)
    spreiding = np.percentile(p[:, 0], 95) / np.percentile(p[:, 0], 5)
    for _ in range(5):
        if spreiding > 1.3:
            a, b = np.polyfit(x[ok], y[ok], 1)
        else:                                                 # te weinig verschil in afstand
            a, b = 1.0, np.median(y[ok] - x[ok])
        r = np.abs(y - a * x - b)
        ok = r < 3 * 1.4826 * np.median(r[ok]) + 1e-9
    na = a / (1 / p[:, 1] - b) - p[:, 0]
    print(f"Dieptefout op de markers: {np.median(p[:, 1] - p[:, 0]):+.1f} mm, "
          f"na correctie {np.median(na):+.1f} mm (spreiding {1.4826 * np.median(np.abs(na)):.1f} mm)")
    return a, b


def schone_diepte(d, a, b):
    """Past de correctie toe en verwijdert zwevende punten langs randen."""
    z = d.astype(np.float32)
    leeg = d == 0
    hoog = cv2.dilate(z, np.ones((3, 3)))
    laag = cv2.erode(np.where(leeg, 1e6, z).astype(np.float32), np.ones((3, 3)))
    z[leeg | (hoog - laag > 0.03 * z)] = np.nan
    return (a / (1 / z - b)).astype(np.float32)


class Volume:
    """Voxelvolume (TSDF): gemiddelde afstand tot het oppervlak per voxel."""

    def __init__(self, breedte, hoogte, voxel, trunc):
        self.v, self.trunc = voxel, trunc
        n, m = int(np.ceil(breedte / voxel)), int(np.ceil(hoogte / voxel))
        self.x = ((np.arange(n) + 0.5) * voxel - n * voxel / 2).astype(np.float32)
        self.z = ((np.arange(m) + 0.5) * voxel).astype(np.float32)
        self.som = np.zeros((m, n, n), np.float32)
        self.gewicht = np.zeros((m, n, n), np.float32)
        self.aantal = np.zeros((m, n, n), np.uint16)

    def voeg_toe(self, z, K, R, t, plakken):
        R, t, K = R.astype(np.float32), t.astype(np.float32), K.astype(np.float32)
        Y, X = np.meshgrid(self.x, self.x, indexing="ij")
        basis = [R[i, 0] * X + R[i, 1] * Y + t[i] for i in range(3)]
        h, b = z.shape
        for k in plakken:
            cx, cy, cz = (basis[i] + R[i, 2] * self.z[k] for i in range(3))
            veilig = np.maximum(cz, 1)
            u = np.rint(K[0, 0] * cx / veilig + K[0, 2]).astype(np.int32)
            v = np.rint(K[1, 1] * cy / veilig + K[1, 2]).astype(np.int32)
            j, i = np.nonzero((cz > 50) & (u >= 0) & (u < b) & (v >= 0) & (v < h))
            sdf = z[v[j, i], u[j, i]] - cz[j, i]
            ok = sdf > -self.trunc                             # NaN valt hier ook af
            j, i, sdf = j[ok], i[ok], sdf[ok]
            w = (500 / cz[j, i]) ** 2
            self.som[k, j, i] += w * np.minimum(sdf / self.trunc, 1)
            self.gewicht[k, j, i] += w
            self.aantal[k, j, i] += 1

    def veld(self, onderkant, min_beelden=3):
        gezien = self.aantal >= min_beelden
        f = np.where(gezien, self.som / np.maximum(self.gewicht, 1e-6), 1.0)
        # Niet gezien, maar wel onder een gemeten oppervlak: binnenkant van het object.
        binnen = gezien & (f < 0)
        eronder = np.logical_or.accumulate(binnen[::-1], axis=0)[::-1]
        f[~gezien & eronder] = -1.0
        # De mat zelf wegsnijden en de vorm recht doortrekken tot de tafel.
        k = int(np.ceil(onderkant / self.v))
        f[:k] = f[k]
        f = ndimage.gaussian_filter(f, (0.7, 0.7, 0.7))
        return f


def naar_mesh(f, vol):
    masker, n = ndimage.label(f < 0)
    if n == 0:
        return None
    grootte = np.bincount(masker.ravel())
    grootte[0] = 0
    hoofd = masker == np.argmax(grootte)
    f = np.where((f < 0) & ~hoofd, 0.01, f)
    # luchtbellen binnenin dichtmaken
    f = np.where(ndimage.binary_fill_holes(hoofd) & ~hoofd, -0.01, f)
    f = np.pad(f, 1, constant_values=1.0)
    f[0] = np.where(f[1] < 0, -f[1], 1.0)                     # vlakke onderkant precies op z = 0
    p, vlak, _, _ = marching_cubes(f.astype(np.float32), 0.0)
    p = (p - 0.5) * vol.v
    xyz = np.column_stack([p[:, 2] + vol.x[0] - vol.v / 2, p[:, 1] + vol.x[0] - vol.v / 2, p[:, 0]])
    a, b, c = (xyz[vlak[:, i]] for i in range(3))
    if np.einsum("ij,ij->i", a, np.cross(b, c)).sum() < 0:    # normalen naar buiten
        vlak = vlak[:, ::-1]
    return xyz, vlak


def is_gesloten(vlak):
    r = np.sort(np.concatenate([vlak[:, [0, 1]], vlak[:, [1, 2]], vlak[:, [2, 0]]]), axis=1)
    return bool((np.unique(r, axis=0, return_counts=True)[1] % 2 == 0).all())


def schrijf_stl(pad, p, vlak):
    t = p[vlak].astype("<f4")
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    uit = np.zeros(len(t), np.dtype([("n", "<f4", 3), ("t", "<f4", (3, 3)), ("a", "<u2")]))
    uit["n"], uit["t"] = n, t
    with open(pad, "wb") as fh:
        fh.write(b"OAK-D handscanner (mm)".ljust(80, b" "))
        fh.write(np.uint32(len(t)).tobytes())
        fh.write(uit.tobytes())


def meld_schaal(mat, plato, marker):
    """Kiest de schaal van het model en vertelt waar die vandaan komt."""
    if marker:
        schaal = marker / mat.marker
        print(f"Schaal volgens de opgegeven markermaat van {marker:g} mm: {schaal:.3f}")
    elif mat.schaal:
        schaal = 1.0                                           # de maten van de mat kloppen al
        print(f"Schaal volgens de kalibratie van de mat: {100 * mat.schaal[0]:.1f} % breed, "
              f"{100 * mat.schaal[1]:.1f} % hoog")
        if printschaal(mat) < 1:
            print("LET OP: de kalibratie lijkt niet bij deze mat te horen, want de vellen liggen volgens de "
                  "beelden te ver uit elkaar. Meet de mat opnieuw na.")
    elif plato:
        schaal = 1.0
        print("LET OP: de mat van het draaiplateau is niet gekalibreerd. De maten kloppen alleen als hij op "
              "100 % geprint is. Meet hem na en reken de scan opnieuw uit met de kalibratie.")
    else:
        schaal = printschaal(mat)
        if schaal < 1:
            print(f"LET OP: de mat is te klein geprint, op ongeveer {100 * schaal:.0f} %. Dit is verrekend. "
                  f"Een zwarte marker hoort {mat.marker:.0f} mm breed te zijn en is nu ongeveer "
                  f"{mat.marker * schaal:.1f} mm. Vul de nagemeten maat in voor een precieze schaal.")
    return schaal


def reconstrueer(map_, uit, voxel=None, doos=None, onderkant=2.0, marker=0.0,
                 methode="beelden", kalibratie=False):
    map_ = Path(map_)
    info = json.loads((map_ / "scan.json").read_text())
    if info.get("modus") == "ruimte":
        raise SystemExit(f"Dit is een kamerscan. Gebruik: python ruimte_model.py {map_}")
    if info.get("modus") == "vrij":
        raise SystemExit(f"Dit is een scan zonder mat. Gebruik: python reconstrueer_vrij.py {map_}")
    plato = info.get("modus") == "plato"
    doos = doos or (200.0 if plato else 300.0)
    K, mat = herstel_midden(info["K"]), MATTEN["plato" if plato else "mat"](info["kolommen"], info["rijen"])
    det = maak_detector(mat)
    if not marker:                                             # een opgegeven markermaat gaat voor
        s = laad_schaal(mat.soort) if kalibratie else info.get("mat_schaal")
        if kalibratie and not s:
            raise SystemExit("Er is geen kalibratie van de mat opgeslagen.")
        mat.schaal = tuple(s) if s else None
    if info.get("hoog"):
        import hoog
        schaal = meld_schaal(mat, True, marker)
        if marker:
            mat.schaal = schaal, schaal
        return *hoog.reconstrueer(map_, info, uit, voxel, doos, onderkant, mat), mat
    paden = sorted(map_.glob("*_grijs.png"))
    print(f"{len(paden)} beelden lezen")
    markers, dieptes, grijs = [], [], []
    for p in paden:
        grijs.append(cv2.imread(str(p), cv2.IMREAD_GRAYSCALE))
        markers.append(detecteer(det, grijs[-1], mat))
        dieptes.append(cv2.imread(str(p).replace("_grijs", "_diepte"), cv2.IMREAD_UNCHANGED))

    def bepaal():
        r = [bepaal_pose(*m, K, mat) for m in markers]
        goed = [i for i, q in enumerate(r) if q is not None]
        return [r[i] for i in goed], [dieptes[i] for i in goed], [grijs[i] for i in goed]

    poses, d, g = bepaal()
    if len(poses) < 10:
        raise SystemExit("Te weinig beelden waarin de mat herkend is (minimaal 10).")
    voor = np.mean([p.fout for p in poses])
    kalibreer_mat(poses, K, mat)
    poses, d, g = bepaal()
    print(f"Mat gekalibreerd: markerfout van {voor:.2f} naar {np.mean([p.fout for p in poses]):.2f} px, "
          f"{len(poses)} beelden bruikbaar")
    a, b = corrigeer_diepte(poses, d, mat)
    schaal = meld_schaal(mat, plato, marker)
    for p in poses:
        p.t = p.t * schaal
    a *= schaal
    if methode == "beelden":
        r = maak_stl_beelden(poses, g, K, uit, voxel, doos, onderkant, plato)
        if r is not None:
            return *r, mat
        print("LET OP: te weinig verschillende standpunten, daarom is alleen de diepte van de "
              "camera zelf gebruikt. Dat is minder nauwkeurig.")
    return *maak_stl(poses, d, K, a, b, uit, voxel or 2.0, doos, max(onderkant, 4.0)), mat


def voeg_samen(vol, kaarten, poses, K, melding):
    n = min(8, os.cpu_count() or 1)
    plakken = [range(i, len(vol.z), n) for i in range(n)]
    with ThreadPoolExecutor(n) as pool:
        for i, (z, p) in enumerate(zip(kaarten, poses)):
            list(pool.map(lambda s: vol.voeg_toe(z, K, p.R, p.t, s), plakken))
            print(f"\r{melding} {i + 1}/{len(poses)}", end="", flush=True)
    print()


def maak_stl_beelden(poses, grijs, K, uit, voxel, doos, onderkant, draait=False):
    """Vorm uit de beelden zelf, of None als er te weinig verschillende standpunten zijn."""
    # eerst grof: waar staat het object en hoe groot is het?
    half = K * [[0.5], [0.5], [1]]
    half[:2, 2] -= 0.25
    klein = [cv2.resize(q, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA) for q in grijs]
    kaarten, gekozen = meerbeeld.dieptekaarten(klein, poses, half, (-doos / 2, -doos / 2, doos / 2, doos / 2, doos),
                                               60, "Object zoeken", draait)
    if len(kaarten) < 10:
        return None
    om = meerbeeld.zoek_object(kaarten, gekozen, half, doos, 8, 3)
    if om is None:
        return None
    x0, y0, x1, y1, top = om
    print(f"Object gevonden: ongeveer {x1 - x0:.0f} x {y1 - y0:.0f} x {top:.0f} mm")
    marge = 12
    om = max(x0 - marge, -doos / 2), max(y0 - marge, -doos / 2), min(x1 + marge, doos / 2), \
        min(y1 + marge, doos / 2), min(top + marge, doos)
    breedte = 2 * max(abs(q) for q in om[:4])
    voxel = voxel or float(np.clip(max(breedte, om[4]) / 170, 1, 2))
    kaarten, gekozen = meerbeeld.dieptekaarten(grijs, poses, K, om, draait=draait)
    if len(kaarten) < 10:
        return None
    vol = Volume(breedte, om[4], voxel, trunc=4 * voxel)
    voeg_samen(vol, kaarten, gekozen, K, "Samenvoegen")
    return bewaar(vol, onderkant, uit)


def maak_stl(poses, d, K, a, b, uit, voxel, doos, onderkant):
    """Voegt de dieptekaarten samen en schrijft de STL. De tafel ligt op z = 0."""
    marge = 20
    vol = Volume(doos + 2 * marge, doos + marge, voxel, trunc=max(4 * voxel, 8.0))
    voeg_samen(vol, (schone_diepte(q, a, b) for q in d), poses, K, "Samenvoegen")
    return bewaar(vol, onderkant, uit)


def bewaar(vol, onderkant, uit):
    mesh = naar_mesh(vol.veld(onderkant), vol)
    if mesh is None:
        raise SystemExit("Geen object gevonden. Stond het in het midden van het scanvolume?")
    p, vlak = mesh
    schrijf_stl(uit, p, vlak)
    m = p.max(0) - p.min(0)
    print(f"{uit}: {len(vlak)} driehoeken, {m[0]:.0f} x {m[1]:.0f} x {m[2]:.0f} mm, "
          f"{'gesloten' if is_gesloten(vlak) else 'NIET helemaal gesloten'}")
    return p, vlak


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("map", help="map van de opname")
    ap.add_argument("-o", "--uit", help="naam van de STL")
    ap.add_argument("--voxel", type=float, help="resolutie in mm (standaard 1 tot 2, naar de grootte)")
    ap.add_argument("--doos", type=float, help="maat van het scanvolume in mm (standaard 300, plateau 200)")
    ap.add_argument("--onderkant", type=float, default=2, help="hoogte die van de tafel wordt weggesneden")
    ap.add_argument("--marker", type=float, default=0,
                    help="nagemeten breedte van een zwarte marker in mm (0 = zelf bepalen)")
    ap.add_argument("--kalibratie", type=int, choices=(0, 1), default=0,
                    help="1 = de nu opgeslagen kalibratie van de mat, 0 = die van tijdens de opname")
    ap.add_argument("--methode", choices=("beelden", "camera"), default="beelden",
                    help="camera = alleen de diepte van de camera zelf (sneller, minder nauwkeurig)")
    x = ap.parse_args()
    reconstrueer(x.map, x.uit or x.map.rstrip("/") + ".stl", x.voxel, x.doos, x.onderkant,
                 x.marker, x.methode, bool(x.kalibratie))
