#!/usr/bin/env python3
"""Test de variant zonder markermat: simuleert beeld, diepte en IMU, en meet de fout.

Extra nodig: pip install open3d
Er is geen mat. Het object staat op een krant op een tafel en de IMU heeft een
nulpuntsfout, ruis en een montagehoek die iets afwijkt van de fabriekskalibratie.
"""
import argparse
import json
import os
import shutil
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import cv2
import numpy as np

from reconstrueer_vrij import reconstrueer_vrij
from scannen import teken
from test_simulatie import BASIS, K, Wereld, ndi, stereo, testobject, vergelijk

FPS, HZ = 10, 200
G = 9.81
RONDES = [25, 45, 65]


def krant(rng):
    """Bedrukt papier, 1 mm per pixel: koppen, tekstregels en foto's."""
    im = np.full((900, 900), 205, np.float32)
    for x in range(10, 880, 74):
        y = 10
        while y < 870:
            soort = rng.random()
            if soort < 0.12:
                h = int(rng.integers(30, 60))
                foto = cv2.GaussianBlur(rng.uniform(0, 255, (h, 66)).astype(np.float32), (0, 0), 3)
                foto = (foto - foto.min()) / np.ptp(foto) * 190 + 20
                im[y:y + h, x:x + 66] = foto[:900 - y]
            else:
                h = 9 if soort < 0.25 else 3
                b = x
                while b < x + 62:
                    w = int(rng.integers(2, 9)) * (2 if h == 9 else 1)
                    im[y:y + h - 1, b:min(b + w, x + 66)] = 45 if h == 9 else 95
                    b += w + 2
            y += h + 2
    return im


class WereldVrij(Wereld):
    def __init__(self, delen, rng):
        super().__init__(delen, rng)
        self.krant = krant(rng)

    def kleur(self, P, obj, n):
        g = np.full(len(P), 90.0)
        g[obj] = 125 + 25 * ndi(self.ruis, P[obj] / 3.0) + 40 * n[obj] @ np.array([0.3, 0.2, 0.6])
        v = ~obj
        g[v] = 60 + 0.4 * self.vloer[(P[v, 1] / 5).astype(int) % 600, (P[v, 0] / 5).astype(int) % 600]
        op = v & (np.abs(P[:, :2]) < 449).all(1)
        g[op] = self.krant[(P[op, 1] + 450).astype(int), (P[op, 0] + 450).astype(int)]
        return g


def baan(t, duur):
    """Vloeiende handbeweging: 1 s stil, dan drie rondes. Geeft R (wereld->camera) en positie."""
    f = np.clip((t - 1) / (duur - 1), 0, 1)
    az = 2 * np.pi * len(RONDES) * f + 0.4
    el = np.radians(np.interp(len(RONDES) * f, [0, .85, 1.15, 1.85, 2.15, 3],
                              np.repeat(RONDES, 2)) + 3 * np.sin(2.1 * az))
    s = min(max(t - 1, 0), 1)
    r = 560 + s * 30 * np.sin(1.7 * az)
    doel = np.array([0, 0, 90]) + s * 15 * np.array([np.sin(2.9 * t), np.sin(2.3 * t), np.cos(1.9 * t)])
    pos = np.array([0, 0, 90]) + r * np.array([np.cos(az) * np.cos(el), np.sin(az) * np.cos(el), np.sin(el)])
    z = (doel - pos) / np.linalg.norm(doel - pos)
    x = np.cross(z, [0, 0, 1])
    x /= np.linalg.norm(x)
    rol = s * 0.08 * np.sin(1.3 * t)
    R = np.stack([x, np.cross(z, x), z])
    return np.array([[np.cos(rol), np.sin(rol), 0], [-np.sin(rol), np.cos(rol), 0], [0, 0, 1]]) @ R, pos


def simuleer_imu(duur, rng, R_ic):
    """Metingen in IMU-assen: tijd, gyro (rad/s), versnelling (m/s2). R_ic: IMU -> camera."""
    h, uit = 1e-3, []
    for t in np.arange(0.01, duur - 0.01, 1 / HZ):
        R0, p0 = baan(t - h, duur)
        R1, p1 = baan(t, duur)
        R2, p2 = baan(t + h, duur)
        w = cv2.Rodrigues(R0 @ R2.T)[0].ravel() / (2 * h)      # draaiing in cameraassen
        a = R1 @ ((p0 - 2 * p1 + p2) / h ** 2 / 1000 + [0, 0, G])
        uit.append(np.r_[t, R_ic.T @ w + [0.012, -0.008, 0.01] + rng.normal(0, 0.004, 3),
                         R_ic.T @ a + rng.normal(0, 0.05, 3)])
    return np.array(uit)


