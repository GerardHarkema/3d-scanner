"""Markermat: indeling, detectie en camerapositie.

Coördinaten in mm. Oorsprong = midden van de mat, x naar rechts, y van je af, z omhoog.
De mat bestaat uit A4-vellen (liggend) die met de papierranden tegen elkaar liggen.
De ronde mat voor een draaiplateau (Plato) bestaat uit twee halve schijven.
"""
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

VEL_B, VEL_H = 297.0, 210.0      # A4 liggend
KOLOMMEN, RIJEN = 5, 3           # markers per vel
MARKER, STEEK = 42.0, 54.0       # markermaat en hart-op-hartafstand
DICT = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_100)
PER_VEL = KOLOMMEN * RIJEN
# wat je op een vel nameet: van de buitenste zwarte rand tot de buitenste zwarte rand
MEET_B, MEET_H = (KOLOMMEN - 1) * STEEK + MARKER, (RIJEN - 1) * STEEK + MARKER
KALIBRATIEMAP = Path(__file__).resolve().parent


@dataclass
class Mat:
    kolommen: int = 2            # vellen naast elkaar
    rijen: int = 3               # vellen boven elkaar
    # per vel: verschuiving x, y (mm) en draaiing (rad) ten opzichte van ideaal
    correctie: np.ndarray = field(default=None)
    # nagemeten printschaal (breedte, hoogte), of None als de mat niet gekalibreerd is
    schaal: tuple = None

    # vaste eigenschappen per soort mat (zonder type, dus geen velden)
    soort = "mat"
    dict = DICT
    eerste = 0                   # nummer van de eerste marker in de dictionary
    per_vel = PER_VEL
    marker = MARKER
    meet = MEET_B, MEET_H

    def __post_init__(self):
        if self.vellen * self.per_vel > 100:
            raise ValueError("Te veel vellen: maximaal 6")
        if self.correctie is None:
            self.correctie = np.zeros((self.vellen, 3))

    @property
    def vellen(self):
        return self.kolommen * self.rijen

    def velmidden(self, vel):
        r, k = divmod(vel, self.kolommen)
        return np.array([(k - (self.kolommen - 1) / 2) * VEL_B,
                         ((self.rijen - 1) / 2 - r) * VEL_H])

    def velhoek(self, vel):
        """Draaiing waarmee een vel hoort te liggen (rad)."""
        return 0.0

    @staticmethod
    def hoeken_op_vel(nr):
        """Hoeken van marker nr (0..14) t.o.v. het midden van het vel."""
        r, k = divmod(nr, KOLOMMEN)
        m = np.array([(k - (KOLOMMEN - 1) / 2) * STEEK, ((RIJEN - 1) / 2 - r) * STEEK])
        h = MARKER / 2
        return m + np.array([[-h, h], [h, h], [h, -h], [-h, -h]])

    def hoeken_geprint(self, nr):
        """Als hoeken_op_vel, maar met de nagemeten maten van de print."""
        return self.hoeken_op_vel(nr) * (self.schaal or (1.0, 1.0))

    def hoeken(self, marker_id, correctie=None):
        """De vier hoeken (4x3) van een marker op de mat."""
        c = self.correctie if correctie is None else correctie
        vel, nr = divmod(int(marker_id), self.per_vel)
        dx, dy, a = c[vel]
        a = a + self.velhoek(vel)
        R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
        xy = self.hoeken_geprint(nr) @ R.T + self.velmidden(vel) + (dx, dy)
        return np.column_stack([xy, np.zeros(4)])


PLATO = 260.0                    # diameter van het draaiplateau
RAND = 106.5, 38.0, 6            # straal, markermaat en aantal per helft: ring langs de rand
BINNEN = 65.0, 30.0, 4           # idem voor de binnenring, voor heel kleine objecten


