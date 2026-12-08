"""Lecture générique d'un plan scanné : graphe vectoriel (contour, murs, ouvertures) à partir de l'image seule.

    python vecto/detecte.py <image.png> <px_par_m> <sortie.json> [--masque x0,y0;x1,y1;... ...]

Tous les seuils sont exprimés en centimètres et convertis avec l'échelle du plan : la même lecture vaut pour un
autre plan, scanné à une autre résolution ou dessiné à une autre échelle.

Étapes :
  1. masque des murs : traits d'au moins 5 cm d'épaisseur ; lettrage, symboles et petits traits écartés ;
  2. faces : segments droits (LSD) sur le bord des murs ; épaisseur mesurée perpendiculairement ;
  3. axes : chaque face donne un axe (face + demi-épaisseur) ; les deux faces d'un même mur fusionnent ;
  4. contour : enveloppe du bâtiment recalée sur la face extérieure des murs épais ;
  5. jonctions : les bouts d'axes qui s'approchent d'un autre mur s'arrêtent sur son axe ;
  6. ouvertures : deux bouts alignés qui se font face = baie ; deux bouts libres proches = baie entre jambages ;
     les petits retours perpendiculaires (jambages) qui encadrent un mur continu = porte fermée.
Le résultat liste aussi ce qui reste ambigu (« à valider »), à trancher dans l'éditeur.
"""
import json
import math
import sys

import cv2
import numpy as np
from scipy import ndimage
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union


