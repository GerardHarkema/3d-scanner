#!/usr/bin/env python3
"""Test de ruimtescanner zonder camera: scant een gesimuleerde kamer en meet de fouten.

Extra nodig: pip install open3d
De kamer is L-vormig met een schuine wand, een deuropening naar een gang, en meubels. De wanden
hebben weinig patroon. De diepte komt uit echte stereomatching met een vaste fout van 0,3 pixel,
en de fabrieksstand van de IMU is verkeerd, net als bij de echte camera.
"""
import argparse
import json
import os
import shutil
import zipfile
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import cv2
import numpy as np
import open3d as o3d
from scipy.interpolate import CubicSpline
from scipy.ndimage import gaussian_filter, map_coordinates
from shapely.geometry import Polygon

from volgen import rot

B, H, F, BASIS = 1280, 800, 800.0, 75.0
K = np.array([[F, 0, 639.5], [0, F, 399.5], [0, 0, 1]])
FPS, HZ, G = 10, 200, 9.81
KAMER = np.array([[0, 0], [5000, 0], [5000, 2600], [3000, 2600], [3000, 4200], [800, 4200], [0, 3400]], float)
HOOG = 2600.0
DEUR = (1200.0, 2100.0, 2050.0)                                # in de wand y = 0: x van, x tot, hoogte


def vlak4(a, b, c, d):
    m = o3d.geometry.TriangleMesh(o3d.utility.Vector3dVector(np.array([a, b, c, d], float)),
                                  o3d.utility.Vector3iVector([[0, 1, 2], [0, 2, 3]]))
    return m


def wand(a, b, z0=0.0, z1=HOOG):
    return vlak4((*a, z0), (*b, z0), (*b, z1), (*a, z1))


def kamer():
    T = o3d.geometry.TriangleMesh
    d0, d1, dh = DEUR
    n = len(KAMER)
    delen = [wand(KAMER[i], KAMER[(i + 1) % n]) for i in range(1, n)]
    delen += [wand((0, 0), (d0, 0)), wand((d1, 0), (5000, 0)), wand((d0, 0), (d1, 0), dh, HOOG)]
    g = -1300                                                  # gang achter de deur
    delen += [wand((-500, g), (3500, g)), wand((-500, g), (-500, 0)), wand((3500, g), (3500, 0)),
              wand((-500, -100), (d0, -100)), wand((d1, -100), (3500, -100)),
              wand((d0, -100), (d0, 0), 0, dh), wand((d1, -100), (d1, 0), 0, dh)]
    delen += [vlak4((-600, g - 100, z), (5100, g - 100, z), (5100, 4300, z), (-600, 4300, z)) for z in (0, HOOG)]
    def doos(x, y, z, bx, by, bz):
        return T.create_box(bx, by, bz).translate((x, y, z))
    delen += [doos(3300, 1700, 0, 1600, 880, 420), doos(3300, 2380, 420, 1600, 200, 400),   # bank
              doos(2300, 100, 700, 1100, 650, 40), doos(2350, 150, 0, 60, 60, 700),          # tafel
              doos(3290, 640, 0, 60, 60, 700), doos(3290, 150, 0, 60, 60, 700), doos(2350, 640, 0, 60, 60, 700),
              doos(20, 1300, 0, 350, 1200, 900), doos(100, 1500, 900, 200, 300, 350),        # kast met tv
              doos(4600, 100, 0, 350, 500, 1200)]
    return delen


