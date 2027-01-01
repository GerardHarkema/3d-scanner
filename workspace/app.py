#!/usr/bin/env python3
"""3D-scanner: één app om objecten en ruimtes te scannen en de resultaten te bekijken.

Start met:  python app.py
De app draait alleen op deze computer en opent in een eigen venster of in de browser.
Met --snelkoppeling komt de app ook in het programmamenu van Linux.
"""
import argparse
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.util import find_spec
from pathlib import Path
from urllib.parse import unquote, urlparse

import cv2
import numpy as np

import mat as markermat
import taal

CODE = Path(__file__).resolve().parent
POORT = 8765
MODEL = {"mat": "reconstrueer.py", "vrij": "reconstrueer_vrij.py", "ruimte": "ruimte_model.py",
         "plato": "reconstrueer.py"}
PDFS = ["markermat.pdf"], ["draaiplateau.pdf"]
KLEUR = {(80, 220, 80): "goed", (60, 60, 255): "fout", (0, 220, 255): "let_op", (255, 255, 255): "info"}


# ---------------------------------------------------------------- de drie manieren van scannen

class MetMat:
    """Object op de geprinte markermat."""

    soort, doos = "mat", 300

    def __init__(self, map_, _cam):
        from scannen import Opname
        self.mat = markermat.MATTEN[self.soort](schaal=markermat.laad_schaal(self.soort))
        self.det, self.vorige = markermat.maak_detector(self.mat), {}
        self.opname, self.loopt = Opname(map_, self.mat), False

    @staticmethod
    def camera():
        from oakd import Camera
        return Camera()

    @property
    def aantal(self):
        return len(self.opname.poses)

    def beeld(self, grijs, diepte, K, tijd, imu):
        from mat import bepaal_pose, detecteer
        from scannen import GROEN, teken
        ids, hoeken = detecteer(self.det, grijs, self.mat)
        pose = bepaal_pose(ids, hoeken, K, self.mat)
        nu = {i: h.mean(0) for i, h in zip(ids, hoeken)}
        samen = [np.linalg.norm(nu[i] - self.vorige[i]) for i in nu if i in self.vorige]
        self.vorige = nu
        tekst, kleur = self.advies(pose, float(np.median(samen)) if samen else 99.0)
        if self.loopt and kleur == GROEN:
            self.opname.voeg_toe(grijs, diepte, K, pose)
        return teken(grijs, diepte, K, pose, self.opname, "", kleur, self.loopt, self.doos, balk=False), tekst, kleur

    def advies(self, pose, snelheid):
        from scannen import advies
        return advies(pose, snelheid, False)

    def start(self, *_):
        self.loopt = True

    def opnieuw(self):
        self.opname.wis()
        self.loopt = False

    def bewaar(self):
        pass                                                   # wordt tijdens de opname al bewaard


class OpPlato(MetMat):
    """Klein object op een draaiplateau met ronde markermat, terwijl de camera stilstaat."""

    soort, doos = "plato", 200

    @staticmethod
    def camera():
        from oakd import Camera
        return Camera(dichtbij=True)

    def advies(self, pose, snelheid):
        from scannen import advies_plato
        return advies_plato(pose, snelheid, self.opname, self.loopt)


class OpPlatoHoog:
    """Als OpPlato, maar met de kleurencamera op volle resolutie. Geeft zelf een Sessie uit hoog.py."""

    def __new__(cls, map_, cam):
        from hoog import Sessie
        return Sessie(map_, cam, markermat.laad_schaal("plato"))

    @staticmethod
    def camera():
        from oakd import KleurCamera
        return KleurCamera()


