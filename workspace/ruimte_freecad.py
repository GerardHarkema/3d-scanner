"""Schrijft de plattegrond als FreeCAD-bestand: een tekening met maten en de wanden in 3D.

Een .FCStd-bestand is een zip met XML en vormen in het BREP-formaat van OpenCascade. Dat schrijven
we zelf, zodat FreeCAD niet geïnstalleerd hoeft te zijn. De maten zijn gewone Draft-maten. Elke wand
is een Part-extrusie van zijn omtrek, zodat de hoogte in FreeCAD aan te passen is.
"""
import base64
import struct
import zipfile
from xml.sax.saxutils import quoteattr

import numpy as np
from shapely.geometry import Polygon

from taal import t

DIK = 100.0                                                    # de scan ziet alleen de binnenkant van een wand
HOOGTE = 2500.0                                                # als het plafond niet gemeten is
ZWART, BLAUW, GRIJS, WIT = 0x000000FF, 0x1F6FD0FF, 0x888888FF, 0xE6E6E0FF
KOP = "<?xml version='1.0' encoding='utf-8'?>\n"
GEEN = base64.b64encode(b"null").decode()


# ---------------------------------------------------------------- vormen (BREP)

def brep(punten, vlakken=(), rand=None):
    """Veelvlak uit hoekpunten en vlakken (indexlijsten, tegen de klok in vanaf buiten), of alleen een lijn."""
    punten = np.asarray(punten, float)
    krommen, opp, vormen, ribben = [], [], [], {}
    rij = lambda v: " ".join(f"{x:.12g}" for x in np.ravel(v) + 0.0)  # noqa: E731

    def erbij(soort, data, vlaggen, delen=()):
        vormen.append((soort, data, vlaggen, delen))
        return len(vormen) - 1
    V = [erbij("Ve", f"1e-07\n{rij(p)}\n0 0", "0101101") for p in punten]

    def ribbe(a, b):
        """Nummer en richting van de ribbe van a naar b; twee vlakken delen hem."""
        if (b, a) in ribben:
            return ribben[b, a], "-"
        if (a, b) not in ribben:
            d = punten[b] - punten[a]
            n = np.linalg.norm(d)
            krommen.append(f"1 {rij(punten[a])} {rij(d / n)}")
            ribben[a, b] = erbij("Ed", f" 1e-07 1 1 0\n1  {len(krommen)} 0 0 {n:.12g}\n0", "0101000",
                                 [(V[a], "+"), (V[b], "-")])
        return ribben[a, b], "+"
    if rand:
        erbij("Wi", "", "0101100" if rand[0] == rand[-1] else "0101000",
              [ribbe(a, b) for a, b in zip(rand[:-1], rand[1:])])
    F = []
    for v in vlakken:
        draad = erbij("Wi", "", "0101100", [ribbe(a, b) for a, b in zip(v, [*v[1:], v[0]])])
        x = punten[v[1]] - punten[v[0]]
        x /= np.linalg.norm(x)
        n = sum(np.cross(punten[a] - punten[v[0]], punten[b] - punten[v[0]]) for a, b in zip(v[1:-1], v[2:]))
        n /= np.linalg.norm(n)
        opp.append(f"1 {rij(punten[v[0]])} {rij(n)} {rij(x)} {rij(np.cross(n, x))}")
        F.append((erbij("Fa", f"0  1e-07 {len(opp)} 0", "0101000", [(draad, "+")]), "+"))
    if F:
        erbij("So", "", "1100000", [(erbij("Sh", "", "0101100", F), "+")])
    n = len(vormen)
    uit = ["", "CASCADE Topology V1, (c) Matra-Datavision", "Locations 0", "Curve2ds 0", f"Curves {len(krommen)}",
           *krommen, "Polygon3D 0", "PolygonOnTriangulations 0", f"Surfaces {len(opp)}", *opp, "Triangulations 0",
           "", f"TShapes {n}"]
    for soort, data, vlaggen, delen in vormen:
        uit += [soort, data, "", vlaggen, " ".join(f"{r}{n - i} 0" for i, r in delen) + " *"]
    return "\n".join([*uit, "", "+1 0 ", ""])


