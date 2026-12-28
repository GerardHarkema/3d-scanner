"""Scannen op hoge resolutie: de kleurencamera op volle resolutie boven het draaiplateau.

De kleurencamera heeft ruim zes keer zoveel pixels per richting als de beelden van de gewone scan.
Hij leest het beeld regel voor regel uit en moet scherpgesteld worden. Daarom:
- wordt een beeld alleen bewaard als het plateau stilstaat;
- staat de scherpstelling tijdens de hele opname vast;
- worden de brandpuntsafstand en de lensvervorming achteraf uit de markers bepaald, want die
  veranderen met de scherpstelling mee.

Markers en posities rekenen in de pixels van een verkleind beeld van 640 breed (met de volle
precisie), zodat alle grenzen in mat.py en reconstrueer.py ook hier gelden.
"""
import json
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares
from scipy.sparse import lil_matrix

import meerbeeld
from mat import Plato, Pose, bepaal_pose, detecteer, laad_schaal, maak_detector
from scannen import GEEL, GROEN, RINGEN, ROOD, Opname, teken

WEINIG = 80                  # minder beelden dan dit: gaten grof opvullen (volledig is ongeveer 108)
BREED = 640                  # rekenbreedte voor markers en posities
DICHTST, VERST = 200, 450    # afstand tot het object in mm
ONSCHERP = 14.0              # breedte van een markerrand in pixels waarboven het beeld onscherp is


def verklein(K, s):
    """K voor een beeld dat s keer zo groot is (pixelmidden op hele getallen)."""
    K = np.array(K, float) * [[s], [s], [1]]
    K[:2, 2] += (s - 1) / 2
    return K


def zoek_markers(det, grijs, mat):
    """Als detecteer, maar snel op een groot beeld en met hoeken op de volle resolutie."""
    s = max(1, round(grijs.shape[1] / 1300))
    klein = cv2.resize(grijs, None, fx=1 / s, fy=1 / s, interpolation=cv2.INTER_AREA) if s > 1 else grijs
    fx, fy = grijs.shape[1] / klein.shape[1], grijs.shape[0] / klein.shape[0]
    ids, hoeken = detecteer(det, klein, mat)
    if len(ids) == 0:
        return ids, hoeken
    p = ((hoeken + 0.5) * (fx, fy) - 0.5).astype(np.float32).reshape(-1, 1, 2)
    cv2.cornerSubPix(grijs, p, (2 * s + 2,) * 2, (-1, -1), (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_COUNT, 30, 0.01))
    return ids, p.reshape(-1, 4, 2)


def zoek_pose(ids, hoeken, K, dist, mat, breed):
    """(pose, K) in rekenpixels, na het verrekenen van de lensvervorming."""
    s = BREED / breed
    Ks = verklein(K, s)
    if len(ids) == 0:
        return None, Ks
    p = cv2.undistortPoints(hoeken.reshape(-1, 1, 2).astype(float), K, dist, P=Ks).reshape(-1, 4, 2)
    return bepaal_pose(ids, p, Ks, mat), Ks


def randbreedte(grijs, hoeken):
    """Hoe breed de overgang van zwart naar wit is op de markerranden, in pixels. None als onbekend."""
    breedtes = []
    midden = np.array(grijs.shape[::-1]) / 2
    for h in sorted(hoeken, key=lambda h: np.linalg.norm(h.mean(0) - midden))[:6]:
        for i in range(4):
            a, b = h[i], h[(i + 1) % 4]
            lang = np.linalg.norm(b - a)
            if lang < 60:
                continue
            langs = (b - a) / lang
            uit = np.array([langs[1], -langs[0]])
            x = np.arange(-16, 16.01, 0.5)
            q = a + np.linspace(0.2, 0.8, 40)[:, None, None] * (b - a) + x[:, None] * uit
            profiel = cv2.remap(grijs, q.astype(np.float32), None, cv2.INTER_LINEAR).astype(float).mean(0)
            if profiel[0] > profiel[-1]:
                profiel = profiel[::-1]
            laag, hoog = profiel[:12].mean(), profiel[-12:].mean()
            if hoog - laag < 30:
                continue
            d = (profiel - laag) / (hoog - laag)
            breedtes.append((np.argmax(d > 0.9) - np.argmax(d > 0.1)) * 0.5)
    return float(np.median(breedtes)) if len(breedtes) >= 4 else None