class ZonderMat:
    """Object op een ondergrond met patroon."""

    def __init__(self, map_, cam):
        from scannen_vrij import Sessie
        self.s = Sessie(map_, cam.R_ic)

    @staticmethod
    def camera():
        from oakd import Camera
        return Camera(imu=True)

    @property
    def aantal(self):
        return len(self.s.beelden)

    @property
    def loopt(self):
        return self.s.loopt

    @loopt.setter
    def loopt(self, aan):
        self.s.loopt = aan

    def beeld(self, grijs, diepte, K, tijd, imu):
        from scannen import teken
        from scannen_vrij import advies
        self.s.verwerk(grijs, diepte, tijd, imu)
        tekst, kleur = advies(self.s, False)
        return teken(grijs, diepte, K, self.s.pose, self.s, "", kleur, self.loopt, 300, balk=False), \
            tekst.replace(", dan spatie", ", en start dan de opname"), kleur

    def start(self, grijs, diepte, K):
        fout = self.s.begin(grijs, diepte, K) if self.s.volger is None else None
        self.s.loopt = fout is None
        return fout

    def opnieuw(self):
        self.s.wis()

    def bewaar(self):
        self.s.bewaar()


class Kamer:
    """Een hele ruimte."""

    def __init__(self, map_, cam):
        from ruimte_scannen import Sessie
        self.s = Sessie(map_, cam.R_ic)

    @staticmethod
    def camera():
        from ruimte_camera import RuimteCamera
        return RuimteCamera()

    @property
    def aantal(self):
        return len(self.s.beelden)

    @property
    def loopt(self):
        return self.s.loopt

    @loopt.setter
    def loopt(self, aan):
        self.s.loopt = aan

    def beeld(self, grijs, diepte, K, tijd, imu):
        from ruimte_scannen import advies, teken
        self.s.verwerk(grijs, diepte, K, tijd, imu)
        tekst, kleur = advies(self.s, diepte)
        return teken(grijs, diepte, self.s, "", kleur, balk=False), \
            tekst.replace(", dan spatie", ", en start dan de opname"), kleur

    def start(self, *_):
        self.s.loopt = True

    def opnieuw(self):
        self.s.wis()

    def bewaar(self):
        self.s.bewaar()


SOORTEN = {"mat": MetMat, "plato": OpPlato, "plato_hoog": OpPlatoHoog, "vrij": ZonderMat, "ruimte": Kamer}


def leg_uit(e):
    """Foutmelding van de camera in gewone taal."""
    t = str(e)
    laag = t.lower()
    if isinstance(e, ImportError):
        return f"Er ontbreekt een onderdeel: {t}. Voer uit: pip install -r requirements.txt"
    if "geen kleurencamera" in laag:
        return t
    if "no available devices" in laag or "no device" in laag or "cannot find" in laag:
        return "Geen camera gevonden. Zit de USB-kabel goed vast, en gebruikt geen ander programma de camera?"
    if "permission" in laag or "udev" in laag:
        return "Geen toegang tot de camera. Stel de udev-regel in, zie Installeren in HANDLEIDING.md."
    return f"De camera is gestopt: {t}"


