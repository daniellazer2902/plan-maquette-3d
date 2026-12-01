"""Crée (ou met à jour) la scène Blender d'un plan orthogonal à partir de l'exemple « appartement » de Blueprint.

  python scripts/scene_ortho.py <dossier du projet> <slug>

Copie houses/apartment/{build,film,score}.py et music_plan.json dans <dépôt>/houses/<slug>/, avec plan.png,
walls.json et plan.json du projet, puis remplace ce que l'exemple code en dur (centre, cuisine, balcon, rideaux,
spots, tableau, caméras, trajet du film) par une lecture de plan.json. À relancer après chaque modification du relevé.
"""
import json
import os
import re
import shutil
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass

CONF = os.path.join(os.path.expanduser("~"), ".blueprint", "plan-maquette.json")


def sub(s, old, new, label):
    if old not in s:
        sys.exit(f"modèle Blueprint inattendu ({label}) : lancer d'abord scripts/installer.py pour revenir à la version figée")
    return s.replace(old, new, 1)


def guard(s, start, end, cond, label):
    """met la section de start (inclus) à end (exclu) sous un if, en l'indentant"""
    i, j = s.find(start), s.find(end)
    if i < 0 or j < 0 or j < i:
        sys.exit(f"modèle Blueprint inattendu ({label})")
    body = s[i:j].rstrip("\n").split("\n")
    head, rest = body[0], body[1:]
    block = head + "\n" + f"if {cond}:\n" + "\n".join(("    " + l) if l.strip() else l for l in rest) + "\n\n\n"
    return s[:i] + block + s[j:]


