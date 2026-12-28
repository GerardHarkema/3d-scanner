#!/usr/bin/env python3
"""Test het scannen op een draaiplateau zonder camera, en meet de fout.

Extra nodig: pip install open3d
De camera staat stil en een huisje draait rond, voor een drukke achtergrond die niet meedraait.
Ook ingebouwd: de mat is op 92 % geprint, niet precies op de draaias geplakt en de naad is slordig.
Met --hoog wordt scannen op hoge resolutie getest: beelden van 12 megapixel met lensvervorming, een
verkeerd opgegeven brandpuntsafstand, en ribbels van 1 mm hoog op het huisje. Dat duurt langer.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
import open3d as o3d

import hoog
import meerbeeld
from mat import PLATO, Plato, VEL_B, VEL_H, bepaal_pose, detecteer, maak_detector
from markermat import teken_helft
from reconstrueer import reconstrueer
from scannen import GROEN, Opname, advies_plato
from test_simulatie import ndi

B, H, F = 640, 480, 481.0
K = np.array([[F, 0, 319.5], [0, F, 239.5], [0, 0, 1]])
SCHAAL = 0.92, 0.915
AS = np.array([2.0, -1.5, 0])                 # de draaias ligt naast het midden van de mat
MAAT = np.array([100.0, 70.0, 90.0])
RIBBELS = False
VERVORMING = np.zeros(14)
AFSTAND = 410


def huisje():
    """Muren van 60 mm hoog met een zadeldak tot 90 mm."""
    x, y, z = MAAT / (2, 2, 1)
    p = [(a, b, c) for a in (-x, x) for b, c in ((-y, 0), (y, 0), (y, 60), (0, z), (-y, 60))]
    v = [(0, 1, 2), (0, 2, 4), (4, 2, 3), (5, 7, 6), (5, 9, 7), (9, 8, 7)]
    for i in range(5):
        j = (i + 1) % 5
        v += [(i, i + 5, j), (j, i + 5, j + 5)]
    huis = o3d.geometry.TriangleMesh(o3d.utility.Vector3dVector(p), o3d.utility.Vector3iVector(v))
    if RIBBELS:                                               # 2 mm breed en 1 mm hoog, om de 8 mm
        for i in range(8):
            for kant in (-y - 1, y - 1):
                r = o3d.geometry.TriangleMesh.create_box(2, 2, 40)
                huis += r.translate((-30 + 8 * i, kant, 10))
    return huis


class Wereld:
    def __init__(self, rng):
        self.s = o3d.t.geometry.RaycastingScene()
        self.s.add_triangles(o3d.t.geometry.TriangleMesh.from_legacy(huisje()))
        self.ruis = rng.normal(0, 1, (64, 64, 64)).astype(np.float32)
        self.straal = None
        self.mat = Plato(schaal=SCHAAL)
        self.mat.correctie[1] = 0.6, -0.8, 0.004
        self.vel = [cv2.GaussianBlur(np.array(teken_helft(self.mat, v).resize((1188, 840))), (3, 3), 0)
                    for v in range(2)]

    def render(self, R, t, hoek, rng, ss=2):
        """Beeld en ware diepte. R, t: mat -> camera. hoek: stand van het plateau."""
        if self.straal is None:
            u, v = np.meshgrid((np.arange(B * ss) + 0.5) / ss - 0.5, (np.arange(H * ss) + 0.5) / ss - 0.5)
            q = cv2.undistortPoints(np.stack([u, v], -1).reshape(-1, 1, 2), K, VERVORMING)[:, 0]
            self.straal = np.column_stack([q, np.ones(len(q))])
        r = self.straal @ R
        c = -R.T @ t
        a = self.s.cast_rays(o3d.core.Tensor(np.hstack([np.broadcast_to(c, r.shape), r]).astype(np.float32)))
        d, n = a["t_hit"].numpy().astype(float), a["primitive_normals"].numpy()
        obj = np.isfinite(d)
        with np.errstate(divide="ignore"):
            schijf = np.where(r[:, 2] < 0, -c[2] / r[:, 2], np.inf)
            tafel = np.where(r[:, 2] < 0, (-25 - c[2]) / r[:, 2], np.inf)
        P = c + r * np.minimum(schijf, 5000)[:, None]
        op = ~obj & np.isfinite(schijf) & (np.hypot(P[:, 0], P[:, 1]) < PLATO / 2)
        # achtergrond: tafel, en een muur op 60 cm achter het plateau, allebei met patroon
        muur = (600 + np.linalg.norm(c[:2] - AS[:2])) / np.maximum(
            r[:, :2] @ (AS[:2] - c[:2]) / np.linalg.norm(c[:2] - AS[:2]), 1e-6)
        d = np.where(obj, d, np.where(op, schijf, np.minimum(np.minimum(tafel, muur), 3000)))
        P = c + r * d[:, None]
        g = np.empty(len(P))
        licht = draai(hoek).T @ np.array([0.3, 0.2, 0.6])      # de lamp draait niet mee
        g[obj] = 115 + 35 * ndi(self.ruis, P[obj] / 2.5) + 45 * np.abs(n[obj]) @ np.abs(licht)
        achter = ~obj & ~op
        g[achter] = 120 + 45 * ndi(self.ruis, ((P[achter] - AS) @ draai(hoek).T) / 7)
        if RIBBELS:                                            # fijne tekening die pas op hoge resolutie te zien is
            g[obj] += 25 * ndi(self.ruis, P[obj] / 0.6)
        for i in range(2):
            dx, dy, s = self.mat.correctie[i]
            s += self.mat.velhoek(i)
            l = P[:, :2] - (dx, dy)
            x, y = np.cos(s) * l[:, 0] + np.sin(s) * l[:, 1], -np.sin(s) * l[:, 0] + np.cos(s) * l[:, 1]
            x, y = x / SCHAAL[0], y / SCHAAL[1]
            deel = op & (y >= 0) if i == 0 else op & (y > 0)
            g[deel] = 25 + 0.8 * self.vel[i][((VEL_H - 45 - y[deel]) * 4).astype(int),
                                            ((VEL_B / 2 + x[deel]) * 4).astype(int)]
        g = cv2.resize(g.reshape(H * ss, B * ss).astype(np.float32), (B, H), interpolation=cv2.INTER_AREA)
        z = d.reshape(H * ss, B * ss)[::ss, ::ss]
        return np.clip(g + rng.normal(0, 2.5, g.shape), 0, 255).astype(np.uint8), \
            np.clip(z + rng.normal(0, 2, z.shape), 0, 65535).astype(np.uint16)


def draai(a):
    return np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])


def standen(n, rng):
    """Drie rondes met de camera stil op een andere hoogte; het plateau draait."""
    for i in range(n):
        ronde = 3 * i // n
        el = np.radians([24, 45, 66][ronde])
        pos = np.array([AFSTAND * np.cos(el), 0, 35 + AFSTAND * np.sin(el)])
        z = np.array([0, 0, 25]) - pos
        z /= np.linalg.norm(z)
        x = np.cross(z, [0, 0, 1])
        x /= np.linalg.norm(x)
        R = np.stack([x, np.cross(z, x), z])                  # wereld -> camera
        a = 2 * np.pi * 3 * i / n + rng.normal(0, 0.02)
        yield R @ draai(a), -R @ pos - R @ draai(a) @ AS, a


def test_markers():
    """Alle markers moeten passen: niet over de naad, niet over de rand en niet over elkaar."""
    m = Plato()
    h = [m.hoeken(i)[:, :2] for i in range(2 * m.per_vel)]
    assert max(np.linalg.norm(q, axis=1).max() for q in h) < PLATO / 2 - 2
    assert min(np.abs(q[:, 1]).min() for q in h) > 4
    blad = np.zeros((1100, 1100), np.uint8)
    for q in h:
        een = np.zeros_like(blad)
        cv2.fillConvexPoly(een, np.round(q * 4 + 550).astype(int), 1)
        blad += een
    assert blad.max() == 1


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--beelden", type=int, default=108)
    ap.add_argument("--voxel", type=float, default=1.0)
    ap.add_argument("--map", default="simulatie_plato")
    ap.add_argument("--hergebruik", action="store_true", help="gebruik de beelden van de vorige keer")
    ap.add_argument("--zonder-filter", action="store_true", help="laat de stilstaande achtergrond meetellen")
    ap.add_argument("--hoog", action="store_true", help="test scannen op hoge resolutie")
    a = ap.parse_args()
    test_markers()
    if a.hoog:
        zet_hoog()
    if a.zonder_filter:
        meerbeeld.stilstaand = lambda *_: None
    if not a.hergebruik:
        neem_hoog_op(a) if a.hoog else neem_op(a)
    p, vlak, _ = reconstrueer(a.map, a.map + ".stl", None if a.hoog else a.voxel)
    vergelijk(p, vlak)


def zet_hoog():
    """Maten van de kleurencamera van een OAK-D."""
    global B, H, F, K, RIBBELS, VERVORMING, AFSTAND
    B, H, F = 4056, 3040, 2950.0
    K = np.array([[F, 0, 2050], [0, F, 1500], [0, 0, 1]])
    RIBBELS, AFSTAND = True, 330
    VERVORMING = np.zeros(14)
    VERVORMING[:5] = 0.03, -0.06, 0.0005, -0.0004, 0.02


class NepCamera:
    vervorming = np.zeros(14)

    def scherpstelling_klaar(self):
        return True

    def zet_scherpstelling_vast(self):
        pass


def neem_hoog_op(a):
    """Elke stand komt twee keer voorbij, want de app legt pas vast als het plateau stilstaat."""
    w, s = Wereld(np.random.default_rng(1)), hoog.Sessie(a.map, NepCamera(), SCHAAL)
    s.start()
    fout = K * [[0.975], [0.975], [1]] + [[0, 0, -20], [0, 0, 15], [0, 0, 0]]       # scherpgesteld op een andere afstand
    s.cam.vervorming = VERVORMING * 0.8
    alle = list(standen(a.beelden, np.random.default_rng(2)))

    def maak(q):
        g = w.render(*q[1], np.random.default_rng(q[0]), 1)[0]
        return cv2.GaussianBlur(g, (0, 0), 1.0)
    with ThreadPoolExecutor(3) as pool:
        for n, g in enumerate(pool.map(maak, enumerate(alle))):
            eerst = s.beeld(g, None, fout)[1]
            tekst = s.beeld(g, None, fout)[1]
            assert s.aantal >= n + 1 - 0.05 * a.beelden, f"{n}: {eerst} / {tekst}"
            assert "even stil" in eerst or "Vastgelegd" in eerst or "compleet" in eerst, eerst
            print(f"\rNabootsen {n + 1}/{len(alle)}", end="", flush=True)
    print(f"\nSimulatie: {s.aantal} van {a.beelden} beelden bewaard, laatste advies: {tekst}")


def neem_op(a):
    w, mat = Wereld(np.random.default_rng(1)), Plato(schaal=SCHAAL)
    det, opname = maak_detector(mat), Opname(a.map, mat)
    alle = list(standen(a.beelden, np.random.default_rng(2)))
    with ThreadPoolExecutor(3) as pool:
        beelden = pool.map(lambda q: w.render(*q[1], np.random.default_rng(q[0])), enumerate(alle))
        posfout, aantal = [], []
        for (R, t, _), (g, d) in zip(alle, beelden):
            pose = bepaal_pose(*detecteer(det, g, mat), K, mat)
            if advies_plato(pose, 0, opname, True)[1] == GROEN and opname.voeg_toe(g, d, K, pose):
                posfout.append(np.linalg.norm(pose.camera + R.T @ t))
                aantal.append(len(pose.ids))
    print(f"Simulatie: {len(opname.poses)} van {a.beelden} beelden bewaard, {np.mean(aantal):.0f} markers per beeld "
          f"(minimaal {min(aantal)}), camerapositie {np.median(posfout):.1f} mm ernaast")
    assert len(opname.poses) > 0.95 * a.beelden


def vergelijk(p, vlak):
    echt = huisje()
    wolk = echt.sample_points_uniformly(100000)
    wolk.estimate_normals()
    scan = o3d.geometry.TriangleMesh(o3d.utility.Vector3dVector(p), o3d.utility.Vector3iVector(vlak))
    q = scan.sample_points_uniformly(50000)
    q.transform(o3d.pipelines.registration.registration_icp(
        q, wolk, 8, np.eye(4), o3d.pipelines.registration.TransformationEstimationPointToPlane()).transformation)
    s = o3d.t.geometry.RaycastingScene()
    s.add_triangles(o3d.t.geometry.TriangleMesh.from_legacy(echt))
    e = s.compute_distance(o3d.core.Tensor(np.asarray(q.points).astype(np.float32))).numpy()
    maat = np.ptp(np.asarray(q.points), axis=0)
    print(f"Fout scan t.o.v. echt object: mediaan {np.median(e):.2f} mm, 90 % binnen {np.percentile(e, 90):.2f} mm, "
          f"maximaal {e.max():.1f} mm")
    print("Maten:", maat.round(1), "echt:", MAAT)
    grens = (0.15, 0.5, 2.5) if RIBBELS else (0.8, 2, 4)          # de ribbels steken 1 mm uit
    assert np.median(e) < grens[0] and np.percentile(e, 90) < grens[1] and np.abs(maat - MAAT).max() < grens[2]
    print("GESLAAGD")


if __name__ == "__main__":
    main()
