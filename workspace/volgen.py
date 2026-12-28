"""Camerapositie bepalen zonder markermat, uit beeld, diepte en (als die er is) de IMU.

Tijdens het scannen volgt Volger punten van beeld naar beeld. Achteraf legt optimaliseer()
alle standpunten samen precies vast, ook over de hele ronde heen (bundelvereffening).
Een pose is (R, t): van wereld naar camera, in mm.
"""
import cv2
import numpy as np
from scipy.sparse import coo_matrix, csr_matrix

BASIS = 75.0                     # afstand tussen de stereocamera's (mm)


def rot(v):
    return cv2.Rodrigues(np.asarray(v, float).reshape(3, 1))[0]


def rotvec(R):
    return cv2.Rodrigues(np.asarray(R, float))[0].ravel()


def scheef(p):
    """Kruisproductmatrix, voor n punten tegelijk."""
    o = np.zeros(len(p))
    x, y, z = p.T
    return np.stack([o, -z, y, z, o, -x, -y, x, o], 1).reshape(-1, 3, 3)


def lees_diepte(diepte, uv):
    """Diepte op beeldpunten; 0 als die er niet is of op een rand ligt."""
    h, b = diepte.shape
    u, v = np.rint(uv).astype(int).T
    ok = (u > 1) & (v > 1) & (u < b - 2) & (v < h - 2)
    u, v = u.clip(2, b - 3), v.clip(2, h - 3)
    buren = np.stack([diepte[v + dy, u + dx] for dy in (-1, 0, 1) for dx in (-1, 0, 1)]).astype(float)
    z = np.median(buren, 0)
    glad = (buren.min(0) > 0) & (np.ptp(buren, axis=0) < 0.03 * z)
    return np.where(ok & glad & (z < 3000), z, 0)


def naar_3d(uv, z, K):
    return np.column_stack([(uv[:, 0] - K[0, 2]) / K[0, 0] * z, (uv[:, 1] - K[1, 2]) / K[1, 1] * z, z])


def pnp(X, uv, K, start=None, drempel=2.5, minimaal=20):
    """Pose uit 3D-2D-paren. Geeft (R, t, inliers) of None."""
    if len(X) < minimaal:
        return None
    X, uv = np.asarray(X, float), np.asarray(uv, float)
    if start is not None:
        rv, tv = rotvec(start[0]).reshape(3, 1), np.array(start[1], float).reshape(3, 1)
        ok, rv, tv, inl = cv2.solvePnPRansac(X, uv, K, None, rv, tv, True, 100, drempel,
                                             flags=cv2.SOLVEPNP_ITERATIVE)
    else:
        ok, rv, tv, inl = cv2.solvePnPRansac(X, uv, K, None, iterationsCount=200,
                                             reprojectionError=drempel, flags=cv2.SOLVEPNP_EPNP)
    if not ok or inl is None or len(inl) < minimaal:
        return None
    inl = np.asarray(inl).ravel()
    rv, tv = cv2.solvePnPRefineLM(X[inl], uv[inl], K, None, rv, tv)
    return rot(rv), np.asarray(tv).ravel(), inl