class Scanner:
    """Bedient de camera in een eigen thread. Er is er hooguit één tegelijk actief."""

    def __init__(self, soort, map_):
        self.soort, self.map = soort, map_
        self.staat, self.fout, self.info = "verbinden", None, ""
        self.tekst, self.kleur, self.jpeg = "Camera starten", "info", None
        self.aantal, self.loopt, self.rondes = 0, False, None
        self.knoppen, self.klaar_met = [], None
        self.nieuw = threading.Condition()
        self.draad = threading.Thread(target=self._draai, daemon=True)
        self.draad.start()

    def knop(self, naam):
        self.knoppen.append(naam)

    def _draai(self):
        sessie = None
        try:
            S = SOORTEN[self.soort]
            with S.camera() as cam:
                self.info, traag = camera_info(cam)
                sessie, melding = S(self.map, cam), (0, "")
                if traag:
                    melding = (time.time() + 8, "De camera zit op USB 2. Gebruik liever een blauwe USB 3-poort.")
                self.staat = "beeld"
                while True:
                    grijs, diepte, K = cam.lees()
                    im, tekst, kleur = sessie.beeld(grijs, diepte, K, cam.tijd, cam.lees_imu())
                    while self.knoppen:
                        k = self.knoppen.pop(0)
                        if k == "start":
                            fout = sessie.start(grijs, diepte, K)
                            if fout:
                                melding = (time.time() + 4, fout)
                        elif k == "pauze":
                            sessie.loopt = False
                        elif k == "opnieuw":
                            sessie.opnieuw()
                        elif k in ("klaar", "stop"):
                            self.klaar_met = k
                    self.aantal, self.loopt = sessie.aantal, sessie.loopt
                    self.rondes = getattr(sessie, "rondes", None)
                    if time.time() < melding[0]:
                        tekst, kleur = melding[1], (0, 220, 255)
                    self.tekst, self.kleur = tekst, KLEUR.get(kleur, "info")
                    ok, buf = cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 85])
                    with self.nieuw:
                        self.jpeg = buf.tobytes()
                        self.nieuw.notify_all()
                    if self.klaar_met:
                        break
        except BaseException as e:                             # ook fouten uit de cameradriver tonen
            traceback.print_exc()
            self.fout = leg_uit(e)
        finally:
            self._rond_af(sessie)

    def _rond_af(self, sessie):
        """Bewaart de opname, of ruimt op als er niets bruikbaars in zit."""
        try:
            self.aantal = sessie.aantal if sessie else 0
            if sessie and self.aantal and self.klaar_met != "stop":
                sessie.bewaar()
            elif self.map.exists():                            # deze map is door deze opname gemaakt
                shutil.rmtree(self.map)
        except Exception as e:
            traceback.print_exc()
            self.fout = self.fout or f"Bewaren is mislukt: {e}"
        self.loopt = False
        self.staat = "fout" if self.fout else "klaar"
        with self.nieuw:
            self.nieuw.notify_all()


def camera_info(cam):
    """Korte beschrijving voor in beeld, en of de verbinding traag is."""
    delen, traag = [], False
    try:
        delen.append(cam.device.getProductName() or cam.device.getDeviceName())
        usb = cam.device.getUsbSpeed().name
        traag = usb in ("LOW", "FULL", "HIGH")
        delen.append("USB 2" if traag else "USB 3")
    except (AttributeError, RuntimeError):
        pass
    if cam.wil_imu:
        delen.append("IMU aan" if cam.imu_rij is not None else "geen IMU")
    return " · ".join(delen), traag


# ---------------------------------------------------------------- van opname naar model

class Taak:
    """Rekent een scan uit in een apart proces, zodat de app vlot blijft."""

    def __init__(self, scan, soort, map_, opties, taalcode):
        self.scan, self.regels, self.stap, self.deel = scan, [], "Beginnen", None
        self.staat, self.begin, self.eind, self.gestopt = "bezig", time.time(), None, False
        doel = map_ / "model" if soort == "ruimte" else map_ / "model.stl"
        self.proces = subprocess.Popen(
            [sys.executable, "-u", str(CODE / MODEL[soort]), str(map_), "-o", str(doel), *opties],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=map_.parent,
            env={**os.environ, "PYTHONIOENCODING": "utf-8", "SCANNER_TAAL": taalcode})
        threading.Thread(target=self._lees, daemon=True).start()

    def _lees(self):
        rest = b""
        while blok := self.proces.stdout.read1(4096):
            *regels, rest = re.split(rb"[\r\n]", rest + blok)
            for r in [*regels, rest]:
                r = r.decode("utf-8", "replace").strip()
                m = re.fullmatch(r"(.+?) (\d+)/(\d+)", r)
                if m:
                    self.stap, self.deel = m[1], int(m[2]) / int(m[3])
            for r in regels:
                r = r.decode("utf-8", "replace").strip()
                if r and not re.fullmatch(r".+? \d+/\d+", r):
                    self.regels.append(r)
                    if not r.startswith("LET OP"):
                        self.stap, self.deel = r, None
        if rest.strip():
            self.regels.append(rest.decode("utf-8", "replace").strip())
        goed = self.proces.wait() == 0
        self.eind = time.time()
        self.staat = "gestopt" if self.gestopt else "klaar" if goed else "mislukt"

    def stop(self):
        self.gestopt = True
        self.proces.terminate()

    def json(self):
        return {"scan": self.scan, "staat": self.staat, "stap": self.stap, "deel": self.deel,
                "regels": self.regels[-40:], "duur": round((self.eind or time.time()) - self.begin)}


