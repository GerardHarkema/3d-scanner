"""Plattegrond met maten uit het 3D-model van een kamer.

Wanden worden rechte lijnen. Die lijnen verdelen de vloer in vakken; de vakken waar de camera
lucht zag en die niet door een wand van de camera gescheiden zijn, vormen samen de kamer.
"""
from collections import deque
from dataclasses import dataclass

import numpy as np
from scipy import ndimage
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import polygonize, unary_union

from taal import t

LANGS, HOOG = 100.0, 200.0                                     # vakjes op een wand (mm)


@dataclass
class Plan:
    vorm: Polygon                # omtrek van de kamer, in mm
    randen: list                 # (hoek a, hoek b, stukken (begin, eind, soort))
    hoogte: float                # plafondhoogte in mm, of None
    meubels: np.ndarray          # rasterbeeld: aandeel gevuld tussen 0,1 en 1,5 m
    kader: tuple                 # (x0, x1, y0, y1) van het rasterbeeld


class Wandpunten:
    """Verticale stukken oppervlak, met per plek een oordeel of het een hele wand is."""

    def __init__(self, p, vlak):
        a, b, c = (p[vlak[:, i]] for i in range(3))
        n = np.cross(b - a, c - a)
        opp = np.linalg.norm(n, axis=1) / 2
        n /= np.maximum(2 * opp, 1e-9)[:, None]
        m = (a + b + c) / 3
        self.plafond = self._plafond(m, n, opp)
        k = (np.abs(n[:, 2]) < 0.3) & (opp > 0) & (m[:, 2] > 150) & (m[:, 2] < (self.plafond or 2700) - 80)
        self.xy, self.z, self.opp = m[k, :2], m[k, 2], opp[k]
        self.n = n[k, :2] / np.linalg.norm(n[k, :2], axis=1)[:, None]

    @staticmethod
    def _plafond(m, n, opp):
        k = (n[:, 2] < -0.85) & (m[:, 2] > 1900)
        if opp[k].sum() < 5e5:                                 # minstens een halve m2 gezien
            return None
        h, w = m[k, 2], opp[k]
        som, rand = np.histogram(h, np.arange(1900, h.max() + 61, 20), weights=w)
        i = int(np.argmax(np.convolve(som, [1, 1, 1], "same")))
        q = np.abs(h - rand[i] - 10) < 50
        return float(np.average(h[q], weights=w[q]))

    def langs(self, d, plek, breed, hoek=20):
        """Metingen op de lijn xy @ d = plek met de normaal langs d: (index, positie langs de lijn)."""
        k = np.flatnonzero((np.abs(self.xy @ d - plek) < breed) & (np.abs(self.n @ d) > np.cos(np.radians(hoek))))
        return k, self.xy[k] @ [-d[1], d[0]]

    def wand(self, d, plek, breed=90):
        """Vakjes van 10 cm langs de lijn die een wand zijn: hoog genoeg, dus geen tafel of bank."""
        k, s = self.langs(d, plek, breed)
        if not len(k):
            return set()
        i, j = np.floor(s / LANGS).astype(int), np.floor(self.z[k] / HOOG).astype(int)
        opp = np.zeros((np.ptp(i) + 1, j.max() + 1))
        np.add.at(opp, (i - i.min(), j), self.opp[k])
        vol = opp > 0.25 * LANGS * HOOG
        hoog = vol[:, int(1400 // HOOG):].sum(1)               # gemeten boven 1,4 m
        ok = (hoog >= 2) | ((vol.sum(1) >= 6) & (hoog >= 1))
        return set((np.flatnonzero(ok) + i.min()).tolist())


def zoek_lijnen(w):
    """Wandlijnen (d, plek) in de twee hoofdrichtingen, daarna schuine wanden."""
    lijnen = []

    def pieken(d, minimaal):
        k = np.flatnonzero(np.abs(w.n @ d) > np.cos(np.radians(12)))
        k = k[w.z[k] > 1000]
        if not len(k):
            return
        plek = w.xy[k] @ d
        rand = np.arange(plek.min() - 50, plek.max() + 61, 10)
        som = ndimage.gaussian_filter1d(np.histogram(plek, rand, weights=w.opp[k])[0], 2.5)
        for i in np.argsort(-som):
            x = rand[i] + 5
            if som[i] < 1500 or som[i] < som[max(i - 1, 0):i + 2].max():
                continue
            if any(abs(d @ e) > 0.985 and abs(x - np.sign(d @ e) * y) < 150 for e, y in lijnen):
                continue
            q, _ = w.langs(d, x, 60, 12)
            q = q[w.z[q] > 1000]
            waarde = w.xy[q] @ d
            volgorde = np.argsort(waarde)
            cum = np.cumsum(w.opp[q][volgorde])
            if not len(cum):
                continue
            x = float(waarde[volgorde][np.searchsorted(cum, cum[-1] / 2)])
            if len(w.wand(d, x)) * LANGS >= minimaal:
                lijnen.append((d, x))
    pieken(np.array([1.0, 0]), 300)
    pieken(np.array([0, 1.0]), 300)
    # schuin: wat hoog zit en niet bij een van de lijnen hoort
    vrij = w.z > 1000
    for d, x in lijnen:
        vrij[w.langs(d, x, 120, 25)[0]] = False
    hoek = np.degrees(np.arctan2(w.n[:, 1], w.n[:, 0])) % 180
    vrij &= np.abs((hoek + 45) % 90 - 45) > 20
    for _ in range(6):
        if w.opp[vrij].sum() < 3e5:
            break
        som = np.histogram(hoek[vrij], np.arange(0, 181, 4), weights=w.opp[vrij])[0]
        som = ndimage.gaussian_filter1d(som, 1, mode="wrap")
        a = np.radians(4 * np.argmax(som) + 2)
        d = np.array([np.cos(a), np.sin(a)])
        k = np.flatnonzero(vrij & (np.abs(w.n @ d) > np.cos(np.radians(15))))
        plek = w.xy[k] @ d
        som, rand = np.histogram(plek, np.arange(plek.min() - 25, plek.max() + 76, 50), weights=w.opp[k])
        k = k[np.abs(plek - rand[np.argmax(som)] - 25) < 90]
        m = np.average(w.xy[k], axis=0, weights=w.opp[k])
        _, _, V = np.linalg.svd((w.xy[k] - m) * np.sqrt(w.opp[k])[:, None], full_matrices=False)
        d = V[1]
        vrij[k] = False
        if abs((np.degrees(np.arctan2(d[1], d[0])) + 45) % 90 - 45) < 20:
            continue                                           # een rafelige rand van een rechte wand
        if len(w.wand(d, m @ d)) * LANGS >= 500:
            lijnen.append((d, float(m @ d)))
            vrij[w.langs(d, m @ d, 120, 25)[0]] = False
    return lijnen


def maak_plattegrond(p, vlak, f, gezien, laag, voxel, camera):
    """p, vlak: mesh met de vloer op z = 0. f, gezien: het volume [z, y, x]. Geeft Plan of None."""
    w = Wandpunten(p, vlak)
    lijnen = zoek_lijnen(w)
    if len(lijnen) < 3:
        return None
    z = (np.arange(f.shape[0]) + 0.5) * voxel + laag[2]
    midden = (z > 1000) & (z < 2000)
    lucht = ((f[midden] > 0.3) & gezien[midden]).sum(0) * voxel > 250
    onder = (z > 100) & (z < 1500)
    meubels = ((f[onder] < 0) & gezien[onder]).sum(0) * voxel / 1400

    y1, x1 = np.array(lucht.shape) * voxel
    kader = box(laag[0] - 200, laag[1] - 200, laag[0] + x1 + 200, laag[1] + y1 + 200)
    R = 1e5
    strepen = [kader.exterior] + [
        LineString([d * x + R * np.array([-d[1], d[0]]), d * x - R * np.array([-d[1], d[0]])]).intersection(kader)
        for d, x in lijnen]
    vakken = [v for v in polygonize(unary_union(strepen)) if v.area > 1000]

    def is_lucht(P):
        i = np.floor((P - laag[:2]) / voxel).astype(int)
        ok = ((i >= 0) & (i < [lucht.shape[1], lucht.shape[0]])).all(1)
        uit = np.zeros(len(P), bool)
        uit[ok] = lucht[i[ok, 1], i[ok, 0]]
        return uit

    from shapely import contains_xy, intersection
    vrij = []
    for v in vakken:
        a, b, c, d = v.bounds
        stap = max(20.0, min(60.0, np.sqrt(v.area) / 8))
        X, Y = np.meshgrid(np.arange(a + stap / 2, c, stap), np.arange(b + stap / 2, d, stap))
        P = np.column_stack([X.ravel(), Y.ravel()])
        P = P[contains_xy(v, P[:, 0], P[:, 1])] if len(P) else P
        vrij.append(is_lucht(P).mean() if len(P) else 0.0)

    wanden = [w.wand(d, x) for d, x in lijnen]

    def aandeel(a, b):
        """Welk deel van het lijnstuk is als wand gemeten?"""
        a, b = np.asarray(a), np.asarray(b)
        for (d, x), vol in zip(lijnen, wanden):
            if abs(a @ d - x) < 2 and abs(b @ d - x) < 2:
                s = np.sort([a @ [-d[1], d[0]], b @ [-d[1], d[0]]])
                q = np.arange(s[0], s[1], 20) + 10
                return float(np.mean([int(i) in vol for i in np.floor(q / LANGS)])) if len(q) else 0.0
        return 0.0

    # begin bij de vakken waar de camera was en loop door zolang er geen wand tussen zit
    bezoek, rij = set(), deque()
    for i, v in enumerate(vakken):
        if sum(v.contains(Point(c[:2])) for c in camera[::3]) >= max(3, 0.03 * len(camera[::3])):
            bezoek.add(i)
            rij.append(i)
    while rij:
        i = rij.popleft()
        for j in range(len(vakken)):
            if j in bezoek or vrij[j] < 0.5:
                continue
            rand = intersection(vakken[i], vakken[j])
            if rand.length < 1:
                continue
            stukken = [g for g in getattr(rand, "geoms", [rand]) if g.length > 0]
            gemeten = sum(aandeel(*np.array(g.coords)[[0, -1]]) * g.length for g in stukken) / rand.length
            if gemeten < 0.5:
                bezoek.add(j)
                rij.append(j)
    vorm = unary_union([vakken[i].buffer(0.5, join_style=2) for i in bezoek]).buffer(-0.5, join_style=2)
    if vorm.is_empty:
        return None
    if vorm.geom_type != "Polygon":
        vorm = max(vorm.geoms, key=lambda g: g.area)
    vorm = Polygon(vorm.exterior, [r for r in vorm.interiors if Polygon(r).area > 2.5e5]).simplify(5)
    if vorm.area < 1e6:
        return None
    hoeken = np.array(vorm.exterior.coords)
    if not vorm.exterior.is_ccw:
        hoeken = hoeken[::-1]

    def open_(a, b):
        """Zag de camera lucht op de plek van de wand, van kniehoogte tot deurhoogte?"""
        i, j = np.floor(((a + b) / 2 - laag[:2]) / voxel).astype(int)
        if not (0 <= i < f.shape[2] and 0 <= j < f.shape[1]):
            return False
        k = (z > 300) & (z < 1900)
        return np.mean((f[k, j, i] > 0.3) & gezien[k, j, i]) > 0.6
    randen = [(a, b, deelwand(a, b, aandeel, open_)) for a, b in zip(hoeken[:-1], hoeken[1:])]
    return Plan(vorm, randen, w.plafond, meubels, (laag[0], laag[0] + x1, laag[1], laag[1] + y1))


def deelwand(a, b, aandeel, open_):
    """Verdeelt een rand in stukken: lijst (begin, eind, "wand" | "opening" | "onbekend")."""
    n = max(1, int(round(np.linalg.norm(b - a) / 100)))
    q = np.linspace(0, 1, n + 1)
    delen = [(a + s * (b - a), a + e * (b - a)) for s, e in zip(q[:-1], q[1:])]
    gat = ndimage.binary_opening(np.pad([open_(*d) for d in delen], 2), np.ones(4))[2:-2]
    vol = np.array([aandeel(*d) >= 0.5 for d in delen])
    vol = ndimage.binary_closing(np.pad(vol, 5, constant_values=True), np.ones(5))[5:-5]
    soort = np.where(gat, "opening", np.where(vol, "wand", "onbekend"))
    uit, i = [], 0
    while i < n:
        j = i
        while j < n and soort[j] == soort[i]:
            j += 1
        uit.append((a + q[i] * (b - a), a + q[j] * (b - a), str(soort[i])))
        i = j
    return uit


def teken_plattegrond(plan, pad, titel):
    """Schrijft pad.pdf (op ware schaal te printen) en pad.png."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: F401
    from matplotlib.figure import Figure
    x0, y0, x1, y1 = plan.vorm.bounds
    ruim = 900                                                 # plaats voor de maatlijnen
    keuzes = [(s, *p) for s in (25, 50, 100, 200) for p in ((297, 210), (210, 297))]
    for schaal, pb, ph in keuzes:
        if (x1 - x0 + 2 * ruim) / schaal < pb - 10 and (y1 - y0 + 2 * ruim) / schaal < ph - 35:
            break
    fig = Figure((pb / 25.4, ph / 25.4))
    ax = fig.add_axes([0, 0, 1, 1])
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2 - 8 * schaal
    ax.set_xlim(mx - pb * schaal / 2, mx + pb * schaal / 2)
    ax.set_ylim(my - ph * schaal / 2, my + ph * schaal / 2)
    ax.set_aspect("equal")
    ax.axis("off")
    a, b, c, d = plan.kader
    from matplotlib.path import Path as Vorm
    from matplotlib.patches import PathPatch
    knip = PathPatch(Vorm(np.array(plan.vorm.exterior.coords)), transform=ax.transData, fc="#fafafa", ec="none")
    ax.add_patch(knip)
    beeld = ax.imshow(np.where(plan.meubels > 0.06, 0.16, 0.0), extent=(a, b, c, d), origin="lower",
                      cmap="Greys", vmin=0, vmax=1, interpolation="nearest", zorder=1)
    beeld.set_clip_path(knip)
    ax.set_xlim(mx - pb * schaal / 2, mx + pb * schaal / 2)
    ax.set_ylim(my - ph * schaal / 2, my + ph * schaal / 2)
    for r in plan.vorm.interiors:
        ax.fill(*np.array(r.coords).T, fc="white", ec="#888", hatch="///", lw=0.5, zorder=2)
    for p, q, stukken in plan.randen:
        for s, e, soort in stukken:
            stijl = {"wand": dict(color="black", lw=3, solid_capstyle="projecting", zorder=4),
                     "opening": dict(color="#1f6fd0", lw=1.5, solid_capstyle="butt", zorder=3),
                     "onbekend": dict(color="black", lw=1.2, ls=(0, (3, 2)), zorder=3)}[soort]
            ax.plot(*np.array([s, e]).T, **stijl)
            if soort == "opening":
                m, l = (s + e) / 2, np.linalg.norm(e - s)
                rl = (e - s) / l
                ax.text(*(m - np.array([rl[1], -rl[0]]) * 4 * schaal), f"{l / 1000:.1f}", color="#1f6fd0",
                        fontsize=7, ha="center", va="center")
        lengte = np.linalg.norm(q - p)
        if lengte < 150:
            continue
        r = (q - p) / lengte
        buiten = np.array([r[1], -r[0]])                       # de omtrek loopt tegen de klok in
        o = buiten * 7 * schaal
        ax.annotate("", p + o, q + o, arrowprops=dict(arrowstyle="<->", lw=0.6, color="#444",
                                                      shrinkA=0, shrinkB=0, mutation_scale=6))
        for k in (p, q):
            ax.plot(*np.array([k + buiten * 2 * schaal, k + buiten * 8.5 * schaal]).T, color="#999", lw=0.4)
        hoek = np.degrees(np.arctan2(r[1], r[0]))
        hoek = (hoek + 90) % 180 - 90 if abs(hoek) != 90 else 90
        ax.text(*((p + q) / 2 + buiten * 10 * schaal), f"{lengte / 1000:.2f}", rotation=hoek, ha="center",
                va="center", fontsize=8 if lengte > 400 else 6, rotation_mode="anchor")
    binnen = plan.vorm.representative_point()
    ax.text(binnen.x, binnen.y, f"{plan.vorm.area / 1e6:.1f} m²", ha="center", va="center", fontsize=13,
            bbox=dict(fc="white", ec="none", alpha=0.8, pad=2), zorder=5)
    onder = my - ph * schaal / 2 + 6 * schaal
    links = mx - pb * schaal / 2 + 8 * schaal
    if plan.hoogte:
        uitleg = t("Maten in meters, plafond {hoogte} m. Schaal 1:{schaal} op A4, printen op 100 %.",
                   hoogte=f"{plan.hoogte / 1000:.2f}", schaal=schaal)
    else:
        uitleg = t("Maten in meters, plafondhoogte niet gemeten. Schaal 1:{schaal} op A4, printen op 100 %.",
                   schaal=schaal)
    ax.text(links, onder + 9 * schaal, titel, fontsize=11, weight="bold")
    ax.text(links, onder + 4 * schaal, uitleg, fontsize=8)
    ax.text(links, onder, t("Blauw: opening. Gestippeld: niet als wand gemeten. Grijs: meubels."), fontsize=8)
    rechts = mx + pb * schaal / 2 - 8 * schaal
    ax.plot([rechts - 1000, rechts], [onder + 2 * schaal] * 2, color="black", lw=2)
    ax.text(rechts - 500, onder + 3.5 * schaal, "1 m", ha="center", fontsize=8)
    fig.savefig(str(pad) + ".pdf")
    fig.savefig(str(pad) + ".png", dpi=150)