def wandomtrek(p, q, s, e, voor, na):
    """Hoeken van de wand op het stuk s-e van de rand p-q, met DIK naar buiten.

    voor en na zijn de buurranden (hoekpunten) als de wand daar om de hoek doorloopt, anders None."""
    r = (q - p) / np.linalg.norm(q - p)
    buiten = np.array([r[1], -r[0]])                           # de omtrek loopt tegen de klok in

    def hoek(punt, buur):
        if buur is not None:
            r2 = (buur[1] - buur[0]) / np.linalg.norm(buur[1] - buur[0])
            b2 = np.array([r2[1], -r2[0]])
            if buiten @ b2 > -0.7:                             # in verstek, behalve bij een heel scherpe hoek
                return punt + (buiten + b2) * DIK / (1 + buiten @ b2)
        return punt + buiten * DIK
    recht = np.array([s, s + buiten * DIK, e + buiten * DIK, e])
    vorm = np.array([s, hoek(s, voor), hoek(e, na), e])
    return vorm if Polygon(vorm).is_valid and (vorm[2] - vorm[1]) @ r > 1 else recht


# ---------------------------------------------------------------- het document

def xml(soort, inhoud="", **attr):
    kop = soort + "".join(f" {k}={quoteattr(str(v))}" for k, v in attr.items())
    return f"<{kop}>{inhoud}</{soort}>" if inhoud else f"<{kop}/>"   # FreeCAD leest lege elementen alleen zo goed


def prop(naam, soort, inhoud, eigen=None):
    """Een eigenschap. eigen: de groep van een eigenschap die Draft zelf toevoegt."""
    extra = f' group="{eigen}" doc="" attr="0" ro="0" hide="0"' if eigen else ""
    return f'<Property name="{naam}" type="App::Property{soort}"{extra}>{inhoud}</Property>'


def waarde(naam, soort, w, eigen=None):
    vak = {"Bool": "Bool", "String": "String", "Font": "String", "Color": "PropertyColor", "Integer": "Integer",
           "Enumeration": "Integer", "Percent": "Integer"}.get(soort, "Float")
    return prop(naam, soort, f"<{vak} value={quoteattr(str(w).lower() if soort == 'Bool' else str(w))}/>", eigen)


def punt(naam, p, soort="VectorDistance", eigen=None):
    return prop(naam, soort, '<PropertyVector valueX="%.9g" valueY="%.9g" valueZ="%.9g"/>' % tuple(p), eigen)


def keuze(naam, nr, opties, eigen):
    lijst = "".join(f"<Enum value={quoteattr(o)}/>" for o in opties)
    return prop(naam, "Enumeration", f'<Integer value="{nr}" CustomEnum="true"/><CustomEnumList count="{len(opties)}">'
                                     f"{lijst}</CustomEnumList>", eigen)


def proxy(module, klasse):
    return prop("Proxy", "PythonObject", f'<Python value="{GEEN}" encoded="yes" module="{module}" class="{klasse}"/>')


