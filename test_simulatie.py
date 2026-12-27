#!/usr/bin/env python3
"""Test de hele keten zonder camera: simuleert een scan uit de hand en meet de fout.

Extra nodig: pip install open3d
Links en rechts worden gerenderd met ruis; de diepte komt uit echte stereomatching.
Ook ingebouwd: slordig gelegde vellen en een stereofout van 0,4 pixel.
"""
import argparse
import shutil

import cv2
import numpy as np
import open3d as o3d

from mat import (MEET_B, MEET_H, Mat, PER_VEL, VEL_B, VEL_H, bepaal_pose, detecteer,
                 maak_detector, schaal_uit_maten)
from markermat import teken_vel
from reconstrueer import kalibreer_mat, printschaal, reconstrueer
from scannen import GROEN, Opname, advies, teken

B, H, F, BASIS = 640, 480, 432.0, 75.0        # OAK-D Lite: 73 graden beeldhoek, 75 mm basis
K = np.array([[F, 0, 319.5], [0, F, 239.5], [0, 0, 1]])


def testobject():
    """Trap + zuil + bol, met bekende maten; totaal 220 x 160 x 280 mm."""
    T = o3d.geometry.TriangleMesh
    delen = [T.create_box(220, 160, 60).translate((-110, -80, 0)),
             T.create_box(100, 160, 60).translate((-110, -80, 59)),
             T.create_cylinder(35, 130, 60).translate((-60, 0, 119 + 64)),
             T.create_sphere(45, 40).translate((-60, 0, 235))]
    return [o3d.t.geometry.TriangleMesh.from_legacy(d) for d in delen]


class Wereld:
    def __init__(self, delen, rng):
        self.s = o3d.t.geometry.RaycastingScene()
        for d in delen:
            self.s.add_triangles(d)
        self.mat = Mat()
        self.mat.correctie = np.column_stack([rng.normal(0, 1.2, (6, 2)), rng.normal(0, 0.004, 6)])
        self.vel = [cv2.GaussianBlur(np.array(teken_vel(self.mat, v).resize((1188, 840))), (3, 3), 0)
                    for v in range(6)]
        ruis = rng.normal(0, 1, (64, 64, 64)).astype(np.float32)
        self.ruis = ruis
        self.vloer = cv2.GaussianBlur(rng.uniform(0, 255, (600, 600)).astype(np.float32), (0, 0), 1.5)

    def kleur(self, P, obj, n):
        g = np.full(len(P), 90.0)
        q = P[obj] / 3.0                                       # gespikkeld oppervlak, korrel 3 mm
        g[obj] = 125 + 35 * ndi(self.ruis, q) + 40 * n[obj] @ np.array([0.3, 0.2, 0.6])
        v = ~obj
        g[v] = self.vloer[(P[v, 1] / 5).astype(int) % 600, (P[v, 0] / 5).astype(int) % 600]
        for i in range(6):
            dx, dy, a = self.mat.correctie[i]
            l = P[:, :2] - self.mat.velmidden(i) - (dx, dy)
            c, s = np.cos(a), np.sin(a)
            x, y = c * l[:, 0] + s * l[:, 1], -s * l[:, 0] + c * l[:, 1]
            op = v & (abs(x) < VEL_B / 2) & (abs(y) < VEL_H / 2)
            g[op] = 25 + 0.8 * self.vel[i][((VEL_H / 2 - y[op]) * 4).astype(int),
                                         ((x[op] + VEL_B / 2) * 4).astype(int)]
        return g

    def render(self, R, t, rng, ss=2):
        """Grijsbeeld met ss x ss stralen per pixel."""
        u, v = np.meshgrid((np.arange(B * ss) + 0.5) / ss - 0.5, (np.arange(H * ss) + 0.5) / ss - 0.5)
        r = np.stack([(u - K[0, 2]) / F, (v - K[1, 2]) / F, np.ones_like(u)], -1).reshape(-1, 3) @ R
        c = -R.T @ t
        a = self.s.cast_rays(o3d.core.Tensor(np.hstack([np.broadcast_to(c, r.shape), r]).astype(np.float32)))
        d, n = a["t_hit"].numpy(), a["primitive_normals"].numpy()
        with np.errstate(divide="ignore"):
            tafel = np.where(r[:, 2] < 0, -c[2] / r[:, 2], np.inf)
        obj = d < tafel
        d = np.minimum(np.minimum(d, tafel), 5000)
        g = self.kleur(c + r * d[:, None], obj, n)
        g = cv2.resize(g.reshape(H * ss, B * ss).astype(np.float32), (B, H), interpolation=cv2.INTER_AREA)
        return np.clip(g + rng.normal(0, 2.5, g.shape), 0, 255).astype(np.uint8)