class Wereld:
    def __init__(self):
        self.s = o3d.t.geometry.RaycastingScene()
        for d in kamer():
            self.s.add_triangles(o3d.t.geometry.TriangleMesh.from_legacy(d))
        rng = np.random.default_rng(1)
        r = rng.normal(0, 1, (96, 96, 96)).astype(np.float32)
        r = gaussian_filter(r, 0.7, mode="wrap")
        self.ruis = r / r.std()

    def n3(self, P, korrel):
        return map_coordinates(self.ruis, (P / korrel).T, order=1, mode="grid-wrap")

    def kleur(self, P, n):
        kamerwand = (np.abs(n[:, 2]) < 0.1)
        g = 165 + 3.5 * self.n3(P, 12) + 5 * self.n3(P, 160) + 14 * (n @ [0.5, 0.3, 0.1])     # stucwerk
        # posters en schilderijen
        langs = P[:, 0] + 1.37 * P[:, 1]
        poster = kamerwand & (P[:, 2] > 1150) & (P[:, 2] < 1750) & (langs % 1300 < 480)
        g[poster] = 120 + 45 * self.n3(P[poster], 35) + 20 * self.n3(P[poster], 9)
        vloer = P[:, 2] < 5
        plank = np.floor(P[vloer, 1] / 140)
        g[vloer] = 95 + 14 * self.n3(P[vloer] * [0.12, 1, 1] + plank[:, None] * [37, 0, 0], 8) \
            - 45 * (P[vloer, 1] % 140 < 5) + 6 * np.sin(plank * 7)
        dak = P[:, 2] > HOOG - 5
        g[dak] = 190 + 3 * self.n3(P[dak], 12) + 4 * self.n3(P[dak], 160)
        plint = kamerwand & (P[:, 2] < 80)
        g[plint] = 215
        meubel = self.binnen(P)
        g[meubel] = 90 + 22 * self.n3(P[meubel], 14) + 18 * self.n3(P[meubel], 60) + 25 * n[meubel] @ [0.3, 0.2, 0.7]
        return g

    @staticmethod
    def binnen(P):
        """Punten die niet op vloer, plafond of wand liggen, zijn meubels."""
        x, y, z = P.T
        d = np.full(len(P), np.inf)
        for a, b in zip(KAMER, np.roll(KAMER, -1, 0)):
            r = (b - a) / np.linalg.norm(b - a)
            d = np.minimum(d, np.abs((x - a[0]) * r[1] - (y - a[1]) * r[0]))
        return (z > 5) & (z < HOOG - 5) & (d > 8) & (y > 0)

    def render(self, R, c, rng):
        u, v = np.meshgrid(np.arange(B), np.arange(H))
        r = np.stack([(u - K[0, 2]) / F, (v - K[1, 2]) / F, np.ones(u.shape)], -1).reshape(-1, 3) @ R
        a = self.s.cast_rays(o3d.core.Tensor(np.hstack([np.broadcast_to(c, r.shape), r]).astype(np.float32)))
        d = np.minimum(a["t_hit"].numpy(), 20000)
        g = self.kleur(c + r * d[:, None], a["primitive_normals"].numpy()).reshape(H, B).astype(np.float32)
        g = cv2.GaussianBlur(g, (0, 0), 0.6)
        return np.clip(g + rng.normal(0, 2.0, g.shape), 0, 255).astype(np.uint8)


def stereo(l, r, bias):
    m = cv2.StereoSGBM_create(0, 96, 5, 8 * 25, 32 * 25, 1, 0, 10, 100, 2)
    breed = [cv2.copyMakeBorder(x, 0, 0, 96, 0, cv2.BORDER_CONSTANT) for x in (l, r)]
    d = np.round(m.compute(*breed)[:, 96:] / 2.0) / 8          # 3 bits subpixel
    z = np.where(d > 1, F * BASIS / np.maximum(d + bias, 1), 0)
    return np.where(z < 65535, z, 0).astype(np.uint16)


PAD = CubicSpline(np.arange(7) / 6, np.array([[1500, 1300], [3500, 1050], [3900, 1300], [2500, 1700],
                                              [2100, 2900], [1300, 2700], [1500, 1300]]), bc_type="periodic")


