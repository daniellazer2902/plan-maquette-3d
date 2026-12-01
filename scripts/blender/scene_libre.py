"""Scène libre : un plateau à murs quelconques (courbes, en biais) décrit dans scene.json (format :
references/format-releve.md), pour les plans que l'exemple orthogonal de Blueprint ne sait pas faire.

Façade en cordes le long du contour (vitre et trumeau en alternance, ou tout vitré), cloisons et noyaux entre deux
points, ascenseurs et escaliers orientés, postes de travail, tables, plantes. Chaque pièce est un objet tagué par
étape (K.PARTS) : le film les fait tomber à leur place, étape par étape, puis plonge à l'intérieur et suit la marche.

Images fixes :
  blender -b --factory-startup -P houses/<slug>/scene.py -- aerial corridor --samples 32 --res 960x540
Film :
  blender -b --factory-startup -P houses/<slug>/scene.py -- --film --res 1280x720 --samples 32 [--step 3] [--stills 0,5,12]
"""
import json
import math
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "kit"))
import bmesh  # noqa: E402
import bpy  # noqa: E402
from mathutils import Matrix, Quaternion, Vector  # noqa: E402

import bkit as K  # noqa: E402

OPTS, SHOTS = K.args(("aerial", "corridor"))
FILM = bool(OPTS.get("film"))
scene = K.setup(OPTS, samples=64, res="1280x720")
D = json.load(open(os.path.join(HERE, "scene.json"), encoding="utf-8"))
H, DH = D["height"], D["door_head"]
OUT = os.path.join(os.environ.get("BLUEPRINT_OUT", "blueprint-out"), os.path.basename(HERE))
os.makedirs(OUT, exist_ok=True)
t0 = time.time()
rng = random.Random(3)

OUTLINE = [tuple(p) for p in D["outline"]]
CEN = Vector((sum(p[0] for p in OUTLINE) / len(OUTLINE), sum(p[1] for p in OUTLINE) / len(OUTLINE), 0.0))

# ---------------------------------------------------------------- matériaux
M = {
    "floor": K.textured("floor", "oak_veneer_01", 1.8, value=0.85),
    "slab": K.principled("slab", (0.5, 0.5, 0.48), 0.85),
    "plaster": K.principled("plaster", (0.86, 0.86, 0.84), 0.85),
    "core": K.principled("core", (0.6, 0.59, 0.56), 0.8),
    "panel": K.principled("panel", (0.11, 0.12, 0.13), 0.35, metal=0.7),
    "mullion": K.principled("mullion", (0.06, 0.06, 0.07), 0.3, metal=0.8),
    "glass": K.glass("glass", tint=(0.86, 0.93, 0.95)),
    "desk": K.textured("desk", "oak_veneer_01", 0.8, value=1.1),
    "black": K.principled("black", (0.02, 0.02, 0.02), 0.4),
    "chair": K.principled("chair", (0.05, 0.07, 0.11), 0.75),
    "screen": K.principled("screen", (0.01, 0.01, 0.012), 0.15),
    "step": K.principled("step", (0.68, 0.67, 0.64), 0.8),
    "lift": K.principled("lift_door", (0.55, 0.56, 0.58), 0.25, metal=1.0),
    "ceiling": K.principled("ceiling", (0.9, 0.9, 0.9), 0.9),
    "light": K.emissive("light_panel", (1.0, 0.97, 0.92), 3.0),
}

# ---------------------------------------------------------------- dalle et plafond
K.STAGE[0] = "slab"
K.prism("slab", OUTLINE, lambda x, y: 0.0, 0.3, M["slab"], mats=[M["floor"], M["slab"], M["slab"]])

K.STAGE[0] = "ceiling"
INTERIOR = bpy.data.collections.new("interior")
scene.collection.children.link(INTERIOR)
ceiling = K.prism("ceiling", OUTLINE, lambda x, y: H + 0.25, 0.25, M["ceiling"])
for o in list(ceiling.users_collection):
    o.objects.unlink(ceiling)
