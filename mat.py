"""Markermat: indeling, detectie en camerapositie.

Coördinaten in mm. Oorsprong = midden van de mat, x naar rechts, y van je af, z omhoog.
De mat bestaat uit A4-vellen (liggend) die met de papierranden tegen elkaar liggen.
"""
from dataclasses import dataclass, field

import cv2
import numpy as np

VEL_B, VEL_H = 297.0, 210.0      # A4 liggend
KOLOMMEN, RIJEN = 5, 3           # markers per vel
MARKER, STEEK = 42.0, 54.0       # markermaat en hart-op-hartafstand
DICT = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_100)
PER_VEL = KOLOMMEN * RIJEN


@dataclass
class Mat:
    kolommen: int = 2            # vellen naast elkaar
    rijen: int = 3               # vellen boven elkaar
    # per vel: verschuiving x, y (mm) en draaiing (rad) ten opzichte van ideaal
    correctie: np.ndarray = field(default=None)

    def __post_init__(self):
        if self.vellen * PER_VEL > 100:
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

    @staticmethod
    def hoeken_op_vel(nr):
        """Hoeken van marker nr (0..14) t.o.v. het midden van het vel."""
        r, k = divmod(nr, KOLOMMEN)
        m = np.array([(k - (KOLOMMEN - 1) / 2) * STEEK, ((RIJEN - 1) / 2 - r) * STEEK])
        h = MARKER / 2
        return m + np.array([[-h, h], [h, h], [h, -h], [-h, -h]])

    def hoeken(self, marker_id, correctie=None):
        """De vier hoeken (4x3) van een marker op de mat."""
        c = self.correctie if correctie is None else correctie
        vel, nr = divmod(int(marker_id), PER_VEL)
        dx, dy, a = c[vel]
        R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
        xy = self.hoeken_op_vel(nr) @ R.T + self.velmidden(vel) + (dx, dy)
        return np.column_stack([xy, np.zeros(4)])


def maak_detector():
    p = cv2.aruco.DetectorParameters()
    p.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    p.cornerRefinementWinSize = 3
    p.minMarkerPerimeterRate = 0.02
    return cv2.aruco.ArucoDetector(DICT, p)


def detecteer(detector, grijs, mat):
    """Geeft (ids, hoeken[n,4,2]) van markers die op deze mat horen."""
    hoeken, ids, _ = detector.detectMarkers(grijs)
    if ids is None:
        return np.empty(0, int), np.empty((0, 4, 2), np.float32)
    ids = np.asarray(ids).ravel().astype(int)
    hoeken = np.asarray(hoeken, np.float32).reshape(-1, 4, 2)
    ok = ids < mat.vellen * PER_VEL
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
    ok, rv, tv, _ = cv2.solvePnPRansac(obj.reshape(-1, 3), hoeken.reshape(-1, 2).astype(float),
                                       K, None, reprojectionError=3.0, iterationsCount=100,
                                       flags=cv2.SOLVEPNP_SQPNP)
    if not ok:
        return None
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
