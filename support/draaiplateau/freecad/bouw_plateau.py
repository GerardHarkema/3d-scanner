"""Bouwt het gemotoriseerde draaiplateau in FreeCAD en exporteert de printbestanden.

Starten:  freecad bouw_plateau.py      (of als macro vanuit FreeCAD)
Maakt draaiplateau.FCStd, en in ../print/ de STL-bestanden en een STEP van het geheel.

Alle maten staan in PARAMETERS en komen als spreadsheet "Parameters" in het model; in FreeCAD
kun je ze daar ook wijzigen. De ligging van de markers komt uit mat.py van de scanner (klasse
Plato) en moet daarmee gelijk blijven.

Assen: z=0 is de tafel, de as van het plateau is x=y=0, de naad tussen de helften ligt op y=0.
"""
import math
import os
import sys

import FreeCAD as App
import Mesh
import MeshPart
import Part
from FreeCAD import Placement, Rotation, Vector as V

HIER = os.path.dirname(os.path.abspath(__file__))
PRINT = os.path.join(os.path.dirname(HIER), "print")

PARAMETERS = [
    # naam, waarde, toelichting
    ("plateau_d", 260, "diameter plateau (PLATO in mat.py)"),
    ("plateau_h", 8, "dikte plateau"),
    ("marker_diepte", 0.8, "diepte van de markers, 4 lagen van 0,2 mm"),
    ("naad", 0.05, "speling per helft bij de naad"),
    ("pen_d", 4.9, "paspen tussen de helften"),
    ("pen_gat", 5.2, "gat voor de paspen"),
    ("pen_r", 120, "plaats paspen vanaf het midden"),
    ("flens_d", 220, "diameter loopflens"),
    ("flens_h", 4, "dikte loopflens"),
    ("flens_z", 39, "hoogte loopvlak boven de tafel"),
    ("glij_r", 100, "straal waarop de 3 glijlagers staan"),
    ("glij_d", 16, "diameter glijlager"),
    ("glij_h", 5, "dikte kop glijlager; dikker of dunner = plateau hoger of lager"),
    ("glij_pen", 8, "pen onder het glijlager"),
    ("glij_gat", 8.2, "gat voor die pen"),
    ("as_d", 16, "middenas"),
    ("as_gat", 16.4, "gat in de naaf"),
    ("module", 1.25, "tandmodule"),
    ("z_groot", 128, "tanden groot tandwiel"),
    ("z_klein", 16, "tanden rondsel"),
    ("hart_extra", 0.4, "extra hartafstand, geeft tandspeling"),
    ("schroef", 3.4, "doorlaat M3"),
    ("schroef_boor", 2.7, "voorgat waarin M3 zelf draad snijdt"),
    ("schroef_diep", 6.2, "diepte voorgat in het plateau (M3x10 verzonken)"),
    ("schroef_r1", 45, "binnenste schroefcirkel"),
    ("schroef_r2", 88, "buitenste schroefcirkel"),
    ("bodem_d", 230, "diameter onderstel"),
    ("bodem_h", 3, "dikte bodem"),
    ("wand", 3, "wanddikte onderstel"),
    ("wand_z", 34, "bovenkant wand"),
    ("motor_hoek", 30, "plaats motor (graden)"),
    ("motor_z", 28, "bovenkant motorhuis"),
    ("motor_oor", 0.85, "dikte bevestigingsoor motor"),
    ("motor_steek", 35, "afstand schroefgaten motor"),
    ("motor_uit", 8, "motoras buiten het midden van de motor"),
    ("motoras_d", 5.2, "gat voor de motoras (as 5 mm)"),
    ("motoras_vlak", 3.15, "breedte over de vlakke kanten (as 3 mm)"),
    ("nano_hoek", 150, "plaats Nano (graden)"),
    ("nano_l", 45.6, "ruimte voor de Nano, lengte"),
    ("nano_b", 18.7, "ruimte voor de Nano, breedte"),
    ("nano_poot", 10, "vrije hoogte onder de Nano"),
    ("driver_l", 35.6, "ruimte voor de ULN2003-print, lengte"),
    ("driver_b", 32.6, "ruimte voor de ULN2003-print, breedte"),
    ("driver_poot", 5, "vrije hoogte onder de driver"),
]
HOEKEN_GLIJ = (90, 210, 330)
HOEKEN_SCHROEF = (30, 90, 150, 210, 270, 330)

