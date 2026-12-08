"""Construit la géométrie 2D propre d'un bâtiment à niveaux à partir de son relevé, la contrôle et écrit le JSON lu par
la page de consultation (site/build.py).

Le chantier est un dossier (variable CHANTIER, sinon le dossier courant) qui contient :
  releve.py                 relevé en pixels du plan (nom du module : variable RELEVE_MODULE)
  hd/plan_<niveau>.png      plans scannés, un par niveau
  vecto/                    lecture automatique et corrections (RELEVE=auto)

  python moteur/geom.py [niveau ...]  -> batiment.json (batiment_auto.json avec RELEVE=auto), hd/ctl/ctl_<niveau>.png
                                         (superposition au scan), rapport des contrôles
"""
import json
import math
import os
import sys
from collections import deque

import numpy as np
import shapely
from PIL import Image, ImageDraw
from shapely import affinity
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import unary_union

import importlib

sys.stdout.reconfigure(encoding="utf-8")
MOTEUR = os.path.dirname(os.path.abspath(__file__))
HERE = os.path.abspath(os.environ.get("CHANTIER", os.getcwd()))
sys.path.insert(0, HERE)
R = importlib.import_module(os.environ.get("RELEVE_MODULE", "releve"))
PXM = R.PXM
NIVEAUX = ["ss", "rdc", "e1", "e2", "e3", "e4", "e5", "e6"]
ORDER = getattr(R, "ORDER", [lv for lv in NIVEAUX if lv in R.OUT])
REFLV = getattr(R, "REF", "rdc")   # niveau de référence : recalage des autres niveaux, portes sur rue
TOP = ORDER[-1]
COMBLES = getattr(R, "COMBLES", False)  # dernier niveau sous rampants : murs de 2,40 m

# hauteurs : estimées si le plan n'a pas de cote verticale
Z = getattr(R, "Z", {lv: round((ORDER.index(lv) - ORDER.index(REFLV)) * 2.9, 2) for lv in ORDER})
TOP_Z = getattr(R, "TOP_Z", Z[TOP] + 3.3)
SLAB = getattr(R, "SLAB", 0.3)
OPEN = {  # allège, linteau (m au-dessus du sol fini)
    "porte": (0.0, 2.05), "porte_ext": (0.0, 2.30), "passage": (0.0, 2.05), "porte_vitrine": (0.0, 2.80),
    "fenetre": (0.95, 2.25), "petite": (1.40, 2.05), "vitrine": (0.35, 2.80), "portefenetre": (0.0, 2.25),
    "velux": (0.0, 0.0),
}


# ---------------------------------------------------------------------- recalage des niveaux sur le RDC
def similitude(src, dst):
    s = np.array([complex(*p) for p in src])
    d = np.array([complex(*p) for p in dst])
    ms, md = s.mean(), d.mean()
    a = np.sum((d - md) * np.conj(s - ms)) / np.sum(np.abs(s - ms) ** 2)
    return a, md - a * ms, np.abs(a * s + (md - a * ms) - d)


def inter(l1, l2):
    (x1, y1, x2, y2), (x3, y3, x4, y4) = l1, l2
    d = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / d
    return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))


RING = {}  # niveau -> [(sommet px, épaisseur, nature, nom)]
for lv, lines in R.OUT.items():
    RING[lv] = [(inter(lines[i - 1][0], lines[i][0]), t, k, nm) for i, (ln, t, k, nm) in enumerate(lines)]

REG = {REFLV: (1 + 0j, 0j)}
CORN = {lv: {nm: p for p, t, k, nm in RING[lv] if nm} for lv in RING}
for _lv, _d in getattr(R, "COIN", {}).items():
    for _nm, (_l1, _l2) in _d.items():
        CORN[_lv][_nm] = inter(_l1, _l2)
for lv in RING:
    if lv == REFLV:
        continue
    keys = [k for k in CORN[lv] if k in CORN[REFLV]]
    a, b, res = similitude([CORN[lv][k] for k in keys], [CORN[REFLV][k] for k in keys])
    REG[lv] = (a, b)
    print(f"recalage {lv} ({''.join(keys)}): échelle {abs(a):.4f} rotation {math.degrees(np.angle(a)):+.2f}° résidus px {np.round(res, 1).tolist()}")
A0 = complex(*CORN[REFLV]["A"])  # origine : le coin nommé A du niveau de référence

# relevé automatique (vecto/detecte.py) : remplace contour, murs, ouvertures et piles saisis à la main. Le recalage
# des niveaux, les escaliers, les étiquettes de pièces et les limites de lots restent ceux du relevé (v1).
AUTO = os.environ.get("RELEVE") == "auto"
RING_MAN = dict(RING)
AUTO_DOUTE = {}
if AUTO:
    sys.path.insert(0, os.path.join(MOTEUR, "vecto"))
    import releve_auto
    for _lv in list(R.OUT):
        _r = releve_auto.releve(_lv, PXM)
        if _r is None:
            continue
        R.OUT[_lv], R.MURS[_lv], R.OUV[_lv], R.BLOCS[_lv] = _r["OUT"], _r["MURS"], _r["OUV"], _r["BLOCS"]
        R.FERMER = getattr(R, "FERMER", {})
        R.FERMER[_lv] = _r.get("fermer", [])
        AUTO_DOUTE[_lv] = [d for d in _r["a_valider"] if isinstance(d["ou"][0], (int, float))]
        RING[_lv] = [(inter(_r["OUT"][i - 1][0], _r["OUT"][i][0]), t, k, nm) for i, (ln, t, k, nm) in enumerate(_r["OUT"])]
        print(f"relevé automatique {_lv} : {len(_r['OUT'])} façades, {len(_r['MURS'])} murs, {len(_r['OUV'])} ouvertures, "
              f"{len(_r['a_valider'])} points à valider")


def to_rdc(lv, p):
    a, b = REG[lv]
    z = a * complex(*p) + b
    return z.real, z.imag


def W(lv, p):
    """pixel du niveau -> mètres (origine pointe A du RDC, x à droite, y vers le haut)"""
    x, y = to_rdc(lv, p)
    return ((x - A0.real) / PXM, -(y - A0.imag) / PXM)


def M(lv, pts):
    return [W(lv, p) for p in pts]


# ---------------------------------------------------------------------- outils
def inset_ring(P, d):
    """décale chaque arête i (P[i] -> P[i+1]) vers l'intérieur de d[i] (polygone en mètres, sens quelconque)"""
    n = len(P)
    sgn = 1 if Polygon(P).exterior.is_ccw else -1
    lines = []
    for i in range(n):
        a, b = np.array(P[i]), np.array(P[(i + 1) % n])
        u = (b - a) / np.linalg.norm(b - a)
        nrm = sgn * np.array([-u[1], u[0]])
        lines.append((a + nrm * d[i], u))
    out = []
    for i in range(n):
        (p1, u1), (p2, u2) = lines[i - 1], lines[i]
        den = u1[0] * u2[1] - u1[1] * u2[0]
        t = ((p2[0] - p1[0]) * u2[1] - (p2[1] - p1[1]) * u2[0]) / den
        out.append(tuple(p1 + u1 * t))
    return out


def polys(g):
    if g.is_empty:
        return []
    if isinstance(g, Polygon):
        return [g]
    return [p for p in getattr(g, "geoms", []) if isinstance(p, Polygon)]


def ring_json(p, simplify=0.0):
    p = p.simplify(simplify) if simplify else p
    return {"ext": [[round(x, 4), round(y, 4)] for x, y in list(p.exterior.coords)[:-1]],
            "holes": [[[round(x, 4), round(y, 4)] for x, y in list(h.coords)[:-1]] for h in p.interiors]}


# ---------------------------------------------------------------------- ajustement des murs sur le scan
_DARK = {}


def dark(lv):
    if lv not in _DARK:
        im = np.asarray(Image.open(os.path.join(HERE, "hd", f"plan_{lv}.png")).convert("L")) < 110
        ys, xs = np.nonzero(im)
        _DARK[lv] = (im, np.stack([xs, ys], axis=1).astype(float))
    return _DARK[lv]


def fit_seg(lv, a, b, band):
    im, P = dark(lv)
    a, b = np.array(a, float), np.array(b, float)
    L = np.linalg.norm(b - a)
    u = (b - a) / L
    n = np.array([-u[1], u[0]])
    lo, hi = np.minimum(a, b) - band, np.maximum(a, b) + band
    Q = P[(P[:, 0] > lo[0]) & (P[:, 0] < hi[0]) & (P[:, 1] > lo[1]) & (P[:, 1] < hi[1])]
    t = (Q - a) @ u
    d = (Q - a) @ n
    sel = (t > 0.12 * L) & (t < 0.88 * L) & (np.abs(d) < band)
    Q, d = Q[sel], d[sel]
    if len(Q) < 25 or L < 25:
        return None
    for _ in range(3):
        m = Q.mean(axis=0)
        _, _, vt = np.linalg.svd(Q - m)
        dd = vt[0] if vt[0] @ u > 0 else -vt[0]
        nn = np.array([-dd[1], dd[0]])
        r = (Q - m) @ nn
        keep = np.abs(r - np.median(r)) < max(2.5 * np.median(np.abs(r - np.median(r))) + 1.5, 3)
        if keep.all():
            break
        Q = Q[keep]
    m = Q.mean(axis=0)
    r = (Q - m) @ nn
    span = (Q - m) @ dd
    if abs(dd @ u) < 0.985 or (span.max() - span.min()) < 0.5 * 0.76 * L:
        return None  # trait absent ou de travers : on garde la saisie
    return m, dd, (np.percentile(r, 95) - np.percentile(r, 5)) / PXM


def refine(lv, pts, band=14):
    lines = [fit_seg(lv, pts[i], pts[i + 1], band) for i in range(len(pts) - 1)]
    out = []
    for k, p in enumerate(pts):
        p = np.array(p, float)
        prev = lines[k - 1] if k > 0 else None
        nxt = lines[k] if k < len(lines) else None
        if prev and nxt and abs(prev[1] @ np.array([-nxt[1][1], nxt[1][0]])) > 0.2:
            (m1, d1, _), (m2, d2, _) = prev, nxt
            A = np.array([d1, -d2]).T
            s = np.linalg.solve(A, m2 - m1)
            q = m1 + d1 * s[0]
        elif nxt or prev:
            m, d, _ = nxt or prev
            q = m + d * ((p - m) @ d)
        else:
            q = p
        out.append(tuple(q) if np.linalg.norm(q - p) < band * 1.5 else tuple(p))
    return out


REFINED = {}


def murs(lv):
    if lv not in REFINED:
        res = []
        for item in R.MURS.get(lv, []):
            pts, t = item[0], item[1]
            q = refine(lv, pts) if len(item) < 3 else list(pts)
            mv = max(math.dist(a, b) for a, b in zip(pts, q))
            if mv > 4:
                print(f"  ~ {lv} mur {[tuple(int(v) for v in p) for p in pts]} recalé de {mv:.0f} px -> {[tuple(int(round(v)) for v in p) for p in q]}")
            res.append((q, t))
        REFINED[lv] = res
    return REFINED[lv]


# ---------------------------------------------------------------------- murs lus sur le scan
# Chaque mur saisi (façade ou cloison) n'est qu'un repère : ses faces, ses bouts, ses changements d'épaisseur et ses
# interruptions (baies, portes) sont lus colonne par colonne sur le scan, dans le repère du mur.
_MASK = {}
GAPMIN = 22      # px : interruption plus courte = défaut du scan, comblée
FACE_TOL = 2.5   # px : variation de face tolérée dans un même tronçon


def mask(lv):
    if lv not in _MASK:
        from scipy import ndimage
        g = np.asarray(Image.open(os.path.join(HERE, "hd", f"plan_{lv}.png")).convert("L"))
        m = ndimage.binary_closing(g < 120, structure=np.ones((3, 3)), iterations=2)
        _MASK[lv] = ndimage.binary_opening(m, structure=np.ones((4, 4)))
    return _MASK[lv]


def _runs(col):
    d = np.diff(np.r_[0, col.astype(np.int8), 0])
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0] - 1))


def _sample(lv, a, u, n, S, O):
    from scipy import ndimage
    X = a[0] + u[0] * S[None, :] + n[0] * O[:, None]
    Y = a[1] + u[1] * S[None, :] + n[1] * O[:, None]
    return ndimage.map_coordinates(mask(lv).astype(np.uint8), [Y, X], order=0, mode="constant") > 0