class Kenmerken:
    """SIFT-punten van één beeld, met diepte."""
    _sift = None

    def __init__(self, grijs, diepte, K, aantal=1200):
        if Kenmerken._sift is None:
            Kenmerken._sift = cv2.SIFT_create(aantal, contrastThreshold=0.02)
        kp, des = Kenmerken._sift.detectAndCompute(grijs, None)
        self.uv = np.array([k.pt for k in kp], float).reshape(-1, 2)
        des = np.zeros((0, 128), np.float32) if des is None else np.asarray(des)
        self.des = np.sqrt(des / np.maximum(des.sum(1, keepdims=True), 1e-9)).astype(np.float32)
        self.z = lees_diepte(diepte, self.uv) if len(self.uv) else np.zeros(0)
        self.X = naar_3d(self.uv, self.z, K)

    def koppel(self, ander, K, minimaal=20):
        """Paren (index hier, index daar) en de pose van daar t.o.v. hier, of None."""
        if len(self.uv) < minimaal or len(ander.uv) < minimaal:
            return None
        s = self.des @ ander.des.T
        beste = s.argmax(1)
        rij = np.arange(len(s))
        s1 = s[rij, beste]
        s[rij, beste] = -1
        s2 = s.max(1)
        s[rij, beste] = s1
        ok = (np.sqrt(np.maximum(2 - 2 * s1, 0)) < 0.8 * np.sqrt(np.maximum(2 - 2 * s2, 1e-9))) \
            & (s.argmax(0)[beste] == rij) & (self.z > 0)
        i, j = rij[ok], beste[ok]
        r = pnp(self.X[i], ander.uv[j], K, drempel=4.0, minimaal=minimaal)
        return None if r is None else (i[r[2]], j[r[2]], r[0], r[1])