class App:
    def __init__(self, map_):
        self.map = Path(map_).resolve()
        self.scanner, self.taak = None, None
        self.slot = threading.RLock()
        self.gezien = time.monotonic()
        self.start, self.geroepen = str(time.time_ns()), 0     # hieraan ziet een tabblad dat de app opnieuw gestart is
        self.tab = threading.Event()                           # een open tabblad vraagt steeds de stand op

    def tab_open(self):
        """Staat er een tabblad of venster van de app open? Dat meldt zich ongeveer elke seconde."""
        self.tab.clear()
        return self.tab.wait(2)

    # ---- scans op schijf

    def pad(self, naam):
        """Map van een scan. Weigert alles wat geen scanmap in de werkmap is."""
        p = self.map / naam
        if not naam or "/" in naam or "\\" in naam or naam.startswith(".") or not (p / "scan.json").is_file():
            raise Weiger(404, "Deze scan bestaat niet meer.")
        return p

    @staticmethod
    def soort(map_):
        # scan.json kan megabytes aan IMU-metingen bevatten: alleen het begin is nodig
        with open(map_ / "scan.json") as fh:
            m = re.search(r'"modus":\s*"(\w+)"', fh.read(200))
        return m[1] if m else "mat"

    @staticmethod
    def is_hoog(map_):
        with open(map_ / "scan.json") as fh:
            return '"hoog": true' in fh.read(200)

    def scans(self):
        uit = []
        for j in self.map.glob("*/scan.json"):
            m = j.parent
            if m.name.startswith("."):
                continue
            if self.scanner and self.scanner.map == m and self.scanner.staat not in ("klaar", "fout"):
                continue
            bestanden = {}
            for sleutel, namen in {"stl": [m / "model.stl", self.map / f"{m.name}.stl"],
                                   "ply": [m / "model.ply", self.map / f"{m.name}.ply"],
                                   "pdf": [m / "model_plattegrond.pdf", self.map / f"{m.name}_plattegrond.pdf"],
                                   "png": [m / "model_plattegrond.png", self.map / f"{m.name}_plattegrond.png"],
                                   "fcstd": [m / "model_plattegrond.FCStd",
                                             self.map / f"{m.name}_plattegrond.FCStd"],
                                   }.items():
                for p in namen:
                    if p.is_file():
                        bestanden[sleutel] = int(p.stat().st_mtime)
                        break
            try:
                soort = self.soort(m)
            except OSError:
                continue
            uit.append({"naam": m.name, "soort": soort, "hoog": self.is_hoog(m), "tijd": int(j.stat().st_mtime),
                        "beelden": sum(1 for _ in m.glob("[0-9]*_grijs.png")), "bestanden": bestanden})
        return sorted(uit, key=lambda s: -s["tijd"])

    def bestand(self, naam, wat):
        m = self.pad(naam)
        if re.fullmatch(r"\d{4}_(grijs|diepte)\.png", wat):
            return m / wat
        for a, p in {"stl": ".stl", "ply": ".ply", "pdf": "_plattegrond.pdf", "png": "_plattegrond.png",
                     "fcstd": "_plattegrond.FCStd"}.items():
            if wat == a:
                q = m / f"model{p}"
                return q if q.is_file() else self.map / f"{naam}{p}"
        raise Weiger(404, "Onbekend bestand.")

    # ---- acties

    def vrije_naam(self, naam):
        naam = re.sub(r"[^\w-]+", "_", naam.strip()).strip("_")[:60]
        naam = "scan_" + (re.sub("^scan_", "", naam) or time.strftime("%Y%m%d_%H%M%S"))
        basis, i = naam, 2
        while (self.map / naam).exists():
            naam, i = f"{basis}_{i}", i + 1
        return naam

    def begin_opname(self, soort, naam):
        if soort not in SOORTEN:
            raise Weiger(400, "Onbekende soort scan.")
        with self.slot:
            if self.scanner and self.scanner.draad.is_alive():
                raise Weiger(409, "Er loopt al een opname.")
            if self.taak and self.taak.staat == "bezig":
                raise Weiger(409, "Wacht tot het model klaar is. Rekenen en scannen tegelijk gaat niet goed samen.")
            self.scanner = Scanner(soort, self.map / self.vrije_naam(naam))

    def knop(self, naam):
        if naam not in ("start", "pauze", "opnieuw", "klaar", "stop"):
            raise Weiger(400, "Onbekende knop.")
        if not self.scanner or not self.scanner.draad.is_alive():
            raise Weiger(409, "Er loopt geen opname.")
        self.scanner.knop(naam)

    def reken(self, naam, opties, taalcode="nl"):
        m = self.pad(naam)
        if taalcode not in taal.talen():
            raise Weiger(400, "Onbekende taal.")
        soort = self.soort(m)
        grenzen = {"voxel": (8, 60) if soort == "ruimte" else (0.2 if self.is_hoog(m) else 0.8, 6)}
        grenzen.update({"schaal": (0.8, 1.25)} if soort == "ruimte" else {"doos": (50, 400), "onderkant": (0, 50)})
        if soort in markermat.MATTEN:
            grenzen.update(marker=(0, 60), kalibratie=(0, 1))
        args = []
        for k, w in opties.items():
            try:
                w = float(w)
            except (TypeError, ValueError):
                raise Weiger(400, f"Vul bij {k} een getal in.") from None
            if k not in grenzen or not grenzen[k][0] <= w <= grenzen[k][1]:
                raise Weiger(400, f"De waarde voor {k} valt buiten het bereik.")
            args += [f"--{k}", f"{w:g}"]
        with self.slot:
            if self.taak and self.taak.staat == "bezig":
                raise Weiger(409, "Er wordt al een model gemaakt.")
            if self.scanner and self.scanner.draad.is_alive():
                raise Weiger(409, "Rond eerst de opname af.")
            self.taak = Taak(naam, soort, m, args, taalcode)

    def verwijder(self, naam):
        """Verplaatst naar .prullenbak, zodat een vergissing te herstellen is."""
        m = self.pad(naam)
        with self.slot:
            if self.taak and self.taak.staat == "bezig" and self.taak.scan == naam:
                raise Weiger(409, "Van deze scan wordt net een model gemaakt.")
            bak = self.map / ".prullenbak"
            bak.mkdir(exist_ok=True)
            m.rename(bak / f"{naam}_{time.time_ns()}")

    def hernoem(self, naam, nieuw):
        m = self.pad(naam)
        with self.slot:
            if self.taak and self.taak.staat == "bezig" and self.taak.scan == naam:
                raise Weiger(409, "Van deze scan wordt net een model gemaakt.")
            if not re.sub(r"[^\w-]+", "", nieuw or ""):
                raise Weiger(400, "Vul een naam in.")
            nieuw = self.vrije_naam(nieuw)
            for p in ("", ".stl", ".ply", "_plattegrond.pdf", "_plattegrond.png", "_plattegrond.FCStd"):
                if (self.map / f"{naam}{p}").exists() and not (self.map / f"{nieuw}{p}").exists():
                    (self.map / f"{naam}{p}").rename(self.map / f"{nieuw}{p}")
        return {"naam": nieuw}

    @staticmethod
    def mat(soort):
        if soort not in markermat.MATTEN:
            raise Weiger(404, "Onbekende mat.")
        b, h = markermat.MATTEN[soort].meet
        return {"hoort": {"breedte": b, "hoogte": h}, "kalibratie": markermat.laad_kalibratie(soort)}

    def kalibreer(self, soort, v):
        """Bewaart de nagemeten maten van de mat, of wist ze als er niets is ingevuld."""
        self.mat(soort)                                        # weigert een onbekende soort
        with self.slot:
            if self.scanner and self.scanner.draad.is_alive():
                raise Weiger(409, "Rond eerst de opname af.")
            if not v:
                markermat.wis_kalibratie(soort)
            else:
                try:
                    markermat.bewaar_kalibratie(v.get("breedte"), v.get("hoogte"), soort)
                except TypeError:
                    raise Weiger(400, "Vul beide maten in.") from None
                except ValueError as e:
                    raise Weiger(400, str(e)) from None
        return self.mat(soort)

    def status(self):
        s = self.scanner
        return {"opname": s and {"soort": s.soort, "naam": s.map.name, "staat": s.staat, "fout": s.fout,
                                 "info": s.info, "tekst": s.tekst, "kleur": s.kleur, "aantal": s.aantal,
                                 "loopt": s.loopt, "rondes": s.rondes, "klaar_met": s.klaar_met},
                "taak": self.taak and self.taak.json(), "start": self.start, "geroepen": self.geroepen}


