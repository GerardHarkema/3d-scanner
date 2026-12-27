"""Diepte uit meerdere standpunten.

De twee lenzen van de camera staan maar 75 mm uit elkaar. Op 70 cm afstand scheelt een halve pixel
dan al bijna een centimeter. Tijdens een scan beweegt de camera veel verder, en door de mat is
precies bekend hoe. Hier wordt elk beeld daarom vergeleken met beelden die 5 tot 20 graden verderop
zijn gemaakt. Dat geeft op hetzelfde object een veel scherpere vorm.
"""
import os
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
from scipy import ndimage

MAX_BEELDEN = 150            # zoveel beelden krijgen een eigen dieptekaart
HOEK = 5, 20                 # hoek (graden) tussen twee vergeleken beelden
VENSTER = 7                  # vergeleken vlakje in pixels
STAP = 0.6                   # verschil tussen twee geteste dieptes in pixels
BODEM = -8.0                 # laagst geteste hoogte (mm), zodat de mat zelf ook past
MAX_CEL = 8e6                # pixels x dieptes; grotere uitsneden worden verkleind


def geleidelijk(C, p1=0.05, p2=0.6):
    """Semi-global matching: zoekt per pixel de beste diepte die ook bij de buren past.

    C[rij, kolom, diepte] zijn de kosten per diepte. Sprongen kosten p1 (1 stap) of p2 (meer).
    """
    h, b, _ = C.shape

    def langs(V):
        L = np.empty_like(V)
        L[0] = V[0]
        for i in range(1, len(V)):
            vorig = L[i - 1]
            laag = vorig.min(1, keepdims=True)
            m = np.minimum(vorig, laag + p2)
            m[:, 1:] = np.minimum(m[:, 1:], vorig[:, :-1] + p1)
            m[:, :-1] = np.minimum(m[:, :-1], vorig[:, 1:] + p1)
            L[i] = V[i] + m - laag
        return L

    S = np.zeros_like(C)
    for V, T in ((C, S), (C.transpose(1, 0, 2), S.transpose(1, 0, 2))):
        T += langs(V)
        T[::-1] += langs(V[::-1])
    kolom, rij = np.arange(b)[None], np.arange(h)[:, None]
    for s in (1, -1):                                         # de twee schuine richtingen
        V = np.take_along_axis(C, ((kolom + s * rij) % b)[..., None], 1)
        L = langs(V) + langs(V[::-1])[::-1]
        S += np.take_along_axis(L, ((kolom - s * rij) % b)[..., None], 1)
    return S


def kies_buren(i, poses, hoogte, aantal=4):
    """Beelden uit een iets andere richting, liefst naar verschillende kanten."""
    doel = np.array([0, 0, hoogte])
    c = poses[i].camera - doel
    kandidaten = []
    for j, p in enumerate(poses):
        e = p.camera - doel
        lc, le = np.linalg.norm(c), np.linalg.norm(e)
        hoek = np.degrees(np.arccos(np.clip(c @ e / lc / le, -1, 1)))
        if j != i and HOEK[0] < hoek < HOEK[1]:
            kandidaten.append((abs(hoek - 11) + 20 * abs(np.log(le / lc)) + 4 * p.fout, j,
                               (e - c) / np.linalg.norm(e - c)))
    gekozen = []
    for _, j, v in sorted(kandidaten, key=lambda k: k[0]):
        if all(v @ w < 0.85 for _, w in gekozen):
            gekozen.append((j, v))
        if len(gekozen) == aantal:
            break
    return [j for j, _ in gekozen]