_w = None


def _start():
    global _w
    cv2.setNumThreads(1)
    _w = WereldVrij(testobject(), np.random.default_rng(1))


def _render(arg):
    i, t, duur = arg
    rng = np.random.default_rng(1000 + i)
    R, pos = baan(t, duur)
    l, r = _w.render(R, -R @ pos, rng), _w.render(R, -R @ pos - (BASIS, 0, 0), rng)
    return l, stereo(l, r, 0.4)


def maak_beelden(map_, n):
    """Rendert alle camerabeelden één keer en bewaart ze."""
    map_ = Path(map_)
    if (map_ / "klaar").exists():
        return
    map_.mkdir(parents=True, exist_ok=True)
    duur = n / FPS
    with ProcessPoolExecutor(os.cpu_count(), get_context("spawn"), _start) as ex:
        for i, (l, d) in enumerate(ex.map(_render, [(i, i / FPS, duur) for i in range(n)])):
            cv2.imwrite(str(map_ / f"{i:04d}_l.png"), l)
            cv2.imwrite(str(map_ / f"{i:04d}_d.png"), d)
            print(f"\rRenderen {i + 1}/{n}", end="", flush=True)
    print()
    (map_ / "klaar").write_text(str(n))


def neem_op(bron, map_, n, met_imu):
    """Speelt de beelden af alsof ze van de camera komen."""
    from scannen_vrij import Sessie, advies
    from volgen import rot
    duur, rng = n / FPS, np.random.default_rng(5)
    R_ic = rot([1.2, -1.2, 1.2])                               # echte stand van de IMU
    imu = simuleer_imu(duur, rng, R_ic) if met_imu else np.zeros((0, 7))
    if Path(map_).exists():
        shutil.rmtree(map_)
    sessie = Sessie(map_, rot([0.02, -0.015, 0.01]) @ R_ic if met_imu else None)
    k = kwijt = 0
    for i in range(n):
        l = cv2.imread(f"{bron}/{i:04d}_l.png", cv2.IMREAD_GRAYSCALE)
        d = cv2.imread(f"{bron}/{i:04d}_d.png", cv2.IMREAD_UNCHANGED)
        t, k0 = i / FPS, k
        k = np.searchsorted(imu[:, 0], t + 0.01)
        if i == 5:                                             # hier drukt de gebruiker op spatie
            fout = sessie.begin(l, d, K)
            assert fout is None, fout
            sessie.loopt = True
        sessie.verwerk(l, d, t, imu[k0:k].tolist())
        kwijt += sessie.volger is not None and sessie.pose is None
        if i == n // 2:
            cv2.imwrite(str(map_) + "_scherm.png",
                        teken(l, d, K, sessie.pose, sessie, *advies(sessie, False), True, 300))
    sessie.bewaar()
    print(f"Opname: {len(sessie.beelden)} van {n} beelden bewaard, spoor kwijt in {kwijt} beelden")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--beelden", type=int, default=370)
    ap.add_argument("--voxel", type=float, default=2.0)
    ap.add_argument("--zonder-imu", action="store_true")
    a = ap.parse_args()
    bron = f"scan_simulatie_beelden_{a.beelden}"
    naam = "simulatie_vrij" + ("_zonder_imu" if a.zonder_imu else "")
    maak_beelden(bron, a.beelden)
    neem_op(bron, naam, a.beelden, not a.zonder_imu)
    p, vlak, (S, s), houd, poses = reconstrueer_vrij(naam, naam + ".stl", a.voxel)

    # De echte baan is bekend: daarmee ligt de STL op 10 mm na goed om te vergelijken.
    tijden = [json.loads((Path(naam) / "scan.json").read_text())["beelden"][i]["tijd"] for i in houd]
    echt = [baan(t, a.beelden / FPS) for t in tijden]
    R0, p0 = echt[0]
    A = R0.T @ poses[0][0]                                     # scanwereld -> echte wereld
    a0 = p0 + A @ poses[0][0].T @ poses[0][1]
    fout = [np.linalg.norm(A @ (-R.T @ t) + a0 - q) for (R, t), (_, q) in zip(poses, echt)]
    print(f"Camerapositie: mediaan {np.median(fout):.1f} mm ernaast, maximaal {np.max(fout):.1f} mm")
    vergelijk((p - s) @ S @ A.T + a0, vlak, testobject())


if __name__ == "__main__":
    main()
