"""Graphe détecté (vecto/graphe_<niveau>.json) + corrections (vecto/corrections_<niveau>.json) du chantier -> relevé au
format du relevé manuel (OUT, MURS, OUV, BLOCS), consommé tel quel par moteur/geom.py.

Les corrections sont ce que l'éditeur enregistre ; la détection relancée ne les touche jamais :
  {"supprime": [[x, y], ...],              ouvertures ou murs détectés les plus proches de ces points : retirés
   "MURS": [[[[x, y], [x, y]], t, "hyp"?], ...],   murs ajoutés (t en m)
   "OUV": [["type", [x, y], [x, y], "baie"?], ...], ouvertures ajoutées ou retypées (la détectée la plus proche est remplacée)
   "OUT": [[x0, y0, x1, y1, t, "nature"], ...]}    contour remplacé (facultatif)
"""
import json
import os

import numpy as np

HERE = os.path.join(os.path.abspath(os.environ.get("CHANTIER", os.getcwd())), "vecto")


def _lit(path, defaut):
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else defaut


def releve(lv, pxm):
    G = _lit(os.path.join(HERE, f"graphe_{lv}.json"), None)
    if G is None:
        return None
    C = _lit(os.path.join(HERE, f"corrections_{lv}.json"), {})
    sup = [np.array(p, float) for p in C.get("supprime", [])]

    def retire(p, lim=0.35):
        return any(np.linalg.norm(np.array(p, float) - q) < lim * pxm for q in sup)

    OUT = [((*r["face"],), r["t"] / pxm, "facade", None) for r in G["contour"]]
    if C.get("OUT"):
        OUT = [((o[0], o[1], o[2], o[3]), o[4], o[5] if len(o) > 5 else "facade", None) for o in C["OUT"]]
    # zones redessinées à la main : la lecture automatique y est ignorée (murs et ouvertures)
    from shapely.geometry import Point as _P, Polygon as _Poly
    zones = [_Poly(z) for z in C.get("zones", [])]

    def en_zone(p):
        return any(z.contains(_P(*p)) for z in zones)

    G = dict(G)
    G["murs"] = [m for m in G["murs"] if not en_zone((np.array(m["a"]) + np.array(m["b"])) / 2)]
    G["ouvertures"] = [o for o in G["ouvertures"] if not en_zone((np.array(o["p1"]) + np.array(o["p2"])) / 2)]
    G["baies_facade"] = [o for o in G.get("baies_facade", []) if not en_zone((np.array(o["p1"]) + np.array(o["p2"])) / 2)]
    murs = [m for m in G["murs"] if not retire(((np.array(m["a"]) + np.array(m["b"])) / 2).tolist())]
    # deux murs alignés séparés par une baie : un seul mur, dont la lecture retrouvera l'interruption
    fus = {}
    for o in G["ouvertures"]:
        if o.get("mode") == "aligne" and "murs" in o:
            i, j = o["murs"]
            fus[i], fus[j] = j, i
    MURS, vus = [], set()
    for k, m in enumerate(G["murs"]):
        if k in vus or m not in murs:
            continue
        a, b, t = np.array(m["a"]), np.array(m["b"]), m["t"]
        if k in fus and G["murs"][fus[k]] in murs:
            n = G["murs"][fus[k]]
            pts = np.array([a, b, n["a"], n["b"]])
            u = (b - a) / np.linalg.norm(b - a)
            s = (pts - a) @ u
            a, b = a + u * s.min(), a + u * s.max()
            t = (t + n["t"]) / 2
            vus.add(fus[k])
        vus.add(k)
        MURS.append(([tuple(a), tuple(b)], t / pxm))
    for m in C.get("MURS", []):
        MURS.append(tuple([[tuple(p) for p in m[0]], m[1]] + list(m[2:])))
    OUV = []
    for o in G["ouvertures"]:
        mid = ((np.array(o["p1"]) + np.array(o["p2"])) / 2).tolist()
        if retire(mid):
            continue
        if o.get("mode") in ("baie", "bout-mur") or (o.get("mode") == "jambages" and False):
            OUV.append((o["type"], tuple(o["p1"]), tuple(o["p2"]), "baie"))
        else:
            OUV.append((o["type"], tuple(o["p1"]), tuple(o["p2"])))
    for o in G.get("baies_facade", []):
        OUV.append((o["type"], tuple(o["p1"]), tuple(o["p2"])))
    for o in C.get("OUV", []):
        m = (np.array(o[1]) + np.array(o[2])) / 2
        OUV = [x for x in OUV if np.linalg.norm((np.array(x[1]) + np.array(x[2])) / 2 - m) > 0.4 * pxm]
        OUV.append(tuple([o[0], tuple(o[1]), tuple(o[2])] + [x for x in o[3:]]))
    return {"OUT": OUT, "MURS": MURS, "OUV": OUV, "BLOCS": C.get("BLOCS", []), "fermer": C.get("fermer", []), "a_valider": [d for d in G.get("a_valider", []) if not (isinstance(d["ou"][0], (int, float)) and any(np.linalg.norm(np.array(d["ou"]) - np.array(q)) < 0.3 * pxm for q in C.get("ignore", [])))]}