class Volger:
    """Volgt de camera live. De wereld is het camerastelsel van het eerste beeld."""

    def __init__(self, K):
        self.K = K
        self.reset()

    def reset(self):
        self.pose = None
        self.vorig = None
        self.uv = np.zeros((0, 2), np.float32)
        self.X = np.zeros((0, 3))
        self.sleutels = []                                     # (R, t, Kenmerken)
        self.kwijt = False
        self.snelheid = 0.0
        self.gyro_fout = []                                    # (afwijking, draaiing) per beeld
        self._probeer = 0

    def _nieuwe_punten(self, grijs, diepte):
        masker = np.full(grijs.shape, 255, np.uint8)
        for u, v in self.uv:
            cv2.circle(masker, (int(u), int(v)), 9, 0, -1)
        p = cv2.goodFeaturesToTrack(grijs, max(600 - len(self.uv), 1), 0.005, 9, mask=masker)
        if p is None:
            return
        p = np.asarray(p).reshape(-1, 2)
        z = lees_diepte(diepte, p)
        p, z = p[z > 0], z[z > 0]
        R, t = self.pose
        self.uv = np.vstack([self.uv, p]).astype(np.float32)
        self.X = np.vstack([self.X, (naar_3d(p, z, self.K) - t) @ R])

    def _sleutel(self, grijs, diepte):
        self.sleutels.append((*self.pose, Kenmerken(grijs, diepte, self.K)))
        self._nieuwe_punten(grijs, diepte)

    def _hervind(self, grijs, diepte):
        """Zoek een eerder beeld dat past; per keer maar een paar, zodat het vlot blijft."""
        nu = Kenmerken(grijs, diepte, self.K)
        n = len(self.sleutels)
        lijst = [n - 1] + [(self._probeer * 3 + k) % n for k in range(3)]
        self._probeer += 1
        for i in dict.fromkeys(lijst):
            R0, t0, k = self.sleutels[i]
            r = k.koppel(nu, self.K, 30)
            if r is not None:
                self.pose = (r[2] @ R0, r[2] @ t0 + r[3])
                return True
        return False

    def verwerk(self, grijs, diepte, dR=None):
        """dR: draaiing van de camera sinds het vorige beeld volgens de gyro (of None).
        Geeft True als dit beeld een nieuw standpunt is om te bewaren."""
        if self.pose is None:
            self.pose = (np.eye(3), np.zeros(3))
            self.vorig = grijs
            self._sleutel(grijs, diepte)
            return True
        oud = self.pose[0]
        if not self.kwijt and len(self.uv) >= 20:
            gelukt = (dR is not None and self.gyro_klopt and self._volg(grijs, dR)) \
                or self._volg(grijs, None)
        else:
            gelukt = False
        if gelukt and dR is not None:
            nu = self.pose[0] @ oud.T
            self.gyro_fout.append((np.linalg.norm(rotvec(nu @ dR.T)), np.linalg.norm(rotvec(nu))))
        if not gelukt:
            self.uv, self.X = np.zeros((0, 2), np.float32), np.zeros((0, 3))
            self.kwijt = not self._hervind(grijs, diepte)
            self.vorig = grijs
            if self.kwijt:
                return False
            self._sleutel(grijs, diepte)
            return True
        self.vorig = grijs
        R, t, _ = self.sleutels[-1]
        verschoven = np.linalg.norm(self.pose[0].T @ self.pose[1] - R.T @ t)
        gedraaid = np.linalg.norm(rotvec(self.pose[0] @ R.T))
        if verschoven > 25 or gedraaid > np.radians(5) or len(self.uv) < 120:
            self._sleutel(grijs, diepte)
            return True
        return False

    @property
    def gyro_klopt(self):
        """Onwaar als de gyro structureel iets anders zegt dan het beeld."""
        e = np.array(self.gyro_fout[-60:])
        return len(e) < 15 or e[:, 0].sum() < 0.7 * e[:, 1].sum() + 0.02 * len(e)

    def _volg(self, grijs, dR):
        """Volgt de punten vanuit het vorige beeld; dR geeft een eerste gok."""
        R, t = self.pose
        gok = None
        if dR is not None:
            # draaien om het punt waar de camera naar kijkt is bij scannen de beste gok
            d = np.array([0, 0, np.median((self.X @ R.T + t)[:, 2])])
            Rg = dR @ R
            q = (self.X - (d - t) @ R) @ Rg.T + d
            gok = (q[:, :2] / q[:, 2:] * [self.K[0, 0], self.K[1, 1]]
                   + self.K[:2, 2]).astype(np.float32).reshape(-1, 1, 2)
        p0 = self.uv.reshape(-1, 1, 2)
        opties = dict(winSize=(21, 21), maxLevel=3)
        if gok is not None:
            p1, s1, _ = cv2.calcOpticalFlowPyrLK(self.vorig, grijs, p0, gok.copy(),
                                                 flags=cv2.OPTFLOW_USE_INITIAL_FLOW, **opties)
        else:
            p1, s1, _ = cv2.calcOpticalFlowPyrLK(self.vorig, grijs, p0, None, **opties)
        p2, s2, _ = cv2.calcOpticalFlowPyrLK(grijs, self.vorig, p1, p0.copy(),
                                             flags=cv2.OPTFLOW_USE_INITIAL_FLOW, **opties)
        p1, p2 = np.asarray(p1).reshape(-1, 2), np.asarray(p2).reshape(-1, 2)
        ok = (np.asarray(s1).ravel() > 0) & (np.asarray(s2).ravel() > 0) \
            & (np.linalg.norm(p2 - self.uv, axis=1) < 1)
        r = pnp(self.X[ok], p1[ok], self.K, self.pose)
        if r is not None and len(r[2]) > 0.3 * ok.sum():
            self.snelheid = float(np.median(np.linalg.norm(p1[ok] - self.uv[ok], axis=1)))
            self.pose = r[:2]
            self.X, self.uv = self.X[ok][r[2]], p1[ok][r[2]].astype(np.float32)
            return True
        return False


# ---------------------------------------------------------------- IMU