def patch_build(s):
    s = sub(s, 'OUT = os.path.join(os.environ.get("BLUEPRINT_OUT", "blueprint-out"), "apartment")',
            'OUT = os.path.join(os.environ.get("BLUEPRINT_OUT", "blueprint-out"), os.path.basename(HERE))', "sortie")
    s = sub(s, "CX, CY = 13.2, 16.3", 'CX, CY = PLAN["center"]', "centre")
    s = sub(s, '    pts = PLAN["balcony"]["poly"]', '    pts = (PLAN.get("balcony") or {}).get("poly") or []', "balcon")
    s = sub(s, "# ---------------------------------------------------------------- balcony: a step down, deck, glass rail",
            '''for g in PLAN.get("garage_doors", []):
    box("garage_lintel", g["x0"], g["x1"], g["y0"], g["y1"], 2.2, H, M["wall"], bevel=0.002, cap=M["cap"])
    gx_, gy_ = (g["x0"] + g["x1"]) / 2, (g["y0"] + g["y1"]) / 2
    for k_ in range(5):
        if g["x1"] - g["x0"] < g["y1"] - g["y0"]:
            box("garage_panel", gx_ - 0.03, gx_ + 0.03, g["y0"] + 0.02, g["y1"] - 0.02, 0.02 + k_ * 0.436, 0.45 + k_ * 0.436, M["white"], bevel=0.006)
        else:
            box("garage_panel", g["x0"] + 0.02, g["x1"] - 0.02, gy_ - 0.03, gy_ + 0.03, 0.02 + k_ * 0.436, 0.45 + k_ * 0.436, M["white"], bevel=0.006)

# ---------------------------------------------------------------- balcony: a step down, deck, glass rail''', "porte de garage")
    s = guard(s, "# ---------------------------------------------------------------- balcony: a step down, deck, glass rail",
              "# ---------------------------------------------------------------- kitchen", 'PLAN.get("balcony")', "section balcon")
    s = sub(s, '''hx = K["hob"]
box("hob", hx - 0.3, hx + 0.3, ky0 + 0.08, ky0 + 0.6, 0.9, 0.906, M["hob"], bevel=0.002)''',
            '''hx = K["hob"]
if K.get("island"):
    ix0, ix1, iy0, iy1 = K["island"]
    box("island_plinth", ix0 + 0.04, ix1 - 0.04, iy0 + 0.04, iy1 - 0.04, 0.0, 0.1, M["black"], bevel=0.002)
    box("island_units", ix0, ix1, iy0, iy1, 0.1, 0.86, M["sage"], bevel=0.004)
    box("island_top", ix0 - 0.03, ix1 + 0.03, iy0 - 0.03, iy1 + 0.25, 0.86, 0.9, M["marble"], bevel=0.004)
    box("hob", hx - 0.3, hx + 0.3, iy0 + 0.05, iy0 + 0.55, 0.9, 0.906, M["hob"], bevel=0.002)
else:
    box("hob", hx - 0.3, hx + 0.3, ky0 + 0.08, ky0 + 0.6, 0.9, 0.906, M["hob"], bevel=0.002)''', "îlot de cuisine")
    s = sub(s, 'box("splashback", fx1, kx1, ky0, ky0 + 0.02, 0.9, 1.48, M["marble"], bevel=0.002)\n',
            '''cuts_ = sorted((max(fx1, o["x0"]), min(kx1, o["x1"]), o.get("sill", 0.0)) for o in PLAN["openings"]
               if o["kind"] in ("window", "glazing") and abs(o["y1"] - ky0) < 0.05 and o["x1"] > fx1 and o["x0"] < kx1)
a_ = fx1
for c0_, c1_, sill_ in cuts_:
    if c0_ > a_:
        box("splashback", a_, c0_, ky0, ky0 + 0.02, 0.9, 1.48, M["marble"], bevel=0.002)
    if sill_ > 0.95:
        box("splashback", c0_, c1_, ky0, ky0 + 0.02, 0.9, sill_ - 0.01, M["marble"], bevel=0.002)
    a_ = c1_
if a_ < kx1:
    box("splashback", a_, kx1, ky0, ky0 + 0.02, 0.9, 1.48, M["marble"], bevel=0.002)
''', "crédence sous la fenêtre")
    s = sub(s, '''box("wall_units", fx1, kx1, ky0, ky0 + 0.35, 1.48, 2.3, M["white"], bevel=0.004)
box("wall_units_shelf", fx1, kx1, ky0, ky0 + 0.36, 1.47, 1.49, M["oak"], bevel=0.002)''',
            '''ux_ = K.get("uppers", [fx1, kx1])
if ux_:
    box("wall_units", ux_[0], ux_[1], ky0, ky0 + 0.35, 1.48, 2.3, M["white"], bevel=0.004)
    box("wall_units_shelf", ux_[0], ux_[1], ky0, ky0 + 0.36, 1.47, 1.49, M["oak"], bevel=0.002)''', "meubles hauts")
    s = guard(s, "# ---------------------------------------------------------------- kitchen",
              "# ---------------------------------------------------------------- furniture", 'PLAN.get("kitchen")', "section cuisine")
    s = re.sub(r"CURTAINS = \[.*?\]\n", 'CURTAINS = [tuple(c) for c in PLAN.get("curtains", [])]\n', s, count=1, flags=re.S)
    s = re.sub(r'# a two-block print over the sofa.*?place\("potted_plant_04"[^\n]*\n',
               '''ART = PLAN.get("art")
if ART:
    box("art_frame", *ART["frame"], 1.3, 2.12, M["black"], bevel=0.004)
    for k_, pr_ in enumerate(ART["prints"][:2]):
        box("art_print", *pr_, 1.34, 2.08, M["art" if k_ == 0 else "art2"], bevel=0.0)
''', s, count=1, flags=re.S)
    s = re.sub(r"DOWN = \(\(.*?\)\)\n", 'DOWN = [tuple(p[:2]) for p in PLAN.get("downlights", [])]\n', s, count=1, flags=re.S)
    s = re.sub(r'# books and a vase on the living-room console.*?place\("ceramic_vase_01"[^\n]*\n',
               '''for d_ in PLAN.get("decor", []):
    place(d_["model"], d_["at"][0], d_["at"][1], z=d_.get("z", 0.0), height=d_.get("height"))
''', s, count=1, flags=re.S)
    s = sub(s, "IMW, IMH, PXM = 2262, 3200, 86.0", 'IMW, IMH = PLAN["image_px"]\n    PXM = PLAN["px_per_m"]', "plan imprimé")
    s = sub(s, "gp = P(13.2, 16.3)", "gp = P(CX, CY)", "ombre")
    s = sub(s, '''    tgt = Vector((0.7, 0.9, 0.0))
    az_, el_, dist = math.radians(252), math.radians(55), 33.0''',
            '''    tgt = Vector((0.0, 0.0, 0.0))
    cm_ = PLAN["cameras"]["maquette"]
    az_, el_, dist = math.radians(cm_["az"]), math.radians(cm_["el"]), cm_["dist"]''', "caméra maquette")
    s = re.sub(r"def living\(\):\n    return interior\(.*?\)\n",
               'def living():\n    c_ = PLAN["cameras"]["interieur"]\n    return interior(tuple(c_["de"][:2]), tuple(c_["vers"][:2]), c_.get("focale", 19), c_.get("decalage", -0.04))\n', s, count=1, flags=re.S)
    s = re.sub(r"def living_b\(\):\n    return interior\(.*?\)\n",
               'def living_b():\n    c_ = PLAN["cameras"].get("interieur_b") or PLAN["cameras"]["interieur"]\n    return interior(tuple(c_["de"][:2]), tuple(c_["vers"][:2]), c_.get("focale", 18), c_.get("decalage", -0.03))\n', s, count=1, flags=re.S)
    s = sub(s, 'SHOT = {"dollhouse": dollhouse, "living": living, "living_b": living_b}',
            'SHOT = {"dollhouse": dollhouse, "living": living, "living_b": living_b, "maquette": dollhouse, "interieur": living, "interieur_b": living_b}', "noms des vues")
    s = sub(s, '"apartment.blend"', 'os.path.basename(HERE) + ".blend"', "fichier blend")
    return s