INTERIOR.objects.link(ceiling)
CORR = [Vector((p[0], p[1], 0)) for p in D["walk"]]
for k in range(1, len(CORR) - 1, 3):
    p, q = CORR[k - 1], CORR[k + 1]
    ang = math.atan2(q.y - p.y, q.x - p.x)
    pn = K.obox("ceiling_light", (CORR[k].x, CORR[k].y, H - 0.01), (1.2, 0.3, 0.02), (0, 0, ang), M["light"], bevel=0.0)
    for o in list(pn.users_collection):
        o.objects.unlink(pn)
    INTERIOR.objects.link(pn)

# ---------------------------------------------------------------- façade : vitre et trumeau de 1,50 m en alternance
K.STAGE[0] = "facade"
FAC = []
FM = float(D.get("facade", {}).get("module", 1.5))
ALL_GLASS = D.get("facade", {}).get("motif", "alterne") == "vitre"
run, glass_on = 0.0, True
loop = OUTLINE + OUTLINE[:1]
for (ax, ay), (bx, by) in zip(loop, loop[1:]):
    a, b = Vector((ax, ay, 0)), Vector((bx, by, 0))
    ln = (b - a).length
    if ln < 1e-3:
        continue
    d = (b - a) / ln
    s = 0.0
    while s < ln - 1e-3:
        step = min(FM - run, ln - s)
        p, q = a + d * s, a + d * (s + step)
        if glass_on:
            FAC.append(K.beam("facade_glass", (p.x, p.y, H / 2), (q.x, q.y, H / 2), 0.024, H - 0.12, M["glass"], bevel=0.0))
            K.beam("facade_rail", (p.x, p.y, 0.05), (q.x, q.y, 0.05), 0.08, 0.1, M["mullion"])
            K.beam("facade_rail", (p.x, p.y, H - 0.05), (q.x, q.y, H - 0.05), 0.08, 0.1, M["mullion"])
        else:
            FAC.append(K.beam("facade_panel", (p.x, p.y, H / 2), (q.x, q.y, H / 2), 0.28, H, M["panel"]))
        if run == 0.0:
            K.box("mullion", p.x - 0.04, p.x + 0.04, p.y - 0.04, p.y + 0.04, 0.0, H, M["mullion"], bevel=0.005)
        s += step
        run += step
        if run >= FM - 1e-6:
            run, glass_on = 0.0, (True if ALL_GLASS else not glass_on)
# un bandeau de rive au-dessus de la façade
for (ax, ay), (bx, by) in zip(loop, loop[1:]):
    if math.hypot(bx - ax, by - ay) > 1e-3:
        K.beam("fascia", (ax, ay, H + 0.2), (bx, by, H + 0.2), 0.32, 0.4, M["panel"])

# ---------------------------------------------------------------- cloisons, noyaux et portes
K.STAGE[0] = "walls"
for w in D["walls"]:
    a, b = Vector((*w["a"], 0)), Vector((*w["b"], 0))
    if (b - a).length < 0.05:
        continue
    core = w["kind"] == "noyau"
    K.beam("wall_" + w["kind"], (a.x, a.y, H / 2), (b.x, b.y, H / 2), 0.2 if core else 0.1, H, M["core"] if core else M["plaster"], bevel=0.002)
for dr in D["doors"]:
    a, b = Vector((*dr["a"], 0)), Vector((*dr["b"], 0))
    K.beam("lintel", (a.x, a.y, (DH + H) / 2), (b.x, b.y, (DH + H) / 2), 0.1, H - DH, M["plaster"], bevel=0.002)

K.STAGE[0] = "core"
for lf in D["lifts"]:
    x, y = lf["c"]
    rot = math.radians(lf["rot"])
    K.obox("lift_shaft", (x, y, H / 2), (lf["side"], lf["side"], H), (0, 0, rot), M["core"], bevel=0.01)
    dvec = Vector((math.cos(rot - math.pi / 2), math.sin(rot - math.pi / 2), 0)) * (lf["side"] / 2 + 0.01)
    K.obox("lift_door", (x + dvec.x, y + dvec.y, 1.05), (0.95, 0.02, 2.1), (0, 0, rot), M["lift"], bevel=0.0)