class Imu:
    """Metingen (n x 7): tijd (s), gyro x y z (rad/s), versnelling x y z (m/s2)."""

    def __init__(self, metingen, R_ic=None):
        self.m = np.asarray(metingen, float).reshape(-1, 7)
        self.R_ic = None if R_ic is None else np.asarray(R_ic, float)   # IMU -> camera
        self.bias, self.dt = np.zeros(3), 0.0

    def draaiing(self, t0, t1):
        """Draaiing tussen twee tijdstippen in IMU-assen (oud stelsel -> nieuw stelsel)."""
        t0, t1 = t0 + self.dt, t1 + self.dt
        t = self.m[:, 0]
        a, b = np.searchsorted(t, [t0, t1])
        if a == 0 or b >= len(t) or b <= a and t1 - t0 > 0.02:
            return None
        if b > a and np.diff(t[a - 1:b + 1]).max() > 0.05:      # gat in de metingen
            return None
        R, tijden = np.eye(3), np.r_[t0, t[a:b], t1]
        for i in range(len(tijden) - 1):
            w = self.m[min(a + i, len(t) - 1), 1:4] - self.bias
            R = rot(-w * (tijden[i + 1] - tijden[i])) @ R
        return R

    def camera_draaiing(self, t0, t1):
        R = None if self.R_ic is None else self.draaiing(t0, t1)
        return None if R is None else self.R_ic @ R @ self.R_ic.T

    def kalibreer(self, poses, tijden):
        """Bepaalt montagehoek, nulpuntsfout en tijdverschil uit de gevolgde baan.
        Geeft de restfout in graden per seconde (mediaan), of None als dat niet lukt."""
        paren = [(i, i + 1) for i in range(len(poses) - 1) if 0.03 < tijden[i + 1] - tijden[i] < 1.5]
        beste = None
        for dt in np.arange(-0.04, 0.0401, 0.005):
            self.dt, self.bias = dt, np.zeros(3)
            rij = []
            for i, j in paren:
                R = self.draaiing(tijden[i], tijden[j])
                if R is not None:
                    h = tijden[j] - tijden[i]
                    rij.append(np.r_[-rotvec(R) / h, -rotvec(poses[j][0] @ poses[i][0].T) / h])
            if len(rij) < 15:
                continue
            g, c = np.array(rij)[:, :3], np.array(rij)[:, 3:]
            ok = np.ones(len(g), bool)
            for _ in range(5):
                gm, cm = g[ok].mean(0), c[ok].mean(0)
                U, S, Vt = np.linalg.svd((c[ok] - cm).T @ (g[ok] - gm))
                R = U @ np.diag([1, 1, np.linalg.det(U @ Vt)]) @ Vt
                bias = gm - R.T @ cm
                e = np.linalg.norm(c - (g - bias) @ R.T, axis=1)
                ok = e < 3 * np.median(e) + 1e-6
            if beste is None or np.median(e) < beste[0]:
                beste = (np.median(e), dt, R, bias, S[1] / S[0])
        if beste is None or beste[4] < 0.005 or np.degrees(beste[0]) > 6:
            self.dt, self.bias = 0.0, np.zeros(3)
            return None
        _, self.dt, self.R_ic, self.bias, _ = beste
        return float(np.degrees(beste[0]))

    def omhoog(self, poses, tijden):
        """Richting omhoog in de wereld; bewegingen middelen zich over de scan uit."""
        som = []
        for (R, _), t in zip(poses, tijden):
            k = np.abs(self.m[:, 0] - t - self.dt) < 0.05
            if k.any():
                som.append(R.T @ self.R_ic @ self.m[k, 4:7].mean(0))
        v = np.median(som, 0)
        return v / np.linalg.norm(v)


# ---------------------------------------------------------------- nauwkeurig achteraf

def zoek_paren(kenmerken, poses, K, stap=print):
    """Koppelt beelden die ongeveer hetzelfde zien: buren en eerdere rondes."""
    n = len(poses)
    pos = np.array([-R.T @ t for R, t in poses])
    kijk = np.array([R[2] for R, _ in poses])
    kandidaten = set()
    for i in range(n):
        kandidaten |= {(i, j) for j in range(i + 1, min(i + 4, n))}
        afstand = np.linalg.norm(pos - pos[i], axis=1) + 600 * np.arccos(np.clip(kijk @ kijk[i], -1, 1))
        afstand[max(0, i - 3):i + 4] = np.inf
        for j in np.argsort(afstand)[:12]:
            if afstand[j] < 700:
                kandidaten.add((min(i, j), max(i, j)))
    uit = []
    for i, j in sorted(kandidaten):
        r = kenmerken[i].koppel(kenmerken[j], K, 25)
        if r is None:
            continue
        verwacht = poses[j][0] @ poses[i][0].T
        if np.linalg.norm(rotvec(r[2] @ verwacht.T)) < np.radians(25):
            uit.append((i, j, *r))
    stap(f"{len(uit)} van {len(kandidaten)} beeldparen gekoppeld")
    return uit


