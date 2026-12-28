"""Positiebepaling voor de ruimtescanner.

Bouwt voort op volgen.py. Verschillen met de objectscanner: diepte tot 6 m, grotere stappen
tussen de beelden en zoeken naar beelden die op elkaar lijken om een ronde te sluiten.
Een pose is (R, t): van wereld naar camera, in mm.
"""
from itertools import permutations, product

import cv2
import numpy as np

from volgen import (Imu, Kenmerken, grootste_groep, lees_diepte, maak_sporen, naar_3d,
                    optimaliseer, pnp, posegraaf, rot, rotvec)


def verklein(grijs, diepte, K):
    """Beeld, diepte en K op ongeveer 640 pixels breed, voor het volgen en samenvoegen."""
    n = max(1, round(grijs.shape[1] / 640))
    if n == 1:
        return grijs, diepte, K
    K = K.copy()
    K[:2] /= n
    K[:2, 2] += 0.5 / n - 0.5
    h, b = grijs.shape
    return cv2.resize(grijs, (b // n, h // n), interpolation=cv2.INTER_AREA), diepte[n // 2::n, n // 2::n], K


def diepte_ver(diepte, uv):
    """Als lees_diepte, maar tot 6 m in plaats van 3 m."""
    return 2 * lees_diepte(diepte / 2, uv)


class RuimteKenmerken(Kenmerken):
    def __init__(self, grijs, diepte, K, aantal=1500):
        if Kenmerken._sift is None:                            # muren hebben weinig contrast
            Kenmerken._sift = cv2.SIFT_create(aantal, contrastThreshold=0.012)
        super().__init__(grijs, diepte / 2, K)
        self.z, self.X = 2 * self.z, 2 * self.X


# ---------------------------------------------------------------- live volgen

class GyroStand:
    """Zoekt uit hoe de IMU in de camera zit, door gyro en beeld te vergelijken.

    De fabriekswaarde klopt niet bij elke camera. Een IMU zit altijd recht op de print, dus
    er zijn maar 24 mogelijkheden plus de fabriekswaarde.
    """

    def __init__(self, fabriek=None):
        self.kandidaten = [] if fabriek is None else [np.asarray(fabriek, float)]
        for p in permutations(range(3)):
            for s in product((1, -1), repeat=3):
                M = np.zeros((3, 3))
                M[range(3), p] = s
                if np.linalg.det(M) > 0:
                    self.kandidaten.append(M)
        self.fout = np.zeros(len(self.kandidaten))
        self.totaal, self.n = 0.0, 0
        self.R_ic = None

    def voeg_toe(self, gyro, beeld):
        """Draaivectoren van hetzelfde stukje tijd: in IMU-assen en in cameraassen."""
        grootte = np.linalg.norm(beeld)
        if grootte < np.radians(0.6):
            return
        self.fout += [np.linalg.norm(R @ gyro - beeld) for R in self.kandidaten]
        self.totaal += grootte
        self.n += 1
        if self.n >= 12:
            i = int(np.argmin(self.fout))
            self.R_ic = self.kandidaten[i] if self.fout[i] < 0.35 * self.totaal else None


class RuimteVolger:
    """Volgt de camera live op het verkleinde beeld. De wereld is het eerste camerastelsel."""
    STAP, HOEK = 150.0, np.radians(8)                          # nieuw beeld na 15 cm of 8 graden

    def __init__(self, K):
        self.K = K
        self.pose, self.vorig = None, None
        self.uv, self.X = np.zeros((0, 2), np.float32), np.zeros((0, 3))
        self.sleutels = []                                     # (R, t, RuimteKenmerken)
        self.kwijt, self.snelheid, self._probeer = False, 0.0, 0

    def _sleutel(self, grijs, diepte):
        self.sleutels.append((*self.pose, RuimteKenmerken(grijs, diepte, self.K)))
        masker = np.full(grijs.shape, 255, np.uint8)
        for u, v in self.uv:
            cv2.circle(masker, (int(u), int(v)), 9, 0, -1)
        p = cv2.goodFeaturesToTrack(grijs, max(700 - len(self.uv), 1), 0.002, 9, mask=masker)
        if p is None:
            return
        p = np.asarray(p).reshape(-1, 2)
        z = diepte_ver(diepte, p)
        p, z = p[z > 0], z[z > 0]
        R, t = self.pose
        self.uv = np.vstack([self.uv, p]).astype(np.float32)
        self.X = np.vstack([self.X, (naar_3d(p, z, self.K) - t) @ R])

    def _hervind(self, grijs, diepte):
        nu = RuimteKenmerken(grijs, diepte, self.K)
        n = len(self.sleutels)
        lijst = [n - 1, max(n - 2, 0)] + [(self._probeer * 3 + k) % n for k in range(3)]
        self._probeer += 1
        for i in dict.fromkeys(lijst):
            R0, t0, k = self.sleutels[i]
            r = k.koppel(nu, self.K, 30)
            if r is not None:
                self.pose = (r[2] @ R0, r[2] @ t0 + r[3])
                return True
        return False

    def _volg(self, grijs, dR):
        R, t = self.pose
        opties = dict(winSize=(21, 21), maxLevel=4)
        p0, gok = self.uv.reshape(-1, 1, 2), None
        if dR is not None:                                     # in een kamer draai je om jezelf
            q = (self.X @ R.T + t) @ dR.T
            if (q[:, 2] > 50).all():
                gok = (q[:, :2] / q[:, 2:] * [self.K[0, 0], self.K[1, 1]]
                       + self.K[:2, 2]).astype(np.float32).reshape(-1, 1, 2)
        vlag = 0 if gok is None else cv2.OPTFLOW_USE_INITIAL_FLOW
        p1, s1, _ = cv2.calcOpticalFlowPyrLK(self.vorig, grijs, p0, gok, flags=vlag, **opties)
        p2, s2, _ = cv2.calcOpticalFlowPyrLK(grijs, self.vorig, p1, p0.copy(),
                                             flags=cv2.OPTFLOW_USE_INITIAL_FLOW, **opties)
        p1, p2 = np.asarray(p1).reshape(-1, 2), np.asarray(p2).reshape(-1, 2)
        ok = (np.asarray(s1).ravel() > 0) & (np.asarray(s2).ravel() > 0) \
            & (np.linalg.norm(p2 - self.uv, axis=1) < 1)
        r = pnp(self.X[ok], p1[ok], self.K, self.pose)
        if r is None or len(r[2]) < 0.3 * ok.sum():
            return False
        self.snelheid = float(np.median(np.linalg.norm(p1[ok] - self.uv[ok], axis=1)))
        self.pose = r[:2]
        self.X, self.uv = self.X[ok][r[2]], p1[ok][r[2]].astype(np.float32)
        return True

    def verwerk(self, grijs, diepte, dR=None):
        """Geeft True als dit beeld een nieuw standpunt is om te bewaren."""
        if self.pose is None:
            self.pose, self.vorig = (np.eye(3), np.zeros(3)), grijs
            self._sleutel(grijs, diepte)
            return True
        gelukt = not self.kwijt and len(self.uv) >= 20 and (
            (dR is not None and self._volg(grijs, dR)) or self._volg(grijs, None))
        self.vorig = grijs
        if not gelukt:
            self.uv, self.X = np.zeros((0, 2), np.float32), np.zeros((0, 3))
            self.kwijt = not self._hervind(grijs, diepte)
            if self.kwijt:
                return False
        R, t, _ = self.sleutels[-1]
        if not gelukt or len(self.uv) < 100 \
                or np.linalg.norm(self.pose[0].T @ self.pose[1] - R.T @ t) > self.STAP \
                or np.linalg.norm(rotvec(self.pose[0] @ R.T)) > self.HOEK:
            self._sleutel(grijs, diepte)
            return True
        return False


# ---------------------------------------------------------------- nauwkeurig achteraf

def zoek_paren(ken, poses, K):
    """Koppelt beelden die hetzelfde zien: buren, beelden dichtbij en beelden die erop lijken."""
    n = len(poses)
    pos = np.array([-R.T @ t for R, t in poses])
    kijk = np.array([R[2] for R, _ in poses])
    kandidaten = {(i, j) for i in range(n) for j in range(i + 1, min(i + 4, n))}
    for i in range(n):
        d = np.linalg.norm(pos - pos[i], axis=1) + 2500 * np.arccos(np.clip(kijk @ kijk[i], -1, 1))
        d[max(0, i - 3):i + 4] = np.inf
        kandidaten |= {(min(i, j), max(i, j)) for j in np.argsort(d)[:10] if d[j] < 2500}
    # Gelijkenis: laat 150 punten per beeld stemmen op het beeld met het best passende punt.
    keuze = [k.des[np.linspace(0, len(k.des) - 1, min(150, len(k.des))).astype(int)] if len(k.des)
             else k.des for k in ken]
    van = np.repeat(np.arange(n), [len(k) for k in keuze])
    alles = np.concatenate(keuze)
    for i in range(n):
        s = keuze[i] @ alles.T
        s[:, np.abs(van - i) < 4] = -1
        if not len(s):
            continue
        beste = s.argmax(1)
        stem = np.bincount(van[beste[s.max(1) > 0.88]], minlength=n)
        kandidaten |= {(min(i, j), max(i, j)) for j in np.argsort(-stem)[:4] if stem[j] >= 5}
    uit = []
    for i, j in sorted(kandidaten):
        r = ken[i].koppel(ken[j], K, 20 if j - i < 4 else 35)
        if r is None:
            continue
        hoek = np.linalg.norm(rotvec(r[2] @ (poses[j][0] @ poses[i][0].T).T))
        ver = np.linalg.norm(pos[j] - poses[i][0].T @ (-r[2].T @ r[3] - poses[i][1]))
        if hoek < np.radians(40) and ver < 1500:               # anders lijken er twee dingen op elkaar
            uit.append((i, j, *r))
    print(f"{len(uit)} van {len(kandidaten)} beeldparen gekoppeld")
    return uit


def bepaal_standpunten(ken, tijden, poses, K, imu):
    """Geeft (behouden beelden, poses, stereofout in px, richting omhoog)."""
    paren = zoek_paren(ken, poses, K)
    if not paren:
        raise SystemExit("De beelden zijn niet aan elkaar te koppelen: te weinig patroon in beeld.")
    houd = grootste_groep(len(poses), paren)
    if len(houd) < len(poses):
        print(f"LET OP: {len(poses) - len(houd)} beelden sluiten niet aan en vallen af")
    if len(houd) < 10:
        raise SystemExit("Te weinig aansluitende beelden (minimaal 10).")
    nieuw = {int(i): k for k, i in enumerate(houd)}
    paren = [(nieuw[p[0]], nieuw[p[1]], *p[2:]) for p in paren if p[0] in nieuw and p[1] in nieuw]
    poses, tijden = [poses[i] for i in houd], [tijden[i] for i in houd]
    if not any(p[1] - p[0] > len(poses) // 2 for p in paren):
        print("LET OP: het einde van de scan sluit niet aan op het begin. "
              "Eindig waar je begon voor een nauwkeurig resultaat.")
    # posegraaf() rekent met fouten van een objectscan; in een kamer zijn die tien keer zo groot
    s = 10.0
    poses = [(R, s * t) for R, t in posegraaf(
        [(R, t / s) for R, t in poses], [(*p[:5], p[5] / s) for p in paren])]
    sporen = maak_sporen([ken[i] for i in houd], paren)
    poses, delta, _ = optimaliseer(poses, *sporen, K)
    omhoog = -np.mean([R[1] for R, _ in poses], 0)             # zonder IMU: camera ongeveer rechtop
    if imu is not None:
        rest = imu.kalibreer(poses, tijden)
        if rest is None:
            print("LET OP: de IMU past niet bij de beelden en wordt niet gebruikt")
        else:
            print(f"IMU gekalibreerd: restfout {rest:.1f} graden/s, tijdverschil {imu.dt * 1000:+.0f} ms")
            omhoog, gyro = imu.omhoog(poses, tijden), []
            for i in range(len(poses) - 1):
                h = tijden[i + 1] - tijden[i]
                R = imu.camera_draaiing(tijden[i], tijden[i + 1]) if h < 3 else None
                if R is not None:
                    gyro.append((i, i + 1, R, 0.003 + np.radians(rest) * h))
            poses, delta, _ = optimaliseer(poses, *sporen, K, gyro)
    return houd, poses, delta, omhoog / np.linalg.norm(omhoog)
