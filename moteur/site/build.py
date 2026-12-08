"""Assemble la page de consultation d'un chantier, en un seul fichier lisible sans serveur :

    CHANTIER=<dossier> python moteur/site/build.py   ->  <chantier>/livrables/plans_3d/index.html
    (RELEVE=auto : relevé automatique corrigé, page index_auto.html avec l'éditeur)

Préalable, une fois : npm install dans moteur/site (three et esbuild).
"""
import base64
import io
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")
SITE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.environ.get("CHANTIER", os.getcwd()))
OUT = os.path.join(ROOT, "livrables", "plans_3d")
AUTO = os.environ.get("RELEVE") == "auto"
B = json.load(open(os.path.join(ROOT, "batiment_auto.json" if AUTO else "batiment.json"), encoding="utf-8"))
PXM = B["pxm"]
NIV = {"ss": "Sous-sol", "rdc": "Rez-de-chaussée", "e1": "1er étage", "e2": "2e étage", "e3": "3e étage", "e4": "4e étage",
       "e5": "5e étage", "e6": "6e étage"}


def scan(L):
    """calque du plan scanné : traits en alpha, recadré sur le niveau, placé en coordonnées monde (3 coins)"""
    p = L["plan"]
    a, b, a0 = complex(*p["a"]), complex(*p["b"]), complex(*p["a0"])

    def world(px, py):
        z = a * complex(px, py) + b
        return [(z.real - a0.real) / PXM, -(z.imag - a0.imag) / PXM]

    def pix(x, y):
        z = complex(x * PXM + a0.real, -y * PXM + a0.imag)
        q = (z - b) / a
        return q.real, q.imag

    im = Image.open(os.path.join(ROOT, p["img"])).convert("L")
    ext = L["outer"]["ext"]
    xs, ys = zip(*[pix(*q) for q in ext])
    m = 1.6 * PXM
    x0, y0 = max(int(min(xs) - m), 0), max(int(min(ys) - m), 0)
    x1, y1 = min(int(max(xs) + m), im.width), min(int(max(ys) + m), im.height)
    crop = im.crop((x0, y0, x1, y1))
    crop = crop.resize((crop.width * 2 // 3, crop.height * 2 // 3), Image.LANCZOS)
    g = np.asarray(crop, dtype=np.float32)
    alpha = np.clip((215 - g) / 150, 0, 1) * 255  # traits en blanc : lu comme alphaMap (canal vert)
    buf = io.BytesIO()
    Image.fromarray(alpha.astype(np.uint8), "L").save(buf, "PNG", optimize=True)
    return {"src": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(),
            "o": world(x0, y0), "ux": world(x1, y0), "vy": world(x0, y1)}


def photo(chemin, cote=1400):
    """photo de rue embarquée dans la page (JPEG réduit)"""
    im = Image.open(os.path.join(ROOT, chemin)).convert("RGB")
    im.thumbnail((cote, cote), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=82, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def facades():
    """comparaison maquette / photo de rue (facultatif, propre au bâtiment : facades.json)"""
    p = os.path.join(ROOT, "facades.json")
    if not os.path.exists(p):
        return []
    out = []
    for f in json.load(open(p, encoding="utf-8"))["facades"]:
        out.append(dict(f, photos=[photo(c) for c in f["photos"]]))
        print("façade", f["id"], sum(len(x) for x in out[-1]["photos"]) // 1024, "ko de photos")
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    data = {"levels": [], "stairs": B["stairs"], "hyp": B["hyp"], "z": B["z"], "slab": B["slab"], "open": B["open"],
            "ref": B.get("ref", "rdc"),
            "facades": facades()}
    for L in B["levels"]:
        d = {k: v for k, v in L.items() if k != "plan"}
        d["nom"] = NIV.get(L["id"], L["id"]) + (" (combles)" if L.get("rampants") else "")
        d["scan"] = scan(L)
        cp = os.path.join(ROOT, "vecto", f"corrections_{L['id']}.json")
        if AUTO:
            d["corrections"] = json.load(open(cp, encoding="utf-8")) if os.path.exists(cp) else {}
        data["levels"].append(d)
        print(L["id"], "calque", len(d["scan"]["src"]) // 1024, "ko")
    with open(os.path.join(SITE, "src", "data.js"), "w", encoding="utf-8") as f:
        f.write("export const DATA = " + json.dumps(data, ensure_ascii=False) + ";\n")
    esb = os.path.join(SITE, "node_modules", ".bin", "esbuild.cmd")
    js = subprocess.run([esb, os.path.join(SITE, "src", "main.js"), "--bundle", "--minify", "--format=iife", "--target=es2020"],
                        capture_output=True, text=True, encoding="utf-8", cwd=SITE)
    if js.returncode:
        sys.exit(js.stderr)
    tpl = open(os.path.join(SITE, "src", "index.html"), encoding="utf-8").read()
    html = tpl.replace("/*APP*/", js.stdout.replace("</script", "<\\/script"))
    nom = "index_auto.html" if AUTO else "index.html"
    open(os.path.join(OUT, nom), "w", encoding="utf-8").write(html)
    print("page :", os.path.join(OUT, nom), f"{len(html) / 2**20:.1f} Mo")


if __name__ == "__main__":
    main()