def ndi(ruis, q):
    from scipy.ndimage import map_coordinates
    return map_coordinates(ruis, q.T, order=1, mode="grid-wrap")


def stereo(l, r, bias):
    # bereik van 95 pixels zoals op de camera, dus niets dichterbij dan 34 cm
    m = cv2.StereoSGBM_create(0, 96, 5, 8 * 25, 32 * 25, 1, 0, 10, 100, 2)
    pad = 96
    breed = [cv2.copyMakeBorder(x, 0, 0, pad, 0, cv2.BORDER_CONSTANT) for x in (l, r)]
    d = m.compute(*breed)[:, pad:] / 16.0
    d = np.round(d * 8) / 8                                    # 3 bits subpixel
    z = np.where(d > 1, F * BASIS / np.maximum(d + bias, 1), 0)
    return np.where(z < 65535, z, 0).astype(np.uint16)


def standpunten(n, rng):
    """Drie rondes om het object, met de onregelmatigheid van een hand."""
    for i in range(n):
        ronde = 3 * i / n
        az = 2 * np.pi * ronde
        el = np.radians([25, 45, 65][int(ronde)] + rng.normal(0, 3))
        doel = np.array([0, 0, 90]) + rng.normal(0, 15, 3)
        pos = np.array([0, 0, 90]) + (560 + rng.normal(0, 25)) * np.array(
            [np.cos(az) * np.cos(el), np.sin(az) * np.cos(el), np.sin(el)])
        z = (doel - pos) / np.linalg.norm(doel - pos)
        x = np.cross(z, [0, 0, 1])
        x /= np.linalg.norm(x)
        rol = rng.normal(0, 0.08)
        R = np.stack([x, np.cross(z, x), z])
        R = np.array([[np.cos(rol), np.sin(rol), 0], [-np.sin(rol), np.cos(rol), 0], [0, 0, 1]]) @ R
        yield R, -R @ pos


def test_printschaal():
    """Een verkleinde mat moet herkend worden, gewone kieren tussen de vellen niet."""
    mat = Mat()
    midden = np.array([mat.velmidden(v) for v in range(6)])
    mat.correctie[:, :2] = midden * (1 / 0.92 - 1) + np.random.default_rng(0).normal(0, 1, (6, 2))
    assert abs(printschaal(mat) - 0.92) < 0.006
    for kier in (0, 2, 5, 15):
        mat.correctie[:, :2] = midden / (VEL_B, VEL_H) * kier
        assert printschaal(mat) == 1


