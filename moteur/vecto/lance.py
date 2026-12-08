"""Lecture automatique des plans du chantier, contrôle visuel et, si un relevé manuel figé existe
(reference_manuelle/releve.py et batiment.json), comparaison avec lui.

    CHANTIER=<dossier> python moteur/vecto/lance.py [niveau ...]
        ->  <chantier>/vecto/graphe_<niveau>.json, <chantier>/vecto/ctl_<niveau>.png, tableau de comparaison
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

MOTEUR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.abspath(os.environ.get("CHANTIER", os.getcwd()))
HERE = os.path.join(ROOT, "vecto")
os.makedirs(HERE, exist_ok=True)
sys.path.insert(0, MOTEUR)
sys.path.insert(0, os.path.join(MOTEUR, "vecto"))
sys.stdout.reconfigure(encoding="utf-8")
import detecte  # noqa: E402

REF = os.path.join(ROOT, "reference_manuelle")


def ref():
    """relevé manuel figé (même format que le relevé du chantier), pour comparer ; None s'il n'y en a pas"""
    import importlib.util
    p = os.path.join(REF, os.environ.get("RELEVE_MODULE", "releve") + ".py")
    if not os.path.exists(p):
        return None
    spec = importlib.util.spec_from_file_location("ref_releve", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def masques_escaliers(lv):
    """emprise des escaliers dessinés sur ce niveau (dernière maquette construite, ramenée dans les pixels du niveau) :
    leurs marches ne sont pas des murs. La détection des escaliers eux-mêmes reste à faire dans l'éditeur."""
    import geom as G
    src = next((p for p in (os.path.join(REF, "batiment.json"), os.path.join(ROOT, "batiment.json")) if os.path.exists(p)), None)
    if src is None:
        return []
    B = json.load(open(src, encoding="utf-8"))
    a, b = G.REG[lv]
    out = []
    for s in B["stairs"]:
        if lv not in (s["de"], s["a"]):
            continue
        for p in s["poly"]:
            P = Polygon(p["ext"]).buffer(0.12, join_style="mitre")
            px = []
            for x, y in P.exterior.coords:
                z = complex(x * G.PXM + G.A0.real, -y * G.PXM + G.A0.imag)
                q = (z - b) / a
                px.append((q.real, q.imag))
            out.append(px)
    return out


def dessin(lv, L, path):
    im = Image.open(os.path.join(ROOT, "hd", f"plan_{lv}.png")).convert("RGB")
    im = Image.blend(im, Image.new("RGB", im.size, (255, 255, 255)), 0.55)
    d = ImageDraw.Draw(im, "RGBA")
    for r in L.ring:
        a, b, n, t = np.array(r["face"][:2]), np.array(r["face"][2:]), np.array(r["n"]), r["t"]
        d.polygon([tuple(a), tuple(b), tuple(b + n * t), tuple(a + n * t)], fill=(0, 90, 255, 70), outline=(0, 60, 220, 255))
    for m in L.murs:
        a, b, t = m["a"], m["b"], m["t"]
        u = (b - a) / max(np.linalg.norm(b - a), 1e-9)
        n = np.array([-u[1], u[0]]) * t / 2
        d.polygon([tuple(a + n), tuple(b + n), tuple(b - n), tuple(a - n)], fill=(230, 0, 0, 90), outline=(200, 0, 0, 255))
        d.line([tuple(a), tuple(b)], fill=(120, 0, 0, 255), width=1)
    for o in L.ouv:
        d.line([tuple(o["p1"]), tuple(o["p2"])], fill=(0, 200, 0, 255), width=5)
    for j in L.jambages:
        x, y = j["p"]
        d.ellipse([x - 6, y - 6, x + 6, y + 6], outline=(220, 0, 220, 255), width=3)
    for q in L.doute:
        if isinstance(q["ou"][0], (int, float)):
            x, y = q["ou"]
            d.rectangle([x - 7, y - 7, x + 7, y + 7], outline=(255, 140, 0, 255), width=3)
    im.save(path)


