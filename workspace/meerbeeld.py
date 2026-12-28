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
HOEK = 5, 20, 32             # hoek (graden) tussen twee vergeleken beelden: kleinst, grootst, noodgeval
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


def kies_buren(i, poses, hoogte, aantal=4, ver=HOEK[1]):
    """Beelden uit een iets andere richting, liefst naar verschillende kanten."""
    doel = np.array([0, 0, hoogte])
    c = poses[i].camera - doel
    kandidaten = []
    for j, p in enumerate(poses):
        e = p.camera - doel
        lc, le = np.linalg.norm(c), np.linalg.norm(e)
        hoek = np.degrees(np.arccos(np.clip(c @ e / lc / le, -1, 1)))
        if j != i and HOEK[0] < hoek < ver:
            kandidaten.append((abs(hoek - 11) + 20 * abs(np.log(le / lc)) + 4 * p.fout, j,
                               (e - c) / np.linalg.norm(e - c)))
    gekozen = []
    for _, j, v in sorted(kandidaten, key=lambda k: k[0]):
        if all(v @ w < 0.85 for _, w in gekozen):
            gekozen.append((j, v))
        if len(gekozen) == aantal:
            break
    if len(gekozen) < 2 and ver < HOEK[2]:                     # te grote stappen gemaakt: neem ze wat verder weg
        return kies_buren(i, poses, hoogte, aantal, HOEK[2])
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


def verfijn(grijs, poses, K, kaarten, gekozen, band=3.0, stap=0.5, venster=9):
    """Maakt grove dieptekaarten nauwkeuriger op grotere beelden.

    grijs, poses en K horen bij de grote beelden; kaarten bij de (kleinere) beelden van gekozen. Rond
    de bekende diepte worden per pixel alleen verschuivingen tot band pixels getest. De vergeleken
    vlakjes volgen daarbij de grove vorm, dus ook schuine vlakken passen goed op elkaar.
    """
    hoog, breed = grijs[0].shape
    v, u = np.indices((hoog, breed), np.float32)
    straal = np.stack([(u - K[0, 2]) / K[0, 0], (v - K[1, 2]) / K[1, 1], np.ones_like(u)], -1).astype(np.float32)
    n = 2 * int(round(band / stap)) + 1

    def vaag(q):
        return cv2.boxFilter(q, -1, (venster, venster), borderType=cv2.BORDER_REFLECT)

    def een(w):
        pose, z = w
        gat = ~np.isfinite(z)
        if gat.mean() > 0.999:
            return np.full((hoog, breed), np.nan, np.float32)
        # gaten krijgen de diepte van de dichtstbijzijnde pixel; ver van een meting blijven ze leeg
        ver, (a, b) = ndimage.distance_transform_edt(gat, return_indices=True)
        grof = cv2.resize(cv2.GaussianBlur(z[a, b].astype(np.float32), (0, 0), 0.7), (breed, hoog),
                          interpolation=cv2.INTER_LINEAR)
        mag = cv2.resize((ver <= 2).astype(np.uint8), (breed, hoog), interpolation=cv2.INTER_NEAREST) > 0
        rij, kolom = np.nonzero(mag)
        r0, r1 = max(rij.min() - venster, 0), rij.max() + venster + 1
        k0, k1 = max(kolom.min() - venster, 0), kolom.max() + venster + 1
        d, mag, g = grof[r0:r1, k0:k1], mag[r0:r1, k0:k1], grijs_van(pose)[r0:r1, k0:k1].astype(np.float32)
        i = nummer(pose)
        verband = [(grijs[j], poses[j].R @ pose.R.T, poses[j].t - poses[j].R @ pose.R.T @ pose.t)
                   for j in kies_buren(i, poses, 20.0)]
        if len(verband) < 2:
            return np.full((hoog, breed), np.nan, np.float32)
        basis = np.median([np.linalg.norm(t) for _, _, t in verband])
        w0, dw = 1 / d, np.float32(stap / (K[0, 0] * basis))               # stap in 1/diepte
        m1 = vaag(g)
        s1 = vaag(g * g) - m1 * m1
        C = np.empty((n, *d.shape), np.float32)
        lijnen = []
        for q, R, t in verband:
            P = straal[r0:r1, k0:k1] @ (K @ R).T.astype(np.float32)
            lijnen.append((q, P, (K @ t).astype(np.float32)))
        for k in range(n):
            w = w0 + (k - n // 2) * dw
            per_buur = []
            for q, P, t in lijnen:
                diep = P[..., 2] + w * t[2]
                h = cv2.remap(q, (P[..., 0] + w * t[0]) / diep, (P[..., 1] + w * t[1]) / diep,
                              cv2.INTER_LINEAR).astype(np.float32)
                m2 = vaag(h)
                c = 1 - (vaag(g * h) - m1 * m2) / np.sqrt((s1 + 4) * (vaag(h * h) - m2 * m2 + 4))
                c[h == 0] = 1
                per_buur.append(c)
            if len(per_buur) > 2:                              # het object kan een buur bedekken
                per_buur = np.sort(per_buur, 0)[:2]
            C[k] = np.minimum(np.mean(per_buur, 0), 1)
        C = C.transpose(1, 2, 0).copy()
        S = geleidelijk(C)
        beste = S.argmin(2)
        k = np.clip(beste, 1, n - 2)
        links, midden, rechts = (np.take_along_axis(S, (k + e)[..., None], 2)[..., 0] for e in (-1, 0, 1))
        fijn = np.clip((links - rechts) / (2 * np.maximum(links + rechts - 2 * midden, 1e-6)), -0.5, 0.5)
        uit = 1 / (w0 + (k + fijn - n // 2) * dw)
        slecht = np.take_along_axis(C, beste[..., None], 2)[..., 0] > 0.7
        uit[slecht | (beste != k) | ~mag] = np.nan
        vol = np.full((hoog, breed), np.nan, np.float32)
        vol[r0:r1, k0:k1] = uit
        return vol

    volgorde = {id(p): i for i, p in enumerate(poses)}

    def nummer(p):
        return volgorde[id(p)]

    def grijs_van(p):
        return grijs[nummer(p)]

    fijne = []
    with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        for i, z in enumerate(pool.map(een, zip(gekozen, kaarten))):
            fijne.append(z)
            print(f"\rVerfijnen {i + 1}/{len(kaarten)}", end="", flush=True)
        print()
        plek = np.array([p.camera for p in gekozen])
        naast = [np.argsort(np.linalg.norm(plek - c, axis=1))[1:9] for c in plek]
        return list(pool.map(lambda i: bevestigd(i, fijne, gekozen, K, naast[i], 0.002), range(len(fijne))))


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