def _faces(lv, a, u, n, S, O, oc, tol, minw=3):
    """par colonne : (bas, haut) du trait le plus proche de oc ; nan si rien ; 'large' si le trait remplit la bande"""
    A = _sample(lv, a, u, n, S, O)
    lo, hi, wide = np.full(len(S), np.nan), np.full(len(S), np.nan), np.zeros(len(S), bool)
    for j in range(len(S)):
        rs = [(O[i0] - 0.5, O[i1] + 0.5) for i0, i1 in _runs(A[:, j]) if i1 - i0 + 1 >= minw]
        if not rs:
            continue
        r = min(rs, key=lambda r: 0 if r[0] <= oc <= r[1] else min(abs(r[0] - oc), abs(r[1] - oc)))
        if not (r[0] - tol <= oc <= r[1] + tol):
            continue
        lo[j], hi[j] = r
        wide[j] = r[0] <= O[0] + 0.5 or r[1] >= O[-1] - 0.5
    return lo, hi, wide


def _pieces(S, lo, hi, wide):
    """tronçons à faces constantes [(s0, s1, bas, haut)] et interruptions [(s0, s1)] le long du mur"""
    v = ~np.isnan(lo)
    lo, hi = lo.copy(), hi.copy()
    # colonnes « larges » (mur croisé, trait qui traverse) : faces reprises des voisines
    ok = v & ~wide
    if ok.sum() == 0:
        return [], []
    idx = np.where(ok)[0]
    for j in np.where(v & wide)[0]:
        k = idx[np.argmin(np.abs(idx - j))]
        lo[j], hi[j] = lo[k], hi[k]
    # bouts isolés (< 6 colonnes) entourés de vide : bruit
    for i0, i1 in _runs(v):
        if i1 - i0 < 5 and (v & ~wide)[i0:i1 + 1].sum() < 3:
            v[i0:i1 + 1] = False
    # trous courts : comblés
    runs = _runs(v)
    gaps = []
    for (a0, a1), (b0, b1) in zip(runs, runs[1:]):
        if b0 - a1 - 1 < GAPMIN:
            v[a1 + 1:b0] = True
            lo[a1 + 1:b0], hi[a1 + 1:b0] = lo[a1], hi[a1]
        else:
            gaps.append((a1 + 1, b0 - 1))
    pieces = []
    for i0, i1 in _runs(v):
        i = i0
        while i <= i1:
            j = i
            while j < i1:
                ml, mh = np.median(lo[max(i, j - 14):j + 1]), np.median(hi[max(i, j - 14):j + 1])
                ahead = range(j + 1, min(j + 6, i1 + 1))
                if len(ahead) >= 4 and all(abs(lo[k] - ml) > FACE_TOL or abs(hi[k] - mh) > FACE_TOL for k in ahead):
                    break
                j += 1
            pieces.append([i, j, float(np.median(lo[i:j + 1])), float(np.median(hi[i:j + 1]))])
            i = j + 1
    # tronçons trop courts : fondus dans le voisin le plus proche
    k = 0
    while len(pieces) > 1 and k < len(pieces):
        p = pieces[k]
        if p[1] - p[0] < 5:
            nb = [q for q in (pieces[k - 1] if k > 0 else None, pieces[k + 1] if k + 1 < len(pieces) else None)
                  if q is not None and (q[0] == p[1] + 1 or q[1] == p[0] - 1)]
            if nb:
                q = min(nb, key=lambda q: abs(q[2] - p[2]) + abs(q[3] - p[3]))
                q[0], q[1] = min(q[0], p[0]), max(q[1], p[1])
                pieces.pop(k)
                continue
        k += 1
    # voisins presque identiques : fusionnés
    out = []
    for p in pieces:
        if out and out[-1][1] + 1 == p[0] and abs(out[-1][2] - p[2]) <= 1.5 and abs(out[-1][3] - p[3]) <= 1.5:
            q = out[-1]
            w0, w1 = q[1] - q[0] + 1, p[1] - p[0] + 1
            q[2], q[3] = (q[2] * w0 + p[2] * w1) / (w0 + w1), (q[3] * w0 + p[3] * w1) / (w0 + w1)
            q[1] = p[1]
        else:
            out.append(p)
    return [(S[i] - 0.5, S[j] + 0.5, l, h) for i, j, l, h in out], [(S[i] - 0.5, S[j] + 0.5) for i, j in gaps]


def wall_scan(lv, p0, p1, t, facade_n=None, ext=12):
    """relève un mur sur le scan. facade_n : normale intérieure (façade, p0-p1 = face extérieure)."""
    a, b = np.array(p0, float), np.array(p1, float)
    Ln = np.linalg.norm(b - a)
    u = (b - a) / Ln
    tp = t * PXM
    if facade_n is not None:
        n = np.array(facade_n, float)
        O = np.arange(-14, tp + 26)
        S = np.arange(-4, Ln + 5)
        # trait fin dans l'épaisseur d'une façade épaisse = vitrage d'une baie, pas du mur
        lo, hi, wide = _faces(lv, a, u, n, S, O, tp / 2, tp / 2 + 3, minw=max(3, min(15, 0.45 * tp)))
    else:
        n = np.array([-u[1], u[0]])
        S = np.arange(-ext, Ln + ext + 1)
        O = np.arange(-(tp / 2 + 14), tp / 2 + 15)
        lo, hi, wide = _faces(lv, a, u, n, S, O, 0, tp / 2 + 10)
        c = (lo + hi) / 2
        sel = ~np.isnan(lo) & ~wide & (hi - lo < 2 * tp + 6)
        if sel.sum() > 0.3 * len(S) and t <= 0.12:  # un refend épais peut avoir des pans décalés : pas de redressement global
            # l'axe saisi n'est qu'approché : on le recale sur le trait (droite ajustée, deux passes)
            for _ in range(2):
                k1, k0 = np.polyfit(S[sel], c[sel], 1)
                r = c - (k0 + k1 * S)
                sel = sel & (np.abs(r) < max(2.5 * np.median(np.abs(r[sel])), 2))
            a = a + n * k0
            uu = u + n * k1
            sc = np.linalg.norm(uu)
            u = uu / sc
            n = np.array([-u[1], u[0]])
            Ln *= sc
            S = np.arange(-ext, Ln + ext + 1)
            lo, hi, wide = _faces(lv, a, u, n, S, O, 0, tp / 2 + 4)
        elif sel.sum() > 0.3 * len(S):
            # refend épais : sa direction est celle de la face la plus longue et la plus droite (un ressaut ne
            # fausse qu'une face) ; l'axe saisi peut être de travers de quelques pixels
            best = None
            for f in (lo, hi):
                s_ = sel.copy()
                for _ in range(3):
                    k1, k0 = np.polyfit(S[s_], f[s_], 1)
                    r = f - (k0 + k1 * S)
                    s_ = sel & (np.abs(r) < 2.0)
                    if s_.sum() < 10:
                        break
                if s_.sum() >= 10 and (best is None or s_.sum() > best[1]):
                    best = (k1, s_.sum())
            if best and best[1] > 0.3 * sel.sum():
                uu = u + n * best[0]
                sc = np.linalg.norm(uu)
                u = uu / sc
                n = np.array([-u[1], u[0]])
                Ln *= sc
                S = np.arange(-ext, Ln + ext + 1)
                lo, hi, wide = _faces(lv, a, u, n, S, O, 0, tp / 2 + 10)
    pieces, gaps = _pieces(S, lo, hi, wide)
    pieces = _regulier(pieces)
    if facade_n is None and t <= 0.25 and pieces:
        # une cloison a une seule épaisseur d'un bout à l'autre : ses faces sont deux droites (pas de cubes empilés)
        wts = [p[1] - p[0] for p in pieces]
        lo_, hi_ = _wmed([p[2] for p in pieces], wts), _wmed([p[3] for p in pieces], wts)
        pieces = [(p[0], p[1], lo_, hi_) for p in pieces]
        out = []
        for p in pieces:
            if out and abs(out[-1][1] - p[0]) < 1.01:
                out[-1] = (out[-1][0], p[1], lo_, hi_)
            else:
                out.append(p)
        pieces = out
    return {"a": a, "u": u, "n": n, "pieces": pieces, "gaps": gaps, "len": Ln, "facade": facade_n is not None, "t": t,
            "cover": sum(p[1] - p[0] for p in pieces) / max(Ln, 1)}


FACE_STEP = 7     # px (6 cm) : écart de face en dessous duquel c'est du bruit de scan, pas un ressaut
MIN_RUN = 47      # px (40 cm) : tronçon plus court = défaut du trait, aligné sur son voisin


def _wmed(vals, wts):
    i = np.argsort(vals)
    c = np.cumsum(np.asarray(wts)[i])
    return float(np.asarray(vals)[i][np.searchsorted(c, c[-1] / 2)])


def _regulier(pieces):
    """mise au propre d'un mur : faces droites, une épaisseur par mur ; un ressaut n'est gardé que s'il est franc
    (>= 5 cm) et long (>= 25 cm), comme un trumeau ou une pile"""
    if not pieces:
        return pieces
    P = [list(p) for p in pieces]
    # familles de faces : tronçons de même épaisseur au bruit près, même de part et d'autre d'une baie
    fam = []
    for p in sorted(P, key=lambda p: -(p[1] - p[0])):
        # même famille : épaisseur voisine ET même alignement (deux faces décalées ensemble = mur qui se décale, réel)
        f = next((f for f in fam if abs(f["lo"] - p[2]) <= FACE_STEP and abs(f["hi"] - p[3]) <= FACE_STEP
                  and abs(f["lo"] + f["hi"] - p[2] - p[3]) <= 10), None)
        if f is None:
            f = {"m": []}
            fam.append(f)
        f["m"].append(p)
        f["lo"] = _wmed([q[2] for q in f["m"]], [q[1] - q[0] for q in f["m"]])
        f["hi"] = _wmed([q[3] for q in f["m"]], [q[1] - q[0] for q in f["m"]])
    for f in fam:
        for q in f["m"]:
            q[2], q[3] = f["lo"], f["hi"]
    P.sort(key=lambda p: p[0])
    # tronçons courts collés à un voisin : prennent ses faces
    for k, p in enumerate(P):
        if p[1] - p[0] >= MIN_RUN:
            continue
        nb = [q for q in (P[k - 1] if k else None, P[k + 1] if k + 1 < len(P) else None)
              if q is not None and min(abs(q[1] - p[0]), abs(q[0] - p[1])) < 1.01 and q[1] - q[0] >= MIN_RUN]
        if nb:
            q = max(nb, key=lambda q: q[1] - q[0])
            p[2], p[3] = q[2], q[3]
    out = []
    for p in P:
        if out and abs(out[-1][1] - p[0]) < 1.01 and out[-1][2] == p[2] and out[-1][3] == p[3]:
            out[-1][1] = p[1]
        else:
            out.append(p)
    return [tuple(p) for p in out]


def _jonctions(WS, reach=30):
    """les murs qui s'approchent se touchent : chaque bout est prolongé dans son axe jusqu'à la face opposée du mur
    qu'il rencontre (angle ou T francs, sans dépasser) ; deux passes pour fermer les angles"""
    def body(ws, p):
        a, u, n = ws["a"], ws["u"], ws["n"]
        return Polygon([a + u * p[0] + n * p[2], a + u * p[1] + n * p[2], a + u * p[1] + n * p[3], a + u * p[0] + n * p[3]])

    for _ in range(2):
        bodies = [[body(ws, p) for p in ws["pieces"]] for ws in WS]
        for i, ws in enumerate(WS):
            if not ws["pieces"]:
                continue
            # seuls les murs qui croisent (plus de 20° d'écart) arrêtent ou prolongent un bout ; un mur dans le
            # prolongement (refend qui s'amincit) garde son épaisseur propre
            others = unary_union([g for j, bs in enumerate(bodies) if j != i and abs(WS[j]["u"] @ ws["u"]) < 0.94 for g in bs])
            a, u, n = ws["a"], ws["u"], ws["n"]
            P = [list(p) for p in ws["pieces"]]
            for k, sgn in ((0, -1), (len(P) - 1, 1)):
                p = P[k]
                s_end = p[0] if sgn < 0 else p[1]
                lo, hi = p[2] + 0.5, p[3] - 0.5
                if hi <= lo:
                    continue
                strip = Polygon([a + u * s_end + n * lo, a + u * (s_end + sgn * reach) + n * lo,
                                 a + u * (s_end + sgn * reach) + n * hi, a + u * s_end + n * hi])
                hit = others.intersection(strip)
                if hit.area < 4:
                    # bout qui ressort de 1 à 15 px derrière le mur traversé : recoupé au nu de ce mur
                    back = Polygon([a + u * s_end + n * lo, a + u * (s_end - sgn * 25) + n * lo,
                                    a + u * (s_end - sgn * 25) + n * hi, a + u * s_end + n * hi])
                    hb = others.intersection(back)
                    if hb.area > 4:
                        near = max(sgn * ((np.array(c) - a) @ u) for g in polys(hb) for c in g.exterior.coords)
                        stub = sgn * s_end - near
                        if 0.5 < stub < 15 and hb.area > 0.6 * (hi - lo) * (25 - stub):
                            if sgn < 0:
                                p[0] = -near
                            else:
                                p[1] = near
                    continue
                far = max(sgn * ((np.array(c) - a) @ u) for g in polys(hit) for c in g.exterior.coords)
                if sgn < 0:
                    p[0] = min(p[0], -far)
                else:
                    p[1] = max(p[1], far)
            ws["pieces"] = [tuple(p) for p in P]
            bodies[i] = [body(ws, p) for p in ws["pieces"]]