def patch_film(s):
    s = sub(s, 'OUTDIR = str(OPTS.get("out", os.path.join(os.environ.get("BLUEPRINT_OUT", "blueprint-out"), "apartment", "film")))',
            'OUTDIR = str(OPTS.get("out", os.path.join(os.environ.get("BLUEPRINT_OUT", "blueprint-out"), os.path.basename(HERE), "film")))', "sortie film")
    s = s.replace('"blueprint-out"), "apartment"), "film.blend")', '"blueprint-out"), os.path.basename(HERE)), "film.blend")')
    s = sub(s, '''    "dist": [(0, 31.0), (T_PLAN, 29.0), (T_TILT, 35.0), (T_ORBIT, 33.5)],
    "tx": [(0, 13.2), (T_PLAN, 13.25), (T_TILT, 13.3), (T_ORBIT, 12.9)],
    "ty": [(0, 14.4), (T_PLAN, 14.9), (T_TILT, 15.9), (T_ORBIT, 16.3)],''',
            '''    "dist": list(zip((0, T_PLAN, T_TILT, T_ORBIT), FILMP["orbite_dist"])),
    "tx": [(0, G["CX"]), (T_PLAN, G["CX"]), (T_TILT, G["CX"]), (T_ORBIT, G["CX"] - 0.3)],
    "ty": [(0, G["CY"]), (T_PLAN, G["CY"]), (T_TILT, G["CY"] + 0.3), (T_ORBIT, G["CY"] + 0.5)],''', "orbite")
    s = sub(s, "ORBIT = {  # elevation", 'FILMP = G["PLAN"]["film"]\nORBIT = {  # elevation', "paramètres du film")
    s = sub(s, "LAND = V3(9.95, 19.35, EYE)", 'LAND = V3(*FILMP["atterrissage"][:2], EYE)', "atterrissage")
    s = sub(s, "D_P1, D_P2 = V3(9.1, 24.5, 11.0), V3(9.95, 19.8, 3.4)", 'D_P1, D_P2 = [V3(*p[:2], p[2] if len(p) > 2 else z_) for p, z_ in zip(FILMP["plongee"], (11.0, 3.4))]', "plongée")
    s = sub(s, "D_T1, D_T2, D_T3 = V3(9.4, 18.5, 0.0), V3(9.95, 17.4, 0.7), V3(9.97, 15.2, 1.45)",
            'D_T1, D_T2, D_T3 = [V3(*p[:2], p[2] if len(p) > 2 else z_) for p, z_ in zip(FILMP["regards"], (0.0, 0.7, 1.45))]', "regards")
    s = re.sub(r"WALK = \[\(9\.95.*?\]\n", 'WALK = [tuple(p[:2]) for p in FILMP["marche"]]\n', s, count=1, flags=re.S)
    s = sub(s, "END_LOOK = V3(7.0, 19.9, 1.2)", 'END_LOOK = V3(*FILMP["regard_final"][:2], FILMP["regard_final"][2] if len(FILMP["regard_final"]) > 2 else 1.2)', "regard final")
    s = sub(s, "    bpy.ops.render.render(animation=True)", "    scene.render.use_overwrite = False\n    bpy.ops.render.render(animation=True)", "reprise du film")
    s = sub(s, '    out_ = smoother((-CAM[f - 1][0].y - (20.15 - G["CY"])) / 0.9) if t > T_SETTLE else 0.0', "    out_ = 0.0", "exposition balcon")
    return s


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    proj, slug = sys.argv[1], sys.argv[2]
    conf = json.load(open(CONF, encoding="utf-8"))
    src = os.path.join(conf["repo"], "houses", "apartment")
    dst = os.path.join(conf["repo"], "houses", slug)
    os.makedirs(dst, exist_ok=True)
    img = json.load(open(os.path.join(proj, "walls.json"), encoding="utf-8")).get("image", "plan.png")
    shutil.copy(os.path.join(proj, img), os.path.join(dst, "plan.png"))
    for f in ("walls.json", "plan.json"):
        shutil.copy(os.path.join(proj, f), os.path.join(dst, f))
    P = json.load(open(os.path.join(proj, "plan.json"), encoding="utf-8"))
    if not P.get("film"):
        print("note : pas de bloc film dans le relevé, seules les images fixes marcheront")
    if not P["cameras"].get("interieur"):
        sys.exit("le relevé doit donner cameras.interieur (de, vers)")
    for f in ("score.py", "music_plan.json"):
        shutil.copy(os.path.join(src, f), os.path.join(dst, f))
    b = patch_build(open(os.path.join(src, "build.py"), encoding="utf-8").read())
    b = b.replace('PLAN = json.load(open(os.path.join(HERE, "plan.json")))', 'PLAN = json.load(open(os.path.join(HERE, "plan.json"), encoding="utf-8"))')
    open(os.path.join(dst, "build.py"), "w", encoding="utf-8").write(b)
    open(os.path.join(dst, "film.py"), "w", encoding="utf-8").write(patch_film(open(os.path.join(src, "film.py"), encoding="utf-8").read()))
    print("scène prête :", dst)


if __name__ == "__main__":
    main()