class Weiger(Exception):
    def __init__(self, code, tekst):
        super().__init__(tekst)
        self.code = code


def maak_handler(app, poort):
    toegestaan = {f"127.0.0.1:{poort}", f"localhost:{poort}"}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def _stuur(self, code, inhoud, soort="application/json", extra=()):
            if not isinstance(inhoud, bytes):
                inhoud = json.dumps(inhoud).encode()
            self.send_response(code)
            self.send_header("Content-Type", soort)
            self.send_header("Content-Length", str(len(inhoud)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in extra:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(inhoud)

        def _doe(self, f):
            try:
                # andere websites mogen de scanner niet bedienen of uitlezen
                if self.headers.get("Host") not in toegestaan:
                    raise Weiger(403, "Geen toegang.")
                app.gezien = time.monotonic()
                f([unquote(d) for d in urlparse(self.path).path.split("/")[1:]])
            except Weiger as e:
                self._stuur(e.code, {"fout": str(e)})
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception as e:
                traceback.print_exc()
                try:
                    self._stuur(500, {"fout": f"Er ging iets mis: {e}"})
                except OSError:
                    pass

        def do_GET(self):
            self._doe(self._get)

        def do_POST(self):
            self._doe(self._post)

        def _get(self, d):
            if d == [""]:
                d = ["web", "index.html"]
            if d[0] == "web" or d in PDFS:
                p = CODE.joinpath(*d).resolve()
                if not (p.is_relative_to(CODE / "web") or d in PDFS) or not p.is_file():
                    raise Weiger(404, "Niet gevonden.")
                self._bestand(p)
            elif d == ["api", "status"]:
                if urlparse(self.path).query == "tab":
                    app.tab.set()
                self._stuur(200, app.status())
            elif d == ["api", "talen"]:
                self._stuur(200, taal.talen())
            elif d == ["api", "scans"]:
                self._stuur(200, app.scans())
            elif len(d) == 3 and d[:2] == ["api", "mat"]:
                self._stuur(200, app.mat(d[2]))
            elif d == ["api", "beeld"]:
                self._film()
            elif len(d) == 5 and d[:2] == ["api", "scan"] and d[3] == "diepte" and d[4].isdigit():
                p = app.bestand(d[2], f"{int(d[4]):04d}_diepte.png")
                self._stuur(200, diepte_kleur(p, app.soort(p.parent)), "image/jpeg")
            elif len(d) == 4 and d[:2] == ["api", "scan"]:
                self._bestand(app.bestand(d[2], d[3]), d[2])
            else:
                raise Weiger(404, "Niet gevonden.")

        def _bestand(self, p, scan=None):
            if not p.is_file():
                raise Weiger(404, "Dit bestand is er niet.")
            soort = {".js": "text/javascript", ".stl": "model/stl", ".ply": "application/octet-stream"}.get(
                p.suffix) or mimetypes.guess_type(p.name)[0] or "application/octet-stream"
            extra = []
            if scan and "download" in urlparse(self.path).query:
                naam = p.name.replace("model", scan, 1) if p.name.startswith("model") else p.name
                naam = naam.encode("ascii", "replace").decode().replace("?", "_")
                extra.append(("Content-Disposition", f'attachment; filename="{naam}"'))
            self._stuur(200, p.read_bytes(), soort, extra)

        def _film(self):
            """Livebeeld als MJPEG."""
            s = app.scanner
            if s is None:
                raise Weiger(404, "Er is geen opname.")
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=beeld")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            while s.staat in ("verbinden", "beeld"):
                with s.nieuw:
                    s.nieuw.wait(1)
                    j = s.jpeg
                if j:
                    self.wfile.write(b"--beeld\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                     + str(len(j)).encode() + b"\r\n\r\n" + j + b"\r\n")

        def _post(self, d):
            n = int(self.headers.get("Content-Length") or 0)
            if n > 10000:
                self.close_connection = True
                raise Weiger(413, "Te groot.")
            ruw = self.rfile.read(n)
            # een gewone webpagina kan deze kop niet meesturen
            if self.headers.get("X-Scanner") != "1":
                raise Weiger(403, "Geen toegang.")
            v = json.loads(ruw or b"{}")
            if not isinstance(v, dict):
                raise Weiger(400, "Onverwachte invoer.")
            uit = None
            if d == ["api", "opname"]:
                app.begin_opname(v.get("soort"), str(v.get("naam") or ""))
            elif d == ["api", "roep"]:
                uit = {"tab": app.tab_open()}
                app.geroepen += uit["tab"]
            elif d == ["api", "knop"]:
                app.knop(v.get("knop"))
            elif len(d) == 3 and d[:2] == ["api", "mat"]:
                uit = app.kalibreer(d[2], v)
            elif d == ["api", "taak", "stop"]:
                if app.taak and app.taak.staat == "bezig":
                    app.taak.stop()
            elif len(d) == 4 and d[:2] == ["api", "scan"] and d[3] == "reken":
                app.reken(d[2], v, self.headers.get("X-Taal", "nl"))
            elif len(d) == 4 and d[:2] == ["api", "scan"] and d[3] == "hernoem":
                uit = app.hernoem(d[2], str(v.get("naam") or ""))
            elif len(d) == 4 and d[:2] == ["api", "scan"] and d[3] == "verwijder":
                app.verwijder(d[2])
            else:
                raise Weiger(404, "Niet gevonden.")
            self._stuur(200, uit or {"ok": True})
    return Handler


def diepte_kleur(pad, soort):
    d = cv2.imread(str(pad), cv2.IMREAD_UNCHANGED)
    if d is None:
        raise Weiger(404, "Dit beeld is er niet.")
    ver = 5000 if soort == "ruimte" else 1200
    k = cv2.applyColorMap(255 - np.clip(d / ver * 255, 0, 255).astype(np.uint8), cv2.COLORMAP_TURBO)
    k[d == 0] = 0
    return cv2.imencode(".jpg", k, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes()


# ---------------------------------------------------------------- starten

def open_venster(url):
    """Liefst een eigen venster zonder adresbalk (Chrome/Chromium), anders de gewone browser."""
    for b in ("google-chrome", "chromium", "chromium-browser", "brave-browser", "microsoft-edge"):
        if shutil.which(b):
            subprocess.Popen([b, f"--app={url}", "--window-size=1280,860"], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
    webbrowser.open(url)


def maak_snelkoppeling():
    def q(p):
        return '"' + re.sub(r'(["`$\\])', r"\\\1", str(p)).replace("%", "%%") + '"'
    # niet resolve(): dan zou de verwijzing buiten de virtuele omgeving wijzen
    doel = Path.home() / ".local/share/applications/3d-scanner.desktop"
    doel.parent.mkdir(parents=True, exist_ok=True)
    doel.write_text("[Desktop Entry]\nType=Application\nName=3D-scanner\nComment=Objecten en ruimtes scannen\n"
                    f"Exec={q(sys.executable)} {q(CODE / 'app.py')}\nPath={CODE}\n"
                    f"Icon={CODE / 'web' / 'icoon.svg'}\nTerminal=false\nCategories=Graphics;3DGraphics;\n")
    print(f"3D-scanner staat nu in het programmamenu ({doel})")


def meld_tabblad():
    """Een webpagina kan zichzelf niet naar voren halen, dus zeg waar de app te vinden is."""
    tekst = "De app staat nog open in je browser. Ga naar het tabblad of venster met een stip voor de naam."
    print(tekst)
    # gestart uit het programmamenu: dan is er geen terminal om het in te lezen
    if not (sys.stdout and sys.stdout.isatty()) and shutil.which("notify-send"):
        subprocess.run(["notify-send", "3D-scanner", tekst], check=False)


def roep_tabblad(url):
    """Vraagt een app die al draait of er een tabblad open staat, en laat dat zich melden."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url + "api/roep", b"{}", {"X-Scanner": "1"}), timeout=5) as r:
            return json.load(r)["tab"]
    except (OSError, ValueError):
        return False


def draait_al(url):
    try:
        with urllib.request.urlopen(url + "api/status", timeout=1) as r:
            return "opname" in json.load(r)
    except (OSError, ValueError):
        return False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--map", default=CODE, help="map waar de scans staan")
    ap.add_argument("--poort", type=int, default=POORT)
    ap.add_argument("--geen-venster", action="store_true", help="alleen de server starten")
    ap.add_argument("--snelkoppeling", action="store_true", help="zet de app in het programmamenu")
    a = ap.parse_args()
    if a.snelkoppeling:
        if os.name == "nt":
            ap.error("--snelkoppeling werkt alleen op Linux. In de documentatie staat hoe het op Windows moet.")
        return maak_snelkoppeling()
    mist = [n for n in ("depthai", "scipy", "skimage", "shapely", "matplotlib") if find_spec(n) is None]
    if mist:
        ap.error(f"er ontbreken onderdelen ({', '.join(mist)}). Voer eerst uit: pip install -r requirements.txt")
    url = f"http://127.0.0.1:{a.poort}/"
    if draait_al(url):
        print("De app draait al.")
        if not a.geen_venster:
            meld_tabblad() if roep_tabblad(url) else open_venster(url)
        return
    app = App(a.map)
    try:
        server = ThreadingHTTPServer(("127.0.0.1", a.poort), maak_handler(app, a.poort))
    except OSError:
        ap.error(f"poort {a.poort} is bezet, kies een andere met --poort")
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"3D-scanner draait op {url}\nSluit het venster of druk op Ctrl+C om te stoppen.")
    if not a.geen_venster:
        meld_tabblad() if app.tab_open() else open_venster(url)
    try:
        while True:                                            # stopt vanzelf als het venster dicht is
            time.sleep(2)
            bezig = app.taak and app.taak.staat == "bezig"
            if not a.geen_venster and not bezig and time.monotonic() - app.gezien > 150:
                break
    except KeyboardInterrupt:
        pass
    if app.scanner and app.scanner.draad.is_alive():
        app.scanner.knop("klaar")
        app.scanner.draad.join(15)
    if app.taak and app.taak.staat == "bezig":
        app.taak.stop()
    server.shutdown()


if __name__ == "__main__":
    main()