class Document:
    def __init__(self):
        self.objecten, self.data, self.beeld, self.bestanden = [], [], [], {}

    def object(self, soort, naam, label, eig, beeld, zichtbaar=True, groep=False):
        naam = f"{naam}{len(self.objecten) + 1:03d}"
        self.objecten.append(xml("Object", type=soort, name=naam, id=len(self.objecten) + 1))
        eig = [waarde("Label", "String", label), waarde("Visibility", "Bool", zichtbaar), *eig]
        beeld = [waarde("Visibility", "Bool", zichtbaar), *beeld]
        for uit, tag, rijen, ext in ((self.data, "Object", eig, "App::GroupExtension"),
                                     (self.beeld, "ViewProvider", beeld, "Gui::ViewProviderGroupExtension")):
            e = (f'<Extensions Count="1"><Extension type="{ext}" name="{ext.split("::")[1]}"></Extension></Extensions>'
                 if groep else "")
            uit.append(f'<{tag} name="{naam}"{" Extensions=" + chr(34) + "True" + chr(34) if groep else ""}>{e}'
                       f'<Properties Count="{len(rijen)}">{"".join(rijen)}</Properties></{tag}>')
        return naam

    def _vorm(self, tekst):
        naam = f"Vorm{len(self.bestanden)}.brp"
        self.bestanden[naam] = tekst.encode()
        return f'<Property name="Shape" type="Part::PropertyPartShape"><Part file="{naam}"/></Property>'

    def lijn(self, label, punten, kleur=ZWART, dikte=2.0, stijl=0, dicht=False, zichtbaar=True):
        """Lijn door de punten (xy, in mm) op de vloer. stijl: 0 = doorgetrokken, 1 = gestippeld."""
        P = np.column_stack([punten, np.zeros(len(punten))])
        knopen = f"Punten{len(self.bestanden)}"
        self.bestanden[knopen] = struct.pack("<I", len(P)) + P.astype("<f8").tobytes()
        rand = [*range(len(P)), *([0] if dicht else [])]
        return self.object("Part::Polygon", "Lijn", label, [
            prop("Nodes", "VectorList", f'<VectorList file="{knopen}"/>'), waarde("Close", "Bool", dicht),
            self._vorm(brep(P, rand=rand))], [
            waarde("LineColor", "Color", kleur), waarde("PointColor", "Color", kleur),
            waarde("LineWidth", "FloatConstraint", dikte), waarde("PointSize", "FloatConstraint", 1.0),
            waarde("DrawStyle", "Enumeration", stijl)], zichtbaar)

    def wand(self, label, omtrek, hoogte, doorzicht):
        """Wand van de vloer tot hoogte. omtrek: vier hoeken, met de klok mee of ertegenin."""
        if Polygon(omtrek).exterior.is_ccw is False:
            omtrek = omtrek[::-1]
        n = len(omtrek)
        P = np.array([[*p, z] for z in (0.0, hoogte) for p in omtrek])
        vlakken = [[*range(n)][::-1], [*range(n, 2 * n)], *([i, (i + 1) % n, (i + 1) % n + n, i + n] for i in range(n))]
        basis = self.lijn(t("Omtrek van {naam}", naam=label), omtrek, dicht=True, zichtbaar=False)
        return self.object("Part::Extrusion", "Wand", label, [
            prop("Base", "Link", xml("Link", value=basis)), punt("Dir", (0, 0, 1), "Vector"),
            waarde("DirMode", "Enumeration", 0), waarde("LengthFwd", "Distance", f"{hoogte:.9g}"),
            waarde("Solid", "Bool", True), waarde("FaceMakerClass", "String", "Part::FaceMakerBullseye"),
            self._vorm(brep(P, vlakken))], [
            waarde("ShapeColor", "Color", WIT), waarde("Transparency", "Percent", doorzicht)])

    def _schrift(self, kleur, grootte):
        return [keuze("AnnotationStyle", 0, [""], "Annotation"), waarde("ScaleMultiplier", "Float", 1.0, "Annotation"),
                waarde("FontName", "Font", "Arial", "Text"), waarde("FontSize", "Length", grootte, "Text"),
                waarde("TextColor", "Color", kleur, "Text")]

    def maat(self, a, b, door, kleur, grootte, ruimte):
        """Draft-maat van a naar b, met de maatlijn door het punt door. ruimte: tussen hulplijn en wand."""
        if (round(b[0] - a[0]), b[1] - a[1]) < (0, 0):
            a, b = b, a                                        # anders staat de tekst op zijn kop
        z = lambda p: (*p, 0.0)  # noqa: E731
        lengte = np.linalg.norm(b - a)
        return self.object("App::FeaturePython", "Maat", t("Maat {lengte} m", lengte=f"{lengte / 1000:.2f}"), [
            punt("Start", z(a), eigen="Linear/radial dimension"), punt("End", z(b), eigen="Linear/radial dimension"),
            punt("Dimline", z(door), eigen="Dimension"), punt("Normal", (0, 0, 1), "Vector", "Dimension"),
            punt("Direction", (0, 0, 0), "Vector", "Linear/radial dimension"),
            waarde("Distance", "Length", f"{lengte:.9g}", "Linear/radial dimension"),
            waarde("Diameter", "Bool", False, "Radial dimension"),
            prop("LinkedGeometry", "LinkSubList", xml("LinkSubList", "\n", count=0), "Dimension"),
            prop("Support", "Link", xml("Link", value=""), "Dimension"),
            proxy("draftobjects.dimension", "LinearDimension")], [
            *self._schrift(kleur, grootte), waarde("TextSpacing", "Length", grootte / 4, "Text"),
            punt("TextPosition", (0, 0, 0), eigen="Text"), waarde("FlipText", "Bool", False, "Text"),
            waarde("Override", "String", "", "Text"), waarde("Decimals", "Integer", 2, "Units"),
            waarde("ShowUnit", "Bool", False, "Units"), waarde("UnitOverride", "String", "m", "Units"),
            waarde("ArrowSize", "Length", grootte / 4, "Graphics"),
            keuze("ArrowType", 2, ["Dot", "Circle", "Arrow", "Tick", "Tick-2"], "Graphics"),
            waarde("FlipArrows", "Bool", False, "Graphics"), waarde("DimOvershoot", "Distance", 0.0, "Graphics"),
            waarde("ExtLines", "Distance", -ruimte, "Graphics"),
            waarde("ExtOvershoot", "Distance", grootte / 3, "Graphics"), waarde("ShowLine", "Bool", True, "Graphics"),
            waarde("LineColor", "Color", kleur, "Graphics"), waarde("LineWidth", "Float", 1.0, "Graphics"),
            proxy("draftviewproviders.view_dimension", "ViewProviderLinearDimension")])

    def tekst(self, label, regels, p, grootte):
        rij = "".join(f"<String value={quoteattr(r)}/>" for r in regels)
        return self.object("App::FeaturePython", "Tekst", label, [
            prop("Placement", "Placement", f'<PropertyPlacement Px="{p[0]:.9g}" Py="{p[1]:.9g}" Pz="0" '
                                           'Q0="0" Q1="0" Q2="0" Q3="1"/>', "Base"),
            prop("Text", "StringList", f'<StringList count="{len(regels)}">{rij}</StringList>', "Base"),
            proxy("draftobjects.text", "Text")], [
            *self._schrift(ZWART, grootte), waarde("LineSpacing", "Float", 1.2, "Text"),
            keuze("Justification", 1, ["Left", "Center", "Right"], "Text"),
            proxy("draftviewproviders.view_text", "ViewProviderText")])

    def groep(self, label, leden):
        lijst = "".join(xml("Link", value=n) for n in leden)
        return self.object("App::DocumentObjectGroup", "Groep", label,
                           [prop("Group", "LinkList", xml("LinkList", lijst, count=len(leden)))], [], groep=True)

    def schrijf(self, pad, titel, midden, hoogte_beeld):
        n = len(self.objecten)
        camera = (f"OrthographicCamera {{ viewportMapping ADJUST_CAMERA position {midden[0]:.1f} {midden[1]:.1f} 10000 "
                  f"orientation 0 0 1 0 nearDistance 1 farDistance 20000 aspectRatio 1 focalDistance 10000 "
                  f"height {hoogte_beeld:.1f} }}")
        with zipfile.ZipFile(pad, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("Document.xml", f'{KOP}<Document SchemaVersion="4" ProgramVersion="0.21" FileVersion="1">'
                       f'<Properties Count="1">{waarde("Label", "String", titel)}</Properties>'
                       + xml("Objects", "".join(self.objecten), Count=n)
                       + xml("ObjectData", "".join(self.data), Count=n) + "</Document>")
            # FreeCAD leest de bestanden één keer door, dus in de volgorde van de XML en GuiDocument als laatste
            for naam, inhoud in self.bestanden.items():
                z.writestr(naam, inhoud)
            z.writestr("GuiDocument.xml", f'{KOP}<Document SchemaVersion="1">'
                       f'<ViewProviderData Count="{n}">{"".join(self.beeld)}</ViewProviderData>'
                       f'<Camera settings={quoteattr(camera)}/></Document>')


def schrijf_freecad(plan, pad, titel):
    """Schrijft het FreeCAD-bestand pad. Maten in mm, met dezelfde oorsprong en assen als het 3D-model."""
    doc = Document()
    x0, y0, x1, y1 = plan.vorm.bounds
    grootte = float(np.clip(max(x1 - x0, y1 - y0) / 35, 80, 250))
    ver = DIK + 2.5 * grootte                                  # maatlijn buiten de wand
    hoogte = plan.hoogte or HOOGTE
    lijnen, maten, wanden = [], [], []
    namen = {"wand": t("Wand"), "opening": t("Opening"), "onbekend": t("Niet gemeten")}
    teller = dict.fromkeys(namen, 0)
    randen = plan.randen
    for i, (p, q, stukken) in enumerate(randen):
        vorige, volgende = randen[i - 1], randen[(i + 1) % len(randen)]
        r = (q - p) / np.linalg.norm(q - p)
        buiten = np.array([r[1], -r[0]])
        # bij een hoek die de kamer in steekt, is er buiten geen plaats voor de maatlijn
        inham = (volgende[1] - q) @ buiten > 0 or (vorige[0] - p) @ buiten > 0
        for j, (s, e, soort) in enumerate(stukken):
            teller[soort] += 1
            label = f"{namen[soort]} {teller[soort]}"
            lijnen.append(doc.lijn(label, [s, e], BLAUW if soort == "opening" else ZWART,
                                   {"wand": 4.0, "opening": 2.0, "onbekend": 2.0}[soort], int(soort == "onbekend")))
            if soort == "opening":
                maten.append(doc.maat(s, e, (s + e) / 2 - buiten * 2 * grootte, BLAUW, grootte, grootte / 2))
                continue
            voor = vorige if j == 0 and vorige[2][-1][2] != "opening" else None
            na = volgende if j == len(stukken) - 1 and volgende[2][0][2] != "opening" else None
            wanden.append(doc.wand(label + " (3D)", wandomtrek(p, q, s, e, voor, na), hoogte, 0 if soort == "wand" else 60))
        if np.linalg.norm(q - p) >= 150:
            opzij = ver if not inham else -grootte * (4 if any(k[2] == "opening" for k in stukken) else 2)
            maten.append(doc.maat(p, q, (p + q) / 2 + buiten * opzij, ZWART, grootte,
                                  grootte / 2 + (0 if inham else DIK)))
    for i, k in enumerate(plan.vorm.interiors, 1):
        lijnen.append(doc.lijn(t("Niet gescand {i}", i=i), np.array(k.coords)[:-1], GRIJS, 2.0, 1, dicht=True))
    midden = plan.vorm.representative_point()
    regels = [titel.removeprefix("scan_").replace("_", " "), f"{plan.vorm.area / 1e6:.1f} m²"]
    if plan.hoogte:
        regels.append(t("plafond {hoogte} m", hoogte=f"{plan.hoogte / 1000:.2f}"))
    tekst = doc.tekst(t("Oppervlak"), regels, (midden.x, midden.y), 1.2 * grootte)
    doc.groep(t("Plattegrond"), [*lijnen, tekst])
    doc.groep(t("Maten"), maten)
    doc.groep(t("Wanden in 3D"), wanden)
    doc.schrijf(pad, titel, ((x0 + x1) / 2, (y0 + y1) / 2), max(x1 - x0, y1 - y0) + 2 * ver + 4 * grootte)