# ligging, gelijk aan Plato in mat.py: straal, markermaat, aantal per helft
RAND, BINNEN = (106.5, 38.0, 6), (65.0, 30.0, 4)
sys.path.insert(0, HIER)
from markers_4x4 import MARKERS  # noqa: E402

doc = App.newDocument("draaiplateau")
blad = doc.addObject("Spreadsheet::Sheet", "p")
blad.Label = "Parameters"
W = {}
for rij, (naam, waarde, uitleg) in enumerate(PARAMETERS, 1):
    blad.set(f"A{rij}", naam)
    blad.set(f"B{rij}", str(waarde))
    blad.set(f"C{rij}", uitleg)
    blad.setAlias(f"B{rij}", naam)
    W[naam] = waarde
doc.recompute()
teller = 0


def zet(o, prop, w):
    """Getal of formule. In formules zijn de parameternamen direct te gebruiken."""
    if isinstance(w, str):
        for n in sorted(W, key=len, reverse=True):
            w = __import__("re").sub(rf"(?<![\w.]){n}(?!\w)", f"p.{n}", w)
        o.setExpression(prop, w)
    else:
        doel, _, sub = prop.partition(".")
        if sub:
            setattr(getattr(o, doel).Base, sub.split(".")[1], w)
            o.setExpression(prop, str(w))
        else:
            setattr(o, prop, w)


def nieuw(soort, naam, x=0, y=0, z=0, **maten):
    o = doc.addObject(soort, naam)
    for k, w in maten.items():
        zet(o, k, w)
    for as_, w in zip("xyz", (x, y, z)):
        if w != 0:
            zet(o, f"Placement.Base.{as_}", w)
    return o


def cil(naam, d, h, x=0, y=0, z=0):
    r = f"({d})/2" if isinstance(d, str) else d / 2
    return nieuw("Part::Cylinder", naam, x, y, z, Radius=r, Height=h)


def kegel(naam, r1, r2, h, x=0, y=0, z=0):
    return nieuw("Part::Cone", naam, x, y, z, Radius1=r1, Radius2=r2, Height=h)


def blok(naam, l, b, h, x=0, y=0, z=0):
    return nieuw("Part::Box", naam, x, y, z, Length=l, Width=b, Height=h)


def polair(r, hoek):
    return f"({r}) * cos({hoek} deg)", f"({r}) * sin({hoek} deg)"


def samen(naam, delen, draai=None):
    o = doc.addObject("Part::MultiFuse", naam)
    o.Shapes = delen
    o.Refine = True
    if draai:
        zet(o, "Placement.Rotation.Angle", f"{draai} * 1 deg")
        o.Placement.Rotation.Axis = V(0, 0, 1)
    return o


def min_(naam, basis, weg):
    o = doc.addObject("Part::Cut", naam)
    o.Base = basis
    if len(weg) == 1:
        o.Tool = weg[0]
    else:
        c = doc.addObject("Part::Compound", naam + "_weg")
        c.Links = weg
        o.Tool = c
    o.Refine = True
    return o


def trek(naam, vlak, h, z=0):
    """Verticaal uitgetrokken vlak."""
    o = doc.addObject("Part::Extrusion", naam)
    o.Base = vlak
    o.DirMode = "Custom"
    o.Dir = V(0, 0, 1)
    o.Solid = True
    zet(o, "LengthFwd", h)
    zet(o, "Placement.Base.z", z)
    return o


def tandwiel(naam, tanden, verschuiving):
    from PartDesign import InvoluteGearFeature
    g = InvoluteGearFeature.makeInvoluteGear(naam)
    zet(g, "NumberOfTeeth", tanden)
    zet(g, "Modules", "module * 1 mm")
    g.HighPrecision = False
    g.ProfileShiftCoefficient = verschuiving
    return g


# ---------------------------------------------------------------- markers