def grootste_groep(n, paren):
    """Beelden die via paren met elkaar verbonden zijn; losse stukken vallen af."""
    groep = list(range(n))

    def wortel(i):
        while groep[i] != i:
            groep[i] = groep[groep[i]]
            i = groep[i]
        return i
    for p in paren:
        groep[wortel(p[0])] = wortel(p[1])
    w = np.array([wortel(i) for i in range(n)])
    return np.flatnonzero(w == np.bincount(w).argmax())


def posegraaf(poses, paren, rondes=15):
    """Verdeelt de sluitfout van een ronde over alle standpunten."""
    n = len(poses)
    R = np.array([p[0] for p in poses])
    t = np.array([p[1] for p in poses])
    i, j = np.array([p[:2] for p in paren]).T
    Rm, tm = np.array([p[4] for p in paren]), np.array([p[5] for p in paren])
    w0 = np.sqrt(np.minimum([len(p[2]) for p in paren], 200) / 100)
    for _ in range(rondes):
        Rij = np.einsum("nab,ncb->nac", R[j], R[i])
        er = np.array([rotvec(a @ b.T) for a, b in zip(Rij, Rm)]) / 0.005
        voorspeld = np.einsum("nab,nb->na", Rm, t[i]) + tm
        et = (t[j] - voorspeld) / 3.0
        e = np.linalg.norm(np.hstack([er, et]), axis=1)
        w = w0 * np.sqrt(np.minimum(1, 5 / np.maximum(e, 1e-9)))
        H, g = 1e-6 * np.eye(6 * n), np.zeros(6 * n)
        H[:6, :6] += 1e8 * np.eye(6)
        for k in range(len(i)):
            Jj = np.zeros((6, 6))
            Ji = np.zeros((6, 6))
            Jj[:3, :3], Ji[:3, :3] = np.eye(3) / 0.005, -Rij[k] / 0.005
            Jj[3:, 3:], Ji[3:, 3:] = np.eye(3) / 3.0, -Rm[k] / 3.0
            r = np.r_[er[k], et[k]]
            a, b, q = slice(6 * i[k], 6 * i[k] + 6), slice(6 * j[k], 6 * j[k] + 6), w[k] ** 2
            H[a, a] += q * Ji.T @ Ji
            H[b, b] += q * Jj.T @ Jj
            H[a, b] += q * Ji.T @ Jj
            H[b, a] += q * Jj.T @ Ji
            g[a] += q * Ji.T @ r
            g[b] += q * Jj.T @ r
        x = np.linalg.solve(H, -g).reshape(-1, 6)
        R = np.array([rot(v[:3]) @ q for v, q in zip(x, R)])
        t = t + x[:, 3:]
        if np.abs(x[:, 3:]).max() < 0.05:
            break
    return list(zip(R, t))


