"""Vindt de tafel en het object in een scan zonder markermat."""
import numpy as np
from scipy import ndimage

from volgen import rot


def punten(diepte, K, R, t, stap=6):
    """Dieptekaart naar 3D-punten in de wereld."""
    z = diepte[::stap, ::stap].astype(float)
    v, u = np.nonzero((z > 0) & (z < 1500))
    z = z[v, u]
    P = np.column_stack([(u * stap - K[0, 2]) / K[0, 0] * z, (v * stap - K[1, 2]) / K[1, 1] * z, z])
    return (P - t) @ R


def kijkpunt(poses):
    """Het punt waar alle beelden naar gericht zijn: daar staat het object."""
    A, b = np.zeros((3, 3)), np.zeros(3)
    for R, t in poses:
        M = np.eye(3) - np.outer(R[2], R[2])
        A += M
        b += M @ (-R.T @ t)
    return np.linalg.solve(A, b)


def vind_tafel(P, camera, omhoog=None):
    """Zoekt het vlak waar (bijna) niets onder zit. Geeft (normaal omhoog, punt) of None."""
    rng = np.random.default_rng(0)
    P = P[rng.permutation(len(P))[:20000]]
    if len(P) < 500:
        return None
    beste = (0.08 * len(P), None, None)
    for _ in range(600):
        a, b, c = P[rng.integers(len(P), size=3)]
        if omhoog is None:
            n = np.cross(b - a, c - a)
            if np.linalg.norm(n) < 2000:
                continue
            n /= np.linalg.norm(n)
            if (camera - a) @ n < 0:
                n = -n
        else:
            n = omhoog
        h = (P - a) @ n
        op = np.count_nonzero(np.abs(h) < 5)
        if op > beste[0] and np.mean(h < -15) < 0.05:
            beste = (op, n, a)
    _, n, a = beste
    if n is None:
        return None
    for grens in (8, 5, 5, 4):                                 # vlak precies passend maken
        Q = P[np.abs((P - a) @ n) < grens]
        a = Q.mean(0)
        m = np.linalg.svd(Q - a, full_matrices=False)[2][2]
        n = m if m @ n > 0 else -m
    if omhoog is not None and n @ omhoog < np.cos(np.radians(12)):
        return None
    return n, a


def assen(n, a, midden):
    """Draaiing en verschuiving (S, s) naar een stelsel met de tafel op z = 0."""
    x = np.cross([0, 1, 0] if abs(n[1]) < 0.9 else [1, 0, 0], n)
    x /= np.linalg.norm(x)
    S = np.stack([x, np.cross(n, x), n])
    oorsprong = midden - ((midden - a) @ n) * n
    return S, -S @ oorsprong


def vind_object(P, doos):
    """Omsluitende rechthoek (x0, y0, x1, y1) en hoogte van wat er midden op de tafel staat."""
    r = 0.9 * doos
    Q = P[(P[:, 2] > 8) & (P[:, 2] < 1.3 * doos) & (np.abs(P[:, :2]) < r).all(1)]
    cel = 6.0
    n = int(np.ceil(2 * r / cel))
    H = np.histogram2d(Q[:, 0], Q[:, 1], bins=n, range=[[-r, r]] * 2)[0]
    if H.max() == 0:
        return None
    masker = ndimage.binary_closing(H > max(3, 0.03 * np.percentile(H[H > 0], 90)), iterations=2)
    label, k = ndimage.label(masker, np.ones((3, 3)))
    if k == 0:
        return None
    ij = np.arange(1, k + 1)
    massa = ndimage.sum(H, label, ij)
    m = np.array(ndimage.center_of_mass(H, label, ij)) * cel - r
    i = ij[np.argmax(massa / (1 + (np.linalg.norm(m, axis=1) / 100) ** 2))]
    x, y = np.nonzero(label == i)
    in_obj = label[((Q[:, 0] + r) / cel).astype(int).clip(0, n - 1),
                   ((Q[:, 1] + r) / cel).astype(int).clip(0, n - 1)] == i
    return (x.min() * cel - r, y.min() * cel - r, (x.max() + 1) * cel - r, (y.max() + 1) * cel - r,
            float(np.percentile(Q[in_obj, 2], 99.5)))


def verplaats(poses, S, s):
    """Zet standpunten om naar het nieuwe stelsel (x' = S x + s)."""
    return [(R @ S.T, t - R @ S.T @ s) for R, t in poses]