def test_kalibratie():
    """Met nagemeten maten moet de camerapositie kloppen, ook als breedte en hoogte verschillen."""
    s = schaal_uit_maten(MEET_B * 0.95, MEET_H * 0.965)
    echt, gekal, ids = Mat(schaal=s), Mat(schaal=s), np.arange(6 * PER_VEL)
    echt.correctie[1:, :2] = np.random.default_rng(0).normal(0, 1, (5, 2))
    ware = list(standpunten(40, np.random.default_rng(2)))

    def meet(R, t):
        P = np.stack([echt.hoeken(i) for i in ids]) @ R.T + t
        return ((P @ K.T)[..., :2] / P[..., 2:]).astype(np.float32)

    beelden = [meet(R, t) for R, t in ware]
    kalibreer_mat([bepaal_pose(ids, h, K, gekal) for h in beelden], K, gekal)
    poses = [bepaal_pose(ids, h, K, gekal) for h in beelden]
    # onderlinge afstanden, want welk vel vastligt is vrij
    a = np.array([p.camera for p in poses])
    b = np.array([-R.T @ t for R, t in ware])
    verschil = np.linalg.norm(a - a[0], axis=1) - np.linalg.norm(b - b[0], axis=1)
    assert np.abs(verschil).max() < 0.5, verschil
    for fout in ((25.8, 15), (258, 140), (float("nan"), 150)):
        try:
            schaal_uit_maten(*fout)
        except ValueError:
            continue
        raise AssertionError(fout)


def main():
    test_printschaal()
    test_kalibratie()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--beelden", type=int, default=150)
    ap.add_argument("--voxel", type=float, default=2.0)
    ap.add_argument("--map", default="simulatie")
    a = ap.parse_args()
    rng = np.random.default_rng(1)
    delen = testobject()
    w, mat, det = Wereld(delen, rng), Mat(), maak_detector()
    opname, posfout = Opname(a.map, mat), []
    for i, (R, t) in enumerate(standpunten(a.beelden, rng)):
        l, r = w.render(R, t, rng), w.render(R, t - (BASIS, 0, 0), rng)
        d = stereo(l, r, 0.4)
        pose = bepaal_pose(*detecteer(det, l, mat), K, mat)
        tekst, kleur = advies(pose, 0, False)
        if kleur == GROEN:
            opname.voeg_toe(l, d, K, pose)
            posfout.append(np.linalg.norm(pose.camera + R.T @ t))
        if i == a.beelden // 2:
            cv2.imwrite(a.map + "_scherm.png", teken(l, d, K, pose, opname, tekst, kleur, True, 300))
    print(f"Simulatie: {len(opname.poses)} van {a.beelden} beelden bewaard, "
          f"camerapositie voor kalibratie {np.median(posfout):.1f} mm ernaast")
    p, vlak, gevonden = reconstrueer(a.map, a.map + ".stl", a.voxel)

    vergelijk(p, vlak, delen)


def vergelijk(p, vlak, delen):
    """Vergelijkt de scan met de echte vorm, na fijn uitlijnen (de oorsprong ligt niet vast)."""
    echt = o3d.geometry.TriangleMesh()
    for deel in delen:
        echt += deel.to_legacy()
    wolk = echt.sample_points_uniformly(200000)
    scan = o3d.geometry.TriangleMesh(o3d.utility.Vector3dVector(p), o3d.utility.Vector3iVector(vlak))
    q = scan.sample_points_uniformly(100000)
    wolk.estimate_normals()
    icp = o3d.pipelines.registration.registration_icp(
        q, wolk, 10, np.eye(4), o3d.pipelines.registration.TransformationEstimationPointToPlane())
    q.transform(icp.transformation)
    s = o3d.t.geometry.RaycastingScene()
    for deel in delen:
        s.add_triangles(deel)
    e = s.compute_distance(o3d.core.Tensor(np.asarray(q.points).astype(np.float32))).numpy()
    scan.transform(icp.transformation)
    maat = scan.get_max_bound() - scan.get_min_bound()
    print(f"Fout scan t.o.v. echt object: mediaan {np.median(e):.2f} mm, "
          f"90 % binnen {np.percentile(e, 90):.2f} mm, maximaal {e.max():.1f} mm")
    print("Maten:", maat.round(1), "echt: [220 160 280]")
    print("Waterdicht volgens Open3D:", scan.is_watertight())
    assert np.median(e) < 1.5 and np.percentile(e, 90) < 4 and np.abs(maat - (220, 160, 280)).max() < 6
    print("GESLAAGD")


if __name__ == "__main__":
    main()