for st in D["stairs"]:
    if "x0" in st:
        x0, x1, y0, y1 = st["x0"], st["x1"], st["y0"], st["y1"]
        xm = (x0 + x1) / 2
        n = 12
        for k in range(n):
            ya, yb = y0 + 0.4 + (y1 - y0 - 1.6) * k / n, y0 + 0.4 + (y1 - y0 - 1.6) * (k + 1) / n
            K.box("step", x0 + 0.05, xm - 0.05, ya, yb, 0.0, 0.17 * (k + 1), M["step"], bevel=0.004)
            K.box("step", xm + 0.05, x1 - 0.05, ya, yb, 0.0, max(0.02, 0.17 * (n - k) - 0.17 * n / 2 + 0.17), M["step"], bevel=0.004)
        K.box("landing", x0 + 0.05, x1 - 0.05, y1 - 1.2, y1 - 0.05, 0.0, 0.17 * n, M["step"], bevel=0.004)
        K.box("stair_wall", xm - 0.05, xm + 0.05, y0 + 0.4, y1 - 1.2, 0.0, 1.1 + 0.17 * n / 2, M["core"], bevel=0.002)
    else:
        cx, cy = st["c"]
        rot = math.radians(st["rot"])
        u = Vector((math.cos(rot), math.sin(rot), 0))
        v = Vector((-u.y, u.x, 0))
        n = 12
        for k in range(n):
            for side, h_ in ((-1, 0.17 * (k + 1)), (1, 0.17 * (n - k))):
                c = Vector((cx, cy, 0)) + v * (side * st["w"] / 4) + u * (-st["l"] / 2 + 0.6 + (st["l"] - 1.8) * (k + 0.5) / n)
                K.obox("step", (c.x, c.y, h_ / 2), ((st["l"] - 1.8) / n - 0.01, st["w"] / 2 - 0.1, h_), (0, 0, rot), M["step"], bevel=0.004)

# ---------------------------------------------------------------- postes de travail
K.STAGE[0] = "furniture"


def workstation(x, y, yaw):
    r = math.radians(yaw)
    f = Vector((math.cos(r), math.sin(r), 0))
    n = Vector((-f.y, f.x, 0))
    if n.dot(CEN - Vector((x, y, 0))) < 0:
        n = -n  # la chaise côté intérieur, l'écran côté façade
    K.obox("desk_top", (x, y, 0.735), (1.6, 0.8, 0.03), (0, 0, r), M["desk"], bevel=0.006)
    for s_ in (-0.74, 0.74):
        c = Vector((x, y, 0)) + f * s_
        K.obox("desk_leg", (c.x, c.y, 0.36), (0.05, 0.7, 0.72), (0, 0, r), M["black"], bevel=0.004)
    sc = Vector((x, y, 0)) - n * 0.25
    K.obox("monitor", (sc.x, sc.y, 0.98), (0.6, 0.025, 0.36), (0, 0, r), M["screen"], bevel=0.005)
    K.obox("monitor_foot", (sc.x, sc.y, 0.76), (0.2, 0.15, 0.02), (0, 0, r), M["black"], bevel=0.003)
    ch = Vector((x, y, 0)) + n * 0.7
    K.cyl("chair_base", ch.x, ch.y, 0.3, 0.05, 0.08, M["black"])
    K.cyl("chair_stem", ch.x, ch.y, 0.03, 0.08, 0.45, M["black"])
    K.obox("chair_seat", (ch.x, ch.y, 0.48), (0.5, 0.5, 0.07), (0, 0, r), M["chair"], bevel=0.02)
    bk = ch + n * 0.24
    K.obox("chair_back", (bk.x, bk.y, 0.8), (0.46, 0.06, 0.55), (0, 0, r), M["chair"], bevel=0.02)


for dk in D["desks"]:
    workstation(*dk["c"], dk["yaw"])