class HogeOpname(Opname):
    """Bewaart grote beelden, met een klein beeld ernaast voor in de app."""

    def bekend(self, pose):
        return any(np.degrees(np.arccos(np.clip((np.trace(p.R @ pose.R.T) - 1) / 2, -1, 1))) < 6 for p in self.poses)

    def schrijf(self, n, grijs, K, dist):
        if n == 0:
            (self.map / "scan.json").write_text(json.dumps(
                {"modus": "plato", "hoog": True, "K": np.array(K).tolist(), "vervorming": np.ravel(dist).tolist(),
                 "kolommen": self.mat.kolommen, "rijen": self.mat.rijen, "mat_schaal": self.mat.schaal}))
        # eerst het grote beeld: het kleine telt in de app als bewijs dat het beeld compleet is
        if not cv2.imwrite(str(self.map / f"{n:04d}_hoog.jpg"), grijs, [cv2.IMWRITE_JPEG_QUALITY, 95]):
            raise OSError("Het beeld kan niet bewaard worden. Is de schijf vol?")
        cv2.imwrite(str(self.map / f"{n:04d}_grijs.png"),
                    cv2.resize(grijs, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA))

    def voeg_toe(self, grijs, K, dist, pose):
        if self.bekend(pose):
            return False
        self.schrijf(len(self.poses), grijs, K, dist)
        self.tel(pose)
        return True


class Sessie:
    """Opname op hoge resolutie, voor de app en voor scannen.py."""

    def __init__(self, map_, cam, schaal=None):
        self.cam = cam
        self.mat = Plato(schaal=schaal)
        self.det, self.vorige = maak_detector(self.mat), {}
        self.opname, self.loopt = HogeOpname(map_, self.mat), False
        self.afstand = None                                    # afstand waarop is scherpgesteld

    def beeld(self, grijs, _diepte, K, _tijd=0, _imu=()):
        """Verwerkt een beeld. Geeft (plaatje, advies, kleur)."""
        ids, hoeken = zoek_markers(self.det, grijs, self.mat)
        pose, Ks = zoek_pose(ids, hoeken, K, self.cam.vervorming, self.mat, grijs.shape[1])
        nu = {i: h.mean(0) for i, h in zip(ids, hoeken)}
        samen = [np.linalg.norm(nu[i] - self.vorige[i]) for i in nu if i in self.vorige]
        self.vorige = nu
        stil = len(samen) >= 4 and np.median(samen) < 3
        tekst, kleur = self.advies(grijs, K, Ks, pose, hoeken, stil)
        klein = cv2.resize(grijs, (640, 480), interpolation=cv2.INTER_AREA)
        return teken(klein, np.ones(klein.shape, np.uint16), Ks, pose, self.opname, "", kleur, self.loopt, 200,
                     balk=False), tekst, kleur

    def advies(self, grijs, K, Ks, pose, hoeken, stil):
        if pose is None:
            return "Plateau niet herkend: breng de markers in beeld", ROOD
        x, y, z = pose.camera
        afstand = np.linalg.norm(pose.camera - (0, 0, 20))
        if afstand < DICHTST:
            return f"Te dichtbij ({afstand / 10:.0f} cm): zet de camera verder weg", ROOD
        if afstand > VERST:
            return f"Te ver weg ({afstand / 10:.0f} cm): zet de camera dichterbij", GEEL
        P = np.array([[0, 0, 0], [0, 0, 40.0]]) @ pose.R.T + pose.t
        uv = (P @ Ks.T)[:, :2] / P[:, 2:]
        if (np.abs(uv / (640, 480) - 0.5) > 0.3).any():
            return "Richt de camera op het midden van het plateau", GEEL
        if self.loopt and self.afstand and abs(afstand / self.afstand - 1) > 0.12:
            return f"Zet de camera weer op {self.afstand / 10:.0f} cm, nu {afstand / 10:.0f} cm: " \
                   "de scherpstelling staat vast", GEEL
        if self.loopt and self.opname.bekend(pose):
            hoogte = np.degrees(np.arctan2(z, np.hypot(x, y)))
            vol = (self.opname.dekking >= 3).all(1)
            if vol.all():
                return "Alle rondes zijn compleet", GROEN
            if any(v and a <= hoogte < b for v, (a, b) in zip(vol, RINGEN)):
                return "Ronde compleet: zet de camera op een andere hoogte", GROEN
            return "Vastgelegd: draai ongeveer 2 cm verder en houd weer stil", GROEN
        if not stil or not self.cam.scherpstelling_klaar():
            return "Houd het plateau even stil", GEEL
        rand = randbreedte(grijs, hoeken)
        if rand and rand > ONSCHERP:
            return "Onscherp: zet de camera iets verder weg of zorg voor meer licht", ROOD
        if self.loopt:
            self.afstand = self.afstand or afstand
            self.opname.voeg_toe(grijs, K, self.cam.vervorming, pose)
            return "Vastgelegd: draai ongeveer 2 cm verder en houd weer stil", GROEN
        if rand is None:
            return f"Goed ({afstand / 10:.0f} cm)", GROEN
        return f"Goed ({afstand / 10:.0f} cm), scherp tot {rand * afstand / K[0, 0]:.1f} mm", GROEN

    @property
    def aantal(self):
        return len(self.opname.poses)

    @property
    def rondes(self):
        """Hoeveel van de drie rondes compleet zijn."""
        return int((self.opname.dekking >= 3).all(1).sum())

    def start(self, *_):
        if not self.aantal:
            self.cam.zet_scherpstelling_vast()
        self.loopt = True

    def opnieuw(self):
        self.opname.wis()
        self.loopt, self.afstand = False, None
        self.cam.stel_scherp()

    def bewaar(self):
        pass                                                   # wordt tijdens de opname al bewaard