def dieptekaart(grijs, pose, buren, K, doos):
    """Dieptekaart van één beeld binnen de doos (x0, y0, x1, y1, hoogte), of None.

    buren: [(grijsbeeld, pose)]. Onzekere pixels zijn NaN.
    """
    hoog, breed = grijs.shape
    x0, y0, x1, y1, top = doos
    X = np.array([[x, y, z] for x in (x0, x1) for y in (y0, y1) for z in (BODEM, top)])
    X = X @ pose.R.T + pose.t
    dichtbij, ver = max(X[:, 2].min(), 150.0), X[:, 2].max()
    if ver < dichtbij * 1.02:
        return None
    if X[:, 2].min() > 100:
        uv = X @ K.T
        uv = uv[:, :2] / uv[:, 2:]
        u0, v0 = np.maximum(np.floor(uv.min(0)).astype(int) - 4, 0)
        u1, v1 = np.minimum(np.ceil(uv.max(0)).astype(int) + 5, (breed, hoog))
    else:
        u0, v0, u1, v1 = 0, 0, breed, hoog
    if u1 - u0 < 40 or v1 - v0 < 40:
        return None

    verband = [(g, q.R @ pose.R.T, q.t - q.R @ pose.R.T @ pose.t) for g, q in buren]
    basis = np.median([np.linalg.norm(t) for _, _, t in verband])
    n = int(np.clip(K[0, 0] * basis * (1 / dichtbij - 1 / ver) / STAP, 24, 160))
    omgekeerd = np.linspace(1 / ver, 1 / dichtbij, n)
    s = min(1.0, np.sqrt(MAX_CEL / ((u1 - u0) * (v1 - v0) * n)))
    b, h = int((u1 - u0) * s), int((v1 - v0) * s)
    # van pixel in de uitsnede naar richting in de camera
    naar_beeld = np.array([[1 / s, 0, u0 + 0.5 / s - 0.5], [0, 1 / s, v0 + 0.5 / s - 0.5], [0, 0, 1]])
    basisbeeld = cv2.warpAffine(grijs, naar_beeld[:2], (b, h),
                                flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR).astype(np.float32)
    straal = np.linalg.inv(K) @ naar_beeld

    def vaag(q):
        return cv2.boxFilter(q, -1, (VENSTER, VENSTER), borderType=cv2.BORDER_REFLECT)

    m1 = vaag(basisbeeld)
    s1 = vaag(basisbeeld * basisbeeld) - m1 * m1
    C = np.empty((len(verband), n, h, b), np.float32)
    for j, (g, R, t) in enumerate(verband):
        for i, w in enumerate(omgekeerd):
            H = K @ (R + np.outer(t, (0, 0, w))) @ straal
            q = cv2.warpPerspective(g, H, (b, h),
                                    flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR).astype(np.float32)
            m2 = vaag(q)
            s2 = vaag(q * q) - m2 * m2
            gelijk = (vaag(basisbeeld * q) - m1 * m2) / np.sqrt((s1 + 4) * (s2 + 4))
            gelijk[q == 0] = 0
            C[j, i] = 1 - gelijk
    if len(verband) > 2:                                      # het object kan een buur bedekken
        C = np.sort(C, 0)[:2]
    C = np.minimum(C.mean(0), 1).transpose(1, 2, 0).copy()

    S = geleidelijk(C)
    beste = S.argmin(2)
    rij, kolom = np.indices(beste.shape)
    k = np.clip(beste, 1, n - 2)
    links, midden, rechts = (S[rij, kolom, k + d] for d in (-1, 0, 1))
    fijn = np.clip((links - rechts) / (2 * np.maximum(links + rechts - 2 * midden, 1e-6)), -0.5, 0.5)
    z = 1 / (omgekeerd[0] + (k + fijn) * (omgekeerd[1] - omgekeerd[0]))
    z[(C[rij, kolom, beste] > 0.9) | (beste != k)] = np.nan
    uit = np.full(grijs.shape, np.nan, np.float32)
    if s == 1:
        uit[v0:v1, u0:u1] = z
    else:
        uit[v0:v1, u0:u1] = cv2.resize(z.astype(np.float32), (u1 - u0, v1 - v0),
                                       interpolation=cv2.INTER_NEAREST)
    return uit


def stilstaand(i, grijs, poses):
    """Pixels die niet meedraaien met het draaiplateau: de achtergrond. None als dat niet te zien is.

    Op de draaias beweegt niets in beeld. De stilstaande achtergrond lijkt daar dus precies op een
    oppervlak boven het object. In beelden met het plateau ver doorgedraaid is alleen de achtergrond
    nog gelijk. Is de camera tussendoor bewogen, dan is er niets gelijk en valt er ook niets af.
    """
    p, ver = poses[i], []
    for j, q in enumerate(poses):
        if p.R[:, 2] @ q.R[:, 2] > np.cos(np.radians(3)) and np.linalg.norm(p.t - q.t) < 15:
            hoek = np.degrees(np.arccos(np.clip((np.trace(p.R @ q.R.T) - 1) / 2, -1, 1)))
            if hoek > 60:
                ver.append(j)
    if len(ver) < 3:
        return None
    ver = [ver[k] for k in np.linspace(0, len(ver) - 1, min(5, len(ver))).astype(int)]

    def vaag(q):
        return cv2.boxFilter(q, -1, (VENSTER, VENSTER), borderType=cv2.BORDER_REFLECT)
    a = grijs[i].astype(np.float32)
    m1 = vaag(a)
    s1 = vaag(a * a) - m1 * m1
    telling = np.zeros(a.shape, int)
    for j in ver:
        b = grijs[j].astype(np.float32)
        m2 = vaag(b)
        s2 = vaag(b * b) - m2 * m2
        telling += (vaag(a * b) - m1 * m2) / np.sqrt((s1 + 4) * (s2 + 4)) > 0.8
    return telling > len(ver) / 2