for t in D["tables"]:
    x, y = t["c"]
    K.cyl("table_top", x, y, t["r"], 0.71, 0.75, M["desk"], verts=64)
    K.cyl("table_foot", x, y, 0.08, 0.0, 0.71, M["black"])
    for k in range(6):
        a = 2 * math.pi * k / 6
        cx_, cy_ = x + (t["r"] + 0.45) * math.cos(a), y + (t["r"] + 0.45) * math.sin(a)
        K.obox("chair_seat", (cx_, cy_, 0.47), (0.48, 0.48, 0.06), (0, 0, a), M["chair"], bevel=0.02)
        K.obox("chair_back", (cx_ + 0.24 * math.cos(a), cy_ + 0.24 * math.sin(a), 0.78), (0.06, 0.44, 0.5), (0, 0, a), M["chair"], bevel=0.02)
        K.cyl("chair_stem", cx_, cy_, 0.025, 0.0, 0.45, M["black"])
for (px_, py_) in D.get("plants", []):
    K.place("potted_plant_02", px_, py_, height=1.3)
print(f"built in {time.time() - t0:.1f} s, {len(K.PARTS)} parts", flush=True)

# ---------------------------------------------------------------- sol : le plan d'évacuation imprimé sous l'étage
K.STAGE[0] = "ground"
IW, IH = D["image_px"][0] / D["px_per_m"], D["image_px"][1] / D["px_per_m"]
bm = bmesh.new()
vs = [bm.verts.new((x, y, -0.32)) for x, y in [(0, -IH), (IW, -IH), (IW, 0), (0, 0)]]
face = bm.faces.new(vs)
uvl = bm.loops.layers.uv.new("UVMap")
for lp in face.loops:
    lp[uvl].uv = (lp.vert.co.x / IW, 1 + lp.vert.co.y / IH)
pm, PN, PL, pb = K.new_mat("plan_sheet")
K.inp(pb, "Roughness", 0.8)
img = PN.new("ShaderNodeTexImage")
img.image = bpy.data.images.load(os.path.join(HERE, "plan.png"))
img.interpolation = "Cubic"
PL.new(PN.new("ShaderNodeTexCoord").outputs["UV"], img.inputs["Vector"])
PL.new(img.outputs["Color"], pb.inputs["Base Color"])
sheet = K._obj("plan_sheet", bm, [pm])
bpy.ops.mesh.primitive_plane_add(size=600, location=(IW / 2, -IH / 2, -0.34))
desk_ = bpy.context.active_object
desk_.data.materials.append(K.principled("desk_surface", (0.62, 0.6, 0.57), 0.7))

# ---------------------------------------------------------------- lumière : ciel HDRI et soleil bas
world = bpy.data.worlds.new("sky")
scene.world = world
world.use_nodes = True
WN, WL = world.node_tree.nodes, world.node_tree.links
env = WN.new("ShaderNodeTexEnvironment")
env.image = bpy.data.images.load(K.ASSETS["kloofendal_48d_partly_cloudy_puresky"])
WL.new(env.outputs["Color"], WN["Background"].inputs["Color"])
bg = WN["Background"]
bg.inputs["Strength"].default_value = 0.8
sun_d = bpy.data.lights.new("sun", "SUN")
sun_d.energy = 4.0
sun_d.angle = math.radians(1.0)
sun_d.color = (1.0, 0.93, 0.84)
sun = bpy.data.objects.new("sun", sun_d)
scene.collection.objects.link(sun)
az, el = math.radians(215), math.radians(38)
to_sun = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
sun.rotation_euler = (-to_sun).to_track_quat("-Z", "Y").to_euler()
for k in range(2, len(CORR) - 1, 6):
    lt = bpy.data.lights.new("corridor_light", "AREA")
    lt.energy, lt.size, lt.color = 45, 1.0, (1.0, 0.95, 0.88)
    lo = bpy.data.objects.new("corridor_light", lt)
    lo.location = (CORR[k].x, CORR[k].y, H - 0.05)
    INTERIOR.objects.link(lo)

for dk in D["desks"]:
    lt = bpy.data.lights.new("office_light", "AREA")
    lt.energy, lt.size, lt.color = 60, 1.2, (1.0, 0.95, 0.88)
    lo = bpy.data.objects.new("office_light", lt)
    lo.location = (dk["c"][0], dk["c"][1], H - 0.05)
    INTERIOR.objects.link(lo)