def _hit(p, d, q, e):
    """paramètre t de p + d.t sur la droite q + e.s"""
    den = d[0] * e[1] - d[1] * e[0]
    if abs(den) < 1e-9:
        return None
    w = q - p
    return (w[0] * e[1] - w[1] * e[0]) / den


NON_LU = ("hyp", "baie")      # éléments saisis sans lecture du scan : ils se posent sur les murs lus
COS_PROLONGE = math.cos(math.radians(20))  # en dessous de 20° d'écart, deux murs jointifs n'en font qu'un


def _axe(ws):
    """extrémités de l'axe d'un mur (milieu de ses faces), en px"""
    P = ws["pieces"]
    return (ws["a"] + ws["u"] * P[0][0] + ws["n"] * (P[0][2] + P[0][3]) / 2,
            ws["a"] + ws["u"] * P[-1][1] + ws["n"] * (P[-1][2] + P[-1][3]) / 2)


def _repose(ws, E0, E1):
    """élément non lu (une seule pièce) reposé sur un nouvel axe E0-E1, même épaisseur"""
    t = ws["pieces"][0][3] - ws["pieces"][0][2]
    Ln = float(np.linalg.norm(E1 - E0))
    u = (E1 - E0) / Ln
    ws.update(a=np.array(E0, float), u=u, n=np.array([-u[1], u[0]]), len=Ln, pieces=[(0.0, Ln, -t / 2, t / 2)])


def _pivote(ws, end, J):
    """mur lu dont un bout est ramené sur le point J (rotation autour de l'autre bout ; tronçons et baies gardés)"""
    P = ws["pieces"]
    k = 0 if end == 1 else -1
    s_f = P[0][0] if end == 1 else P[-1][1]
    c_f = (P[k][2] + P[k][3]) / 2
    F = ws["a"] + ws["u"] * s_f + ws["n"] * c_f
    v = (J - F) if end == 1 else (F - J)
    u = v / np.linalg.norm(v)
    n = np.array([-u[1], u[0]])
    if n @ ws["n"] < 0:
        n = -n
    a = F - u * s_f - n * c_f
    ws.update(a=a, u=u, n=n)
    s_j = (J - a) @ u
    if end == 1:
        P[-1] = (P[-1][0], s_j, P[-1][2], P[-1][3])
    else:
        P[0] = (s_j, P[0][1], P[0][2], P[0][3])
        ws["len"] = float(P[-1][1] - s_j)


def _bout(ws, end):
    p = ws["pieces"][0] if end == 0 else ws["pieces"][-1]
    return ws["a"] + ws["u"] * (p[0] if end == 0 else p[1]), p


def _prolonge(WS):
    """murs qui se prolongent (bouts jointifs, moins de 20° d'écart) : un seul mur. Une chaîne de tronçons prend une
    épaisseur commune (celle des tronçons lus sur le scan), un élément non lu se pose sur l'axe du mur lu qu'il
    prolonge, et les faces se raccordent à l'onglet : ni marche ni cassure."""
    pairs = []
    for i, A in enumerate(WS):
        if A["kind"] == "facade" or not A["pieces"]:
            continue
        for j, Bw in enumerate(WS):
            if j <= i or Bw["kind"] == "facade" or not Bw["pieces"] or abs(A["u"] @ Bw["u"]) < COS_PROLONGE:
                continue
            best = None
            for ea in (0, 1):
                for eb in (0, 1):
                    pa, qa = _bout(A, ea)
                    pb, qb = _bout(Bw, eb)
                    d = np.linalg.norm(pa - pb)
                    # et dans le même alignement : chaque bout à moins de 12 px de l'axe de l'autre (deux murs
                    # parallèles décalés ne se prolongent pas)
                    ca = A["a"] + A["n"] * (qa[2] + qa[3]) / 2
                    cb = Bw["a"] + Bw["n"] * (qb[2] + qb[3]) / 2
                    lat = min(abs((pa - cb) @ Bw["n"]), abs((pb - ca) @ A["n"]))
                    # bouts à moins de 25 cm : les tronçons lus débordent de quelques px au-delà du sommet saisi
                    lmax = 20 if A.get("src") == "hyp" or Bw.get("src") == "hyp" else 12  # cloison supposée : approchée
                    if lat <= lmax and d <= max(30, qa[3] - qa[2] + qb[3] - qb[2]) and (best is None or d < best[0]):
                        best = (d, ea, eb)
            if best:
                pairs.append((i, best[1], j, best[2]))
    # chaînes : une épaisseur par chaîne, fixée avant toute coupe
    grp = list(range(len(WS)))

    def racine(k):
        while grp[k] != k:
            k = grp[k]
        return k
    for i, _, j, _ in pairs:
        grp[racine(j)] = racine(i)
    chaines = {}
    for i, _, j, _ in pairs:
        for k in (i, j):
            chaines.setdefault(racine(k), set()).add(k)
    for ks in chaines.values():
        lus = [k for k in ks if WS[k].get("src") not in NON_LU] or list(ks)
        Ls = [WS[k]["pieces"][-1][1] - WS[k]["pieces"][0][0] for k in lus]
        ts = [np.median([p[3] - p[2] for p in WS[k]["pieces"]]) for k in lus]
        tc = float(np.dot(ts, Ls) / sum(Ls))
        for k in ks:
            W_ = WS[k]
            W_["pieces"] = [(p[0], p[1], (p[2] + p[3]) / 2 - tc / 2, (p[2] + p[3]) / 2 + tc / 2) for p in W_["pieces"]]
    # un élément non lu prend l'axe du mur qu'il prolonge (le plus court des deux si aucun n'est lu)
    for i, ea, j, eb in pairs:
        A, Bw = WS[i], WS[j]
        na, nb = A.get("src") in NON_LU, Bw.get("src") in NON_LU
        if not na and not nb:
            # deux tronçons lus : leurs axes se rejoignent en un sommet commun (le décalage de quelques px est du
            # bruit de lecture, un mur continu n'a pas de cran)
            (pa, qa), (pb, qb) = _bout(A, ea), _bout(Bw, eb)
            ca, cb = pa + A["n"] * (qa[2] + qa[3]) / 2, pb + Bw["n"] * (qb[2] + qb[3]) / 2
            if abs((ca - cb) @ Bw["n"]) < 0.5 and abs((cb - ca) @ A["n"]) < 0.5:
                continue
            J = None
            if abs(A["u"] @ Bw["u"]) < math.cos(math.radians(3)):
                t = _hit(ca, A["u"], cb, Bw["u"])
                if t is not None:
                    J = ca + A["u"] * t
                    if np.linalg.norm(J - ca) > 30 or np.linalg.norm(J - cb) > 30:
                        J = None
            if J is None:
                J = (ca + cb) / 2
            _pivote(A, ea, J)
            _pivote(Bw, eb, J)
            continue
        if na and nb:
            mv = (i, ea, j) if A["len"] <= Bw["len"] else (j, eb, i)
        else:
            mv = (i, ea, j) if na else (j, eb, i)
        Mw, em, F = WS[mv[0]], mv[1], WS[mv[2]]
        E0, E1 = _axe(Mw)
        Fa, _ = _axe(F)
        P = E1 if em else E0
        proj = Fa + F["u"] * ((P - Fa) @ F["u"])
        if abs(Mw["u"] @ F["u"]) > math.cos(math.radians(6)):
            # même direction au relevé près : c'est le même mur, l'élément saisi prend toute la droite du mur lu
            _repose(Mw, Fa + F["u"] * ((E0 - Fa) @ F["u"]), Fa + F["u"] * ((E1 - Fa) @ F["u"]))
        elif 0.3 < np.linalg.norm(proj - P) < 20:
            _repose(Mw, *((E0, proj) if em else (proj, E1)))
    joints = set()
    for i, ea, j, eb in pairs:
        A, Bw = WS[i], WS[j]
        pa, qa = _bout(A, ea)
        pb, qb = _bout(Bw, eb)
        tc = qa[3] - qa[2]
        na_lo, na_hi = A["a"] + A["n"] * qa[2], A["a"] + A["n"] * qa[3]
        # côté « lo » de A correspond au côté « lo » de B si leurs normales vont dans le même sens
        same = A["n"] @ Bw["n"] > 0
        nb_lo, nb_hi = Bw["a"] + Bw["n"] * qb[2], Bw["a"] + Bw["n"] * qb[3]
        if not same:
            nb_lo, nb_hi = nb_hi, nb_lo
        t_lo = _hit(na_lo, A["u"], nb_lo, Bw["u"])
        t_hi = _hit(na_hi, A["u"], nb_hi, Bw["u"])
        P_lo = P_hi = None
        if t_lo is not None and t_hi is not None:
            P_lo, P_hi = na_lo + A["u"] * t_lo, na_hi + A["u"] * t_hi
            if max(np.linalg.norm(P_lo - pa), np.linalg.norm(P_hi - pa)) > 3 * tc + 30:
                P_lo = None
        if P_lo is None:  # quasi alignés : coupe commune d'équerre au milieu des deux bouts
            m = (pa + pb) / 2
            sm = (m - A["a"]) @ A["u"]
            P_lo, P_hi = A["a"] + A["u"] * sm + A["n"] * qa[2], A["a"] + A["u"] * sm + A["n"] * qa[3]
        A[f"cut{ea}"] = (P_lo, P_hi)
        Bw[f"cut{eb}"] = (P_lo, P_hi) if same else (P_hi, P_lo)
        joints |= {(i, ea), (j, eb)}
    return joints


def _vjonctions(WS, back=25, fwd=35, maxmove=45, blocs=()):
    """jonctions vectorielles : chaque bout de cloison qui rencontre un autre mur (plus de 20° d'écart) est coupé sur
    la face la plus éloignée de ce mur. Ses deux faces sont prolongées ou raccourcies jusqu'à cette droite : angle,
    T ou croisement francs, sans manque ni surplus, quel que soit l'angle."""
    joints = _prolonge(WS)
    bodies = []
    for j, ws in enumerate(WS):
        a, u, n = ws["a"], ws["u"], ws["n"]
        if ws["kind"] == "facade":
            bodies.append((j, ws["band"].buffer(0), [(a, u), (a + n * ws["tdom_px"], u)]))
            for s0, s1, lo, hi in ws["pieces"]:
                bodies.append((j, _pxpoly(ws, s0, s1, lo, hi).buffer(0), [(a + n * hi, u)]))
        else:
            for s0, s1, lo, hi in ws["pieces"]:
                bodies.append((j, _pxpoly(ws, s0, s1, lo, hi).buffer(0), [(a + n * lo, u), (a + n * hi, u)]))
    for k, g in enumerate(blocs):
        c = [np.array(q) for q in list(g.exterior.coords)[:-1]]
        bodies.append((-1 - k, g, [(c[m], (c[(m + 1) % len(c)] - c[m]) / max(np.linalg.norm(c[(m + 1) % len(c)] - c[m]), 1e-9))
                                   for m in range(len(c))]))
    for i, ws in enumerate(WS):
        if ws["kind"] == "facade" or not ws["pieces"]:
            continue
        a, u, n = ws["a"], ws["u"], ws["n"]
        # un encadrement de porte saisi est toujours tenu par un mur : son bout libre va chercher le mur le plus proche
        fw, mm = (70, 75) if ws.get("src") == "baie" else (fwd, maxmove)
        for end, sgn in ((0, -1), (1, 1)):
            if (i, end) in joints:
                continue
            p = ws["pieces"][0] if end == 0 else ws["pieces"][-1]
            s_end = p[0] if end == 0 else p[1]
            lo, hi = p[2], p[3]
            win = Polygon([a + u * (s_end - sgn * back) + n * lo, a + u * (s_end + sgn * fw) + n * lo,
                           a + u * (s_end + sgn * fw) + n * hi, a + u * (s_end - sgn * back) + n * hi])
            best = None
            for j, poly, faces in bodies:
                if j == i or (j >= 0 and abs(WS[j]["u"] @ u) >= COS_PROLONGE):
                    continue
                ar = poly.intersection(win).area
                if ar > 4 and (best is None or ar > best[0]):
                    best = (ar, j)
            if not best:
                continue
            faces = [f for j, poly, fs in bodies if j == best[1] for f in fs]
            body = unary_union([poly for j, poly, fs in bodies if j == best[1]]).buffer(2)
            cand = []
            for q, e in faces:
                t_lo, t_hi = _hit(a + n * lo, u, q, e), _hit(a + n * hi, u, q, e)
                if t_lo is None or t_hi is None:
                    continue
                avg = (t_lo + t_hi) / 2
                P_lo, P_hi = a + u * t_lo + n * lo, a + u * t_hi + n * hi
                # la face rencontrée ne compte que là où le mur existe : pas de pointe prolongée dans le vide
                if abs(avg - s_end) <= mm and body.contains(Point(*P_lo)) and body.contains(Point(*P_hi)):
                    cand.append((avg, P_lo, P_hi))
            if not cand:
                continue
            avg, P_lo, P_hi = max(cand, key=lambda c: sgn * c[0])
            ws[f"cut{end}"] = (P_lo, P_hi)