# ---------------------------------------------------------------- van opname naar model

def kalibreer_lens(poses, volle, K, dist, mat, maat):
    """Brandpuntsafstand en lensvervorming bij de scherpstelling van deze opname, uit de markers.

    volle: per pose de markerhoeken in het grote beeld {nummer: hoeken}.
    """
    kies = np.unique(np.linspace(0, len(poses) - 1, min(len(poses), 60)).astype(int))
    obj = [np.concatenate([mat.hoeken(i) for i in poses[k].ids]).astype(np.float32) for k in kies]
    bld = [np.concatenate([volle[k][i] for i in poses[k].ids]).astype(np.float32) for k in kies]
    d = np.zeros(14)
    d[:len(dist)] = dist
    vlag = (cv2.CALIB_USE_INTRINSIC_GUESS | cv2.CALIB_FIX_ASPECT_RATIO | cv2.CALIB_FIX_TANGENT_DIST
            | cv2.CALIB_RATIONAL_MODEL | cv2.CALIB_THIN_PRISM_MODEL | cv2.CALIB_TILTED_MODEL
            | cv2.CALIB_FIX_K3 | cv2.CALIB_FIX_K4 | cv2.CALIB_FIX_K5 | cv2.CALIB_FIX_K6
            | cv2.CALIB_FIX_S1_S2_S3_S4 | cv2.CALIB_FIX_TAUX_TAUY)
    kijk = [np.degrees(np.arcsin(np.clip(abs(p.R[2, 2]), 0, 1))) for p in poses]
    if np.ptp(kijk) < 12:                                      # één ronde: het midden is dan niet te bepalen
        vlag |= cv2.CALIB_FIX_PRINCIPAL_POINT
    fout, K2, d2, _, _ = cv2.calibrateCamera(obj, bld, maat, np.array(K, float), d, flags=vlag)
    if not 0.85 < K2[0, 0] / K[0, 0] < 1.2 or np.abs(K2[:2, 2] - K[:2, 2]).max() > 0.05 * maat[0]:
        print("LET OP: de lens kon niet uit de markers gekalibreerd worden. Maak rondes op verschillende hoogtes.")
        return K, dist
    return K2, d2.ravel()