for hx, hy in D.get("lights", []):
    lt = bpy.data.lights.new("hall_light", "AREA")
    lt.energy, lt.size, lt.color = 180, 1.5, (1.0, 0.95, 0.88)
    lo = bpy.data.objects.new("hall_light", lt)
    lo.location = (hx, hy, H - 0.05)
    INTERIOR.objects.link(lo)
    pn = K.obox("ceiling_light", (hx, hy, H - 0.01), (1.2, 1.2, 0.02), (0, 0, 0), M["light"], bevel=0.0)
    for c_ in list(pn.users_collection):
        c_.objects.unlink(pn)
    INTERIOR.objects.link(pn)

CENTER = Vector((*D["center"], 0.0)) if D.get("center") else CEN.copy()
EXT = max(max(p[0] for p in OUTLINE) - min(p[0] for p in OUTLINE), max(p[1] for p in OUTLINE) - min(p[1] for p in OUTLINE))
ORB = dict({"az_start": 270.0, "az_end": 215.0, "el_end": 40.0, "dist_end": EXT * 0.9, "aerial_az": 250.0, "aerial_el": 48.0, "aerial_dist": EXT * 1.0}, **D.get("orbit", {}))


def cam_obj(name):
    cd = bpy.data.cameras.new(name)
    cd.sensor_width = 36
    cd.clip_start = 0.04
    cd.clip_end = 600
    o = bpy.data.objects.new(name, cd)
    scene.collection.objects.link(o)
    return o


def look(loc, tgt):
    return (tgt - loc).to_track_quat("-Z", "Y")


def sph(tgt, el, az, dist):
    e, a = math.radians(el), math.radians(az)
    return tgt + Vector((math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e))) * dist


if not FILM:
    def aerial():
        INTERIOR.hide_render = True
        scene.view_settings.exposure = 0.0
        loc = sph(CENTER, ORB["aerial_el"], ORB["aerial_az"], ORB["aerial_dist"])
        return loc, look(loc, CENTER), 40

    def corridor():
        INTERIOR.hide_render = False
        scene.view_settings.exposure = 0.2
        a, b = CORR[0], CORR[min(len(CORR) - 1, 4)]
        loc = Vector((a.x, a.y, 1.6))
        return loc, look(loc, Vector((b.x, b.y, 1.45))), 18

    for s in SHOTS:
        loc, q, lens = {"aerial": aerial, "corridor": corridor}[s]()
        c = cam_obj("cam_" + s)
        c.location, c.rotation_mode, c.rotation_quaternion = loc, "QUATERNION", q
        c.data.lens = lens
        scene.camera = c
        scene.render.filepath = os.path.join(OUT, f"render_{s}.png")
        t1 = time.time()
        bpy.ops.render.render(write_still=True)
        print(f"rendered {s} in {time.time() - t1:.1f} s", flush=True)
    sys.exit(0)

# ================================================================ le film
FPS, T_END = 30, 22.0
NF = int(round(T_END * FPS))
scene.render.fps = FPS
scene.frame_start, scene.frame_end = 1, NF


def F(t):
    return 1 + int(round(t * FPS))


def T(f):
    return (f - 1) / FPS


def smooth(x):
    x = max(0.0, min(1.0, x))
    return x * x * x * (x * (6 * x - 15) + 10)


def lerp(a, b, u):
    return a + (b - a) * u


# la caméra : vue du dessus sur le plan, orbite pendant la construction, plongée dans le hall, marche dans le couloir
T_TOP, T_ORB, T_DIVE, T_LAND = 1.2, 12.5, 15.0, 15.4
IMC = Vector((IW / 2, -IH / 2, 0))
DIST0 = max(IW, IH * 16 / 9) / 2 / math.tan(math.radians(24.2)) * 1.05
WALK = [Vector((p.x, p.y, 1.6)) for p in CORR]
HALL = WALK[0]
CUM = [0.0]
for a, b in zip(WALK, WALK[1:]):
    CUM.append(CUM[-1] + (b - a).length)