@dataclass
class Plato(Mat):
    """Ronde mat voor een draaiplateau: twee halve schijven, met de rechte kanten tegen elkaar.

    Een vel is hier een helft. De oorsprong is het midden van de schijf, helft 2 ligt een halve slag gedraaid.
    """
    kolommen: int = 1
    rijen: int = 2

    soort = "plato"
    dict = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_250)
    eerste = 100                 # andere nummers dan de gewone mat, dus die mag in beeld liggen
    per_vel = RAND[2] + BINNEN[2]
    marker = RAND[1]
    meet = 250.0, 122.0          # tussen de streepjes A en van de naad tot streepje B

    def velmidden(self, vel):
        return np.zeros(2)

    def velhoek(self, vel):
        return np.pi * vel

    @staticmethod
    def hoeken_op_vel(nr):
        """Hoeken van marker nr (0..9) t.o.v. het midden van de schijf, op de bovenste helft."""
        (straal, maat, n), k = (RAND, nr) if nr < RAND[2] else (BINNEN, nr - RAND[2])
        a = np.pi * (k + 0.5) / n
        buiten, rechts = np.array([np.cos(a), np.sin(a)]), np.array([np.sin(a), -np.cos(a)])
        return straal * buiten + maat / 2 * np.array([buiten - rechts, buiten + rechts,
                                                      rechts - buiten, -buiten - rechts])


MATTEN = {"mat": Mat, "plato": Plato}


def schaal_uit_maten(breedte, hoogte, soort="mat"):
    """Printschaal (breedte, hoogte) uit de nagemeten maten in mm. ValueError als die niet kunnen kloppen."""
    hoort_b, hoort_h = MATTEN[soort].meet
    s = float(breedte) / hoort_b, float(hoogte) / hoort_h
    for naam, q, hoort in (("breedte", s[0], hoort_b), ("hoogte", s[1], hoort_h)):
        if not 0.7 <= q <= 1.1:
            raise ValueError(f"De {naam} kan niet kloppen. Die hoort rond {hoort:.0f} mm te zijn.")
    if abs(s[0] / s[1] - 1) > 0.03:
        raise ValueError(f"Breedte ({100 * s[0]:.1f} %) en hoogte ({100 * s[1]:.1f} %) verschillen te veel "
                         "van elkaar. Meet ze nog eens na.")
    return s


def kalibratiebestand(soort="mat"):
    return KALIBRATIEMAP / f"{soort}_kalibratie.json"


def laad_kalibratie(soort="mat"):
    """De opgeslagen kalibratie {breedte, hoogte, schaal, tijd}, of None."""
    try:
        k = json.loads(kalibratiebestand(soort).read_text())
        return {**k, "schaal": schaal_uit_maten(k["breedte"], k["hoogte"], soort)}
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"LET OP: {kalibratiebestand(soort).name} is onleesbaar en wordt niet gebruikt ({e})")
        return None


def laad_schaal(soort="mat"):
    k = laad_kalibratie(soort)
    return k and k["schaal"]


def bewaar_kalibratie(breedte, hoogte, soort="mat"):
    schaal_uit_maten(breedte, hoogte, soort)
    tijdelijk = kalibratiebestand(soort).with_suffix(".tmp")
    tijdelijk.write_text(json.dumps({"breedte": float(breedte), "hoogte": float(hoogte), "tijd": int(time.time())}))
    os.replace(tijdelijk, kalibratiebestand(soort))
    return laad_kalibratie(soort)


def wis_kalibratie(soort="mat"):
    kalibratiebestand(soort).unlink(missing_ok=True)


def herstel_midden(K, breedte=640):
    """Corrigeert het beeldmidden als DepthAI het bijsnijden van het beeld is vergeten.

    Een OAK-D met sensoren van 1280x800 maakt 640x480 door te verkleinen naar 768x480 en links en
    rechts 64 pixels weg te snijden. K hoort dan bij het beeld van 768 breed (midden 384 in
    plaats van 320). Bij een Lite (640x480) klopt K al en verandert er niets.
    """
    K = np.array(K, float)
    if breedte == 640 and 360 < K[0, 2] < 410:
        K[0, 2] -= 64
    return K


def maak_detector(mat=Mat):
    p = cv2.aruco.DetectorParameters()
    p.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    p.cornerRefinementWinSize = 3
    p.minMarkerPerimeterRate = 0.02
    return cv2.aruco.ArucoDetector(mat.dict, p)


