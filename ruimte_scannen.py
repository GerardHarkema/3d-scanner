#!/usr/bin/env python3
"""Neemt een scan van een kamer op.

Spatie = start/pauze, r = opnieuw beginnen, q = klaar.
"""
import argparse
import json
import shutil
import time
from pathlib import Path

import cv2
import numpy as np

from ruimte_volgen import GyroStand, RuimteVolger, naar_3d, rotvec, verklein
from volgen import Imu

GROEN, ROOD, GEEL, WIT = (80, 220, 80), (60, 60, 255), (0, 220, 255), (255, 255, 255)
KAART, CEL = 480, 25.0                                         # kaart in pixels, mm per pixel


class Sessie:
    """Volgt de camera en bewaart de beelden die nodig zijn voor het model."""

    def __init__(self, map_, R_ic=None):
        self.map, self.fabriek = Path(map_), R_ic
        self.wis()

    def wis(self):
        self.volger, self.K = None, None
        self.beelden, self.imu = [], []
        self.stand = GyroStand(self.fabriek)
        self.laatste_tijd, self.loopt = None, False
        self.kaart = np.zeros((KAART, KAART), np.float32)
        self.wolk = []
        self.assen = None
        if self.map.exists():
            for p in self.map.glob("[0-9]*_*.png"):
                p.unlink()

    def verwerk(self, grijs, diepte, K, tijd, imu=()):
        """Verwerkt één beeld; bewaart het als het een nieuw standpunt is."""
        self.imu.extend(imu)
        if not self.loopt and self.volger is None:
            self.imu = self.imu[-400:]
            return
        g, d, k = verklein(grijs, diepte, K)
        if self.volger is None:
            self.K, self.volger = K, RuimteVolger(k)
            self.map.mkdir(parents=True, exist_ok=True)
        ruw = None                                             # draaiing volgens de gyro, in IMU-assen
        if self.laatste_tijd is not None and self.imu:
            ruw = Imu(self.imu[-400:]).draaiing(self.laatste_tijd, tijd)
        M, oud = self.stand.R_ic, self.volger.pose
        kwijt = self.volger.kwijt
        nieuw = self.volger.verwerk(g, d, None if ruw is None or M is None else M @ ruw @ M.T)
        if ruw is not None and oud is not None and not kwijt and not self.volger.kwijt:
            self.stand.voeg_toe(rotvec(ruw), rotvec(self.volger.pose[0] @ oud[0].T))
        self.laatste_tijd = tijd
        if nieuw and self.loopt:
            n = len(self.beelden)
            cv2.imwrite(str(self.map / f"{n:04d}_grijs.png"), grijs, [cv2.IMWRITE_PNG_COMPRESSION, 1])
            cv2.imwrite(str(self.map / f"{n:04d}_diepte.png"), diepte, [cv2.IMWRITE_PNG_COMPRESSION, 1])
            R, t = self.volger.pose
            self.beelden.append({"tijd": tijd, "R": R.tolist(), "t": t.tolist()})
            self._naar_kaart(d, k)

    @property
    def pose(self):
        return None if self.volger is None or self.volger.kwijt else self.volger.pose

    def _naar_kaart(self, d, K):
        """Zet de gemeten punten op de kaart van bovenaf."""
        R, t = self.volger.pose
        if self.assen is None:
            up = np.array([0, -1.0, 0])                        # zonder IMU: camera recht vooruit
            if self.stand.R_ic is not None and len(self.imu) > 40:
                up = R.T @ self.stand.R_ic @ np.mean(np.array(self.imu[-40:])[:, 4:7], 0)
                up /= np.linalg.norm(up)
            if self.stand.R_ic is not None or len(self.beelden) > 30:
                x = np.cross([0, 0, 1.0], up)
                x /= np.linalg.norm(x)
                self.assen = np.stack([-x, np.cross(-x, up), up])
        v, u = np.mgrid[4:d.shape[0]:8, 4:d.shape[1]:8]
        z = d[v, u].astype(float).ravel()
        ok = (z > 0) & (z < 4000)
        P = (naar_3d(np.column_stack([u.ravel(), v.ravel()])[ok], z[ok], K) - t) @ R
        self.wolk.append(P)
        if self.assen is not None:
            for P in self.wolk:
                q = P @ self.assen.T
                q = q[np.abs(q[:, 2]) < 900]                   # alleen rond camerahoogte: wanden
                i = np.rint(KAART / 2 + q[:, :2] / CEL * [1, -1]).astype(int)
                i = i[((i >= 0) & (i < KAART)).all(1)]
                np.add.at(self.kaart, (i[:, 1], i[:, 0]), 1)
            self.wolk = []

    def bewaar(self):
        t0, t1 = self.beelden[0]["tijd"] - 1, self.beelden[-1]["tijd"] + 1
        R_ic = self.stand.R_ic
        (self.map / "scan.json").write_text(json.dumps({
            "modus": "ruimte", "K": self.K.tolist(), "beelden": self.beelden,
            "R_ic": None if R_ic is None else R_ic.tolist(),
            "imu": [list(map(float, m)) for m in self.imu if t0 < m[0] < t1]}))