def markervlak(bits, straal, maat, hoek):
    """Alle zwarte vakjes van een marker als vlak. Schuin rakende vakjes krijgen een bruggetje van
    0,2 mm, anders hangen ze met een lijn zonder dikte aan elkaar en is de STL niet dicht."""
    c = maat / 6
    zwart = {(r, k) for r in range(6) for k in range(6)
             if r in (0, 5) or k in (0, 5) or not bits[(r - 1) * 4 + k - 1]}
    a = math.radians(hoek)
    b, rr = V(math.cos(a), math.sin(a)), V(math.sin(a), -math.cos(a))
    lo = b * straal + (b - rr) * (maat / 2)                  # linksboven, zoals hoeken_op_vel()

    def vlak(punten):
        p = [lo + rr * u - b * v for u, v in punten]
        return Part.Face(Part.makePolygon(p + p[:1]))
    v = [vlak([(k * c, r * c), ((k + 1) * c, r * c), ((k + 1) * c, (r + 1) * c), (k * c, (r + 1) * c)])
         for r, k in sorted(zwart)]
    for r in range(1, 6):
        for k in range(1, 6):
            vier = [(r - 1, k - 1) in zwart, (r - 1, k) in zwart, (r, k - 1) in zwart, (r, k) in zwart]
            if vier in ([True, False, False, True], [False, True, True, False]):
                q = 0.1 * math.sqrt(2)
                v.append(vlak([(k * c - q, r * c), (k * c, r * c - q), (k * c + q, r * c), (k * c, r * c + q)]))
    return v[0].multiFuse(v[1:]).removeSplitter()


def inlegvlak(helft):
    delen, q = [], 180 * helft
    for nr in range(10):
        (straal, maat, n), k = (RAND, nr) if nr < RAND[2] else (BINNEN, nr - RAND[2])
        delen.append(markervlak(MARKERS[100 + 10 * helft + nr], straal, maat, 180 * (k + 0.5) / n + q))
    # meetstreepjes van markermat.py: A tot A 250 mm, van de naad tot B 122 mm
    draai = App.Matrix()
    draai.rotateZ(math.radians(q))
    for x, y, l, b in ((-125.4, 1, 0.8, 6), (124.6, 1, 0.8, 6), (-5, 121.6, 10, 0.8)):
        delen.append(Part.makePlane(l, b, V(x, y, 0)).transformGeometry(draai))
    o = doc.addObject("Part::Feature", f"markervlak_{helft + 1}")
    o.Shape = Part.makeCompound([f for d in delen for f in d.Faces])
    return o


def schroefplaatsen(hoeken=HOEKEN_SCHROEF):
    return [(r, h) for r in ("schroef_r1", "schroef_r2") for h in hoeken]


# ---------------------------------------------------------------- plateau

BOVEN = "flens_z + flens_h + plateau_h"
ONDER = "flens_z + flens_h"


def helft(nr):
    s = f"_{nr + 1}"
    y = "naad" if nr == 0 else "-plateau_d - naad"
    schijf = cil("schijf" + s, "plateau_d", "plateau_h", z=ONDER)
    half = doc.addObject("Part::Common", "halve_schijf" + s)
    half.Base = schijf
    half.Tool = blok("helftkeuze" + s, "2 * plateau_d", "plateau_d", "plateau_h", "-plateau_d", y, ONDER)
    weg = []
    for i, (r, h) in enumerate(schroefplaatsen(HOEKEN_SCHROEF[3 * nr:3 * nr + 3])):
        weg.append(cil(f"voorgat{s}_{i}", "schroef_boor", "schroef_diep", *polair(r, h), ONDER))
    for i, t in enumerate((-1, 1)):
        c = cil(f"pengat{s}_{i}", "pen_gat", 30.6, f"{t} * pen_r", 15.3, f"{ONDER} + 3.7")
        c.Placement.Rotation = Rotation(V(1, 0, 0), 90)
        weg.append(c)
    for r in (15, 30, 45):                                   # groefjes om het object te centreren
        g = min_(f"groef{s}_{r}", cil(f"groef_buiten{s}_{r}", 2 * r + 0.6, 1, z=f"{BOVEN} - 0.4"),
                 [cil(f"groef_binnen{s}_{r}", 2 * r - 0.6, 1, z=f"{BOVEN} - 0.4")])
        weg.append(g)
    vlak = inlegvlak(nr)
    weg.append(trek("markergat" + s, vlak, "marker_diepte + 1", f"{BOVEN} - marker_diepte"))
    wit = min_(f"plateau_helft{s}", half, weg)
    zwart = trek(f"markers_zwart{s}", vlak, "marker_diepte", f"{BOVEN} - marker_diepte")
    return wit, zwart