def _pxpoly(ws, s0, s1, lo, hi):
    a, u, n = ws["a"], ws["u"], ws["n"]
    return Polygon([a + u * s0 + n * lo, a + u * s1 + n * lo, a + u * s1 + n * hi, a + u * s0 + n * hi])


def _elem_polys(ws):
    """polygones d'un mur (px) : tronçons à faces droites, bouts coupés sur les murs rencontrés"""
    a, u, n = ws["a"], ws["u"], ws["n"]
    out = []
    P = ws["pieces"]
    for k, (s0, s1, lo, hi) in enumerate(P):
        A0, B0 = a + u * s0 + n * lo, a + u * s0 + n * hi
        A1, B1 = a + u * s1 + n * lo, a + u * s1 + n * hi
        if k == 0 and "cut0" in ws:
            A0, B0 = ws["cut0"]
        if k == len(P) - 1 and "cut1" in ws:
            A1, B1 = ws["cut1"]
        g = Polygon([A0, A1, B1, B0]).buffer(0)
        out += [q for q in polys(g) if q.area > 1]
    return out


def _pxrect(ws, s0, s1, o0, o1):
    a, u, n = ws["a"], ws["u"], ws["n"]
    return Polygon(M_px(ws["lv"], [a + u * s0 + n * o0, a + u * s1 + n * o0, a + u * s1 + n * o1, a + u * s0 + n * o1]))


def M_px(lv, pts):
    return [W(lv, tuple(p)) for p in pts]


def _angles(lv):
    """directions du bâtiment à ce niveau (façades et murs saisis, et leurs perpendiculaires), en radians mod pi"""
    out = []
    for (x0, y0, x1, y1), *_ in R.OUT[lv]:
        out.append(math.atan2(y1 - y0, x1 - x0))
    for item in R.MURS.get(lv, []):
        pts = item[0]
        for p, q in zip(pts, pts[1:]):
            out.append(math.atan2(q[1] - p[1], q[0] - p[0]))
    out += [a + math.pi / 2 for a in out]
    return [a % math.pi for a in out]


def _snap_poly(pts, angles, tol=math.radians(15), lmin=8):
    """contour de maçonnerie redressé : chaque côté prend la direction du bâtiment la plus proche, les angles
    deviennent des intersections franches de droites"""
    P = Polygon(pts).buffer(0)
    if P.is_empty or not isinstance(P, Polygon):
        return P
    c = list(P.exterior.coords)[:-1]
    lines = []
    for i in range(len(c)):
        a, b = np.array(c[i]), np.array(c[(i + 1) % len(c)])
        L = np.linalg.norm(b - a)
        if L < lmin:
            continue
        ang = math.atan2(b[1] - a[1], b[0] - a[0]) % math.pi
        best = min(angles, key=lambda t: min(abs(t - ang), math.pi - abs(t - ang)))
        if min(abs(best - ang), math.pi - abs(best - ang)) < tol:
            ang = best
        lines.append(((a + b) / 2, np.array([math.cos(ang), math.sin(ang)])))
    out = []
    for (p1, u1), (p2, u2) in zip(lines, lines[1:] + lines[:1]):
        if abs(u1[0] * u2[1] - u1[1] * u2[0]) < math.sin(math.radians(8)):
            continue
        out.append(line_inter(p1, u1, p2, u2))
    if len(out) < 3:
        return P
    Q = Polygon(out).buffer(0)
    if Q.is_empty or abs(Q.area - P.area) > 0.2 * P.area:
        return P
    return Q if isinstance(Q, Polygon) else max(polys(Q), key=lambda g: g.area)