def walk_at(s):
    s = max(0.0, min(CUM[-1], s))
    i = max(0, min(len(CUM) - 2, next((k for k in range(len(CUM) - 1) if CUM[k + 1] >= s), len(CUM) - 2)))
    seg = CUM[i + 1] - CUM[i]
    return WALK[i].lerp(WALK[i + 1], (s - CUM[i]) / seg if seg > 0 else 0)


def orbit(t):
    u = smooth((t - T_TOP) / (T_ORB - T_TOP))
    el = lerp(89.9, ORB["el_end"], u)
    az = lerp(ORB["az_start"], ORB["az_end"], u)
    dist = lerp(DIST0, ORB["dist_end"], u)
    tgt = IMC.lerp(CENTER, smooth((t - T_TOP) / 5.0))
    return sph(tgt, el, az, dist), tgt, lerp(40.0, 36.0, u)


def bez(p0, p1, p2, p3, u):
    v = 1 - u
    return p0 * v ** 3 + p1 * 3 * v * v * u + p2 * 3 * v * u * u + p3 * u ** 3


D0, DT0, _ = orbit(T_ORB)
look_in = walk_at(3.0)


def cam_at(t):
    if t <= T_ORB:
        loc, tgt, lens = orbit(t)
        return loc, look(loc, tgt), lens
    if t <= T_DIVE:
        u = smooth((t - T_ORB) / (T_DIVE - T_ORB))
        loc = bez(D0, D0.lerp(HALL, 0.5) + Vector((0, -6, 14)), HALL + Vector((-2.5, -3.0, 6.0)), HALL, u)
        tgt = bez(DT0, CENTER.lerp(HALL, 0.7), HALL + Vector((-4, 0.5, 0.5)), Vector((look_in.x, look_in.y, 1.5)), u)
        return loc, look(loc, tgt), lerp(36.0, 18.0, smooth(u * 1.2 - 0.1))
    if t <= T_LAND:
        return HALL, look(HALL, Vector((look_in.x, look_in.y, 1.5))), 18.0
    x = (t - T_LAND) / (T_END - 0.4 - T_LAND)
    x = max(0.0, min(1.0, x))
    s = CUM[-1] * (x * x * (3 - 2 * x) * 0.35 + x * 0.65)
    pos = walk_at(s)
    ahead = walk_at(s + 3.0)
    yaw_glance = math.radians(32) * math.exp(-(((t - T_LAND) - 3.0) / 0.9) ** 2)
    d = Vector((ahead.x - pos.x, ahead.y - pos.y, 0)).normalized()
    d = Matrix.Rotation(-yaw_glance, 3, "Z") @ d
    ph = s / 0.62
    bob = Vector((0, 0, 0.012 * math.sin(2 * math.pi * ph)))
    return pos + bob, look(pos + bob, pos + d * 3 + Vector((0, 0, -0.1))), 18.0


cam = cam_obj("film_cam")
cam.rotation_mode = "QUATERNION"
scene.camera = cam
prev = None
cam_z = []
for f in range(1, NF + 1):
    loc, q, lens = cam_at(T(f))
    if prev is not None and prev.dot(q) < 0:
        q = -q
    prev = q
    cam.location, cam.rotation_quaternion = loc, q
    cam.data.lens = lens
    cam.keyframe_insert("location", frame=f)
    cam.keyframe_insert("rotation_quaternion", frame=f)
    cam.data.keyframe_insert("lens", frame=f)
    cam_z.append(loc.z)
f_inside = next(f for f in range(1, NF + 1) if T(f) > T_ORB and cam_z[f - 1] < H + 0.6)

# le plafond et les lumières du couloir n'existent que vu de l'intérieur ; l'exposition s'ouvre en entrant
for o in list(INTERIOR.all_objects):
    o.hide_render = True
    o.keyframe_insert("hide_render", frame=1)
    o.hide_render = False
    o.keyframe_insert("hide_render", frame=f_inside)