def loopflens():
    g = tandwiel("tandprofiel_groot", "z_groot", -0.3)
    ring = min_("tandkrans", trek("tandwiel_vol", g, "7.5", "flens_z - 7.5"),
                [cil("tandkrans_gat", 144, 10, z="flens_z - 8")])
    vol = samen("flens_vol", [cil("flens", "flens_d", "flens_h", z="flens_z"), ring,
                              cil("naaf", "as_gat + 12", 8, z="flens_z - 8")])
    weg = [cil("naafgat", "as_gat", 20, z="flens_z - 9"),
           kegel("naaf_zoeker", "as_gat / 2 + 1", "as_gat / 2", 1, z="flens_z - 8")]
    for i, (r, h) in enumerate(schroefplaatsen()):
        x, y = polair(r, h)
        weg += [cil(f"flensgat_{i}", "schroef", 10, x, y, "flens_z - 1"),
                kegel(f"verzinking_{i}", 3.3, "schroef / 2", 1.8, x, y, "flens_z")]
    return min_("loopflens_met_tandwiel", vol, weg)


FASE = 11.25


def rondsel():
    x, y = polair("(z_groot + z_klein) * module / 2 + hart_extra", "motor_hoek * 1")
    g = tandwiel("tandprofiel_klein", "z_klein", 0.3)
    gat = doc.addObject("Part::Common", "dubbel_D")
    gat.Base = cil("asgat", "motoras_d", 20, z="motor_z")
    gat.Tool = blok("asvlak", "motoras_vlak", 10, 20, "-motoras_vlak / 2", -5, "motor_z")
    o = min_("rondsel_los", trek("rondsel_vol", g, 8, "motor_z + 2"),
             [gat, cil("asgat_rond", "motoras_d + 0.1", 2.4, z="motor_z + 2")])
    p = doc.addObject("Part::Compound", "rondsel")
    p.Links = [o]
    zet(p, "Placement.Base.x", x)
    zet(p, "Placement.Base.y", y)
    zet(p, "Placement.Rotation.Angle", f"{FASE} * 1 deg")     # tand van het rondsel in een tandholte
    p.Placement.Rotation.Axis = V(0, 0, 1)
    return p


# ---------------------------------------------------------------- onderstel