def baan(t, duur):
    """1 s stil, dan drie rondes door de kamer, kijkend naar buiten: recht, omhoog, omlaag."""
    f = 3 * np.clip((t - 1) / (duur - 1), 0, 1)
    s = min(max(t - 1, 0), 1)
    pos = np.r_[PAD(f % 1), 1450 + s * 25 * np.sin(4 * t)] + s * np.array([12 * np.sin(3.1 * t), 12 * np.cos(2.7 * t), 0])
    az = 2 * np.pi * f + np.radians(225) + s * 0.05 * np.sin(1.9 * t)
    el = np.radians(np.interp(f, [0, .9, 1.1, 1.9, 2.1, 3], [-4, -4, 36, 36, -30, -30]) + s * 3 * np.sin(1.3 * t))
    z = np.array([np.cos(az) * np.cos(el), np.sin(az) * np.cos(el), np.sin(el)])
    x = np.cross(z, [0, 0, 1])
    x /= np.linalg.norm(x)
    return rot([0, 0, s * 0.06 * np.sin(1.7 * t)]) @ np.stack([x, np.cross(z, x), z]), pos


def simuleer_imu(duur, rng, R_ic):
    h, uit = 1e-3, []
    for t in np.arange(0.01, duur - 0.01, 1 / HZ):
        (R0, p0), (R1, p1), (R2, p2) = (baan(q, duur) for q in (t - h, t, t + h))
        w = cv2.Rodrigues(R0 @ R2.T)[0].ravel() / (2 * h)
        a = R1 @ ((p0 - 2 * p1 + p2) / h ** 2 / 1000 + [0, 0, G])
        uit.append(np.r_[t, R_ic.T @ w + [0.012, -0.008, 0.01] + rng.normal(0, 0.004, 3),
                         R_ic.T @ a + rng.normal(0, 0.05, 3)])
    return np.array(uit)


_w = None


def _start():
    global _w
    cv2.setNumThreads(1)
    _w = Wereld()


def _render(arg):
    i, t, duur = arg
    rng = np.random.default_rng(1000 + i)
    R, pos = baan(t, duur)
    l, r = _w.render(R, pos, rng), _w.render(R, pos + BASIS * R[0], rng)
    return l, stereo(l, r, 0.3)


def maak_beelden(map_, n):
    map_ = Path(map_)
    if (map_ / "klaar").exists():
        return
    map_.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(os.cpu_count(), get_context("spawn"), _start) as ex:
        for i, (l, d) in enumerate(ex.map(_render, [(i, i / FPS, n / FPS) for i in range(n)])):
            cv2.imwrite(str(map_ / f"{i:04d}_l.png"), l, [cv2.IMWRITE_PNG_COMPRESSION, 1])
            cv2.imwrite(str(map_ / f"{i:04d}_d.png"), d, [cv2.IMWRITE_PNG_COMPRESSION, 1])
            print(f"\rRenderen {i + 1}/{n}", end="", flush=True)
    print()
    (map_ / "klaar").write_text(str(n))


def neem_op(bron, map_, n, met_imu):
    """Speelt de beelden af alsof ze van de camera komen."""
    from ruimte_scannen import Sessie, advies, teken
    duur, rng = n / FPS, np.random.default_rng(5)
    echte_stand = rot([0.015, -0.01, 0.012])                   # bijna recht op de camera
    fabriek = np.array([[0, 1.0, 0], [1, 0, 0], [0, 0, -1]])   # verkeerd, zoals op de echte camera
    imu = simuleer_imu(duur, rng, echte_stand) if met_imu else np.zeros((0, 7))
    if Path(map_).exists():
        shutil.rmtree(map_)
    sessie = Sessie(map_, fabriek if met_imu else None)
    k = kwijt = 0
    for i in range(n):
        l = cv2.imread(f"{bron}/{i:04d}_l.png", cv2.IMREAD_GRAYSCALE)
        d = cv2.imread(f"{bron}/{i:04d}_d.png", cv2.IMREAD_UNCHANGED)
        t, k0 = i / FPS, k
        k = np.searchsorted(imu[:, 0], t + 0.01)
        sessie.loopt = i >= 5                                  # hier drukt de gebruiker op spatie
        sessie.verwerk(l, d, K, t, imu[k0:k].tolist())
        kwijt += sessie.volger is not None and sessie.pose is None
        if i == int(n * 0.45):
            cv2.imwrite(str(map_) + "_scherm.png", teken(l, d, sessie, *advies(sessie, d)))
    sessie.bewaar()
    print(f"Opname: {len(sessie.beelden)} van {n} beelden bewaard, spoor kwijt in {kwijt} beelden")