def block_scan(lv, poly):
    """maçonnerie pleine (pile, conduit) : contour du noir du scan dans le polygone saisi (élargi de 6 px)"""
    import cv2
    P = Polygon(poly).buffer(6)
    x0, y0, x1, y1 = [int(v) for v in P.bounds]
    sub = mask(lv)[y0:y1 + 1, x0:x1 + 1].copy()
    keep = Image.new("L", (sub.shape[1], sub.shape[0]), 0)
    ImageDraw.Draw(keep).polygon([(x - x0, y - y0) for x, y in P.exterior.coords], fill=255)
    sub &= np.asarray(keep) > 0
    cs, _ = cv2.findContours(sub.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    out = []
    for c in cs:
        if cv2.contourArea(c) < 60:
            continue
        ap = cv2.approxPolyDP(c, 3.5, True)[:, 0, :]
        if len(ap) >= 3:
            g = _snap_poly([(x + x0, y + y0) for x, y in ap], _angles(lv))
            # pointes de moins de 8 cm laissées par le contour du scan : une pile n'a pas d'épine
            g = g.buffer(-5, join_style="mitre").buffer(5, join_style="mitre").intersection(g)
            out += [q for q in polys(g) if q.area > 60]
    # le noir du scan déborde du contour saisi (cote, flèche, chiffre collés) : 3 px de marge au plus
    return unary_union(out).intersection(Polygon(poly).buffer(3, join_style="mitre")) if out else Polygon(poly)


# ---------------------------------------------------------------------- battants de porte
CIRC = {"palier", "entree", "hall", "degagement"}


PORTE_MAX = 0.83
GARDE_CORPS = {"coursive"}   # natures de façade rendues en garde-corps (coursive à l'air libre)


def swing(lv, o, wall, inner, rooms, battus=()):
    """choisit charnière et sens d'ouverture pour que le battant ne touche aucun mur ; angle réduit sinon"""
    if o["type"] not in ("porte", "porte_ext", "porte_vitrine"):
        return
    e, (s1, s2) = o["e"], o["s"]
    wl = min(o["w"] - 0.03, 0.9) if o["type"] == "porte_vitrine" else o["w"] - 0.03
    obst = unary_union([wall.difference(o["cut"].buffer(0.01)).buffer(-0.004)] + [b for b in battus])
    free = inner.difference(wall).buffer(0.01)
    best = None
    sides = [1] if e["kind"] == "facade" else [1, -1]
    vers = o.get("vers")
    for sg in sides:
        if vers is not None and e["kind"] != "facade" and (np.array(vers) - e["a"]) @ (e["n"] * sg) < 0:
            continue  # sens imposé par une correction
        for hs, du in ((s1, 1), (s2, -1)):
            if e["kind"] == "facade":
                off = e["t"]
            else:
                off = sg * e["t"] / 2
            dn = e["n"] * sg if e["kind"] != "facade" else e["n"]
            dir_u = e["u"] * du
            # le jambage peut mordre de quelques centimètres sur la baie : la paumelle se pose contre lui
            for inset in (0.0, 0.03, 0.06):
                hinge = e["a"] + e["u"] * hs + e["n"] * off + dir_u * inset
                wle = wl - inset
                ok = False
                for ang in (90, 80, 70, 60, 50, 40, 30):
                    pts = [hinge] + [hinge + (math.cos(math.radians(a)) * dir_u + math.sin(math.radians(a)) * dn) * wle
                                     for a in np.linspace(0, ang, 10)]
                    sweep = Polygon(pts).buffer(0.005)
                    # tolérance de quelques cm² : le vantail rasant le chambranle n'est pas une collision
                    if sweep.intersection(obst).area > 0.0015 or sweep.buffer(-0.02).difference(free).area > 0.004:
                        continue
                    side_pt = Point(hinge + dn * 0.4 + dir_u * wle / 2)
                    room = next((r for r in rooms if r["poly"].contains(side_pt)), None)
                    pref = 0 if (room and room["type"] not in CIRC) else (1 if room and room["poly"].area >= 3 else 2)
                    score = (0 if ang >= 70 else 1, pref, -ang, inset)
                    if best is None or score < best[0]:
                        best = (score, hinge, dir_u, dn, ang, wle)
                    ok = True
                    break
                if ok:
                    break
    if best is None:
        print(f"  ! {lv} porte {o['type']} sans place pour un battant : laissée en passage ouvert")
        o["leaf"] = None
        return
    _, hinge, dir_u, dn, ang, wl = best
    o["leaf"] = {"hinge": [round(v, 4) for v in hinge], "du": [round(v, 5) for v in dir_u], "dn": [round(v, 5) for v in dn],
                 "wl": round(wl, 3), "ang": ang}


# ---------------------------------------------------------------------- un niveau
def _ep_voisins(WS, pts, r=20):
    """épaisseur (m) des cloisons lues qui touchent ces points : une baie prend celle des murs qui la tiennent"""
    ts = []
    for ws in WS:
        if ws["kind"] == "facade" or ws.get("src") in NON_LU:
            continue
        for s0, s1, lo, hi in ws["pieces"]:
            if any(_pxpoly(ws, s0, s1, lo, hi).distance(Point(*p)) < r for p in pts):
                ts.append(hi - lo)
    return float(np.median(ts)) / PXM if ts else None


def _jambages(lv, ws):
    """longueur (px) des jambages dessinés à chaque bout d'une baie : trait noir plein dans l'épaisseur, depuis le bout"""
    a, u, n = ws["a"], ws["u"], ws["n"]
    s0, s1, lo, hi = ws["pieces"][0]
    m = mask(lv)
    S = np.arange(s0, s1 + 0.5)
    # un jambage est souvent dessiné en T (retour d'équerre au bout du mur) : tout trait dans l'épaisseur compte
    O = np.arange(lo - 3, hi + 3.5)
    pts = a[None, None, :] + u[None, None, :] * S[:, None, None] + n[None, None, :] * O[None, :, None]
    x = np.clip(np.round(pts[..., 0]).astype(int), 0, m.shape[1] - 1)
    y = np.clip(np.round(pts[..., 1]).astype(int), 0, m.shape[0] - 1)
    plein = m[y, x].any(axis=1)
    d = int(np.argmin(plein)) if not plein.all() else len(S)
    f = int(np.argmin(plein[::-1])) if not plein.all() else len(S)
    return float(d), float(f)


def _libre(e, s1, s2, wall_nb, pas=0.01):
    """portion de l'ouverture hors des murs qui la croisent (un mur traversé déborde de part et d'autre des faces)"""
    from shapely.prepared import prep
    P = prep(wall_nb)
    ss = np.arange(s1, s2 + 1e-9, pas)

    def mur(v, sg):  # mur qui part de ce côté : présent à 3 cm et à 10 cm des faces
        if e["kind"] == "facade":  # façade : seul le côté intérieur compte, à partir de la face intérieure
            return sg > 0 and all(P.contains(Point(*(e["a"] + e["u"] * v + e["n"] * (e["t"] + d)))) for d in (0.03, 0.10))
        return all(P.contains(Point(*(e["a"] + e["u"] * v + e["n"] * sg * (e["t"] / 2 + d)))) for d in (0.03, 0.10))
    ok = [not (mur(v, 1) or mur(v, -1)) for v in ss]
    best, k0 = None, None
    for k, v in enumerate(ok + [False]):
        if v and k0 is None:
            k0 = k
        elif not v and k0 is not None:
            if best is None or k - k0 > best[1] - best[0]:
                best = (k0, k)
            k0 = None
    if not best or best[1] - best[0] < 2:
        return s1, s2
    return float(ss[best[0]]), float(ss[best[1] - 1])


def _vantail(typ, w):
    """largeur de porte dans une ouverture de w m : 83 cm au plus, encadrement de 6 cm au moins de chaque côté"""
    return w if typ != "porte" else min(w, max(min(w - 0.12, PORTE_MAX), 0.6))


def _elem_world(lv, a, u, n, o_face, t_m, kind, nat=None):
    """repère monde d'un mur : a = point de l'axe (cloison) ou de la face extérieure (façade) à s = 0"""
    q0 = np.array(W(lv, tuple(a + n * o_face)))
    qu = np.array(W(lv, tuple(a + n * o_face + u * 50)))
    qn = np.array(W(lv, tuple(a + n * o_face + n * 50)))
    uw = (qu - q0) / np.linalg.norm(qu - q0)
    nw = (qn - q0) / np.linalg.norm(qn - q0)
    return {"kind": kind, "nat": nat, "a": q0, "u": uw, "n": nw, "t": t_m}


def _open_from_elem(typ, e, s1, s2, wall, dist=0.0):
    if e["kind"] == "facade":
        o0, o1 = -0.05, e["t"] + 0.05
    else:
        o0, o1 = -e["t"] / 2 - 0.05, e["t"] / 2 + 0.05
    rect = Polygon([e["a"] + e["u"] * s + e["n"] * o for s, o in ((s1, o0), (s2, o0), (s2, o1), (s1, o1))])
    return {"type": typ, "rect": rect, "cut": rect.intersection(wall), "u": e["u"], "n": e["n"], "w": s2 - s1, "s": (s1, s2),
            "e": e, "c": e["a"] + e["u"] * (s1 + s2) / 2 + e["n"] * (o0 + o1) / 2, "facade": e["kind"] == "facade",
            "t": e["t"], "dist": dist}


def _open_from_gap(lv, typ, g, wall):
    ws = g["ws"]
    if typ in ("porte", "porte_ext"):
        # porte plus étroite que l'interruption : centrée, le reste en encadrement (le rectangle de l'interruption
        # fait déjà partie du mur)
        wpx = g["s1"] - g["s0"]
        wc = min(wpx, max(min(wpx - 0.12 * PXM, PORTE_MAX * PXM), 0.6 * PXM)) if typ == "porte" else wpx
        if wc < wpx - 1:
            c = (g["s0"] + g["s1"]) / 2
            g = dict(g, s0=c - wc / 2, s1=c + wc / 2)
    a, u, n = ws["a"], ws["u"], ws["n"]
    if ws["kind"] == "facade":
        e = _elem_world(lv, a + u * g["s0"], u, n, g["o0"], 0, "facade", ws.get("nat"))
    else:
        e = _elem_world(lv, a + u * g["s0"], u, n, (g["o0"] + g["o1"]) / 2, 0, "mur")
    q_beg = np.array(W(lv, tuple(a + u * g["s0"] + n * g["o0"])))
    q_end = np.array(W(lv, tuple(a + u * g["s1"] + n * g["o0"])))
    q_in = np.array(W(lv, tuple(a + u * g["s0"] + n * g["o1"])))
    w = float(np.linalg.norm(q_end - q_beg))
    e["t"] = float(np.linalg.norm(q_in - q_beg))
    rect = _pxrect(ws, g["s0"], g["s1"], g["o0"] - 1.5, g["o1"] + 1.5)
    c = np.array(g["rect"].centroid.coords[0])
    return {"type": typ, "rect": g["rect"], "cut": rect.intersection(wall), "u": e["u"], "n": e["n"], "w": w, "s": (0.0, w),
            "e": e, "c": c, "facade": ws["kind"] == "facade", "t": e["t"], "dist": 0.0}


def build(lv):
    ring = [(np.array(p, float), t, k) for p, t, k, nm in RING[lv]]
    ring_px = Polygon([tuple(p) for p, t, k in ring]).buffer(0)
    outer_ring = Polygon(M(lv, [tuple(p) for p, t, k in ring])).buffer(0)
    if not isinstance(outer_ring, Polygon):
        outer_ring = max(polys(outer_ring), key=lambda g: g.area)
    WS, parts, gaps, elems, notes = [], [], [], [], []
    for i, (p, t, k) in enumerate(ring):
        a, b = p, ring[(i + 1) % len(ring)][0]
        u = (b - a) / np.linalg.norm(b - a)
        nn = np.array([-u[1], u[0]])
        if not ring_px.contains(Point(*((a + b) / 2 + nn * 4))):
            nn = -nn
        ws = wall_scan(lv, a, b, t, facade_n=nn)
        ws.update(lv=lv, kind="facade", nat=k)
        WS.append(ws)
        elems.append(dict(_elem_world(lv, a, u, nn, 0, t, "facade", k), L=float(np.linalg.norm(b - a)) / PXM))
    hyp_walls = []
    for item in R.MURS.get(lv, []):
        pts, t = item[0], item[1]
        flag = item[2] if len(item) > 2 else None
        if flag == "hyp":
            hyp_walls.append((pts, t))
            continue
        for i in range(len(pts) - 1):
            ws = wall_scan(lv, pts[i], pts[i + 1], t)
            ws.update(lv=lv, kind="mur")
            if flag == "plein":  # trait interrompu par la mauvaise qualité du scan, pas par une baie
                P = ws["pieces"]
                wts = [p[1] - p[0] for p in P]
                ws["pieces"] = [(P[0][0], P[-1][1], _wmed([p[2] for p in P], wts), _wmed([p[3] for p in P], wts))]
                ws["gaps"] = []
                ws["cover"] = 1.0
            if ws["cover"] < 0.3:
                notes.append(f"  ! {lv} cloison {pts[i]}-{pts[i + 1]} presque absente du scan ({ws['cover']:.0%}) : gardée telle que saisie")
                hyp_walls.append(([pts[i], pts[i + 1]], t))
                continue
            WS.append(ws)
            elems.append(dict(_elem_world(lv, ws["a"], ws["u"], ws["n"], 0, t, "mur"), L=ws["len"] / PXM))
    # --- assemblage vectoriel : chaque mur = deux droites (ses faces) ; à chaque rencontre, le bout est coupé sur la
    # face du mur rencontré (intersection de droites), jamais par un rectangle d'équerre qui déborde
    tp_list = []
    for ws in WS[:len(ring)]:
        fam = {}
        for s0, s1, lo, hi in ws["pieces"]:
            fam[hi] = fam.get(hi, 0) + (s1 - s0)
        # ceinture : la plus faible épaisseur qui règne sur au moins 50 cm ; les crans du scan sont comblés
        tp_list.append(min([h for h, L in fam.items() if L >= 60] or [max(fam, key=fam.get)]) if fam else ws["t"] * PXM)
    ring_pts = [p for p, t, k in ring]
    inset_px = inset_ring(ring_pts, tp_list)
    for i, ws in enumerate(WS[:len(ring)]):
        ws["tdom_px"] = tp_list[i]
        ws["band"] = Polygon([ring_pts[i], ring_pts[(i + 1) % len(ring)], inset_px[(i + 1) % len(ring)], inset_px[i]])
        i1 = (i + 1) % len(ring)
        ws["deep"] = Polygon([ring_pts[i], ring_pts[i1], ring_pts[i1] + (np.array(inset_px[i1]) - ring_pts[i1]) * 4,
                              ring_pts[i] + (np.array(inset_px[i]) - ring_pts[i]) * 4]).buffer(0)
    # interruptions (baies) relevées avant d'épurer les tronçons de façade
    for ws in WS:
        for s0, s1 in ws["gaps"]:
            nb = [p for p in ws["pieces"] if abs(p[1] - s0) < 1.01 or abs(p[0] - s1) < 1.01]
            o0, o1 = min(p[2] for p in nb), max(p[3] for p in nb)
            if ws["kind"] == "facade":
                o0, o1 = min(o0, 0.0), max(o1, ws["tdom_px"])
            gaps.append({"ws": ws, "s0": s0, "s1": s1, "o0": o0, "o1": o1, "rect": _pxrect(ws, s0, s1, o0, o1)})
    # façade : la ceinture porte l'épaisseur courante ; seuls les trumeaux nettement plus épais s'y ajoutent
    for ws in WS[:len(ring)]:
        ws["pieces"] = [(s0, s1, 0.0, hi) for s0, s1, lo, hi in ws["pieces"] if hi > ws["tdom_px"] + FACE_STEP]
    # cloisons supposées et baies : mêmes éléments vectoriels, sans lecture du scan
    baies = [o for o in R.OUV.get(lv, []) if "baie" in o[3:]]
    extra = [(pts, t, "hyp") for pts, t in hyp_walls] + [([o[1], o[2]], _ep_voisins(WS, [o[1], o[2]]) or 0.08, "baie")
                                                         for o in baies]
    baie_ws = []
    for pts, t, kind in extra:
        for i in range(len(pts) - 1):
            a, b = np.array(pts[i], float), np.array(pts[i + 1], float)
            Ln = float(np.linalg.norm(b - a))
            u = (b - a) / Ln
            n = np.array([-u[1], u[0]])
            tp = t * PXM
            WS.append({"a": a, "u": u, "n": n, "pieces": [(0.0, Ln, -tp / 2, tp / 2)], "gaps": [], "len": Ln, "facade": False,
                       "t": t, "lv": lv, "kind": "mur", "src": kind})
            if kind == "hyp":
                elems.append(dict(_elem_world(lv, a, u, n, 0, t, "mur"), L=Ln / PXM, ws=WS[-1]))
            else:
                baie_ws.append(WS[-1])
    blocs_px = [block_scan(lv, B) for B in R.BLOCS.get(lv, [])]
    if blocs_px:
        # trumeau de façade pris dans une pile : la pile fait foi (sinon pointe en biais le long de la bissectrice)
        bu = unary_union(blocs_px).buffer(4)
        for ws in WS[:len(ring)]:
            ws["pieces"] = [p for p in ws["pieces"]
                            if _pxpoly(ws, *p).intersection(bu).area < 0.5 * max(_pxpoly(ws, *p).area, 1e-9)]
    _vjonctions(WS, blocs=[q for g in blocs_px for q in polys(g)])
    for k, el in enumerate(elems):  # cloisons supposées reposées sur les murs qu'elles prolongent
        if "ws" in el:
            ws = el["ws"]
            t = (ws["pieces"][0][3] - ws["pieces"][0][2]) / PXM
            elems[k] = dict(_elem_world(lv, ws["a"], ws["u"], ws["n"], 0, t, "mur"), L=ws["len"] / PXM)
    for g in gaps:
        ws = g["ws"]
        if ws["kind"] == "facade":
            continue
        nb = [p for p in ws["pieces"] if abs(p[1] - g["s0"]) < 1.01 or abs(p[0] - g["s1"]) < 1.01]
        if nb:
            g["o0"], g["o1"] = min(p[2] for p in nb), max(p[3] for p in nb)
            g["rect"] = _pxrect(ws, g["s0"], g["s1"], g["o0"], g["o1"])
    ins = Polygon(M(lv, inset_px))
    rp = Polygon(M(lv, ring_pts)).buffer(0)
    if ins.is_valid:
        parts.append(rp.difference(ins))
    else:  # côté très court : l'anneau intérieur se croise ; ceinture = bandes des façades, rognées au contour
        parts.append(unary_union([Polygon(M_px(lv, list(ws["band"].exterior.coords)[:-1])).buffer(0)
                                  for ws in WS[:len(ring)]]).intersection(rp))
    baie_polys, baie_polys_px = [], []
    for ws in WS:
        for g in _elem_polys(ws):
            if "deep" in ws:
                g = g.intersection(ws["deep"])
                if g.is_empty or not isinstance(g, Polygon):
                    continue
            (baie_polys if ws.get("src") == "baie" else parts).append(Polygon(M_px(lv, list(g.exterior.coords)[:-1])))
            if ws.get("src") == "baie":
                baie_polys_px.append(g)
    for g in gaps:
        parts.append(g["rect"])
    for B in R.BLOCS.get(lv, []):
        pass
    for g in blocs_px:
        parts += [Polygon(M(lv, list(q.exterior.coords)[:-1])) for q in polys(g)]
    # fermeture de 2 cm : comble fentes et crans laissés entre deux murs, angles vifs conservés
    wall_nb = unary_union([g.buffer(0) for g in parts]).buffer(0.02, join_style="mitre").buffer(-0.02, join_style="mitre")
    wall = unary_union([wall_nb] + [g.buffer(0) for g in baie_polys])
    wall = wall.intersection(outer_ring)
    out_u = unary_union([outer_ring, wall])
    outer = Polygon(max(polys(out_u), key=lambda g: g.area).exterior)
    # coursive : le trait fin qui la borde côté vide est un garde-corps, pas un mur (passage à l'air libre)
    garde_corps = []
    bands = [Polygon(M_px(lv, list(ws["band"].exterior.coords)[:-1])).buffer(0) for ws in WS[:len(ring)]]
    for i, ws in enumerate(WS[:len(ring)]):
        if ws.get("nat") not in GARDE_CORPS or ws["t"] > 0.10:  # trait fin seulement : un mur épais reste un mur
            continue
        autres = unary_union([b for j, b in enumerate(bands) if j != i and (WS[j].get("nat") not in GARDE_CORPS or WS[j]["t"] > 0.10)])
        g = bands[i].difference(autres).intersection(wall)
        i1 = (i + 1) % len(ring)
        c0 = (np.array(ring_pts[i]) + np.array(inset_px[i])) / 2
        c1 = (np.array(ring_pts[i1]) + np.array(inset_px[i1])) / 2
        if g.area > 0.01:
            garde_corps.append({"poly": g, "ligne": LineString(M_px(lv, [c0, c1]))})

    # ouvertures : chaque ouverture saisie prend l'interruption du trait qui la porte ; sinon posée sur le mur le plus proche
    opens, used = [], set()
    for item in R.OUV.get(lv, []):
        typ, p1, p2 = item[:3]
        vers = next((x["vers"] for x in item[3:] if isinstance(x, dict) and "vers" in x), None)
        n_avant = len(opens)
        if "baie" in item[3:]:
            k = [b for b in R.OUV.get(lv, []) if "baie" in b[3:]].index(item)
            bw = baie_ws[k]
            E0, E1 = _axe(bw)
            q1, q2 = np.array(W(lv, tuple(E0))), np.array(W(lv, tuple(E1)))
            u = (q2 - q1) / np.linalg.norm(q2 - q1)
            e = {"kind": "mur", "a": q1, "u": u, "n": np.array([-u[1], u[0]]),
                 "t": (bw["pieces"][0][3] - bw["pieces"][0][2]) / PXM}
            w = float(np.linalg.norm(q2 - q1))
            # une porte est toujours tenue par un mur : elle se pose entre les jambages dessinés, hors des murs qui
            # croisent la baie, vantail de largeur courante (83 cm au plus) centré, le reste de la baie en encadrement
            j0, j1 = _jambages(lv, bw)
            a0, a1 = _libre(e, j0 / PXM, w - j1 / PXM, wall_nb)
            wc = _vantail(typ, a1 - a0)
            s1 = (a0 + a1 - wc) / 2
            o = _open_from_elem(typ, e, s1, s1 + wc, wall)
            bp = unary_union([Polygon(M_px(lv, list(g.exterior.coords)[:-1])).buffer(0) for g in _elem_polys(bw)])
            o["cut"] = bp.intersection(o["rect"].buffer(0.002)).difference(wall_nb).buffer(0)
            o["vers"] = np.array(W(lv, vers)) if vers else None
            opens.append(o)
            continue
        m = (np.array(p1, float) + np.array(p2, float)) / 2
        best = None
        for gi, g in enumerate(gaps):
            ws = g["ws"]
            s, o = (m - ws["a"]) @ ws["u"], (m - ws["a"]) @ ws["n"]
            ds = max(g["s0"] - s, s - g["s1"], 0)
            do = max(g["o0"] - o, o - g["o1"], 0)
            if ds < 30 and do < 18 and gi not in used:
                sc = ds + do + abs(s - (g["s0"] + g["s1"]) / 2) * 0.01
                if best is None or sc < best[0]:
                    best = (sc, gi)
        if best:
            used.add(best[1])
            g_ = gaps[best[1]]
            # ouverture saisie nettement plus courte que l'interruption (vitrine coupée par une porte) : elle garde
            # ses extrémités, l'interruption n'est plus proposée ailleurs
            if np.linalg.norm(np.array(p2, float) - np.array(p1, float)) >= 0.75 * (g_["s1"] - g_["s0"]):
                opens.append(_open_from_gap(lv, typ, g_, wall))
                continue
        elif any(max(g["s0"] - ((m - g["ws"]["a"]) @ g["ws"]["u"]), ((m - g["ws"]["a"]) @ g["ws"]["u"]) - g["s1"], 0) < 1
                 and abs((m - g["ws"]["a"]) @ g["ws"]["n"] - (g["o0"] + g["o1"]) / 2) < 30 for gi, g in enumerate(gaps) if gi in used):
            pass  # dans une interruption déjà partagée : percée aux extrémités saisies
        q1, q2 = np.array(W(lv, p1)), np.array(W(lv, p2))
        mid = (q1 + q2) / 2
        cand = []
        for e in elems:
            v = mid - e["a"]
            o = v @ e["n"]
            d = max(-o, o - e["t"], 0) if e["kind"] == "facade" else max(abs(o) - e["t"] / 2, 0)
            s = v @ e["u"]
            d = math.hypot(d, max(-s, s - e.get("L", 1e9), 0))
            cand.append((d, e))
        d, e = min(cand, key=lambda c: c[0])
        s1, s2 = sorted((np.dot(q1 - e["a"], e["u"]), np.dot(q2 - e["a"], e["u"])))
        if e["kind"] != "facade":
            # le mur construit (lu sur le scan) fait foi : axe et épaisseur mesurés au milieu de la porte
            m0 = e["a"] + e["u"] * (s1 + s2) / 2
            ray = LineString([m0 - e["n"] * 0.4, m0 + e["n"] * 0.4]).intersection(wall_nb)
            segs = [g for g in getattr(ray, "geoms", [ray]) if not g.is_empty and g.length > 0.02]
            seg = min(segs, key=lambda g: g.distance(Point(*m0)), default=None)
            if seg is not None and seg.distance(Point(*m0)) < 0.05:
                o = sorted((np.array(c) - e["a"]) @ e["n"] for c in seg.coords)
                e = dict(e, a=e["a"] + e["n"] * (o[0] + o[-1]) / 2, t=float(o[-1] - o[0]))
        else:
            # façade : la face intérieure réelle (trumeau plus épais que la ceinture) porte la charnière
            m0 = e["a"] + e["u"] * (s1 + s2) / 2
            ray = LineString([m0 - e["n"] * 0.1, m0 + e["n"] * 1.2]).intersection(wall_nb)
            segs = [g for g in getattr(ray, "geoms", [ray]) if not g.is_empty and g.length > 0.02]
            seg = min(segs, key=lambda g: g.distance(Point(*(m0 + e["n"] * 0.05))), default=None)
            if seg is not None and seg.distance(Point(*(m0 + e["n"] * 0.05))) < 0.05:
                t_in = max((np.array(c) - e["a"]) @ e["n"] for c in seg.coords)
                if t_in > e["t"]:
                    e = dict(e, t=float(t_in))
        if typ in ("porte", "porte_ext", "porte_vitrine"):
            s1, s2 = _libre(e, s1, s2, wall_nb)
            wc = _vantail(typ, s2 - s1)
            s1, s2 = (s1 + s2 - wc) / 2, (s1 + s2 + wc) / 2
        opens.append(_open_from_elem(typ, e, s1, s2, wall, d))
        notes.append(f"  · {lv} {typ} {p1}-{p2} : pas d'interruption du trait sur le plan, ouverture percée")
        if d > 0.12:
            notes.append(f"  ! {lv} ouverture {typ} {p1}-{p2} loin de tout mur ({d:.2f} m)")
    fermer = [np.array(p, float) for p in getattr(R, "FERMER", {}).get(lv, [])]
    for gi, g in enumerate(gaps):
        if gi in used:
            continue
        ws_ = g["ws"]
        gm = ws_["a"] + ws_["u"] * (g["s0"] + g["s1"]) / 2 + ws_["n"] * (g["o0"] + g["o1"]) / 2
        if any(np.linalg.norm(gm - f) < 0.4 * PXM for f in fermer):
            continue
        ws = g["ws"]
        typ = "fenetre" if ws["kind"] == "facade" else "passage"
        a = ws["a"] + ws["u"] * g["s0"] + ws["n"] * (g["o0"] + g["o1"]) / 2
        b = ws["a"] + ws["u"] * g["s1"] + ws["n"] * (g["o0"] + g["o1"]) / 2
        notes.append(f"  ? {lv} interruption du trait non saisie ({typ}) : {tuple(int(v) for v in a)}-{tuple(int(v) for v in b)}"
                     f" ({(g['s1'] - g['s0']) / PXM:.2f} m)")
        opens.append(_open_from_gap(lv, typ, g, wall))

    # pièces = intérieur moins murs (ouvertures fermées)
    lims = [LineString(M(lv, l)) for l in R.LIM.get(lv, [])]
    cutters = unary_union([l.buffer(0.01) for l in lims]) if lims else Polygon()
    free0 = outer.difference(wall)
    free = free0.difference(cutters).buffer(-0.04, join_style="mitre").buffer(0.04, join_style="mitre").intersection(free0)
    free = free.difference(cutters)
    rooms = []
    labels = R.PIECES.get(lv, [])
    for k, pg in enumerate(sorted(polys(free), key=lambda g: -g.area)):
        if pg.area < 0.15:
            continue
        lab = [L for L in labels if pg.contains(Point(W(lv, L[0])))]
        if len(lab) > 1:
            notes.append(f"  ! {lv} plusieurs étiquettes dans une même pièce : {[L[2] for L in lab]}")
        if not lab and pg.distance(outer.exterior) < 0.03:
            notes.append(f"  · {lv} espace extérieur dans le contour écarté ({pg.area:.2f} m²)")
            continue
        nom, typ, lot = (lab[0][2], lab[0][1], lab[0][3]) if lab else (f"? ({pg.area:.1f} m²)", "inconnu", None)
        rooms.append({"id": f"{lv}-{k:02d}", "lv": lv, "nom": nom, "type": typ, "lot": lot, "poly": pg})
    for L in labels:
        if not any(r["poly"].contains(Point(W(lv, L[0]))) for r in rooms):
            notes.append(f"  ! {lv} étiquette hors pièce : {L[2]}")
    inner = outer
    battus = []
    # les portes d'entrée et les portes des pièces d'abord : elles choisissent leur sens avant les autres
    opens.sort(key=lambda o: (o["type"] != "porte_ext", o["w"]))
    for o in opens:
        swing(lv, o, wall, inner, rooms, battus)
        if o["type"] in ("porte", "porte_ext", "porte_vitrine") and not o.get("leaf") and battus:
            # entrée trop petite pour que tous les battants s'ouvrent sans se croiser : on garde la porte (une porte sans
            # vantail serait un trou dans le mur) et on le signale
            swing(lv, o, wall, inner, rooms)
            if o.get("leaf"):
                print(f"  · {lv} porte {tuple(round(v, 2) for v in o['c'])} : son débattement croise celui d'une porte voisine")
        if o.get("leaf"):
            f = o["leaf"]
            h, du, dn = np.array(f["hinge"]), np.array(f["du"]), np.array(f["dn"])
            battus.append(Polygon([h] + [h + (math.cos(math.radians(a)) * du + math.sin(math.radians(a)) * dn) * f["wl"]
                                         for a in np.linspace(0, f["ang"], 12)]).buffer(0.01))
    for t in notes:
        print(t)
    return {"id": lv, "outer": outer, "inner": inner, "wall": wall, "opens": opens, "rooms": rooms, "elems": elems, "lims": lims,
            "garde_corps": garde_corps,
            "ws": WS, "gaps": gaps}


# ---------------------------------------------------------------------- escaliers (géométrie commune)
RISER = 0.18


def offset_line(p, u, d):
    n = np.array([-u[1], u[0]])
    return p + n * d


def line_inter(p1, u1, p2, u2):
    A = np.array([u1, -u2]).T
    s = np.linalg.solve(A, p2 - p1)
    return p1 + u1 * s[0]


def ray_rect(c, ang, u0, u1, v0, v1):
    d = np.array([math.cos(ang), math.sin(ang)])
    ts = []
    for k, (lo, hi) in enumerate(((u0, u1), (v0, v1))):
        if abs(d[k]) > 1e-9:
            for bnd in (lo, hi):
                t = (bnd - c[k]) / d[k]
                if t > 1e-9:
                    q = c + d * t
                    o = 1 - k
                    lo2, hi2 = ((u0, u1), (v0, v1))[o]
                    if lo2 - 1e-6 <= q[o] <= hi2 + 1e-6:
                        ts.append(t)
    return c + d * min(ts)


def u_stair(levels=None):
    """escalier principal en U dans sa cage ; renvoie le repère et les segments (marches en monde)"""
    lv = R.CAGE.get("niveau", REFLV)
    nw = [np.array(W(lv, p)) for p in R.CAGE["nw_mur"]]
    # épaisseur du mur de cage : celle du mur relevé le plus proche du milieu de ce côté
    cm_ = LineString(R.CAGE["nw_mur"]).interpolate(0.5, normalized=True)
    near = [(LineString(item[0]).distance(cm_), item[1]) for item in R.MURS.get(lv, []) if len(item[0]) >= 2]
    t_nw = min(near)[1] if near and min(near)[0] < 25 else 0.25
    u = (nw[0] - nw[1]) / np.linalg.norm(nw[0] - nw[1])        # vers le nord-est (mitoyen)
    ring = RING_MAN[lv]  # contour saisi : repère de la cage de l'escalier principal (v1)
    pts = [np.array(W(lv, p)) for p, t, k, nm in ring]
    outer = Polygon(pts)
    sgn = 1 if outer.exterior.is_ccw else -1

    def inner_face(kind):
        i = [k for k, (p, t, kk, nm) in enumerate(ring) if kk == kind][0]
        a, b = pts[i], pts[(i + 1) % len(pts)]
        uu = (b - a) / np.linalg.norm(b - a)
        return a + sgn * np.array([-uu[1], uu[0]]) * ring[i][1], uu

    pb, ub = inner_face(R.CAGE.get("face_rue", "rue"))       # façade qui borde la cage côté rue
    pm, um = inner_face(R.CAGE.get("face_fond", "mitoyen"))  # façade du fond de la cage
    v = np.array([-u[1], u[0]])
    if np.dot(pb - nw[1], v) < 0:
        v = -v                                                   # vers la rue
    face_nw = nw[1] + v * t_nw / 2
    sw = np.array(W(lv, R.CAGE["sw"]))
    O = line_inter(face_nw, u, sw, v)                            # angle sud-ouest / nord-ouest de la cage
    Wc = abs(np.dot(line_inter(O, v, pb, ub) - O, v))
    mid = O + v * Wc / 2
    Lc = abs(np.dot(line_inter(mid, u, pm, um) - mid, u))
    # plus grand rectangle (dans le repère de la cage) libre à tous les niveaux traversés : la cage n'a pas
    # exactement la même forme du sous-sol au 1er
    if levels:
        free = None
        # niveaux traversés par la cage, sauf le palier d'arrivée le plus haut (sa trémie a une autre forme)
        for l2 in sorted({x for de, a, _ in R.CAGE["segments"] for x in (de, a)}, key=ORDER.index)[:-1]:
            f = levels[l2]["inner"].difference(levels[l2]["wall"]).buffer(-0.03)
            free = f if free is None else free.intersection(f)
        st_ = 0.02
        us = np.arange(-0.1, Lc + 0.3, st_)
        vs = np.arange(-0.25, Wc + 0.25, st_)
        from shapely import contains_xy
        UU, VV = np.meshgrid(us, vs, indexing="ij")
        X = O[0] + u[0] * UU + v[0] * VV
        Y = O[1] + u[1] * UU + v[1] * VV
        ok = contains_xy(free, X, Y)
        best, hgt = (0, None), np.zeros(len(vs), int)
        for i in range(len(us)):
            hgt = np.where(ok[i], hgt + 1, 0)
            stack = []
            for j in range(len(vs) + 1):
                hcur = hgt[j] if j < len(vs) else 0
                start = j
                while stack and stack[-1][1] >= hcur:
                    s0, h0 = stack.pop()
                    w_ = (j - s0) * st_
                    L_ = h0 * st_
                    if w_ >= 1.3 and L_ >= w_ / 2 + 0.6 and w_ * L_ > best[0]:
                        best = (w_ * L_, (us[i] - L_ + st_, vs[s0], L_, w_))
                    start = s0
                stack.append((start, hcur))
        if best[1]:
            u0, v0, Lc, Wc = best[1]
            O = O + u * u0 + v * v0
    F = Lc - Wc / 2

    def P(uu, vv):
        return (O + u * uu + v * vv).tolist()

    segs = []
    for de, a, sens in R.CAGE["segments"]:
        z0, z1 = Z[de], Z[a]
        n = max(int(round(abs(z1 - z0) / RISER)), 4)
        h = (z1 - z0) / n
        nwind = 6
        nA = (n - 1 - nwind + 1) // 2
        nB = n - 1 - nwind - nA
        sideA = (0, Wc / 2) if sens > 0 else (Wc / 2, Wc)
        sideB = (Wc / 2, Wc) if sens > 0 else (0, Wc / 2)
        steps, k = [], 0
        for i in range(nA):
            g = F / nA
            steps.append({"poly": [P(i * g, sideA[0]), P((i + 1) * g, sideA[0]), P((i + 1) * g, sideA[1]), P(i * g, sideA[1])],
                          "z": z0 + (k + 1) * h})
            k += 1
        c = np.array([F, Wc / 2])
        a0, a1 = (-math.pi / 2, math.pi / 2) if sens > 0 else (math.pi / 2, -math.pi / 2)
        for i in range(nwind):
            t0, t1 = a0 + (a1 - a0) * i / nwind, a0 + (a1 - a0) * (i + 1) / nwind
            q0, q1 = ray_rect(c, t0, F, Lc, 0, Wc), ray_rect(c, t1, F, Lc, 0, Wc)
            loc = [c, q0]
            for cu, cv in ((Lc, 0), (Lc, Wc)):                   # coins du fond pris par le secteur
                ang = math.atan2(cv - c[1], cu - c[0])
                if min(t0, t1) < ang < max(t0, t1):
                    loc.append(np.array([cu, cv]))
            loc.append(q1)
            if len(loc) == 4 and sens < 0:
                pass
            loc = [loc[0]] + sorted(loc[1:], key=lambda q: (math.atan2(q[1] - c[1], q[0] - c[0]) - a0) * (1 if sens > 0 else -1))
            steps.append({"poly": [P(q[0], q[1]) for q in loc], "z": z0 + (k + 1) * h})
            k += 1
        for i in range(nB):
            g = F / nB
            uu0, uu1 = F - i * g, F - (i + 1) * g
            steps.append({"poly": [P(uu1, sideB[0]), P(uu0, sideB[0]), P(uu0, sideB[1]), P(uu1, sideB[1])],
                          "z": z0 + (k + 1) * h})
            k += 1
        foot = Polygon([P(0, 0), P(Lc, 0), P(Lc, Wc), P(0, Wc)])
        segs.append({"id": f"principal_{de}_{a}", "type": "u", "de": de, "a": a, "z0": z0, "z1": z1, "steps": steps, "h": h,
                     "poly": foot, "arrive": [P(0, 0), P(0, Wc)], "bas": Point(P(-0.3, (sideA[0] + sideA[1]) / 2)), "haut": Point(P(-0.3, (sideB[0] + sideB[1]) / 2)),
                     "frame": {"O": O.tolist(), "u": u.tolist(), "v": v.tolist(), "L": Lc, "W": Wc}})
    print(f"escalier principal : cage {Lc:.2f} x {Wc:.2f} m, volées de {F:.2f} m")
    return segs


def chain_stair(s):
    """escalier relevé sur les plans : suite de nez de marche (niveau, côté jour, côté mur) reliés par des volées
    ou des tournants ; le départ se lit sur le plan du bas, l'arrivée sur celui du haut"""
    ch = s["chaine"]
    edges = [(np.array(W(e[0], e[1])), np.array(W(e[0], e[2]))) for e in ch[0::2]]
    parts = ch[1::2]
    n_tot = sum(p["n"] for p in parts)
    z0, z1 = Z[s["lv"]], Z[s["a"]]
    h = (z1 - z0) / (n_tot + 1)
    steps, k = [], 0
    for (p0, q0), (p1, q1), part in zip(edges, edges[1:], parts):
        n = part["n"]
        if "coin" in part:  # marches dansantes autour du jour p0 (= p1)
            c = np.array(W(part["coin"][0], part["coin"][1]))
            path = [q0, c, q1]
            seg = [np.linalg.norm(path[i + 1] - path[i]) for i in range(2)]
            tot = sum(seg)

            def at(d):
                return q0 + (c - q0) * (d / seg[0]) if d <= seg[0] else c + (q1 - c) * ((d - seg[0]) / seg[1])

            piv = (p0 + p1) / 2
            for i in range(n):
                d0, d1 = tot * i / n, tot * (i + 1) / n
                poly = [piv, at(d0)] + ([c] if d0 < seg[0] < d1 else []) + [at(d1)]
                steps.append({"poly": [tuple(v) for v in poly], "z": z0 + (k + 1) * h})
                k += 1
        else:
            for i in range(n):
                a0, b0 = p0 + (p1 - p0) * i / n, q0 + (q1 - q0) * i / n
                a1, b1 = p0 + (p1 - p0) * (i + 1) / n, q0 + (q1 - q0) * (i + 1) / n
                steps.append({"poly": [tuple(a0), tuple(b0), tuple(b1), tuple(a1)], "z": z0 + (k + 1) * h})
                k += 1
    poly = unary_union([Polygon(t["poly"]).buffer(0.002) for t in steps]).buffer(-0.002)
    (pa, qa), (pb, qb) = edges[0], edges[1]
    d0 = (pb + qb - pa - qa) / 2
    d0 /= np.linalg.norm(d0)
    (pz, qz), (py, qy) = edges[-1], edges[-2]
    d1 = (pz + qz - py - qy) / 2
    d1 /= np.linalg.norm(d1)
    return {"id": s["id"], "type": "releve", "de": s["lv"], "a": s["a"], "z0": z0, "z1": z1, "steps": steps, "h": h,
            "poly": poly, "bas": Point(*((pa + qa) / 2 - d0 * 0.3)), "haut": Point(*((pz + qz) / 2 + d1 * 0.3)),
            "arrive": [pz.tolist(), qz.tolist()]}


def stairs(levels):
    out = []
    for s in R.ESC:
        if "chaine" in s:
            out.append(chain_stair(s))
            continue
        lv = s["lv"]
        a, b = np.array(W(lv, s["pied"][0])), np.array(W(lv, s["pied"][1]))
        p0 = np.array(s["pied"][0], float)
        d = np.array(W(lv, p0 + np.array(s["dir"]) * 100)) - np.array(W(lv, p0))
        d /= np.linalg.norm(d)
        L = s["lg"]
        z0, z1 = Z[lv], Z[s["a"]]
        n = s.get("n") or max(int(round(abs(z1 - z0) / RISER)), 3)
        h = (z1 - z0) / n
        g = L / (n - 1)
        steps = [{"poly": [(a + d * g * k).tolist(), (b + d * g * k).tolist(), (b + d * g * (k + 1)).tolist(), (a + d * g * (k + 1)).tolist()],
                  "z": z0 + (k + 1) * h} for k in range(n - 1)]
        poly = Polygon([a, b, b + d * L, a + d * L])
        out.append({"id": s["id"], "type": "droit", "de": lv, "a": s["a"], "z0": z0, "z1": z1, "steps": steps, "h": h,
                    "poly": poly, "bas": Point((a + b) / 2 - d * 0.3), "haut": Point((a + b) / 2 + d * (L + 0.3)),
                    "arrive": [(a + d * L).tolist(), (b + d * L).tolist()]})
    if getattr(R, "CAGE", None):
        out += u_stair(levels)
    # marche relevée dont le bord mord de 1 ou 2 cm sur le mur qui la borde : rognée au nu du mur
    for s in out:
        for t in s["steps"]:
            P = Polygon(t["poly"])
            for lv, L in levels.items():
                top = Z[lv] + (Z[ORDER[ORDER.index(lv) + 1]] - Z[lv] if lv != TOP else 3.3)
                if Z[lv] < t["z"] < top - 0.05:
                    hit = P.intersection(L["wall"]).area
                    if 0 < hit < 0.03:
                        g = max(polys(P.difference(L["wall"].buffer(0.005))), key=lambda q: q.area)
                        P = g
            t["poly"] = [tuple(c) for c in list(P.simplify(0.004).exterior.coords)[:-1]]
        s["poly"] = unary_union([Polygon(t["poly"]).buffer(0.002) for t in s["steps"]]).buffer(-0.002)
    return out


# ---------------------------------------------------------------------- contrôles
def accessibilite(levels, stairs_):
    nodes = {r["id"]: r for L in levels.values() for r in L["rooms"]}
    adj = {k: set() for k in nodes}
    adj["ext"] = set()
    for lv, L in levels.items():
        for o in L["opens"]:
            if o["type"] not in ("porte", "porte_ext", "passage", "porte_vitrine"):
                continue
            probe = o["rect"].buffer(0.12)
            touch = [r["id"] for r in L["rooms"] if r["poly"].intersects(probe)]
            if o["facade"] and lv == REFLV:  # depuis la rue : seulement les portes du niveau de référence
                touch.append("ext")
            for i in touch:
                for j in touch:
                    if i != j:
                        adj[i].add(j)
            o["relie"] = touch
            if len(touch) < 2 and not o["facade"]:  # porte d'étage sur coursive : un seul côté intérieur
                print(f"  ! {lv} {o['type']} ne relie rien : {touch}")
        for l in L["lims"]:
            touch = [r["id"] for r in L["rooms"] if r["poly"].distance(l) < 0.03]
            for i in touch:
                for j in touch:
                    if i != j:
                        adj[i].add(j)
    for s in stairs_:
        lo = [r["id"] for r in levels[s["de"]]["rooms"] if r["poly"].distance(s["bas"]) < 0.25] if s["de"] in levels else []
        hi = [r["id"] for r in levels[s["a"]]["rooms"] if r["poly"].distance(s["haut"]) < 0.25] if s["a"] in levels else []
        s["relie"] = lo + hi
        for i in lo:
            for j in hi:
                adj[i].add(j)
                adj[j].add(i)
        if not lo or not hi:
            print(f"  ! escalier {s['id']} : bas {lo} haut {hi}")
    seen, q = {"ext"}, deque(["ext"])
    while q:
        k = q.popleft()
        for j in adj[k]:
            if j not in seen:
                seen.add(j)
                q.append(j)
    miss = [nodes[k] for k in nodes if k not in seen and nodes[k]["type"] != "comble"]
    return miss


def fidelite(lv, L):
    """part du noir du scan couverte par les murs du modèle, et part des murs posés sur du blanc"""
    im = np.asarray(Image.open(os.path.join(HERE, "hd", f"plan_{lv}.png")).convert("L")) < 110
    a, b = REG[lv]
    H, Wd = im.shape
    mask = Image.new("L", (Wd, H), 0)
    dr = ImageDraw.Draw(mask)

    def back(m):
        z = complex(m[0] * PXM + A0.real, -m[1] * PXM + A0.imag)
        q = (z - b) / a
        return (q.real, q.imag)

    cut = unary_union([o["cut"] for o in L["opens"] if not o["cut"].is_empty])
    for p in polys(L["wall"].difference(cut)):  # murs tels que construits, baies ouvertes
        dr.polygon([back(c) for c in p.exterior.coords], fill=255)
        for h in p.interiors:
            dr.polygon([back(c) for c in h.coords], fill=0)
    mk = np.asarray(mask) > 0
    bb = [back(c) for c in L["outer"].buffer(0.3).exterior.coords]
    xs, ys = [int(c[0]) for c in bb], [int(c[1]) for c in bb]
    sl = (slice(max(min(ys), 0), min(max(ys), H)), slice(max(min(xs), 0), min(max(xs), Wd)))
    sc, mo = im[sl], mk[sl]
    # noir épais du scan (traits de 3 px et moins écartés : textes, hachures fines)
    from scipy import ndimage
    thick = ndimage.binary_opening(sc, structure=np.ones((5, 5)))
    cov = (thick & ndimage.binary_dilation(mo, iterations=4)).sum() / max(thick.sum(), 1)
    over = (mo & ~ndimage.binary_dilation(sc, iterations=4)).sum() / max(mo.sum(), 1)
    return cov, over


def overlay(lv, L, st, tiles=True):
    im = Image.open(os.path.join(HERE, "hd", f"plan_{lv}.png")).convert("RGB")
    dr = ImageDraw.Draw(im, "RGBA")
    a, b = REG[lv]

    def back(m):
        z = complex(m[0] * PXM + A0.real, -m[1] * PXM + A0.imag)
        q = (z - b) / a
        return (q.real, q.imag)

    for r in L["rooms"]:
        dr.polygon([back(c) for c in r["poly"].exterior.coords], outline=(230, 150, 0, 255))
        c = r["poly"].representative_point()
        dr.text(back((c.x, c.y)), r["nom"], fill=(200, 100, 0, 255))
    lay = Image.new("L", im.size, 0)
    dl = ImageDraw.Draw(lay)
    for p in polys(L["wall"]):
        dl.polygon([back(c) for c in p.exterior.coords], fill=255)
        for h in p.interiors:
            dl.polygon([back(c) for c in h.coords], fill=0)
    im.paste(Image.new("RGB", im.size, (255, 60, 60)), mask=lay.point(lambda v: v * 70 // 255))
    dr = ImageDraw.Draw(im, "RGBA")
    for p in polys(L["wall"]):
        dr.polygon([back(c) for c in p.exterior.coords], outline=(255, 0, 0, 255))
        for h in p.interiors:
            dr.polygon([back(c) for c in h.coords], outline=(255, 0, 0, 255))
    for l in L["lims"]:
        dr.line([back(c) for c in l.coords], fill=(255, 0, 255, 255), width=3)
    for o in L["opens"]:
        col = {"fenetre": (0, 160, 255), "petite": (0, 160, 255), "vitrine": (0, 200, 200)}.get(o["type"], (0, 200, 0))
        dr.polygon([back(c) for c in o["rect"].exterior.coords], fill=col + (110,), outline=col + (255,))
    for s in st:
        if s["de"] == lv or s["a"] == lv:
            dr.polygon([back(c) for c in s["poly"].exterior.coords] if isinstance(s["poly"], Polygon) else [],
                       outline=(120, 0, 255, 255))
    os.makedirs(os.path.join(HERE, "hd", "ctl"), exist_ok=True)
    full = os.path.join(HERE, "hd", "ctl", f"ctl_{lv}.png")
    im.save(full)
    return full


# ---------------------------------------------------------------------- principal
def main():
    want = sys.argv[1:] or [lv for lv in ORDER if lv in R.OUT]
    levels = {lv: build(lv) for lv in ORDER if lv in R.OUT}
    st = stairs(levels)
    for lv in want:
        L = levels[lv]
        cov, over = fidelite(lv, L)
        print(f"{lv}: {len(L['rooms'])} pièces, {len(L['opens'])} ouvertures ; noir du scan couvert {cov:.0%}, murs sur du blanc {over:.0%}")
        for r in L["rooms"]:
            print(f"   {r['id']} {r['nom']:<22} {r['poly'].area:6.1f} m²")
        overlay(lv, L, st)
    for s in st:  # marches qui entrent dans un mur
        for k, t in enumerate(s["steps"]):
            for lv, L in levels.items():
                top = Z[lv] + (Z[ORDER[ORDER.index(lv) + 1]] - Z[lv] if lv != TOP else 3.3)
                if Z[lv] < t["z"] < top - 0.05 and t["z"] - abs(s["h"]) - 0.12 - Z[lv] <= 0.3:  # plus haut : mur arasé sous la marche
                    hit = Polygon(t["poly"]).buffer(-0.02).intersection(L["wall"]).area
                    if hit > 0.005:
                        print(f"  ! escalier {s['id']} marche {k} entre dans un mur du niveau {lv} ({hit:.3f} m²)")
    miss = accessibilite(levels, st)
    print("pièces inaccessibles depuis la rue :", [f"{r['id']} {r['nom']}" for r in miss] or "aucune")
    write(levels, st)


def solid(p):
    """anneaux + triangles (triangulation contrainte : faces du dessus et du dessous sans défaut)"""
    p = p.buffer(0)
    d = ring_json(p)
    tri = []
    for t in polys(shapely.constrained_delaunay_triangles(p)):
        c = list(t.exterior.coords)[:3]
        tri += [round(v, 4) for q in c for v in q]
    d["tri"] = tri
    return d


def solids(g):
    return [solid(p) for p in polys(g) if p.area > 1e-5]


def write(levels, st):
    B = {"nom": getattr(R, "NOM", ""), "ordre": ORDER, "ref": REFLV, "z": Z, "top_z": TOP_Z, "slab": SLAB, "open": OPEN,
         "pxm": PXM, "levels": [], "stairs": []}
    for lv in ORDER:
        if lv not in levels:
            continue
        L = levels[lv]
        cut = unary_union([o["cut"] for o in L["opens"] if not o["cut"].is_empty]) if L["opens"] else Polygon()
        # trémies : escaliers qui arrivent à ce niveau ou le traversent
        hs = [s for s in st if max(s["z0"], s["z1"]) == Z[lv] or (min(s["z0"], s["z1"]) < Z[lv] < max(s["z0"], s["z1"]))]
        # trémie : seulement au-dessus des marches où l'on n'aurait plus 2,10 m d'échappée sous ce plancher
        def _lim(s):
            tr = next((e.get("tremie") for e in R.ESC if e["id"] == s["id"]), None)
            return Polygon(M(tr[0], tr[1])) if tr and tr[0] == lv else None
        holes = unary_union([(Polygon(t["poly"]).buffer(0.01).intersection(_lim(s)) if _lim(s) else Polygon(t["poly"]).buffer(0.01))
                             for s in hs for t in s["steps"] if t["z"] > Z[lv] - 2.1])
        holes = holes.buffer(0.02, join_style="mitre") if not holes.is_empty else Polygon()
        for s in hs:  # marches vues d'en haut : celles qui sont dans la trémie, les autres passent sous le plancher
            s.setdefault("vus", {})[lv] = [k for k, t in enumerate(s["steps"])
                                           if t["z"] > Z[lv] - 2.1 and holes.contains(Polygon(t["poly"]).representative_point())]
        # un mur qui passe sous un escalier s'arrête sous les marches qu'il porte (mur d'échiffre)
        h_lv = (Z[ORDER[ORDER.index(lv) + 1]] if lv != TOP else TOP_Z) - Z[lv] - (SLAB if lv != TOP else 0)
        if lv == TOP and COMBLES:
            h_lv = 2.4
        gcp = unary_union([g["poly"] for g in L.get("garde_corps", [])]) if L.get("garde_corps") else Polygon()
        murs = L["wall"].difference(cut).difference(gcp.buffer(0.002))
        bas = []
        for s in st:
            for t in s["steps"]:
                dessous = t["z"] - abs(s["h"]) - 0.12 - Z[lv]
                if not (0.3 < dessous < h_lv):
                    continue
                g = murs.intersection(Polygon(t["poly"]))
                if g.area > 0.002:
                    murs = murs.difference(Polygon(t["poly"]))
                    bas += [{"poly": solid(q), "h": round(dessous, 3)} for q in polys(g) if q.area > 0.0005]
        free = L["inner"].difference(L["wall"])
        rails = []
        if hs and not holes.is_empty:
            arrive =unary_union([LineString(s["arrive"]).buffer(0.08) for s in hs if s.get("arrive")])
            edge = holes.exterior if isinstance(holes, Polygon) else unary_union([p.exterior for p in polys(holes)])
            keep = edge.intersection(free.buffer(-0.03)).difference(arrive)
            for g in getattr(keep, "geoms", [keep]):
                if isinstance(g, LineString) and g.length > 0.15:
                    rails.append([[round(x, 4), round(y, 4)] for x, y in g.coords])
        B["levels"].append({
            "id": lv, "z": Z[lv],
            "outer": solid(L["outer"]), "inner": ring_json(L["inner"]),
            "walls": [ring_json(p) for p in polys(L["wall"])],
            "walls_cut": solids(murs),
            "walls_bas": bas,
            "garde_corps": [{"poly": solids(g["poly"].difference(cut)),
                             "lignes": [[[round(x, 4), round(y, 4)] for x, y in q.coords]
                                        for q in getattr(g["ligne"].difference(cut.buffer(0.02)), "geoms",
                                                         [g["ligne"].difference(cut.buffer(0.02))])
                                        if isinstance(q, LineString) and q.length > 0.1]}
                            for g in L.get("garde_corps", [])],
            "slab": solids(L["outer"].difference(holes)),
            "opens": [{"type": o["type"], "rect": ring_json(o["rect"]), "cut": solids(o["cut"]),
                       "w": round(o["w"], 3), "c": [round(v, 4) for v in o["c"]],
                       "u": [round(v, 5) for v in o["u"]], "n": [round(v, 5) for v in o["n"]], "t": o["t"],
                       "facade": o["facade"], "z": OPEN[o["type"]], "relie": o.get("relie", []), "leaf": o.get("leaf")}
                      for o in L["opens"]],
            "rooms": [{"id": r["id"], "nom": r["nom"], "type": r["type"], "lot": r["lot"], "area": round(r["poly"].area, 2),
                       "lab": [round(v, 3) for v in (lambda q: (q.x, q.y))(r["poly"].buffer(-0.35).representative_point()
                                                                             if r["poly"].buffer(-0.35).area > 0.2 else r["poly"].representative_point())],
                       "floor": solids(r["poly"].difference(holes)),
                       **ring_json(r["poly"])} for r in L["rooms"]],
            "h": round((Z[ORDER[ORDER.index(lv) + 1]] if lv != TOP else TOP_Z) - Z[lv] - (SLAB if lv != TOP else 0), 3),
            "h_mur": round(h_lv, 3), "rampants": lv == TOP and COMBLES,
            "plan": {"img": f"hd/plan_{lv}.png", "a": [REG[lv][0].real, REG[lv][0].imag], "b": [REG[lv][1].real, REG[lv][1].imag],
                     "a0": [A0.real, A0.imag]},
            "gc": [[list(W(lv, p)) for p in g] for g in R.GC.get(lv, [])] + rails,
            "velux": [[list(W(lv, p)) for p in v] for v in getattr(R, "VELUX", {}).get(lv, [])],
            # pour l'éditeur : relevé en pixels du plan et passage pixels -> mètres
            **({"releve": {"out": [[list(o[0]), o[1]] for o in R.OUT[lv]],
                           "murs": [[[list(p) for p in m[0]], m[1]] + list(m[2:]) for m in R.MURS.get(lv, [])],
                           "ouv": [[o[0], list(o[1]), list(o[2])] + list(o[3:]) for o in R.OUV.get(lv, [])],
                           "doute": AUTO_DOUTE.get(lv, [])},
                "px": {"a": [REG[lv][0].real, REG[lv][0].imag], "b": [REG[lv][1].real, REG[lv][1].imag],
                       "a0": [A0.real, A0.imag], "pxm": PXM}} if AUTO else {}),
        })
    for s in st:
        d = {k: v for k, v in s.items() if k not in ("poly", "bas", "haut")}
        d["poly"] = [ring_json(p) for p in polys(s["poly"])]
        d["steps"] = [{"poly": [[round(x, 4), round(y, 4)] for x, y in t["poly"]], "z": round(t["z"], 4)} for t in s["steps"]]
        B["stairs"].append(d)
    B["hyp"] = R.HYP
    nom = "batiment_auto.json" if AUTO else "batiment.json"
    json.dump(B, open(os.path.join(HERE, nom), "w", encoding="utf-8"), ensure_ascii=False)
    print(nom, "écrit")


if __name__ == "__main__":
    main()