def vereffen(poses, volle, K, dist, mat):
    """Bepaalt posities, lens en de ware ligging van elke markerhoek samen.

    Een geplakte mat ligt nooit helemaal vlak: een bobbel van een halve millimeter is al een paar pixels.
    Elke markerhoek mag daarom iets van zijn plek afwijken, ook in hoogte. Geeft (poses, K, dist,
    markerfout in pixels, grootste hoogteverschil van een marker in mm).
    """
    zien = [(k, i) for k, p in enumerate(poses) for i in p.ids]
    nummers = sorted({i for _, i in zien})
    beeld, marker = np.array([k for k, _ in zien]), np.array([nummers.index(i) for _, i in zien])
    gemeten = np.stack([volle[k][i] for k, i in zien]).astype(float)
    vlak = np.stack([mat.hoeken(i) for i in nummers])
    d0 = np.zeros(14)
    d0[:len(dist)] = dist
    m = 5 + vlak.size

    def camera(x):
        d = d0.copy()
        d[:2] = x[3:5]
        return np.array([[x[0] * 1000, 0, x[1] * 100], [0, x[0] * 1000, x[2] * 100], [0, 0, 1]]), d

    def rest(x):
        K2, d = camera(x)
        los = x[5:m].reshape(vlak.shape)
        v = x[m:].reshape(-1, 6)
        R = np.stack([cv2.Rodrigues(r)[0] for r in v[:, :3]])[beeld]
        P = np.einsum("nij,nkj->nki", R, (vlak + los)[marker]) + v[beeld, None, 3:] * 100
        uv = cv2.projectPoints(P.reshape(-1, 3), np.zeros(3), np.zeros(3), K2, d)[0].reshape(gemeten.shape)
        # zonder houvast verschuift de mat als geheel; hoogte mag wat meer afwijken
        return np.concatenate([(uv - gemeten).ravel(), (los / (1, 1, 2)).ravel()])

    x0 = np.concatenate([[K[0, 0] / 1000, K[0, 2] / 100, K[1, 2] / 100, *d0[:2]], np.zeros(vlak.size)]
                        + [np.r_[cv2.Rodrigues(p.R)[0].ravel(), p.t / 100] for p in poses])
    J = lil_matrix((gemeten.size + vlak.size, len(x0)), dtype=np.uint8)
    J[:gemeten.size, :5] = 1
    for n, (k, i) in enumerate(zip(beeld, marker)):
        J[8 * n:8 * n + 8, 5 + 12 * i:17 + 12 * i] = 1
        J[8 * n:8 * n + 8, m + 6 * k:m + 6 * k + 6] = 1
    for n in range(vlak.size):
        J[gemeten.size + n, 5 + n] = 1
    x = least_squares(rest, x0, jac_sparsity=J, loss="soft_l1", x_scale="jac", max_nfev=60).x
    fout = np.linalg.norm(rest(x)[:gemeten.size].reshape(gemeten.shape), axis=2).mean(1)
    K2, d = camera(x)
    nieuw = [Pose(cv2.Rodrigues(v[:3])[0], v[3:] * 100, float(fout[beeld == k].mean()) * BREED / (2 * K2[0, 2]),
                  p.ids, p.hoeken) for k, (p, v) in enumerate(zip(poses, x[m:].reshape(-1, 6)))]
    return nieuw, K2, d, float(np.median(fout)), float(np.ptp(x[5:m].reshape(vlak.shape)[..., 2].mean(1)))