def main():
    from ruimte_model import maak_model
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--beelden", type=int, default=420)
    ap.add_argument("--voxel", type=float, default=20.0)
    ap.add_argument("--zonder-imu", action="store_true")
    a = ap.parse_args()
    bron = f"scan_simulatie_ruimte_beelden_{a.beelden}"
    naam = "simulatie_ruimte" + ("_zonder_imu" if a.zonder_imu else "")
    maak_beelden(bron, a.beelden)
    neem_op(bron, naam, a.beelden, not a.zonder_imu)
    p, vlak, plan, houd, poses, _ = maak_model(naam, None, a.voxel, 1.0, not a.zonder_imu)

    # uitlijnen op de echte camerabaan (draaien en schuiven, niet schalen)
    tijden = [json.loads((Path(naam) / "scan.json").read_text())["beelden"][i]["tijd"] for i in houd]
    echt = np.array([baan(t, a.beelden / FPS)[1] for t in tijden])
    c = np.array([-R.T @ t for R, t in poses])
    U, _, V = np.linalg.svd((echt - echt.mean(0)).T @ (c - c.mean(0)))
    A = U @ np.diag([1, 1, np.linalg.det(U @ V)]) @ V
    b = echt.mean(0) - A @ c.mean(0)
    fout = np.linalg.norm(c @ A.T + b - echt, axis=1)
    print(f"Camerapositie: mediaan {np.median(fout):.0f} mm ernaast, maximaal {fout.max():.0f} mm")
    m = o3d.geometry.TriangleMesh(o3d.utility.Vector3dVector(p @ A.T + b), o3d.utility.Vector3iVector(vlak))
    q = np.asarray(m.sample_points_uniformly(200000).points).astype(np.float32)
    s = o3d.t.geometry.RaycastingScene()
    for d in kamer():
        s.add_triangles(o3d.t.geometry.TriangleMesh.from_legacy(d))
    e = s.compute_distance(o3d.core.Tensor(q)).numpy()
    print(f"Model: mediaan {np.median(e):.0f} mm fout, 90 % binnen {np.percentile(e, 90):.0f} mm")
    assert plan is not None, "geen plattegrond"
    assert zipfile.ZipFile(naam + "_plattegrond.FCStd").testzip() is None
    vorm = Polygon(np.array(plan.vorm.exterior.coords) @ A[:2, :2].T + b[:2])
    echt = Polygon(KAMER)
    iou = vorm.intersection(echt).area / vorm.union(echt).area
    lengtes = sorted(np.linalg.norm(q - p) for p, q, _ in plan.randen)
    waar = sorted(np.linalg.norm(np.roll(KAMER, -1, 0) - KAMER, axis=1))
    print("Wanden gemeten:", np.round(lengtes).astype(int), "\nWanden echt:   ", np.round(waar).astype(int))
    print(f"Oppervlak {vorm.area / 1e6:.2f} m2 (echt {echt.area / 1e6:.2f}), overlap {100 * iou:.1f} %, "
          f"plafond {plan.hoogte or 0:.0f} mm (echt {HOOG:.0f})")
    assert len(lengtes) == len(waar) and np.abs(np.subtract(lengtes, waar)).max() < 80 and iou > 0.96
    assert plan.hoogte and abs(plan.hoogte - HOOG) < 50
    print("GESLAAGD")


if __name__ == "__main__":
    main()