def compare(lv, L, R):
    """murs : un mur du relevé est retrouvé si un axe détecté le longe (écart < 10 cm, angle < 6°) sur au moins
    la moitié de sa longueur ; ouvertures : milieu à moins de 40 cm"""
    pxm = L.pxm
    tol = 0.10 * pxm
    det = [LineString([m["a"], m["b"]]) for m in L.murs]
    ref_m = []
    for item in R.MURS.get(lv, []):
        if len(item) > 2 and item[2] == "hyp":
            continue
        pts = item[0]
        ref_m += [LineString([pts[i], pts[i + 1]]) for i in range(len(pts) - 1)]

    def ang(l):
        (x0, y0), (x1, y1) = l.coords[0], l.coords[-1]
        return math.atan2(y1 - y0, x1 - x0) % math.pi

    def couvre(l, autres):
        bande = unary_union([o.buffer(tol) for o in autres if min(abs(ang(o) - ang(l)), math.pi - abs(ang(o) - ang(l))) < math.radians(6)])
        return l.intersection(bande).length / l.length if not bande.is_empty else 0
    trouves = sum(1 for l in ref_m if couvre(l, det) >= 0.5)
    exces = sum(1 for l in det if couvre(l, ref_m) < 0.5)
    ro = [((np.array(o[1]) + np.array(o[2])) / 2) for o in R.OUV.get(lv, [])]
    do = [((np.array(o["p1"]) + np.array(o["p2"])) / 2) for o in L.ouv]
    # les fenêtres de façade sont lues comme interruptions de la ceinture : comptées à part
    ro_int = [((np.array(o[1]) + np.array(o[2])) / 2) for o in R.OUV.get(lv, []) if o[0] in ("porte", "passage")]
    ok_ouv = sum(1 for p in ro_int if any(np.linalg.norm(p - q) < 0.4 * pxm for q in do))
    if os.environ.get("DETAIL"):
        for l in ref_m:
            if couvre(l, det) < 0.5:
                print(f"   {lv} mur manqué {[tuple(int(v) for v in c) for c in l.coords]}")
        for l in det:
            if couvre(l, ref_m) < 0.5:
                print(f"   {lv} mur en trop {[tuple(int(v) for v in c) for c in l.coords]}")
        for o in R.OUV.get(lv, []):
            p = (np.array(o[1]) + np.array(o[2])) / 2
            near = [x for x in L.ouv + getattr(L, "ouv_facade", []) if np.linalg.norm(p - (np.array(x["p1"]) + np.array(x["p2"])) / 2) < 0.4 * pxm]
            print(f"   {lv} {o[0]:<13} {tuple(int(v) for v in p)} -> {[(x['type'], x.get('mode'), x.get('arc')) for x in near] or 'MANQUÉE'}")
    return {"niveau": lv, "murs relevés": len(ref_m), "retrouvés": trouves, "murs en trop": exces,
            "portes relevées": len(ro_int), "portes retrouvées": ok_ouv, "ouvertures détectées": len(do),
            "à valider": len(L.doute)}


def main():
    import geom as G
    R = ref()
    lvs = sys.argv[1:] or G.ORDER
    rows = []
    for lv in lvs:
        L = detecte.lire(os.path.join(ROOT, "hd", f"plan_{lv}.png"), G.PXM, masques_escaliers(lv))
        json.dump(L.graphe(), open(os.path.join(HERE, f"graphe_{lv}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        dessin(lv, L, os.path.join(HERE, f"ctl_{lv}.png"))
        if R is not None:
            rows.append(compare(lv, L, R))
    if not rows:
        return
    keys = list(rows[0].keys())
    print(" | ".join(keys))
    for r in rows:
        print(" | ".join(str(r[k]) for k in keys))


if __name__ == "__main__":
    main()