def reconstrueer(map_, info, uit, voxel, doos, onderkant, mat):
    """STL uit een opname op hoge resolutie. mat heeft de juiste schaal al."""
    from reconstrueer import Volume, bewaar, kalibreer_mat, voeg_samen
    paden = sorted(Path(map_).glob("*_hoog.jpg"))
    K, dist, det = np.array(info["K"], float), np.array(info["vervorming"], float), maak_detector(mat)
    markers = []
    for n, p in enumerate(paden):
        g = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
        if g is not None:
            maat = g.shape[::-1]
            markers.append((p, *zoek_markers(det, g, mat)))
        print(f"\rBeelden lezen {n + 1}/{len(paden)}", end="", flush=True)
    print()

    def bepaal():
        r = [(p, zoek_pose(i, h, K, dist, mat, maat[0])[0], dict(zip(i, h))) for p, i, h in markers]
        r = [q for q in r if q[1] is not None]
        if len(r) < 10:
            raise SystemExit("Te weinig beelden waarin de mat herkend is (minimaal 10).")
        return [list(q) for q in zip(*r)]

    goed, poses, volle = bepaal()
    voor, f = np.mean([p.fout for p in poses]), K[0, 0]
    for _ in range(3):                                         # mat en lens hangen van elkaar af
        kalibreer_mat(poses, verklein(K, BREED / maat[0]), mat)
        K, dist = kalibreer_lens(poses, volle, K, dist, mat, maat)
        goed, poses, volle = bepaal()
    poses, K, dist, fout, bobbel = vereffen(poses, volle, K, dist, mat)
    print(f"Mat en lens gekalibreerd: markerfout van {voor * maat[0] / BREED:.1f} naar {fout:.1f} px, "
          f"{len(poses)} beelden bruikbaar")
    if bobbel > 0.8:
        print(f"LET OP: de mat ligt niet vlak, het hoogteverschil is ongeveer {bobbel:.1f} mm. Dit is verrekend, "
              "maar een vlak geplakte mat geeft een beter model.")
    print(f"Brandpunt {K[0, 0]:.0f} px, dat is {100 * (K[0, 0] / f - 1):+.1f} % ten opzichte van de fabriek")

    def lees(K2, b, h, melding):
        """Alle beelden zonder lensvervorming, als uitsnede van b x h pixels bij camera K2."""
        m1, m2 = cv2.initUndistortRectifyMap(K, dist, None, K2, (b, h), cv2.CV_16SC2)
        verkleind = K2[0, 0] < 0.7 * K[0, 0]
        r = []
        for n, p in enumerate(goed):
            g = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
            if verkleind:                                      # eerst vervagen, anders ontstaan er valse patronen
                g = cv2.GaussianBlur(g, (0, 0), 0.4 * K[0, 0] / K2[0, 0])
            r.append(cv2.remap(g, m1, m2, cv2.INTER_LINEAR))
            print(f"\r{melding} {n + 1}/{len(goed)}", end="", flush=True)
        print()
        return r

    # 1. grof: waar staat het object?
    b = 400
    Kg = verklein(K, b / maat[0])
    grof = lees(Kg, b, round(b * maat[1] / maat[0]), "Beelden verkleinen")
    kaarten, gekozen = meerbeeld.dieptekaarten(grof, poses, Kg, (-doos / 2, -doos / 2, doos / 2, doos / 2, doos),
                                               60, "Object zoeken", True)
    om = meerbeeld.zoek_object(kaarten, gekozen, Kg, doos, 5, 3, 4.0) if len(kaarten) >= 10 else None
    if om is None:
        raise SystemExit("Geen object gevonden. Stond het in het midden van het scanvolume?")
    x0, y0, x1, y1, top = om
    print(f"Object gevonden: ongeveer {x1 - x0:.0f} x {y1 - y0:.0f} x {top:.0f} mm")
    r = doos / 2
    om = max(x0 - 8, -r), max(y0 - 8, -r), min(x1 + 8, r), min(y1 + 8, r), min(top + 8, doos)

    # 2. alleen het stuk van het beeld waar het object in staat
    X = np.array([[x, y, z] for x in (om[0], om[2]) for y in (om[1], om[3]) for z in (meerbeeld.BODEM, om[4])])
    uv = np.concatenate([(X @ p.R.T + p.t) @ K.T for p in poses])
    uv = uv[:, :2] / uv[:, 2:]
    u0, v0 = np.clip(np.floor(uv.min(0)) - 20, 0, None).astype(int)
    u1, v1 = np.minimum(np.ceil(uv.max(0)) + 20, maat).astype(int)
    z = np.median([np.linalg.norm(p.camera) for p in poses])
    per_px = z / K[0, 0]
    # meer dan 2,5 miljoen pixels per beeld kost veel tijd en geheugen
    s = min(1.0, np.sqrt(2.5e6 / ((u1 - u0) * (v1 - v0))))
    Kf = verklein(K, s)
    Kf[:2, 2] -= round(u0 * s), round(v0 * s)
    fijn = lees(Kf, round((u1 - u0) * s), round((v1 - v0) * s), "Uitsnedes maken")
    print(f"Eén pixel is ongeveer {per_px / s:.2f} mm op het object")

    # 3. vorm op middelgrote beelden, daarna per pixel verfijnen
    m = float(np.clip(0.3 / (per_px / s), 1, 6))
    b, h = round(fijn[0].shape[1] / m), round(fijn[0].shape[0] / m)
    midden = [cv2.resize(g, (b, h), interpolation=cv2.INTER_AREA) for g in fijn]
    Km = verklein(Kf, b / fijn[0].shape[1])
    kaarten, gekozen = meerbeeld.dieptekaarten(midden, poses, Km, om, draait=True)
    if len(kaarten) < 10:
        raise SystemExit("Te weinig verschillende standpunten. Maak rondes op verschillende hoogtes.")
    verfijnd = meerbeeld.verfijn(fijn, poses, Kf, kaarten, gekozen)
    breedte = 2 * max(abs(q) for q in om[:4])
    voxel = voxel or float(np.clip(max(breedte, om[4]) / 300, 0.2, 1))
    vol = Volume(breedte, om[4], voxel, trunc=max(4 * voxel, 1.0))
    voeg_samen(vol, verfijnd, gekozen, Kf, "Samenvoegen")
    if len(poses) < WEINIG:
        # Te weinig beelden: waar verfijnen niet lukte is de middelgrote kaart beter dan een gat.
        # Bij een volledige scan niet doen, daar maakt het randen juist minder nauwkeurig.
        print(f"LET OP: maar {len(poses)} bruikbare beelden. Gaten worden grof opgevuld; maak alle rondes compleet "
              "voor een nauwkeurig model.")
        ruw = Volume(breedte, om[4], voxel, trunc=vol.trunc)
        voeg_samen(ruw, kaarten, gekozen, Km, "Gaten opvullen")
        leeg = vol.aantal < 3
        for deel in ("som", "gewicht", "aantal"):
            getattr(vol, deel)[leeg] = getattr(ruw, deel)[leeg]
    return bewaar(vol, onderkant, uit)
