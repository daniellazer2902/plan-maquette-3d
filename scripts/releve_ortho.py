"""Relevé d'un plan orthogonal (releve.json, mètres) -> walls.json + plan.json pour la scène, et controle.png.

  python scripts/releve_ortho.py <dossier du projet>

Le dossier contient plan.png et releve.json (format : references/format-releve.md). Les coordonnées du relevé
partent de l'angle extérieur haut-gauche du bâtiment (x vers la droite, y vers le bas, en mètres). Elles sont
décalées dans le repère de l'image (px / px_par_m depuis le coin de plan.png), pour que le plan imprimé au sol du
film tombe exactement sous les murs.

Les murs sont des rectangles pleins : les ouvertures sont découpées dedans automatiquement. controle.png redessine
tout sur le plan (murs rouges, portes vertes, fenêtres bleues, baies violettes, porte de garage orange, mobilier
orange avec un trait vers leur face ou leur tête, paroi de douche bleue, vantaux verts, cuisine noire, trajet de la
caméra en rose avec les points de plongée en carrés et un trait vers le regard final) : le regarder avant tout rendu.
"""
import json
import os
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass

from PIL import Image, ImageDraw

KINDS = ("door", "entrance", "window", "glazing", "garage")


def cut(walls, opens):
    out = []
    for x0, x1, y0, y1 in walls:
        pieces = [(x0, x1, y0, y1)]
        for o in opens:
            nxt = []
            for a0, a1, b0, b1 in pieces:
                ox0, ox1, oy0, oy1 = o["x0"], o["x1"], o["y0"], o["y1"]
                if not (min(a1, ox1) > max(a0, ox0) + 1e-6 and min(b1, oy1) > max(b0, oy0) + 1e-6):
                    nxt.append((a0, a1, b0, b1))
                    continue
                if (a1 - a0) >= (b1 - b0):
                    if ox0 > a0 + 1e-6:
                        nxt.append((a0, ox0, b0, b1))
                    if ox1 < a1 - 1e-6:
                        nxt.append((ox1, a1, b0, b1))
                else:
                    if oy0 > b0 + 1e-6:
                        nxt.append((a0, a1, b0, oy0))
                    if oy1 < b1 - 1e-6:
                        nxt.append((a0, a1, oy1, b1))
            pieces = nxt
        out += pieces
    return out


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    d = sys.argv[1]
    R = json.load(open(os.path.join(d, "releve.json"), encoding="utf-8"))
    img = Image.open(os.path.join(d, R.get("plan", "plan.png"))).convert("RGB")
    ppm = float(R["px_par_m"])
    OX, OY = R["origine_px"][0] / ppm, R["origine_px"][1] / ppm

    def sx(v):
        return round(v + OX, 3)

    def sy(v):
        return round(v + OY, 3)

    def spt(p):
        return [sx(p[0]), sy(p[1])] + ([p[2]] if len(p) > 2 else [])

    def srect(r):
        r = dict(r)
        for k in ("x0", "x1"):
            if k in r:
                r[k] = sx(r[k])
        for k in ("y0", "y1"):
            if k in r:
                r[k] = sy(r[k])
        if "at" in r:
            r["at"] = spt(r["at"])
        if "leaf" in r:
            r["leaf"] = {k: spt(v) for k, v in r["leaf"].items()}
        return r

    opens = R.get("ouvertures", [])
    bad = [o for o in opens if o["kind"] not in KINDS]
    if bad:
        sys.exit(f"type d'ouverture inconnu : {bad[0]['kind']} (attendus : {', '.join(KINDS)})")
    pieces = cut([tuple(w) for w in R["murs"]], opens)
    walls = {"px_per_m": ppm, "image": R.get("plan", "plan.png"),
             "walls": [srect(dict(x0=a, x1=b, y0=c, y1=e)) for a, b, c, e in pieces],
             "floor": [srect(dict(x0=a, x1=b, y0=c, y1=e)) for a, b, c, e in R["emprise"]]}

    xs = [v for r in R["emprise"] for v in r[:2]]
    ys = [v for r in R["emprise"] for v in r[2:]]
    center = [sx((min(xs) + max(xs)) / 2), sy((min(ys) + max(ys)) / 2)]
    k = R.get("cuisine")
    if k:
        k = {kk: ([sx(v) for v in val] if kk in ("fridge", "uppers") else
                  [sx(val[0]), sx(val[1]), sy(val[2]), sy(val[3])] if kk in ("run", "island") else sx(val))
             for kk, val in k.items()}
    terr = R.get("terrasse")
    cams = R.get("cameras", {})
    film = R.get("film", {})
    plan = {
        "_about": R.get("description", ""),
        "height": R.get("hauteur", 2.7),
        "door_head": R.get("linteau_porte", 2.1),
        "window_head": R.get("linteau_fenetre", 2.2),
        "image_px": list(img.size),
        "px_per_m": ppm,
        "center": center,
        "openings": [srect(o) for o in opens if o["kind"] != "garage"],
        "garage_doors": [srect(o) for o in opens if o["kind"] == "garage"],
        "floors": [srect(f) for f in R.get("sols", [])],
        "balcony": {"poly": [spt(p) for p in terr["poly"]], "rail": [spt(p) for p in terr.get("garde_corps", [])]} if terr else None,
        "kitchen": k,
        "furniture": [srect(f) for f in R.get("mobilier", [])],
        "curtains": [[c[0], sx(c[1]) if c[0] == "x" else sy(c[1]), sx(c[2]) if c[0] == "x" else sy(c[2]), sy(c[3]) if c[0] == "x" else sx(c[3])] for c in R.get("rideaux", [])],
        "downlights": [spt(p) for p in R.get("spots", [])],
        "decor": [dict(x, at=spt(x["at"])) for x in R.get("deco", [])],
        "art": ({"frame": [sx(R["tableau"]["cadre"][0]), sx(R["tableau"]["cadre"][1]), sy(R["tableau"]["cadre"][2]), sy(R["tableau"]["cadre"][3])],
                 "prints": [[sx(p[0]), sx(p[1]), sy(p[2]), sy(p[3])] for p in R["tableau"]["toiles"]]} if R.get("tableau") else None),
        "cameras": {
            "maquette": cams.get("maquette", {"az": 240, "el": 55, "dist": 31}),
            "interieur": {kk: (spt(v) if kk in ("de", "vers") else v) for kk, v in cams["interieur"].items()} if "interieur" in cams else None,
            "interieur_b": {kk: (spt(v) if kk in ("de", "vers") else v) for kk, v in cams["interieur_b"].items()} if "interieur_b" in cams else None,
        },
        "film": {
            "orbite_dist": film.get("orbite_dist", [40, 37, 36, 33]),
            "atterrissage": spt(film["atterrissage"]),
            "plongee": [spt(p) for p in film["plongee"]],
            "regards": [spt(p) for p in film["regards"]],
            "marche": [spt(p) for p in film["marche"]],
            "regard_final": spt(film["regard_final"]),
        } if film else None,
    }
    json.dump(walls, open(os.path.join(d, "walls.json"), "w", encoding="utf-8"), indent=1)
    json.dump(plan, open(os.path.join(d, "plan.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)

    dr = ImageDraw.Draw(img, "RGBA")

    def px(x, y):
        return (x * ppm, y * ppm)

    for w in walls["walls"]:
        dr.rectangle([px(w["x0"], w["y0"]), px(w["x1"], w["y1"])], fill=(255, 0, 0, 110))
    col = {"door": (0, 160, 0, 170), "entrance": (0, 90, 255, 180), "window": (0, 200, 255, 180), "glazing": (180, 0, 255, 180), "garage": (255, 150, 0, 180)}
    for o in plan["openings"] + plan["garage_doors"]:
        dr.rectangle([px(o["x0"], o["y0"]), px(o["x1"], o["y1"])], fill=col[o["kind"]])
    DIR = {"+x": (1, 0), "-x": (-1, 0), "+y": (0, 1), "-y": (0, -1)}
    for f in plan["furniture"]:
        if "x0" in f:
            dr.rectangle([px(f["x0"], f["y0"]), px(f["x1"], f["y1"])], outline=(255, 120, 0, 255), width=2)
            cx, cy = px((f["x0"] + f["x1"]) / 2, (f["y0"] + f["y1"]) / 2)
        elif "at" in f:
            cx, cy = px(*f["at"][:2])
            dr.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], outline=(255, 120, 0, 255), width=2)
        else:
            continue
        o_ = f.get("face") or f.get("head")
        if o_ in DIR:
            dx, dy = DIR[o_]
            dr.line([(cx, cy), (cx + dx * 0.45 * ppm, cy + dy * 0.45 * ppm)], fill=(140, 60, 0, 255), width=3)
        if f.get("type") == "shower" and f.get("glass") in ("x0", "x1", "y0", "y1"):
            g = f["glass"]
            if g[0] == "x":
                xx = px(f[g], 0)[0]
                dr.line([(xx, px(0, f["y0"])[1]), (xx, px(0, f["y1"])[1])], fill=(0, 160, 255, 255), width=3)
            else:
                yy = px(0, f[g])[1]
                dr.line([(px(f["x0"], 0)[0], yy), (px(f["x1"], 0)[0], yy)], fill=(0, 160, 255, 255), width=3)
    for o in plan["openings"]:
        if o.get("leaf"):
            dr.line([px(*o["leaf"]["hinge"][:2]), px(*o["leaf"]["to"][:2])], fill=(0, 110, 0, 255), width=2)
    if k:
        for key in ("run", "island"):
            if key in k:
                r = k[key]
                dr.rectangle([px(r[0], r[2]), px(r[1], r[3])], outline=(0, 0, 0, 255), width=2)
    if plan["film"]:
        pts = [px(*p[:2]) for p in plan["film"]["marche"]]
        for a, b in zip(pts, pts[1:]):
            dr.line([a, b], fill=(255, 0, 200, 255), width=3)
        x, y = px(*plan["film"]["regard_final"][:2])
        dr.ellipse([x - 6, y - 6, x + 6, y + 6], outline=(255, 0, 200, 255), width=3)
        dr.line([pts[-1], (x, y)], fill=(255, 0, 200, 140), width=1)
        for q in plan["film"]["plongee"]:
            x, y = px(*q[:2])
            dr.rectangle([x - 5, y - 5, x + 5, y + 5], outline=(255, 0, 200, 255), width=2)
    for name, c in plan["cameras"].items():
        if c and "de" in c:
            a, b = px(*c["de"][:2]), px(*c["vers"][:2])
            dr.line([a, b], fill=(0, 0, 0, 160), width=1)
            dr.ellipse([a[0] - 5, a[1] - 5, a[0] + 5, a[1] + 5], fill=(0, 0, 0, 200))
    x0 = min(w["x0"] for w in walls["walls"]) * ppm - 40
    y0 = min(w["y0"] for w in walls["walls"]) * ppm - 40
    x1 = max(w["x1"] for w in walls["walls"]) * ppm + 40
    y1 = max(w["y1"] for w in walls["walls"]) * ppm + 40
    crop = img.crop((max(0, int(x0)), max(0, int(y0)), min(img.width, int(x1)), min(img.height, int(y1))))
    s = max(1.0, 1400 / max(crop.size))
    crop.resize((int(crop.width * s), int(crop.height * s))).save(os.path.join(d, "controle.png"))
    print(f"{len(pieces)} morceaux de murs, {len(opens)} ouvertures, {len(plan['furniture'])} meubles -> walls.json, plan.json, controle.png")


if __name__ == "__main__":
    main()
