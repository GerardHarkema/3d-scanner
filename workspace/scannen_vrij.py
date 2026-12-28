#!/usr/bin/env python3
"""Neemt een scan op zonder markermat, met hulp van de IMU.

Spatie = start/pauze, r = opnieuw beginnen, q = klaar.
"""
import argparse
import json
import shutil
import time
from pathlib import Path

import cv2
import numpy as np

from mat import Pose
from scannen import GEEL, GROEN, RINGEN, ROOD, SECTOREN, WIT, teken
from tafel import assen, punten, vind_tafel
from volgen import Imu, Volger


class Sessie:
    """Volgt de camera en bewaart de beelden die nodig zijn voor de STL."""

    def __init__(self, map_, R_ic=None):
        self.map, self.R_ic = Path(map_), R_ic
        self.imu = []
        self.wis()

    def wis(self):
        self.volger = None
        self.beelden, self.poses = [], []
        self.dekking = np.zeros((len(RINGEN), SECTOREN), int)
        self.laatste_tijd = None
        self.loopt = False
        if self.map.exists():
            for p in self.map.glob("[0-9]*_*.png"):
                p.unlink()

    def begin(self, grijs, diepte, K):
        """Eerste beeld: zoek de tafel en het object in het midden. Geeft een foutmelding of None."""
        vak = diepte[200:280, 280:360]
        if np.count_nonzero(vak) < 600:
            return "Geen diepte in het midden: richt op het object"
        midden = np.array([0, 0, float(np.median(vak[vak > 0]))])
        P = punten(diepte, K, np.eye(3), np.zeros(3), 4)
        P = P[np.linalg.norm(P - midden, axis=1) < 450]
        omhoog = None
        if self.R_ic is not None and len(self.imu) > 40:
            a = self.R_ic @ np.mean(np.array(self.imu[-40:])[:, 4:7], 0)
            omhoog = a / np.linalg.norm(a)
            omhoog = omhoog if omhoog[2] < 0 else -omhoog      # de camera kijkt omlaag
        tafel = vind_tafel(P, np.zeros(3), omhoog) or vind_tafel(P, np.zeros(3))
        if tafel is None:
            return "Geen tafel gevonden: kijk schuin van boven"
        self.S, self.s = assen(*tafel, midden)
        self.K, self.volger = K, Volger(K)
        self.map.mkdir(parents=True, exist_ok=True)
        return None

    def verwerk(self, grijs, diepte, tijd, imu=()):
        """Verwerkt één beeld; bewaart het als het een nieuw standpunt is."""
        self.imu.extend(imu)
        if self.volger is None:
            self.imu = self.imu[-400:]
            return
        dR = None
        if self.R_ic is not None and self.laatste_tijd is not None and self.imu:
            # alleen de laatste metingen zijn nodig; ontbreekt het einde nog, dan zonder gyro
            dR = Imu(self.imu[-400:], self.R_ic).camera_draaiing(self.laatste_tijd, tijd)
        self.laatste_tijd = tijd
        nieuw = self.volger.verwerk(grijs, diepte, dR)
        if nieuw and self.loopt:
            n = len(self.beelden)
            cv2.imwrite(str(self.map / f"{n:04d}_grijs.png"), grijs)
            cv2.imwrite(str(self.map / f"{n:04d}_diepte.png"), diepte)
            R, t = self.volger.pose
            self.beelden.append({"tijd": tijd, "R": R.tolist(), "t": t.tolist()})
            p = self.pose
            self.poses.append(p)
            x, y, z = p.camera
            hoogte = np.degrees(np.arctan2(z, np.hypot(x, y)))
            sector = int((np.degrees(np.arctan2(y, x)) % 360) / (360 / SECTOREN)) % SECTOREN
            for r, (a, b) in enumerate(RINGEN):
                if a <= hoogte < b:
                    self.dekking[r, sector] += 1

    @property
    def pose(self):
        """Camerapositie ten opzichte van de tafel, of None als de camera kwijt is."""
        if self.volger is None or self.volger.kwijt or self.volger.pose is None:
            return None
        R, t = self.volger.pose
        return Pose(R @ self.S.T, t - R @ self.S.T @ self.s, 0, None, None)

    def bewaar(self):
        t0, t1 = self.beelden[0]["tijd"] - 1, self.beelden[-1]["tijd"] + 1
        (self.map / "scan.json").write_text(json.dumps({
            "modus": "vrij", "K": self.K.tolist(), "beelden": self.beelden,
            "R_ic": None if self.R_ic is None else np.asarray(self.R_ic).tolist(),
            "imu": [list(map(float, m)) for m in self.imu if t0 < m[0] < t1]}))


def advies(sessie, dichtbij):
    if sessie.volger is None:
        return "Object in het midden, schuin van boven, dan spatie", WIT
    p = sessie.pose
    if p is None:
        return "Spoor kwijt: ga terug naar een vorig standpunt", ROOD
    afstand = np.linalg.norm(p.camera - (0, 0, 80))
    if afstand < (300 if dichtbij else 430):
        return f"Te dichtbij ({afstand / 10:.0f} cm): ga achteruit", ROOD
    if afstand > 850:
        return f"Te ver weg ({afstand / 10:.0f} cm): kom dichterbij", GEEL
    if sessie.volger.snelheid > 15:
        return "Beweeg rustiger", GEEL
    if len(sessie.volger.uv) < 80:
        return "Weinig patroon in beeld: leg een krant neer", GEEL
    return f"Goed ({afstand / 10:.0f} cm)", GROEN


def main():
    from oakd import Camera
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("naam", nargs="?", default=time.strftime("scan_%Y%m%d_%H%M%S"))
    ap.add_argument("--doos", type=float, default=300, help="maat van het scanvolume in mm")
    ap.add_argument("--dichtbij", action="store_true", help="voor kleine objecten, vanaf 30 cm")
    ap.add_argument("--belichting", type=float, default=6, help="maximale belichting in ms")
    ap.add_argument("--zonder-imu", action="store_true", help="IMU niet gebruiken")
    a = ap.parse_args()
    if Path(a.naam).exists():
        ap.error(f"map {a.naam} bestaat al, kies een andere naam")

    with Camera(dichtbij=a.dichtbij, max_belichting_ms=a.belichting, imu=not a.zonder_imu) as cam:
        if cam.imu_rij is None:
            print("Geen IMU in gebruik: scannen kan, maar beweeg extra rustig.")
        elif cam.R_ic is None:
            print("De IMU heeft geen fabriekskalibratie; de stand wordt achteraf uit de scan bepaald.")
        sessie, melding = Sessie(a.naam, cam.R_ic), (0, "")
        try:
            while True:
                grijs, diepte, K = cam.lees()
                sessie.verwerk(grijs, diepte, cam.tijd, cam.lees_imu())
                tekst, kleur = advies(sessie, a.dichtbij)
                if time.time() < melding[0]:
                    tekst, kleur = melding[1], ROOD
                cv2.imshow("Handscanner zonder mat", teken(grijs, diepte, K, sessie.pose, sessie, tekst,
                                                           kleur, sessie.loopt, a.doos))
                toets = cv2.waitKey(1) & 0xFF
                if toets == ord(" "):
                    fout = sessie.begin(grijs, diepte, K) if sessie.volger is None else None
                    if fout:
                        melding = (time.time() + 3, fout)
                    else:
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
    print(f"{len(sessie.beelden)} beelden in {a.naam}\nMaak nu de STL met:\n"
          f"  python reconstrueer_vrij.py {a.naam}")


if __name__ == "__main__":
    main()