def advies(sessie, diepte):
    if sessie.volger is None:
        return "Richt op een hoek met spullen, dan spatie", WIT
    if sessie.pose is None:
        return "Spoor kwijt: richt weer op iets dat al gescand is", ROOD
    if sessie.volger.snelheid > 30:
        return "Beweeg rustiger", GEEL
    z = diepte[::8, ::8]
    if np.count_nonzero(z) < 0.15 * z.size:
        return "Weinig diepte: kale wand of te dichtbij", GEEL
    if len(sessie.volger.uv) < 80:
        return "Weinig herkenbaars: houd meubels of een hoek in beeld", GEEL
    if np.median(z[z > 0]) < 900:
        return "Dichtbij: neem meer afstand (1 tot 3 m)", GEEL
    return "Goed", GROEN


def teken(grijs, diepte, sessie, tekst, kleur, balk=True):
    """Camerabeeld met daarnaast de kaart van bovenaf."""
    g, d, _ = verklein(grijs, diepte, np.eye(3))
    im = cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)
    im[d == 0] = im[d == 0] // 2 + np.array([60, 0, 0], np.uint8)        # geen diepte: blauw
    im = cv2.copyMakeBorder(im, 0, KAART - im.shape[0], 0, 0, cv2.BORDER_CONSTANT)
    k = cv2.cvtColor((255 * np.minimum(sessie.kaart / 12, 1)).astype(np.uint8), cv2.COLOR_GRAY2BGR)
    if sessie.assen is not None:
        for b in sessie.beelden[::3]:
            c = sessie.assen @ (-np.array(b["R"]).T @ b["t"])
            cv2.circle(k, (int(KAART / 2 + c[0] / CEL), int(KAART / 2 - c[1] / CEL)), 1, GEEL, -1)
        if sessie.pose is not None:
            R, t = sessie.pose
            c, r = sessie.assen @ (-R.T @ t), sessie.assen @ R[2]
            p = (int(KAART / 2 + c[0] / CEL), int(KAART / 2 - c[1] / CEL))
            cv2.arrowedLine(k, p, (int(p[0] + 28 * r[0]), int(p[1] - 28 * r[1])), GROEN, 2, tipLength=0.4)
    cv2.line(k, (15, KAART - 15), (15 + int(1000 / CEL), KAART - 15), WIT, 2)
    cv2.putText(k, "1 m", (15, KAART - 22), cv2.FONT_HERSHEY_SIMPLEX, 0.45, WIT, 1)
    im = np.hstack([im, k])
    if not balk:                                               # de app toont de tekst zelf
        return im
    cv2.rectangle(im, (0, 0), (640, 30), (0, 0, 0), -1)
    cv2.putText(im, tekst, (8, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.6, kleur, 2)
    status = f"{'OPNAME' if sessie.loopt else 'PAUZE (spatie = start)'}  {len(sessie.beelden)} beelden"
    cv2.putText(im, status, (8, KAART - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.6, ROOD if sessie.loopt else WIT, 2)
    return im


def main():
    from ruimte_camera import RuimteCamera
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("naam", nargs="?", default=time.strftime("scan_ruimte_%Y%m%d_%H%M%S"))
    ap.add_argument("--belichting", type=float, default=8, help="maximale belichting in ms")
    ap.add_argument("--zonder-imu", action="store_true", help="IMU niet gebruiken")
    a = ap.parse_args()
    if Path(a.naam).exists():
        ap.error(f"map {a.naam} bestaat al, kies een andere naam")

    with RuimteCamera(max_belichting_ms=a.belichting, imu=not a.zonder_imu) as cam:
        print(f"Camera: {cam.device.getProductName()}, sensor {cam.sensor[0]}x{cam.sensor[1]}, "
              f"USB {cam.device.getUsbSpeed().name}, IMU {'aan' if cam.imu_rij else 'uit'}")
        sessie = Sessie(a.naam, cam.R_ic)
        grijs, _, K = cam.lees()
        if abs(K[0, 2] / grijs.shape[1] - 0.5) > 0.06:
            print(f"LET OP: het beeldmidden ({K[0, 2]:.0f} van {grijs.shape[1]}) klopt waarschijnlijk niet")
        try:
            while True:
                grijs, diepte, K = cam.lees()
                sessie.verwerk(grijs, diepte, K, cam.tijd, cam.lees_imu())
                cv2.imshow("Ruimtescanner", teken(grijs, diepte, sessie, *advies(sessie, diepte)))
                toets = cv2.waitKey(1) & 0xFF
                if toets == ord(" "):
                    sessie.loopt = not sessie.loopt
                elif toets == ord("r"):
                    sessie.wis()
                elif toets in (ord("q"), 27):
                    break
        finally:
            if sessie.beelden:
                sessie.bewaar()
    cv2.destroyAllWindows()
    if not sessie.beelden:
        if sessie.map.exists():
            shutil.rmtree(sessie.map)
        print("Niets opgenomen.")
        return
    print(f"{len(sessie.beelden)} beelden in {a.naam}\nMaak nu het model en de plattegrond met:\n"
          f"  python ruimte_model.py {a.naam}")


if __name__ == "__main__":
    main()