for f in range(1, NF + 1, 3):
    k = smooth((8.0 - cam_z[f - 1]) / 6.0) if T(f) > T_ORB else 0.0
    scene.view_settings.exposure = 0.2 * k
    scene.view_settings.keyframe_insert("exposure", frame=f)

# la construction : chaque pièce tombe à sa place, étape par étape, dans un balayage d'ouest en est
WAVES = {"slab": (1.4, 2.0), "facade": (2.2, 6.2), "walls": (4.6, 8.0), "core": (6.0, 8.6), "furniture": (8.0, 10.6)}
timeline = []
by_stage = {}
for o, st in K.PARTS:
    if st in WAVES and o.parent is None:
        by_stage.setdefault(st, []).append(o)
for st, objs in by_stage.items():
    a, b = WAVES[st]
    if st == "facade":
        objs.sort(key=lambda o: math.atan2(o.location.y - CEN.y, o.location.x - CEN.x) + rng.uniform(-0.05, 0.05))
    else:
        objs.sort(key=lambda o: o.location.x + rng.uniform(-2, 2))
    for i, o in enumerate(objs):
        land = a + (b - a) * i / max(1, len(objs) - 1) + rng.uniform(-0.08, 0.08)
        dur = 0.55 + rng.random() * 0.35 if st != "slab" else 0.6
        launch = land - dur
        rest_l, rest_r = o.location.copy(), o.rotation_euler.copy()
        o.rotation_mode = "XYZ"
        drop = Vector((rng.uniform(-2.5, 2.5), rng.uniform(-2.5, 2.5), rng.uniform(7, 14) if st != "slab" else 2.0))
        o.location = rest_l + drop
        o.rotation_euler = (rest_r.x + rng.uniform(-0.6, 0.6), rest_r.y + rng.uniform(-0.6, 0.6), rest_r.z + rng.uniform(-0.9, 0.9))
        o.scale = (0.0, 0.0, 0.0)
        o.keyframe_insert("scale", frame=max(1, F(launch) - 1))
        o.scale = (1.0, 1.0, 1.0)
        o.keyframe_insert("scale", frame=F(launch))
        o.keyframe_insert("location", frame=F(launch))
        o.keyframe_insert("rotation_euler", frame=F(launch))
        o.location, o.rotation_euler = rest_l, rest_r
        o.keyframe_insert("location", frame=F(land))
        o.keyframe_insert("rotation_euler", frame=F(land))
        timeline.append({"t": round(land, 3), "stage": st, "name": o.name.split(".")[0]})
        if o.animation_data and o.animation_data.action:
            for fc in getattr(o.animation_data.action, "fcurves", []):
                if fc.data_path == "scale":
                    for kp in fc.keyframe_points:
                        kp.interpolation = "CONSTANT"
OUTDIR = str(OPTS.get("out", os.path.join(OUT, "film")))
os.makedirs(OUTDIR, exist_ok=True)
json.dump({"duration": T_END, "fps": FPS, "events": sorted(timeline, key=lambda e: e["t"])}, open(os.path.join(OUT, "timeline.json"), "w"), indent=0)
scene.render.use_motion_blur = True
scene.render.motion_blur_shutter = 0.4
print(f"film set up: {len(timeline)} landings, inside at {T(f_inside):.2f} s", flush=True)

if OPTS.get("stills"):
    for ts in str(OPTS["stills"]).split(","):
        scene.frame_set(F(float(ts)))
        scene.render.filepath = os.path.join(OUTDIR, f"still_{float(ts):05.2f}.png")
        bpy.ops.render.render(write_still=True)
    sys.exit(0)

step = int(OPTS.get("step", 1))
f_from = F(float(OPTS["from"])) if "from" in OPTS else 1
f_to = min(NF, F(float(OPTS["to"]))) if "to" in OPTS else NF
for f in range(f_from, f_to + 1, step):
    path = os.path.join(OUTDIR, f"f_{f:04d}.png")
    if os.path.exists(path) and os.path.getsize(path) > 0:
        continue
    scene.frame_set(f)
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
print("film done", flush=True)