def maak_sporen(kenmerken, paren):
    """Voegt paren samen tot punten die in meer beelden gezien zijn."""
    begin = np.cumsum([0] + [len(k.uv) for k in kenmerken])
    beeld_van = np.repeat(np.arange(len(kenmerken)), np.diff(begin))
    ouder = np.arange(begin[-1])

    def wortel(i):
        while ouder[i] != i:
            ouder[i] = ouder[ouder[i]]
            i = ouder[i]
        return i
    leden = {}
    for i, j, a, b, _, _ in paren:
        for x, y in zip(begin[i] + a, begin[j] + b):
            x, y = wortel(x), wortel(y)
            if x == y:
                continue
            lx, ly = leden.get(x, {beeld_van[x]}), leden.get(y, {beeld_van[y]})
            if lx & ly:                                        # zelfde punt twee keer in één beeld
                continue
            ouder[y] = x
            leden[x] = lx | ly
            leden.pop(y, None)
    w = np.array([wortel(i) for i in range(len(ouder))])
    telling = np.bincount(w, minlength=len(w))
    k = np.flatnonzero(telling[w] >= 2)
    _, punt = np.unique(w[k], return_inverse=True)
    b = beeld_van[k]
    uv = np.concatenate([q.uv for q in kenmerken])[k]
    z = np.concatenate([q.z for q in kenmerken])[k]
    return b, punt, uv, z