def onderstel():
    H = "bodem_h"
    huls = min_("wand_ring", cil("wand_buiten", "bodem_d", "wand_z"),
                [cil("wand_binnen", "bodem_d - 2 * wand", "wand_z", z=1)])
    delen = [huls, cil("bodem", "bodem_d - 1", H), cil("zuil", 28, "flens_z - 10"),
             cil("middenas", "as_d", "flens_z + flens_h - 1.5"),
             kegel("zuilvoet", 20, 14, 6, z=H)]
    weg = []
    for h in HOEKEN_GLIJ:
        x, y = polair("glij_r", h)
        delen += [cil(f"glijpost_{h}", "glij_d + 2", "flens_z - glij_h", x, y)]
        weg += [cil(f"glijgat_{h}", "glij_gat", 13, x, y, "flens_z - glij_h - 13")]
    # motorsteun: plaatselijk ligt de motor op de x-as en wordt daarna gedraaid
    mr = "(z_groot + z_klein) * module / 2 + hart_extra - motor_uit"
    kolom = []
    for t in (-1, 1):
        n = "l" if t > 0 else "r"
        y0 = "14.4" if t > 0 else "-23.5"
        kolom += [blok(f"motorpost_{n}", 10, 9.1, "motor_z - motor_oor", f"{mr} - 5", y0),
                  blok(f"motorschoor_{n}", 24, 4, 14, f"{mr} - 12", 19 if t > 0 else -23)]
    m = min_("motorsteun", samen("motorposten", kolom),
             [cil(f"motorboor_{t}", "schroef_boor", 12, mr, f"{t} * motor_steek / 2", "motor_z - motor_oor - 12")
              for t in (-1, 1)])
    # houders: hoekpootjes met opstaande rand, de print gaat vast met een tie-wrap
    def houder(naam, l, b, poot, midden, diep):
        d = []
        for i, sx in enumerate((-1, 1)):
            for j, sy in enumerate((-1, 1)):
                n = f"{naam}_{i}{j}"
                px, py = (f"{midden} + ({s}) * ({m_}) / 2 - {k}" for s, m_, k in
                          ((sx, l, diep if sx > 0 else 2), (sy, b, 3 if sy > 0 else 2)))
                py = py.replace(midden + " + ", "")
                vol = blok(n + "_poot", diep + 2, 5, f"{H} + {poot} + 2.5", px, py)
                bak = blok(n + "_bak", l, b, 10, f"{midden} - ({l}) / 2", f"-({b}) / 2", f"{H} + {poot}")
                d.append(min_(n, vol, [bak]))
        return d
    nano = houder("nano", "nano_l", "nano_b", "nano_poot", "50", 3)
    driver = houder("driver", "driver_l", "driver_b", "driver_poot", "48", 3)
    delen += [samen("motorsteun_geplaatst", [m], "motor_hoek"), samen("nanohouder", nano, "nano_hoek"),
              samen("driverhouder", driver, "270")]
    # sleuven: tie-wraps om de printen, en kabelopeningen in de wand (rechts naast elkaar: USB en 5 V)
    sleuf = []
    for t in (-1, 1):
        sleuf += [blok(f"tie_nano_{t}", 4, 2, 9, 48, f"{t} * (nano_b / 2 + 4) - 1", -1)]
    sleuf += [blok("kabel_usb", 14, 16, 40, 105, -8, 8), blok("kabel_5v", 14, 9, 40, 105, 14, 8),
              blok("trek_a", 2, 4, 9, 101, -12, -1), blok("trek_b", 2, 4, 9, 101, 9, -1),
              blok("trek_c", 2, 4, 9, 101, 25, -1)]
    weg.append(samen("sleuven_nano", sleuf, "nano_hoek"))
    weg.append(samen("sleuven_driver", [blok(f"tie_driver_{t}", 4, 2, 9, 46, f"{t} * (driver_b / 2 + 4) - 1", -1)
                                        for t in (-1, 1)], "270"))
    return min_("onderstel", samen("onderstel_vol", delen), weg)


def glijlager(h):
    x, y = polair("glij_r", h)
    kop = cil(f"glijkop_{h}", "glij_d", "glij_h - 1", x, y, "flens_z - glij_h")
    rand = kegel(f"glijrand_{h}", "glij_d / 2", "glij_d / 2 - 1", 1, x, y, "flens_z - 1")
    pen = cil(f"glijpen_{h}", "glij_pen", 12.5, x, y, "flens_z - glij_h - 12")
    return samen(f"glijlager_{h}", [kop, rand, pen])


def paspen(t):
    n = "l" if t < 0 else "r"
    c = cil(f"pen_rond_{n}", "pen_d", 30, f"{t} * pen_r", 15, f"{ONDER} + 3.7")
    c.Placement.Rotation = Rotation(V(1, 0, 0), 90)
    return min_(f"paspen_{n}", c, [blok(f"pen_vlak_{n}", 10, 40, 5, f"{t} * pen_r - 5", -20, f"{ONDER} + 3.7 - 7.05")])


def motor():
    """Motor 28BYJ-48, alleen ter controle van de inbouw."""
    mr = "(z_groot + z_klein) * module / 2 + hart_extra - motor_uit"
    oor = "motor_z - motor_oor"
    d = [cil("m_huis", 28, 19, mr, 0, "motor_z - 19"), cil("m_kraag", 9, 1.5, f"{mr} + motor_uit", 0, "motor_z"),
         cil("m_as_rond", 5, 4, f"{mr} + motor_uit", 0, "motor_z"),
         blok("m_oor", 7, 35, "motor_oor", f"{mr} - 3.5", -17.5, oor),
         blok("m_kabelkast", 17, 14.7, 16.5, f"{mr} - 17", -7.35, "motor_z - 16.5")]
    d += [cil(f"m_oor_{t}", 7, "motor_oor", mr, f"{t} * 17.5", oor) for t in (-1, 1)]
    a = doc.addObject("Part::Common", "m_as_plat")
    a.Base = cil("m_as_cil", 5, 6, f"{mr} + motor_uit", 0, "motor_z + 4")
    a.Tool = doc.addObject("Part::Compound", "m_as_vlakken")
    a.Tool.Links = [blok("m_as_blok", 3, 10, 6, -1.5, -5)]
    zet(a.Tool, "Placement.Base.x", f"{mr} + motor_uit")
    zet(a.Tool, "Placement.Base.z", "motor_z + 4")
    zet(a.Tool, "Placement.Rotation.Angle", f"({FASE} - motor_hoek) * 1 deg")
    return samen("motor_28BYJ48", d + [a], "motor_hoek")


