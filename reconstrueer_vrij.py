#!/usr/bin/env python3
"""Maakt een gesloten STL (mm) van een scan zonder markermat, gemaakt met scannen_vrij.py."""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from mat import Pose, herstel_midden
from reconstrueer import maak_stl
from tafel import assen, kijkpunt, punten, verplaats, vind_object, vind_tafel
from volgen import (BASIS, Imu, Kenmerken, grootste_groep, maak_sporen, optimaliseer,
                    posegraaf, zoek_paren)


def bepaal_standpunten(grijs, dieptes, tijden, poses, K, imu):
    """Geeft (behouden beelden, poses, stereofout in px, richting omhoog of None)."""
    ken = [Kenmerken(g, d, K) for g, d in zip(grijs, dieptes)]
    paren = zoek_paren(ken, poses, K)
    if not paren:
        raise SystemExit("De beelden zijn niet aan elkaar te koppelen: te weinig patroon in beeld.")
    houd = grootste_groep(len(poses), paren)
    if len(houd) < len(poses):
        print(f"LET OP: {len(poses) - len(houd)} beelden sluiten niet aan en vallen af")
    nieuw = {int(i): k for k, i in enumerate(houd)}
    paren = [(nieuw[p[0]], nieuw[p[1]], *p[2:]) for p in paren if p[0] in nieuw and p[1] in nieuw]
    poses, tijden = [poses[i] for i in houd], [tijden[i] for i in houd]
    if len(poses) < 10:
        raise SystemExit("Te weinig aansluitende beelden (minimaal 10).")
    if not any(p[1] - p[0] > len(poses) // 3 for p in paren):
        print("LET OP: het einde van de scan sluit niet aan op het begin. "
              "Loop een volledige ronde voor een nauwkeurig resultaat.")
    poses = posegraaf(poses, paren)
    sporen = maak_sporen([ken[i] for i in houd], paren)
    poses, delta, _ = optimaliseer(poses, *sporen, K)
    omhoog = None
    if imu is not None:
        rest = imu.kalibreer(poses, tijden)
        if rest is None:
            print("LET OP: de IMU past niet bij de beelden en wordt niet gebruikt")
        else:
            print(f"IMU gekalibreerd: restfout {rest:.1f} graden/s, tijdverschil {imu.dt * 1000:+.0f} ms")
            omhoog = imu.omhoog(poses, tijden)
            gyro = []
            for i in range(len(poses) - 1):
                h = tijden[i + 1] - tijden[i]
                R = imu.camera_draaiing(tijden[i], tijden[i + 1]) if h < 3 else None
                if R is not None:
                    gyro.append((i, i + 1, R, 0.003 + np.radians(rest) * h))
            poses, delta, _ = optimaliseer(poses, *sporen, K, gyro)
    return houd, poses, delta, omhoog


def reconstrueer_vrij(map_, uit, voxel=2.0, doos=300.0, onderkant=4.0, met_imu=True):
    map_ = Path(map_)
    info = json.loads((map_ / "scan.json").read_text())
    if info.get("modus") == "ruimte":
        raise SystemExit(f"Dit is een kamerscan. Gebruik: python ruimte_model.py {map_}")
    if info.get("modus") != "vrij":
        raise SystemExit(f"Dit is een scan met markermat. Gebruik: python reconstrueer.py {map_}")
    K = herstel_midden(info["K"])
    beelden = info["beelden"]
    print(f"{len(beelden)} beelden lezen")
    grijs = [cv2.imread(str(map_ / f"{i:04d}_grijs.png"), cv2.IMREAD_GRAYSCALE) for i in range(len(beelden))]
    dieptes = [cv2.imread(str(map_ / f"{i:04d}_diepte.png"), cv2.IMREAD_UNCHANGED) for i in range(len(beelden))]
    poses = [(np.array(q["R"]), np.array(q["t"])) for q in beelden]
    imu = Imu(info["imu"], info["R_ic"]) if met_imu and len(info["imu"]) > 100 else None
    if imu is None:
        print("Zonder IMU: de tafel wordt alleen uit de diepte bepaald")

    houd, poses, delta, omhoog = bepaal_standpunten(
        grijs, dieptes, [q["tijd"] for q in beelden], poses, K, imu)
    dieptes = [dieptes[i] for i in houd]
    b = delta / (K[0, 0] * BASIS)                              # zelfde correctie als bij de mat
    recht = [np.where(d > 0, 1 / (1 / np.maximum(d, 1) - b), 0) for d in dieptes]

    midden = kijkpunt(poses)
    P = np.vstack([punten(d, K, R, t) for d, (R, t) in zip(recht, poses)])
    P = P[np.linalg.norm(P - midden, axis=1) < 1.2 * doos]
    camera = np.mean([-R.T @ t for R, t in poses], 0)
    if omhoog is not None and omhoog @ (camera - midden) < 0:
        omhoog = -omhoog
    tafel = vind_tafel(P, camera, omhoog)
    if tafel is None and omhoog is not None:
        print("LET OP: geen vlak gevonden dat bij de IMU past, zoeken zonder IMU")
        tafel = vind_tafel(P, camera)
    if tafel is None:
        raise SystemExit("Geen tafelblad gevonden. Zorg dat er rondom het object vlakke tafel in beeld is.")
    S, s = assen(*tafel, midden)
    obj = vind_object(P @ S.T + s, doos)
    if obj is None:
        raise SystemExit("Geen object op de tafel gevonden.")
    x0, y0, x1, y1, h = obj
    print(f"Object gevonden: ongeveer {x1 - x0:.0f} x {y1 - y0:.0f} x {h:.0f} mm")
    if max(x1 - x0, y1 - y0, h) > doos + 15:
        print(f"LET OP: groter dan het scanvolume van {doos:.0f} mm, de rest wordt afgesneden")
    s = s - np.array([(x0 + x1) / 2, (y0 + y1) / 2, 0])
    nieuw = [Pose(R, t, 0, None, None) for R, t in verplaats(poses, S, s)]
    p, vlak = maak_stl(nieuw, dieptes, K, 1.0, b, uit, voxel, doos, onderkant)
    return p, vlak, (S, s), houd, poses


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("map", help="map van de opname")
    ap.add_argument("-o", "--uit", help="naam van de STL")
    ap.add_argument("--voxel", type=float, default=2.0, help="resolutie in mm (kleiner = langzamer)")
    ap.add_argument("--doos", type=float, default=300, help="maat van het scanvolume in mm")
    ap.add_argument("--onderkant", type=float, default=4, help="hoogte die van de tafel wordt weggesneden")
    ap.add_argument("--zonder-imu", action="store_true", help="IMU-metingen niet gebruiken")
    x = ap.parse_args()
    reconstrueer_vrij(x.map, x.uit or x.map.rstrip("/") + ".stl", x.voxel, x.doos, x.onderkant,
                      not x.zonder_imu)