def optimaliseer(poses, b, punt, uv, z, K, gyro=(), stap=print):
    """Bundelvereffening met diepte: standpunten, punten en vaste stereofout samen.

    gyro: lijst (i, j, R_ij, sigma in rad). Geeft (poses, stereofout in px, fout in px).
    """
    n, m = len(poses), punt.max() + 1
    R = np.array([p[0] for p in poses])
    t = np.array([p[1] for p in poses])
    fB = K[0, 0] * BASIS
    f, c = np.array([K[0, 0], K[1, 1]]), K[:2, 2]
    met = z > 0
    disp = np.where(met, fB / np.maximum(z, 1), 0)
    delta = 0.0
    P = np.einsum("nba,nb->na", R[b], naar_3d(uv, z, K) - t[b])
    teller = np.bincount(punt[met], minlength=m)
    X = np.stack([np.bincount(punt[met], P[met, k], m) for k in range(3)], 1) / np.maximum(teller, 1)[:, None]
    houd = teller[punt] > 0
    SIG = np.array([0.6, 0.6, 0.35])                           # beeldpunt en dispariteit, in px

    def rest(R, t, X, delta):
        Q = np.einsum("nab,nb->na", R[b], X[punt])
        C = Q + t[b]
        zz = np.maximum(C[:, 2], 50)
        r = np.column_stack([f * C[:, :2] / zz[:, None] + c - uv,
                             np.where(met, fB / zz + delta - disp, 0)]) / SIG
        return Q, C, zz, r

    def kosten(r, schaal, geldig, R, delta):
        e = np.linalg.norm(r[geldig], axis=1)
        k = np.where(e < schaal, e ** 2, 2 * schaal * e - schaal ** 2).sum()
        for i, j, Rm, s in gyro:
            k += (rotvec(R[j] @ R[i].T @ Rm.T) ** 2).sum() / s ** 2
        return k + delta ** 2

    for schaal, rondes in ((10.0, 8), (3.0, 8), (2.0, 12)):
        lam = 1e-4
        # punten met nog maar één goede waarneming doen niet mee
        houd &= np.bincount(punt[houd], minlength=m)[punt] >= 2
        Q, C, zz, r = rest(R, t, X, delta)
        nu = kosten(r, schaal, houd, R, delta)
        for _ in range(rondes):
            o = np.flatnonzero(houd)
            e = np.linalg.norm(r[o], axis=1)
            w = np.minimum(1, schaal / np.maximum(e, 1e-9))
            dC = np.zeros((len(o), 3, 3))
            dC[:, 0, 0], dC[:, 1, 1] = f[0] / zz[o], f[1] / zz[o]
            dC[:, 0, 2] = -f[0] * C[o, 0] / zz[o] ** 2
            dC[:, 1, 2] = -f[1] * C[o, 1] / zz[o] ** 2
            dC[:, 2, 2] = np.where(met[o], -fB / zz[o] ** 2, 0)
            dC /= SIG[:, None]
            Jp = np.concatenate([-dC @ scheef(Q[o]), dC], 2)   # 3 x 6
            Jx = dC @ R[b[o]]                                  # 3 x 3
            Jd = np.where(met[o], 1 / SIG[2], 0)
            N = 6 * n + 1
            sw = np.sqrt(w)
            rijen = np.repeat(np.arange(3 * len(o)).reshape(-1, 3, 1), 6, 2)
            kol = np.broadcast_to((6 * b[o])[:, None, None] + np.arange(6), rijen.shape)
            A = coo_matrix(((Jp * sw[:, None, None]).ravel(), (rijen.ravel(), kol.ravel())), (3 * len(o), N))
            A = (A + coo_matrix((Jd * sw, (3 * np.arange(len(o)) + 2, np.full(len(o), N - 1))),
                                (3 * len(o), N))).tocsr()
            kol = np.broadcast_to((3 * punt[o])[:, None, None] + np.arange(3), (len(o), 3, 3))
            B = csr_matrix(((Jx * sw[:, None, None]).ravel(),
                            (rijen[:, :, :3].ravel(), kol.ravel())), (3 * len(o), 3 * m))
            rr = (r[o] * sw[:, None]).ravel()
            U, W = (A.T @ A).toarray(), (A.T @ B).tocsr()
            ga, gb = A.T @ rr, B.T @ rr
            U[-1, -1] += 1
            ga[-1] += delta
            for i, j, Rm, s in gyro:
                e = rotvec(R[j] @ R[i].T @ Rm.T)
                Ji, a, q = -(R[j] @ R[i].T), slice(6 * i, 6 * i + 3), slice(6 * j, 6 * j + 3)
                U[a, a] += np.eye(3) / s ** 2
                U[q, q] += np.eye(3) / s ** 2
                U[q, a] += Ji / s ** 2
                U[a, q] += Ji.T / s ** 2
                ga[a] += Ji.T @ e / s ** 2
                ga[q] += e / s ** 2
            U[:6, :6] += 1e10 * np.eye(6)                      # eerste beeld ligt vast
            V = np.zeros((m, 3, 3))
            np.add.at(V, punt[o], np.einsum("n,nka,nkb->nab", w, Jx, Jx))
            beter = False
            for _ in range(6):
                Vi = np.linalg.inv(V + (lam * np.trace(V, axis1=1, axis2=2) / 3 + 1e-9)[:, None, None] * np.eye(3))
                VI = csr_matrix((Vi.ravel(), (np.repeat(np.arange(3 * m), 3),
                                              (3 * np.arange(m)[:, None, None] + np.tile(np.arange(3), (3, 1))).ravel())))
                WV = W @ VI
                S = U + lam * np.diag(np.diag(U) + 1e-9) - (WV @ W.T).toarray()
                da = np.linalg.solve(S, -ga + WV @ gb)
                dx = VI @ (-gb - W.T @ da)
                stapjes = da[:-1].reshape(-1, 6)
                R2 = np.array([rot(v[:3]) @ q for v, q in zip(stapjes, R)])
                t2, X2, d2 = t + stapjes[:, 3:], X + dx.reshape(-1, 3), delta + da[-1]
                nieuw = rest(R2, t2, X2, d2)
                k = kosten(nieuw[3], schaal, houd, R2, d2)
                if k < nu:
                    beter = True
                    break
                lam = max(lam, 1e-6) * 10
            if not beter:
                break
            winst = (nu - k) / nu
            R, t, X, delta, (Q, C, zz, r), nu, lam = R2, t2, X2, d2, nieuw, k, lam / 10
            if winst < 1e-4:
                break
        houd = houd & (np.linalg.norm(r, axis=1) < 3 * max(schaal, 2)) & (C[:, 2] > 100)
    fout = float(np.median(np.linalg.norm(r[houd, :2] * SIG[:2], axis=1)))
    stap(f"{n} standpunten vastgelegd met {len(np.unique(punt[houd]))} punten, "
         f"beeldfout {fout:.2f} px, vaste stereofout {delta:+.2f} px")
    return list(zip(R, t)), float(delta), fout