ONDERDELEN = {}
for i in (0, 1):
    ONDERDELEN[f"plateau_helft_{i + 1}"], ONDERDELEN[f"markers_zwart_{i + 1}"] = helft(i)
ONDERDELEN["loopflens_met_tandwiel"] = loopflens()
ONDERDELEN["rondsel"] = rondsel()
ONDERDELEN["onderstel"] = onderstel()
for h in HOEKEN_GLIJ:
    ONDERDELEN[f"glijlager_{h}"] = glijlager(h)
ONDERDELEN["paspen_l"], ONDERDELEN["paspen_r"] = paspen(-1), paspen(1)
ONDERDELEN["motor_28BYJ48"] = motor()
doc.recompute()

KLEUR = {"plateau": (.95, .95, .93), "markers": (.05, .05, .05), "loopflens": (.96, .55, .15), "rondsel": (.8, .15, .15),
         "onderstel": (.35, .42, .5), "glijlager": (.2, .65, .4), "paspen": (.9, .8, .2), "motor": (.7, .72, .75)}
fout = [o.Name for o in doc.Objects if not o.isValid()]
for n, o in ONDERDELEN.items():
    if not o.Shape.isValid() or not o.Shape.Solids:
        fout.append(n)
if fout:
    print("FOUT in", fout)
if App.GuiUp:
    for o in doc.Objects:
        if o.ViewObject:
            o.ViewObject.Visibility = o in ONDERDELEN.values()
    for n, o in ONDERDELEN.items():
        o.ViewObject.ShapeColor = KLEUR[n.split("_")[0]]
doc.saveAs(os.path.join(HIER, "draaiplateau.FCStd"))

# ---------------------------------------------------------------- printbestanden, in printstand op z = 0
os.makedirs(PRINT, exist_ok=True)
KEER = Rotation(V(1, 0, 0), 180)
STAND = {"plateau_helft_1": Rotation(V(0, 0, 1), 45), "plateau_helft_2": Rotation(V(0, 0, 1), 225),
         "loopflens_met_tandwiel": KEER, "rondsel": KEER, "glijlager_90": KEER, "onderstel": Rotation(),
         "paspen_l": Rotation(), "markers_zwart_1": None, "markers_zwart_2": None}


def exporteer(naam, vorm, stand, schuif=None):
    s = vorm.copy()
    s.Placement = Placement(V(), stand) * s.Placement
    b = s.BoundBox
    schuif = schuif or V(-(b.XMin + b.XMax) / 2, -(b.YMin + b.YMax) / 2, -b.ZMin)
    s.translate(schuif)
    m = MeshPart.meshFromShape(Shape=s, LinearDeflection=0.02, AngularDeflection=0.15)
    m.write(os.path.join(PRINT, naam + ".stl"))
    b = s.BoundBox
    print(f"{naam}: {b.XLength:.1f} x {b.YLength:.1f} x {b.ZLength:.1f} mm, dicht={m.isSolid()}, "
          f"{vorm.Volume / 1000:.0f} cm3")
    return schuif


for i in (1, 2):                                             # wit en zwart met dezelfde verschuiving
    st = STAND[f"plateau_helft_{i}"]
    q = exporteer(f"plateau_helft_{i}_wit", ONDERDELEN[f"plateau_helft_{i}"].Shape, st)
    exporteer(f"plateau_helft_{i}_zwart", ONDERDELEN[f"markers_zwart_{i}"].Shape, st, q)
for n, bestand in (("loopflens_met_tandwiel",) * 2, ("rondsel",) * 2, ("onderstel",) * 2,
                   ("glijlager_90", "glijlager_3x"), ("paspen_l", "paspen_2x")):
    exporteer(bestand, ONDERDELEN[n].Shape, STAND[n])
Part.export(list(ONDERDELEN.values()), os.path.join(PRINT, "samenstelling.step"))
print("klaar")