def detecteer(detector, grijs, mat):
    """Geeft (ids, hoeken[n,4,2]) van markers die op deze mat horen."""
    hoeken, ids, _ = detector.detectMarkers(grijs)
    if ids is None:
        return np.empty(0, int), np.empty((0, 4, 2), np.float32)
    ids = np.asarray(ids).ravel().astype(int) - mat.eerste
    hoeken = np.asarray(hoeken, np.float32).reshape(-1, 4, 2)
    ok = (ids >= 0) & (ids < mat.vellen * mat.per_vel)
    return ids[ok], hoeken[ok]


@dataclass
class Pose:
    R: np.ndarray                # mat -> camera
    t: np.ndarray
    fout: float                  # gemiddelde herprojectiefout (px)
    ids: np.ndarray
    hoeken: np.ndarray           # alleen de goedgekeurde markers

    @property
    def camera(self):
        """Positie van de camera op de mat."""
        return -self.R.T @ self.t


def bepaal_pose(ids, hoeken, K, mat, min_markers=4):
    """Camerapositie uit alle zichtbare markers, of None als het niet betrouwbaar is."""
    if len(ids) < min_markers:
        return None
    obj = np.stack([mat.hoeken(i) for i in ids])
    pose = None
    for begin in (_begin_ransac, _begin_vlak):                 # de tweede vangt mislukkingen van de eerste op
        r = begin(obj, hoeken.astype(float), K)
        pose = pose or r and _verfijn_pose(*r, obj, ids, hoeken, K, min_markers)
    return pose


def _begin_ransac(obj, hoeken, K):
    ok, rv, tv, _ = cv2.solvePnPRansac(obj.reshape(-1, 3), hoeken.reshape(-1, 2), K, None, reprojectionError=3.0,
                                       iterationsCount=100, flags=cv2.SOLVEPNP_SQPNP)
    return (rv, tv) if ok else None


def _begin_vlak(obj, hoeken, K):
    """Via een homografie: alle markers liggen in één vlak."""
    H, ok = cv2.findHomography(obj.reshape(-1, 3)[:, :2], hoeken.reshape(-1, 2), cv2.RANSAC, 3.0)
    if H is None or ok.sum() < 12:
        return None
    ok = ok.ravel() > 0
    n, rv, tv, _ = cv2.solvePnPGeneric(obj.reshape(-1, 3)[ok], hoeken.reshape(-1, 2)[ok], K, None,
                                       flags=cv2.SOLVEPNP_IPPE)
    return (rv[0], tv[0]) if n else None                       # de eerste past het best


def _verfijn_pose(rv, tv, obj, ids, hoeken, K, min_markers):
    for _ in range(2):
        p = cv2.projectPoints(obj.reshape(-1, 3), rv, tv, K, None)[0].reshape(-1, 4, 2)
        goed = np.linalg.norm(p - hoeken, axis=2).max(1) < 3.0
        if goed.sum() < min_markers:
            return None
        rv, tv = cv2.solvePnPRefineLM(obj[goed].reshape(-1, 3),
                                      hoeken[goed].reshape(-1, 2).astype(float), K, None, rv, tv)
    p = cv2.projectPoints(obj[goed].reshape(-1, 3), rv, tv, K, None)[0].reshape(-1, 4, 2)
    fout = float(np.linalg.norm(p - hoeken[goed], axis=2).mean())
    pose = Pose(cv2.Rodrigues(rv)[0], tv.ravel(), fout, ids[goed], hoeken[goed])
    if fout > 1.5 or pose.camera[2] < 30:
        return None
    return pose


def marker_dieptes(pose, diepte, mat):
    """Per marker: (werkelijke afstand volgens de mat, gemeten afstand) in mm."""
    uit = []
    for i, h in zip(pose.ids, pose.hoeken):
        z = (pose.R @ mat.hoeken(i).mean(0) + pose.t)[2]
        u, v = h.mean(0).round().astype(int)
        vak = diepte[max(v - 3, 0):v + 4, max(u - 3, 0):u + 4]
        vak = vak[vak > 0]
        if len(vak) >= 25:
            uit.append((z, float(np.mean(vak))))
    return np.array(uit).reshape(-1, 2)
