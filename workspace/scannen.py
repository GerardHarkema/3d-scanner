#!/usr/bin/env python3
"""Neemt een scan op. Spatie = start/pauze, r = opnieuw beginnen, q = klaar."""
import argparse
import json
import shutil
import time
from pathlib import Path

import cv2
import numpy as np

from mat import Mat, Plato, bepaal_pose, detecteer, laad_schaal, maak_detector

SECTOREN = 12
RINGEN = [(10, 35), (35, 58), (58, 91)]        # kijkhoek boven de tafel, in graden
GROEN, ROOD, GEEL, WIT = (80, 220, 80), (60, 60, 255), (0, 220, 255), (255, 255, 255)


class Opname:
    """Bewaart alleen scherpe beelden vanuit een nieuw standpunt."""

    def __init__(self, map_, mat):
        self.map, self.mat = Path(map_), mat
        self.wis()

    def wis(self):
        if self.map.exists():
            shutil.rmtree(self.map)
        self.map.mkdir(parents=True)
        self.poses = []
        self.dekking = np.zeros((len(RINGEN), SECTOREN), int)

    def bekend(self, pose):
        for p in self.poses:
            hoek = np.degrees(np.arccos(np.clip((np.trace(p.R @ pose.R.T) - 1) / 2, -1, 1)))
            if np.linalg.norm(p.camera - pose.camera) < 20 and hoek < 5:
                return True
        return False

    def voeg_toe(self, grijs, diepte, K, pose):
        if self.bekend(pose):
            return False
        n = len(self.poses)
        if n == 0:
            (self.map / "scan.json").write_text(json.dumps(
                {**({"modus": "plato"} if self.mat.soort == "plato" else {}), "K": K.tolist(), "kolommen": self.mat.kolommen, "rijen": self.mat.rijen,
                 "mat_schaal": self.mat.schaal}))
        cv2.imwrite(str(self.map / f"{n:04d}_grijs.png"), grijs)
        cv2.imwrite(str(self.map / f"{n:04d}_diepte.png"), diepte)
        self.tel(pose)
        return True

    def tel(self, pose):
        """Onthoudt het standpunt en werkt de dekkingskaart bij."""
        self.poses.append(pose)
        x, y, z = pose.camera
        hoogte = np.degrees(np.arctan2(z, np.hypot(x, y)))
        s = int((np.degrees(np.arctan2(y, x)) % 360) / (360 / SECTOREN))
        for r, (a, b) in enumerate(RINGEN):
            if a <= hoogte < b:
                self.dekking[r, s] += 1


def advies(pose, snelheid, dichtbij):
    if pose is None:
        return "Mat niet herkend: richt op de markers", ROOD
    afstand = np.linalg.norm(pose.camera - (0, 0, 80))
    if afstand < (300 if dichtbij else 430):
        return f"Te dichtbij ({afstand / 10:.0f} cm): ga achteruit", ROOD
    if afstand > 800:
        return f"Te ver weg ({afstand / 10:.0f} cm): kom dichterbij", GEEL
    if snelheid > 12:
        return "Beweeg rustiger", GEEL
    return f"Goed ({afstand / 10:.0f} cm)", GROEN


def advies_plato(pose, snelheid, opname, loopt):
    """Zelfde voor een draaiplateau: dichterbij, en met een seintje als een ronde klaar is."""
    if pose is None:
        return "Plateau niet herkend: breng de markers in beeld", ROOD
    x, y, z = pose.camera
    afstand = np.linalg.norm(pose.camera - (0, 0, 40))
    if afstand < 280:
        return f"Te dichtbij ({afstand / 10:.0f} cm): zet de camera verder weg", ROOD
    if afstand > 600:
        return f"Te ver weg ({afstand / 10:.0f} cm): zet de camera dichterbij", GEEL
    if snelheid > 12:
        return "Draai langzamer", GEEL
    hoogte = np.degrees(np.arctan2(z, np.hypot(x, y)))
    vol = (opname.dekking >= 3).all(1)
    if loopt and vol.all():
        return "Alle rondes zijn compleet", GROEN
    if loopt and any(v and a <= hoogte < b for v, (a, b) in zip(vol, RINGEN)):
        return "Ronde compleet: zet de camera op een andere hoogte", GROEN
    return f"Goed ({afstand / 10:.0f} cm)", GROEN