class Lecture:
    def __init__(self, path, pxm, masques=()):
        g = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
        if g is None:
            sys.exit(f"image illisible : {path}")
        self.g, self.pxm = g, float(pxm)
        self.masques = [Polygon(m) for m in masques]
        self.doute = []

    def cm(self, v):
        return v * self.pxm / 100.0

    # ------------------------------------------------------------------ 1. masque des murs
    def masque(self):
        dark = self.g < 128
        dark = ndimage.binary_closing(dark, structure=np.ones((3, 3)))
        for m in self.masques:  # zones à ne pas lire (escaliers dessinés : leurs marches feraient de faux murs)
            mk = np.zeros(dark.shape, np.uint8)
            cv2.fillPoly(mk, [np.round(np.array(m.exterior.coords)).astype(np.int32)], 1)
            dark &= mk == 0
        self.dark = dark
        r = max(2, int(round(self.cm(1.6))))  # garde les cloisons de 5 cm
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
        walls = cv2.morphologyEx(dark.astype(np.uint8), cv2.MORPH_OPEN, k) > 0
        # lettrage et symboles isolés : composantes plus petites que 45 cm d'emprise
        lab, n = ndimage.label(walls)
        objs = ndimage.find_objects(lab)
        keep = np.zeros(n + 1, bool)
        lim = self.cm(45)
        for i, sl in enumerate(objs):
            h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
            keep[i + 1] = max(h, w) >= lim
            # numéro de lot cerclé, symbole : petite boucle isolée, presque aussi haute que large, creuse
            if keep[i + 1] and max(h, w) < self.cm(110) and min(h, w) > 0.6 * max(h, w):
                comp = lab[sl] == i + 1
                if comp.sum() < 0.35 * h * w and ndimage.binary_fill_holes(comp).sum() > 2 * comp.sum():
                    keep[i + 1] = False
        self.walls = keep[lab]
        self.dt = cv2.distanceTransform(self.walls.astype(np.uint8), cv2.DIST_L2, 5)
        # murs épais (au moins 10 cm) : seuls ils portent une façade ; vitrages et caissons de baies sont plus minces
        r2 = max(3, int(round(self.cm(5))))
        k2 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r2 + 1, 2 * r2 + 1))
        self.epais = cv2.morphologyEx(self.walls.astype(np.uint8), cv2.MORPH_OPEN, k2) > 0
        return self.walls

    def noir(self, p):
        x, y = int(round(p[0])), int(round(p[1]))
        return 0 <= y < self.walls.shape[0] and 0 <= x < self.walls.shape[1] and self.walls[y, x]

    def epais_en(self, p):
        x, y = int(round(p[0])), int(round(p[1]))
        return 0 <= y < self.epais.shape[0] and 0 <= x < self.epais.shape[1] and self.epais[y, x]

    def course(self, p, d, lim):
        """longueur de noir depuis p dans la direction d (px)"""
        if not self.noir(p):
            return None
        for k in range(1, int(lim)):
            if not self.noir(p + d * k):
                return k - 0.5
        return None

    # ------------------------------------------------------------------ 2-3. faces puis axes
    def axes(self):
        img = (self.walls * 255).astype(np.uint8)
        img = cv2.GaussianBlur(img, (3, 3), 0)
        lsd = cv2.createLineSegmentDetector(cv2.LSD_REFINE_STD)
        segs = lsd.detect(img)[0]
        segs = [] if segs is None else np.asarray(segs).reshape(-1, 4)
        tmax = self.cm(90)
        out = []
        for x0, y0, x1, y1 in segs:
            a, b = np.array([x0, y0]), np.array([x1, y1])
            L = np.linalg.norm(b - a)
            if L < self.cm(12):
                continue
            u = (b - a) / L
            n = np.array([-u[1], u[0]])
            # côté noir de la face
            m = (a + b) / 2
            if self.noir(m + n * 2) and not self.noir(m - n * 2):
                pass
            elif self.noir(m - n * 2) and not self.noir(m + n * 2):
                n = -n
            else:
                continue
            ts = []
            for f in np.linspace(0.15, 0.85, 7):
                t = self.course(a + (b - a) * f + n * 0.5, n, tmax)
                if t:
                    ts.append(t)
            if len(ts) < 4:
                continue
            t = float(np.median(ts))
            if t < self.cm(4):
                continue
            c = n * (t / 2 + 0.5)
            out.append({"a": a + c, "b": b + c, "t": t})
        return self._fusion(out)

    def _fusion(self, A):
        """les axes issus des deux faces d'un mur, et les morceaux d'un même mur coupés par le scan, fusionnent"""
        gap_max = self.cm(18)
        A = sorted(A, key=lambda s: -np.linalg.norm(s["b"] - s["a"]))
        res = []
        for s in A:
            a, b, t = s["a"], s["b"], s["t"]
            u = (b - a) / np.linalg.norm(b - a)
            done = False
            for r in res:
                ru = r["u"]
                if abs(u @ ru) < math.cos(math.radians(4)):
                    continue
                n = np.array([-ru[1], ru[0]])
                if abs((a - r["o"]) @ n) > max(self.cm(3), 0.3 * r["t"]) or abs((b - r["o"]) @ n) > max(self.cm(3), 0.3 * r["t"]):
                    continue
                if abs(t - r["t"]) > max(self.cm(4), 0.35 * r["t"]):
                    continue
                s0, s1 = sorted(((a - r["o"]) @ ru, (b - r["o"]) @ ru))
                if s0 > r["s1"] + gap_max or s1 < r["s0"] - gap_max:
                    continue
                w0, w1 = r["s1"] - r["s0"], s1 - s0
                r["s0"], r["s1"] = min(r["s0"], s0), max(r["s1"], s1)
                r["t"] = (r["t"] * w0 + t * w1) / (w0 + w1)
                done = True
                break
            if not done:
                res.append({"o": a.copy(), "u": u, "s0": 0.0, "s1": float(np.linalg.norm(b - a)), "t": t})
        out = []
        for r in res:
            a, b = r["o"] + r["u"] * r["s0"], r["o"] + r["u"] * r["s1"]
            if np.linalg.norm(b - a) >= self.cm(10):
                out.append({"a": a, "b": b, "t": r["t"]})
        return out

    # ------------------------------------------------------------------ 4. contour du bâtiment
    def contour(self):
        light = self.g < 160
        k = int(round(self.cm(12))) | 1
        m = cv2.morphologyEx(light.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
        m = ndimage.binary_fill_holes(m)
        # les traits et caissons collés au dehors (trottoir, saillies de baies) sont plus minces que le bâtiment
        ko = int(round(self.cm(30))) | 1
        m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((ko, ko), np.uint8)) > 0
        lab, n = ndimage.label(m)
        sizes = ndimage.sum(m, lab, range(1, n + 1))
        big = lab == (1 + int(np.argmax(sizes)))
        cs, _ = cv2.findContours(big.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        c = max(cs, key=cv2.contourArea)
        # contour grossier : les caissons de baies et traits extérieurs collés au bâtiment sont lissés ; chaque côté
        # est ensuite recalé sur la face réelle des murs
        ap = cv2.approxPolyDP(c, self.cm(12), True)[:, 0, :].astype(float)
        P = Polygon(ap)
        if not P.exterior.is_ccw:
            ap = ap[::-1]
        # chaque côté glisse vers l'intérieur jusqu'à la face des murs épais (traits fins extérieurs écartés)
        lines = []
        N = len(ap)
        for i in range(N):
            a, b = ap[i], ap[(i + 1) % N]
            L = np.linalg.norm(b - a)
            if L < self.cm(40):
                continue
            u = (b - a) / L
            n = np.array([-u[1], u[0]])  # intérieur (anneau dans le sens direct, y vers le bas : à vérifier)
            # intérieur : côté où la silhouette pleine du bâtiment se trouve
            m_ = (a + b) / 2
            def dedans(q):
                x, y = int(round(q[0])), int(round(q[1]))
                return 0 <= y < big.shape[0] and 0 <= x < big.shape[1] and big[y, x]
            sc = sum(dedans(m_ + n * k) for k in (4, 8, 16, 32)) - sum(dedans(m_ - n * k) for k in (4, 8, 16, 32))
            if sc < 0:
                n = -n
            # face : premier décalage où le mur épais couvre une bonne part de ce qu'il couvre au mieux (une façade de
            # vitrines n'a que ses trumeaux en noir)
            ds = np.arange(-self.cm(3), self.cm(45), 1.0)
            covs = np.array([np.mean([self.epais_en(a + u * L * f + n * d) for f in np.linspace(0.04, 0.96, 40)]) for d in ds])
            best = None
            if covs.max() >= 0.06:
                best = float(ds[np.argmax(covs >= 0.6 * covs.max())])
            if best is None:
                self.doute.append({"quoi": "façade sans mur épais", "ou": [a.tolist(), b.tolist()]})
                best = 0.0
            # direction : droite ajustée sur la face des murs épais le long du côté (le contour grossier peut être
            # de travers de quelques degrés)
            ss, oo = [], []
            for f in np.linspace(0.02, 0.98, 80):
                q = a + u * L * f
                for d in np.arange(best - self.cm(6), best + self.cm(6), 0.5):
                    if self.epais_en(q + n * d):
                        ss.append(L * f)
                        oo.append(d)
                        break
            if len(ss) >= 8:
                ss, oo = np.array(ss), np.array(oo)
                sel = np.ones(len(ss), bool)
                for _ in range(3):
                    k1, k0 = np.polyfit(ss[sel], oo[sel], 1)
                    r = oo - (k0 + k1 * ss)
                    sel = np.abs(r) < max(1.5, 2 * np.median(np.abs(r[sel])))
                    if sel.sum() < 6:
                        break
                fa, fb = a + n * k0, b + n * (k0 + k1 * L)
                u = (fb - fa) / np.linalg.norm(fb - fa)
                n2 = np.array([-u[1], u[0]])
                n = n2 if n2 @ n > 0 else -n2
            else:
                fa, fb = a + n * best, b + n * best
            ts = [self.course(fa + (fb - fa) * f + n * 1.5, n, self.cm(90)) for f in np.linspace(0.05, 0.95, 40)]
            ts = [t for t in ts if t and t >= self.cm(8)]
            t = float(np.median(ts)) if ts else self.cm(20)
            lines.append({"a": fa, "b": fb, "u": u, "n": n, "t": t})
        # sommets = intersections de côtés successifs. Une façade percée de baies donne des crans au contour : un
        # côté court entre deux côtés alignés est un cran, pas un mur ; les côtés alignés fusionnent en une droite.
        merged = list(lines)
        changed = True
        while changed and len(merged) > 3:
            changed = False
            N = len(merged)
            for i in range(N):
                p, l, q = merged[i - 1], merged[i], merged[(i + 1) % N]
                Ll = np.linalg.norm(l["b"] - l["a"])
                if abs(p["u"] @ q["u"]) > math.cos(math.radians(6)) and Ll < self.cm(150) and \
                        abs((q["a"] - p["a"]) @ p["n"]) < self.cm(30):
                    ip, iq = (i - 1) % N, (i + 1) % N
                    f = _fusionne(p, q)
                    merged = [f if k == ip else m for k, m in enumerate(merged) if k not in (i, iq)]
                    changed = True
                    break
                # deux côtés presque alignés (moins de 4,5° et 15 cm d'écart) : la même façade lue en deux morceaux
                if abs(p["u"] @ l["u"]) > math.cos(math.radians(4.5)) and abs((l["a"] - p["a"]) @ p["n"]) < self.cm(15):
                    merged[i - 1] = _fusionne(p, l)
                    del merged[i]
                    changed = True
                    break
        ring = []
        # deux côtés voisins presque parallèles se coupent très loin : on les relie par un retour droit
        full = []
        for i, l in enumerate(merged):
            p = merged[i - 1]
            q = np.array(_inter(p, l))
            if min(np.linalg.norm(q - p["b"]), np.linalg.norm(q - l["a"])) > self.cm(60):
                a, b = p["b"], l["a"]
                if np.linalg.norm(b - a) > 1:
                    u = (b - a) / np.linalg.norm(b - a)
                    n = np.array([-u[1], u[0]])
                    if n @ (p["n"] + l["n"]) < 0:
                        n = -n
                    full.append({"a": a, "b": b, "u": u, "n": n, "t": min(p["t"], l["t"])})
            full.append(l)
        merged = full
        for l in merged:
            ring.append({"face": [float(v) for v in (*l["a"], *l["b"])], "t": float(l["t"]), "n": [float(v) for v in l["n"]]})
        self.ring = ring
        self.env = Polygon([_inter(merged[i - 1], merged[i]) for i in range(len(merged))]).buffer(0)
        return ring

    # ------------------------------------------------------------------ 5. murs intérieurs et jonctions
    def interieurs(self, axes):
        env = self.env
        inner = env.buffer(-self.cm(4))
        ring_lines = [(np.array(r["face"][:2]), np.array(r["face"][2:]), r["t"], np.array(r["n"])) for r in self.ring]
        murs, jamb = [], []
        for s in axes:
            a, b, t = s["a"], s["b"], s["t"]
            u = (b - a) / np.linalg.norm(b - a)
            mid = (a + b) / 2
            # façade : axe parallèle à un côté du contour, dans son épaisseur
            fac = False
            for fa, fb, ft, fn in ring_lines:
                fu = (fb - fa) / np.linalg.norm(fb - fa)
                if abs(u @ fu) > math.cos(math.radians(8)):
                    o = (mid - fa) @ fn
                    sproj = (mid - fa) @ fu
                    if -self.cm(6) < o < ft + self.cm(10) and -self.cm(20) < sproj < np.linalg.norm(fb - fa) + self.cm(20):
                        fac = True
                        break
            if fac or not inner.contains(Point(*mid)):
                continue
            L = np.linalg.norm(b - a)
            murs.append({"a": a, "b": b, "t": t, "u": u, "L": L})
        # jambages : petits retours (moins de 35 cm) perpendiculaires accrochés à un mur plus long
        longs = [m for m in murs if m["L"] >= self.cm(35)]
        reste = []
        for m in murs:
            if m["L"] < self.cm(35):
                host = None
                for h in longs + [{"a": np.array(r["face"][:2]) + np.array(r["n"]) * r["t"] / 2,
                                   "b": np.array(r["face"][2:]) + np.array(r["n"]) * r["t"] / 2, "t": r["t"],
                                   "u": (np.array(r["face"][2:]) - np.array(r["face"][:2])) /
                                   np.linalg.norm(np.array(r["face"][2:]) - np.array(r["face"][:2]))} for r in self.ring]:
                    if abs(m["u"] @ h["u"]) > math.cos(math.radians(55)):
                        continue
                    seg = LineString([h["a"], h["b"]])
                    if min(seg.distance(Point(*m["a"])), seg.distance(Point(*m["b"]))) < h["t"] / 2 + self.cm(4):
                        host = h
                        break
                if host is not None:
                    jamb.append({"p": (m["a"] + m["b"]) / 2, "host": host})
                    continue
            reste.append(m)
        self.jambages = jamb
        self.murs = reste
        self._jonctions()
        self.murs = [m for m in self.murs if m["L"] >= self.cm(10)]
        return self.murs

    def _jonctions(self):
        reach = self.cm(30)
        M = self.murs
        ring_axes = [{"a": np.array(r["face"][:2]) + np.array(r["n"]) * r["t"] / 2,
                      "b": np.array(r["face"][2:]) + np.array(r["n"]) * r["t"] / 2, "t": r["t"]} for r in self.ring]
        for m in M:
            m["libre"] = [True, True]
        for i, m in enumerate(M):
            for e in (0, 1):
                p = m["a"] if e == 0 else m["b"]
                d = -m["u"] if e == 0 else m["u"]
                best = None
                for j, o in enumerate(M + ring_axes):
                    if j == i or np.linalg.norm(o["b"] - o["a"]) < 1:
                        continue
                    ou = (o["b"] - o["a"]) / np.linalg.norm(o["b"] - o["a"])
                    if abs(ou @ m["u"]) > math.cos(math.radians(20)):
                        continue
                    t = _t_inter(p, d, o["a"], ou)
                    if t is None or not (-reach - o["t"] / 2 < t < reach + o["t"] / 2):
                        continue
                    q = p + d * t
                    so = (q - o["a"]) @ ou
                    if not (-o["t"] < so < np.linalg.norm(o["b"] - o["a"]) + o["t"]):
                        continue
                    if best is None or abs(t) < abs(best[0]):
                        best = (t, q)
                if best is not None:
                    if e == 0:
                        m["a"] = best[1]
                    else:
                        m["b"] = best[1]
                    m["libre"][e] = False
            m["L"] = float(np.linalg.norm(m["b"] - m["a"]))

    # ------------------------------------------------------------------ 6. ouvertures
    def ouvertures(self):
        M, ouv = self.murs, []
        bouts = [(i, e, (m["a"] if e == 0 else m["b"]), (-m["u"] if e == 0 else m["u"]))
                 for i, m in enumerate(M) for e in (0, 1) if m["libre"][e]]
        pris = set()
        walls_union = unary_union([LineString([m["a"], m["b"]]).buffer(m["t"] / 2 - 1) for m in M])
        # a) bouts alignés qui se font face : une baie dans la continuité du mur
        cand = []
        for x, (i, e, p, d) in enumerate(bouts):
            for y, (j, f, q, dq) in enumerate(bouts):
                if y <= x or i == j or d @ dq > -math.cos(math.radians(12)):
                    continue
                v = q - p
                along, lat = v @ d, abs(v @ np.array([-d[1], d[0]]))
                if self.cm(40) <= along <= self.cm(320) and lat < self.cm(8):
                    cand.append((along, x, y))
        for along, x, y in sorted(cand):
            if x in pris or y in pris:
                continue
            pris |= {x, y}
            p, q = bouts[x][2], bouts[y][2]
            typ = "porte" if self.cm(55) <= along <= self.cm(105) else "passage"
            ouv.append({"type": typ, "p1": p.tolist(), "p2": q.tolist(), "mode": "aligne", "murs": [bouts[x][0], bouts[y][0]]})
        # b) bouts libres proches à angle : baie entre deux jambages (deux bouts parallèles tournés du même côté
        # bordent une niche ou une alcôve, pas une baie)
        cand = []
        for x, (i, e, p, d) in enumerate(bouts):
            for y, (j, f, q, dq) in enumerate(bouts):
                if y <= x or i == j or x in pris or y in pris or d @ dq > math.cos(math.radians(30)):
                    continue
                L = np.linalg.norm(q - p)
                if self.cm(55) <= L <= self.cm(125) and not LineString([p, q]).buffer(-0.5).intersects(walls_union.buffer(-2)):
                    cand.append((L, x, y))
        for L, x, y in sorted(cand):
            if x in pris or y in pris:
                continue
            pris |= {x, y}
            ouv.append({"type": "porte" if L <= self.cm(100) else "passage", "p1": bouts[x][2].tolist(),
                        "p2": bouts[y][2].tolist(), "mode": "baie"})
        # c) jambages qui encadrent un mur continu : porte fermée entre eux
        J = self.jambages
        used = set()
        for x in range(len(J)):
            for y in range(x + 1, len(J)):
                if x in used or y in used or J[x]["host"] is not J[y]["host"]:
                    continue
                L = np.linalg.norm(J[x]["p"] - J[y]["p"])
                if self.cm(55) <= L <= self.cm(110):
                    used |= {x, y}
                    ouv.append({"type": "porte", "p1": J[x]["p"].tolist(), "p2": J[y]["p"].tolist(), "mode": "jambages"})
        # c bis) deux jambages qui se font face sur deux murs différents : porte entre eux
        for x in range(len(J)):
            for y in range(x + 1, len(J)):
                if x in used or y in used or J[x]["host"] is J[y]["host"]:
                    continue
                L = np.linalg.norm(J[x]["p"] - J[y]["p"])
                if self.cm(55) <= L <= self.cm(115) and not LineString([J[x]["p"], J[y]["p"]]).buffer(-0.5).intersects(walls_union.buffer(-3)):
                    used |= {x, y}
                    ouv.append({"type": "porte", "p1": J[x]["p"].tolist(), "p2": J[y]["p"].tolist(), "mode": "jambages"})
        # d) bout libre face à un mur à une largeur de porte : baie du bout au mur (jambage contre mur)
        tous = [LineString([m["a"], m["b"]]).buffer(m["t"] / 2) for m in M] + \
               [Polygon([r["face"][:2], r["face"][2:], (np.array(r["face"][2:]) + np.array(r["n"]) * r["t"]).tolist(),
                         (np.array(r["face"][:2]) + np.array(r["n"]) * r["t"]).tolist()]) for r in self.ring]
        for x, (i, e, p, d) in enumerate(bouts):
            if x in pris:
                continue
            best = None
            u_own = M[i]["u"]
            perp = np.array([-u_own[1], u_own[0]])
            for k, g in enumerate(tous):
                if k == i:
                    continue
                # niche : deux retours parallèles et courts se font face, ce n'est pas une porte
                if k < len(M) and abs(M[k]["u"] @ u_own) > 0.9 and min(M[k]["L"], M[i]["L"]) < self.cm(80):
                    continue
                # la porte prolonge d'abord le jambage d'équerre ; à défaut, elle rejoint le mur au plus court
                cands = []
                for dv in (perp, -perp):
                    hit = LineString([p, p + dv * self.cm(120)]).intersection(g.exterior)
                    if not hit.is_empty:
                        pts_ = [np.array(c) for gg in getattr(hit, "geoms", [hit]) for c in gg.coords]
                        cands.append(min(pts_, key=lambda c: np.linalg.norm(c - p)))
                if not cands:
                    cands = [np.array(g.exterior.interpolate(g.exterior.project(Point(*p))).coords[0])]
                for q in cands:
                    L = np.linalg.norm(q - p)
                    if self.cm(55) <= L <= self.cm(115) and not LineString([p, q]).buffer(-0.5).intersects(walls_union.difference(g).buffer(-3)):
                        if best is None or L < best[0]:
                            best = (L, q)
            if best:
                pris.add(x)
                ouv.append({"type": "porte", "p1": p.tolist(), "p2": best[1].tolist(), "mode": "bout-mur"})
        for x, jb in enumerate(J):
            if x not in used:
                self.doute.append({"quoi": "jambage isolé (porte possible)", "ou": jb["p"].tolist()})
        for x, (i, e, p, d) in enumerate(bouts):
            if x not in pris:
                self.doute.append({"quoi": "bout de mur libre", "ou": p.tolist()})
        for o in ouv:  # un battant dessiné tranche entre porte et passage
            f, h, side = self.arc(np.array(o["p1"]), np.array(o["p2"]))
            o["arc"] = round(f, 2)
            if f >= 0.35 and np.linalg.norm(np.array(o["p1"]) - np.array(o["p2"])) <= self.cm(125):
                o["type"] = "porte"
        self.ouv = ouv
        return ouv

    # ------------------------------------------------------------------ arcs de porte
    def arc(self, p, q):
        """part d'un quart de cercle dessiné en trait fin, centré sur p ou q (paumelle), de rayon |pq|, d'un côté ou
        de l'autre de la baie ; renvoie (part, paumelle, côté)"""
        thin = self.dark & ~self.walls
        thin = ndimage.binary_dilation(thin, iterations=2)
        best = (0.0, None, None)
        L = np.linalg.norm(q - p)
        if L < 5:
            return best
        for h, o in ((p, q), (q, p)):
            u = (o - h) / L
            for n in (np.array([-u[1], u[0]]), np.array([u[1], -u[0]])):
                # le vantail peut être plus étroit que la baie (imposte, partie fixe) : plusieurs rayons essayés
                for rr in (1.0, 0.9, 0.8, 0.7, 0.6):
                    hits = 0
                    angs = np.linspace(math.radians(12), math.radians(80), 24)
                    for a in angs:
                        x, y = h + (math.cos(a) * u + math.sin(a) * n) * L * rr
                        xi, yi = int(round(x)), int(round(y))
                        if 0 <= yi < thin.shape[0] and 0 <= xi < thin.shape[1] and thin[yi, xi]:
                            hits += 1
                    f = hits / len(angs)
                    if f > best[0]:
                        best = (f, h, n)
        return best

    def traits(self, a, u, n, t, s0, s1):
        """nombre de traits fins qui traversent l'épaisseur d'un mur dans une interruption (médiane de coupes)"""
        """... et leur pente : un vitrage court parallèle au mur (pente nulle), un vantail fermé le traverse en biais.
        Renvoie (nombre de traits, pente)"""
        cnt, ss, dd = [], [], []
        ds = np.arange(-self.cm(4), t + self.cm(4), 1.0)
        for s in np.linspace(s0 + (s1 - s0) * 0.15, s1 - (s1 - s0) * 0.15, 11):
            col = []
            for d in ds:
                x, y = a + u * s + n * d
                xi, yi = int(round(x)), int(round(y))
                col.append(0 <= yi < self.g.shape[0] and 0 <= xi < self.g.shape[1] and self.g[yi, xi] < 128)  # brut : doubles traits non fondus
            col = np.array(col, int)
            k = int(np.sum(np.diff(np.r_[0, col]) == 1))
            cnt.append(k)
            if k == 1:
                ss.append(s)
                dd.append(float(np.mean(ds[col > 0])))
        pente = abs(np.polyfit(ss, dd, 1)[0]) if len(ss) >= 4 else 0.0
        return (int(np.median(cnt)) if cnt else 0), pente

    def baies_facade(self):
        """interruptions des façades : porte si un battant est dessiné, sinon fenêtre (vitrine au-delà de 2,2 m)"""
        out = []
        for r in self.ring:
            fa, fb, n, t = np.array(r["face"][:2]), np.array(r["face"][2:]), np.array(r["n"]), r["t"]
            L = np.linalg.norm(fb - fa)
            u = (fb - fa) / L
            cov = np.array([any(self.epais_en(fa + u * s + n * d) for d in (t * 0.3, t * 0.5, t * 0.7)) for s in np.arange(0, L, 1.0)])
            k = 0
            while k < len(cov):
                if cov[k]:
                    k += 1
                    continue
                j = k
                while j < len(cov) and not cov[j]:
                    j += 1
                if k > 0 and j < len(cov) and j - k >= self.cm(35):
                    p1, p2 = fa + u * k + n * t / 2, fa + u * j + n * t / 2
                    w = (j - k) / self.pxm
                    # battant dessiné ouvert (arc), ou vantail fermé : un seul trait fin dans l'épaisseur du mur,
                    # là où un vitrage en montre deux
                    f, h, side = self.arc(fa + u * k + n * t, fa + u * j + n * t)
                    traits, pente = self.traits(fa, u, n, t, k, j)
                    if (f >= 0.5 and side is not None and side @ n > 0) or (traits == 1 and pente > 0.2 and w <= 1.6):
                        typ = "porte_ext"
                    else:
                        typ = "vitrine" if w > 2.2 else "fenetre"
                    out.append({"type": typ, "p1": p1.tolist(), "p2": p2.tolist(), "mode": "facade", "arc": round(f, 2),
                                "traits": traits, "pente": round(float(pente), 2)})
                k = j
        self.ouv_facade = out
        if not any(o["type"] == "porte_ext" for o in out):
            self.doute.append({"quoi": "aucune porte d'entrée dessinée en façade", "ou": list(self.env.centroid.coords[0])})
        return out

    # ------------------------------------------------------------------ export
    def graphe(self):
        return {"pxm": self.pxm,
                "contour": self.ring,
                "murs": [{"a": m["a"].tolist(), "b": m["b"].tolist(), "t": round(float(m["t"]), 2)} for m in self.murs],
                "ouvertures": self.ouv,
                "baies_facade": getattr(self, "ouv_facade", []),
                "jambages": [j["p"].tolist() for j in self.jambages],
                "a_valider": self.doute}


def _t_inter(p, d, q, e):
    den = d[0] * e[1] - d[1] * e[0]
    if abs(den) < 1e-9:
        return None
    w = q - p
    return (w[0] * e[1] - w[1] * e[0]) / den


def _fusionne(p, q):
    """deux côtés alignés -> une seule droite (moindres carrés sur leurs extrémités, pondérée par la longueur)"""
    pts = np.array([p["a"], p["b"], q["a"], q["b"]])
    w = np.array([np.linalg.norm(p["b"] - p["a"])] * 2 + [np.linalg.norm(q["b"] - q["a"])] * 2)
    c = (pts * w[:, None]).sum(0) / w.sum()
    u = p["u"] if np.linalg.norm(p["b"] - p["a"]) >= np.linalg.norm(q["b"] - q["a"]) else q["u"]
    n = np.array([-u[1], u[0]])
    if n @ p["n"] < 0:
        n = -n
    off = float(((pts - c) @ n * w).sum() / w.sum())
    c = c + n * off
    s = (pts - c) @ u
    tt = [p["t"], q["t"]]
    return {"a": c + u * s.min(), "b": c + u * s.max(), "u": u, "n": n, "t": float(np.average(tt, weights=w[::2]))}


def _inter(l1, l2):
    t = _t_inter(l1["a"], l1["u"], l2["a"], l2["u"])
    return tuple(l1["a"] + l1["u"] * t) if t is not None else tuple(l1["b"])


def lire(path, pxm, masques=()):
    L = Lecture(path, pxm, masques)
    L.masque()
    ax = L.axes()
    L.contour()
    L.interieurs(ax)
    L.ouvertures()
    L.baies_facade()
    return L


if __name__ == "__main__":
    img, pxm, out = sys.argv[1], float(sys.argv[2]), sys.argv[3]
    masques = []
    for k, a in enumerate(sys.argv):
        if a == "--masque":
            masques.append([tuple(map(float, q.split(","))) for q in sys.argv[k + 1].split(";")])
    L = lire(img, pxm, masques)
    G = L.graphe()
    json.dump(G, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{img} : contour {len(G['contour'])} côtés, {len(G['murs'])} murs, {len(G['ouvertures'])} ouvertures, "
          f"{len(G['jambages'])} jambages, {len(G['a_valider'])} points à valider")