def naar_mat(z, pose, K):
    """Alle geldige pixels van een dieptekaart als punten op de mat, plus hun pixelplaats."""
    v, u = np.nonzero(np.isfinite(z))
    q = z[v, u]
    X = np.column_stack([(u - K[0, 2]) / K[0, 0] * q, (v - K[1, 2]) / K[1, 1] * q, q])
    return (X - pose.t) @ pose.R, v, u


def bevestigd(i, kaarten, poses, K, buren, tolerantie=0.006, nodig=2):
    """Bewaart alleen diepte die ook in minstens twee andere dieptekaarten terugkomt."""
    X, v, u = naar_mat(kaarten[i], poses[i], K)
    telling = np.zeros(len(X), int)
    hoog, breed = kaarten[i].shape
    for j in buren:
        Y = X @ poses[j].R.T + poses[j].t
        diep = np.maximum(Y[:, 2], 1)
        a = np.rint(K[0, 0] * Y[:, 0] / diep + K[0, 2]).astype(int)
        b = np.rint(K[1, 1] * Y[:, 1] / diep + K[1, 2]).astype(int)
        ok = (Y[:, 2] > 1) & (a >= 0) & (a < breed) & (b >= 0) & (b < hoog)
        ander = np.full(len(X), np.nan)
        ander[ok] = kaarten[j][b[ok], a[ok]]
        telling += np.abs(ander - Y[:, 2]) < tolerantie * Y[:, 2]
    uit = np.full_like(kaarten[i], np.nan)
    goed = telling >= nodig
    uit[v[goed], u[goed]] = kaarten[i][v[goed], u[goed]]
    return uit


def dieptekaarten(grijs, poses, K, doos, maximaal=MAX_BEELDEN, melding="Vorm berekenen", draait=False):
    """Geeft (dieptekaarten, poses) voor een gelijkmatige keuze uit de beelden.

    draait: het object draaide op een plateau, dus de stilstaande achtergrond telt niet mee.
    """
    keuze = np.unique(np.linspace(0, len(poses) - 1, min(len(poses), maximaal)).astype(int))
    werk = []
    for i in keuze:
        buren = kies_buren(i, poses, doos[4] / 3)
        if len(buren) >= 2:
            werk.append((i, buren))
    kaarten, gekozen = [], []

    def maak(i, buren):
        z = dieptekaart(grijs[i], poses[i], [(grijs[j], poses[j]) for j in buren], K, doos)
        stil = stilstaand(i, grijs, poses) if draait and z is not None else None
        if stil is not None:
            z[stil] = np.nan
        return z

    with ThreadPoolExecutor(min(6, os.cpu_count() or 1)) as pool:
        taken = pool.map(lambda w: maak(*w), werk)
        for n, ((i, _), z) in enumerate(zip(werk, taken)):
            print(f"\r{melding} {n + 1}/{len(werk)}", end="", flush=True)
            if z is not None:
                kaarten.append(z)
                gekozen.append(poses[i])
        print()
        if len(kaarten) < 3:
            return [], []
        plek = np.array([p.camera for p in gekozen])
        naast = [np.argsort(np.linalg.norm(plek - c, axis=1))[1:9] for c in plek]
        schoon = list(pool.map(lambda i: bevestigd(i, kaarten, gekozen, K, naast[i]),
                               range(len(kaarten))))
    return schoon, gekozen


def zoek_object(kaarten, poses, K, doos, vanaf, minimaal, cel=5.0):
    """Omhullende (x0, y0, x1, y1, hoogte) van wat er in het scanvolume op de mat staat, of None."""
    m, h = int(np.ceil(doos / cel)), int(np.ceil(doos / cel))
    telling = np.zeros((m, m, h), int)
    for z, p in zip(kaarten, poses):
        X = naar_mat(z, p, K)[0]
        X = X[(np.abs(X[:, :2]) < doos / 2).all(1) & (X[:, 2] > vanaf) & (X[:, 2] < doos)]
        c = np.unique(((X + (doos / 2, doos / 2, 0)) / cel).astype(int), axis=0)
        c = np.minimum(c, (m - 1, m - 1, h - 1))
        telling[tuple(c.T)] += 1
    vlek, n = ndimage.label(telling >= minimaal, np.ones((3, 3, 3)))
    if n == 0:
        return None
    grootte = np.bincount(vlek.ravel())
    grootte[0] = 0
    if grootte.max() < 20:
        return None
    a = np.argwhere(vlek == np.argmax(grootte))
    laag, hoog = a.min(0) * cel, (a.max(0) + 1) * cel
    return laag[0] - doos / 2, laag[1] - doos / 2, hoog[0] - doos / 2, hoog[1] - doos / 2, hoog[2]