def teken(grijs, diepte, K, pose, opname, tekst, kleur, loopt, doos, balk=True):
    im = cv2.cvtColor(grijs, cv2.COLOR_GRAY2BGR)
    im[diepte == 0] = im[diepte == 0] // 2 + np.array([60, 0, 0], np.uint8)   # geen diepte: blauw
    if pose is not None:
        b = doos / 2
        P = np.array([[x, y, z] for z in (0, doos) for x, y in ((-b, -b), (b, -b), (b, b), (-b, b))])
        c = P @ pose.R.T + pose.t
        if c[:, 2].min() > 50:
            q = c @ K.T
            q = (q[:, :2] / q[:, 2:]).round().astype(int).clip(-5000, 5000).tolist()
            for i in range(4):
                for a, e in ((i, (i + 1) % 4), (i + 4, (i + 1) % 4 + 4), (i, i + 4)):
                    cv2.line(im, q[a], q[e], GEEL, 1)
    # dekkingskaart van bovenaf: buitenste ring = laag standpunt
    m, straal = (560, 400), 66
    for r in range(len(RINGEN)):
        for s in range(SECTOREN):
            n = opname.dekking[r, s]
            vul = GROEN if n >= 3 else GEEL if n else (70, 70, 70)
            hoek = -360 / SECTOREN * s
            cv2.ellipse(im, m, (straal - 22 * r,) * 2, 0, hoek - 360 / SECTOREN + 1, hoek - 1, vul, -1)
        cv2.circle(im, m, straal - 22 * (r + 1) + 1, (0, 0, 0), -1)
    if pose is not None:
        x, y, z = pose.camera
        e = np.degrees(np.arctan2(z, np.hypot(x, y)))
        a, l = np.arctan2(y, x), straal * (90 - e) / 80
        cv2.circle(im, (int(m[0] + l * np.cos(a)), int(m[1] - l * np.sin(a))), 5, WIT, -1)
    if not balk:                                              # de app toont de tekst zelf
        return im
    cv2.rectangle(im, (0, 0), (640, 30), (0, 0, 0), -1)
    cv2.putText(im, tekst, (8, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.6, kleur, 2)
    status = f"{'OPNAME' if loopt else 'PAUZE (spatie = start)'}  {len(opname.poses)} beelden"
    cv2.putText(im, status, (8, 468), cv2.FONT_HERSHEY_SIMPLEX, 0.6, ROOD if loopt else WIT, 2)
    return im


def neem_hoog_op(naam, schaal):
    from hoog import Sessie
    from oakd import KleurCamera
    with KleurCamera() as cam:
        s = Sessie(naam, cam, schaal)
        while True:
            im, tekst, kleur = s.beeld(*cam.lees())
            cv2.rectangle(im, (0, 0), (640, 30), (0, 0, 0), -1)
            cv2.putText(im, tekst, (8, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.55, kleur, 1)
            cv2.putText(im, f"{'OPNAME' if s.loopt else 'PAUZE (spatie = start)'}  {s.aantal} beelden", (8, 468),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, ROOD if s.loopt else WIT, 2)
            cv2.imshow("Handscanner", im)
            toets = cv2.waitKey(1) & 0xFF
            if toets == ord(" "):
                if s.loopt:
                    s.loopt = False
                else:
                    s.start()
            elif toets == ord("r"):
                s.opnieuw()
            elif toets in (ord("q"), 27):
                break
    cv2.destroyAllWindows()
    if not s.aantal:
        shutil.rmtree(naam)
        print("Niets opgenomen.")
        return
    print(f"{s.aantal} beelden in {naam}\nMaak nu de STL met:\n  python reconstrueer.py {naam}")


def main():
    from oakd import Camera
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("naam", nargs="?", default=time.strftime("scan_%Y%m%d_%H%M%S"))
    ap.add_argument("--kolommen", type=int, default=2)
    ap.add_argument("--rijen", type=int, default=3)
    ap.add_argument("--doos", type=float, help="maat van het scanvolume in mm (standaard 300, plateau 200)")
    ap.add_argument("--plato", action="store_true", help="object staat op het draaiplateau, de camera staat stil")
    ap.add_argument("--hoog", action="store_true", help="met --plato: hoge resolutie, met de kleurencamera")
    ap.add_argument("--dichtbij", action="store_true", help="voor kleine objecten, vanaf 30 cm")
    ap.add_argument("--belichting", type=float, default=6, help="maximale belichting in ms")
    ap.add_argument("--zonder-kalibratie", action="store_true",
                    help="gebruik de opgeslagen kalibratie van de mat niet, bijvoorbeeld bij een andere mat")
    a = ap.parse_args()
    if Path(a.naam).exists():
        ap.error(f"map {a.naam} bestaat al, kies een andere naam")

    if a.hoog and not a.plato:
        ap.error("--hoog werkt alleen samen met --plato")

    soort = "plato" if a.plato else "mat"
    doos = a.doos or (200 if a.plato else 300)
    schaal = None if a.zonder_kalibratie else laad_schaal(soort)
    print(f"Mat gekalibreerd: {100 * schaal[0]:.1f} % breed, {100 * schaal[1]:.1f} % hoog" if schaal
          else "Mat niet gekalibreerd (zie matkalibratie.py)")
    if a.hoog:
        return neem_hoog_op(a.naam, schaal)
    mat = Plato(schaal=schaal) if a.plato else Mat(a.kolommen, a.rijen, schaal=schaal)
    det = maak_detector(mat)
    opname, loopt, vorige = Opname(a.naam, mat), False, {}
    with Camera(dichtbij=a.dichtbij or a.plato, max_belichting_ms=a.belichting) as cam:
        while True:
            grijs, diepte, K = cam.lees()
            ids, hoeken = detecteer(det, grijs, mat)
            pose = bepaal_pose(ids, hoeken, K, mat)
            nu = {i: h.mean(0) for i, h in zip(ids, hoeken)}
            samen = [np.linalg.norm(nu[i] - vorige[i]) for i in nu if i in vorige]
            snelheid = float(np.median(samen)) if samen else 99.0      # px per beeld
            vorige = nu
            tekst, kleur = advies_plato(pose, snelheid, opname, loopt) if a.plato \
                else advies(pose, snelheid, a.dichtbij)
            if loopt and kleur == GROEN:
                opname.voeg_toe(grijs, diepte, K, pose)
            cv2.imshow("Handscanner", teken(grijs, diepte, K, pose, opname, tekst, kleur, loopt, doos))
            toets = cv2.waitKey(1) & 0xFF
            if toets == ord(" "):
                loopt = not loopt
            elif toets == ord("r"):
                opname.wis()
                loopt = False
            elif toets in (ord("q"), 27):
                break
    cv2.destroyAllWindows()
    if not opname.poses:
        shutil.rmtree(opname.map)
        print("Niets opgenomen.")
        return
    print(f"{len(opname.poses)} beelden in {a.naam}\nMaak nu de STL met:\n"
          f"  python reconstrueer.py {a.naam}")


if __name__ == "__main__":
    main()
