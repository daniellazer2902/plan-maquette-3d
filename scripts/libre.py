"""Plans non orthogonaux (murs courbes ou en biais) : contrôle du relevé et installation de la scène.

  python scripts/libre.py controle <dossier du projet>          scene.json redessiné sur plan.png -> controle.png
  python scripts/libre.py scene <dossier du projet> <slug>      copie la scène dans <dépôt>/houses/<slug>/

scene.json est en mètres, x vers la droite, y vers le HAUT (y = -pixel / px_per_m), origine au coin haut-gauche de
plan.png. Format : references/format-releve.md.
"""
import json
import os
import shutil
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
CONF = os.path.join(os.path.expanduser("~"), ".blueprint", "plan-maquette.json")
REQUIRED = ("outline", "walls", "walk", "height", "door_head", "image_px", "px_per_m")


def load(proj):
    D = json.load(open(os.path.join(proj, "scene.json"), encoding="utf-8"))
    missing = [k for k in REQUIRED if k not in D]
    if missing:
        sys.exit("scene.json incomplet, il manque : " + ", ".join(missing))
    for k in ("doors", "lifts", "stairs", "desks", "tables", "plants", "lights"):
        D.setdefault(k, [])
    return D


def controle(proj):
    D = load(proj)
    s = D["px_per_m"]
    im = Image.open(os.path.join(proj, D.get("plan", "plan.png"))).convert("RGB")
    k = max(1, round(1800 / im.width))
    im = im.resize((im.width * k, im.height * k))
    dr = ImageDraw.Draw(im, "RGBA")

    def P(p):
        return (p[0] * s * k, -p[1] * s * k)

    dr.line([P(p) for p in D["outline"] + D["outline"][:1]], fill=(0, 90, 255, 220), width=2 * k)
    for w in D["walls"]:
        dr.line([P(w["a"]), P(w["b"])], fill=(160, 0, 160, 220) if w.get("kind") == "noyau" else (255, 0, 0, 190), width=2 * k)
    for d in D["doors"]:
        dr.line([P(d["a"]), P(d["b"])], fill=(0, 200, 0, 240), width=3 * k)
    for l in D["lifts"]:
        x, y = P(l["c"])
        r = l["side"] / 2 * s * k
        dr.rectangle([x - r, y - r, x + r, y + r], outline=(255, 140, 0, 255), width=2)
    for st in D["stairs"]:
        if "x0" in st:
            dr.rectangle([P((st["x0"], st["y1"])), P((st["x1"], st["y0"]))], outline=(0, 0, 0, 255), width=2)
        else:
            x, y = P(st["c"])
            dr.ellipse([x - 6, y - 6, x + 6, y + 6], outline=(0, 0, 0, 255), width=2)
    for de in D["desks"]:
        x, y = P(de["c"])
        dr.rectangle([x - 3 * k, y - 3 * k, x + 3 * k, y + 3 * k], fill=(255, 140, 0, 200))
    pts = [P(p) for p in D["walk"]]
    for a, b in zip(pts, pts[1:]):
        dr.line([a, b], fill=(255, 0, 200, 255), width=2 * k)
    if pts:
        dr.ellipse([pts[0][0] - 8, pts[0][1] - 8, pts[0][0] + 8, pts[0][1] + 8], outline=(255, 0, 200, 255), width=3)
    out = os.path.join(proj, "controle.png")
    im.save(out)
    print(f"{len(D['walls'])} murs, {len(D['doors'])} portes, {len(D['desks'])} postes -> {out}")


def scene(proj, slug):
    load(proj)
    conf = json.load(open(CONF, encoding="utf-8"))
    dst = os.path.join(conf["repo"], "houses", slug)
    os.makedirs(dst, exist_ok=True)
    shutil.copy(os.path.join(HERE, "blender", "scene_libre.py"), os.path.join(dst, "scene.py"))
    shutil.copy(os.path.join(proj, "scene.json"), os.path.join(dst, "scene.json"))
    D = json.load(open(os.path.join(proj, "scene.json"), encoding="utf-8"))
    shutil.copy(os.path.join(proj, D.get("plan", "plan.png")), os.path.join(dst, "plan.png"))
    print("scène prête :", dst)


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("controle", "scene"):
        sys.exit(__doc__)
    if sys.argv[1] == "controle":
        controle(sys.argv[2])
    else:
        if len(sys.argv) < 4:
            sys.exit(__doc__)
        scene(sys.argv[2], sys.argv[3])


if __name__ == "__main__":
    main()
