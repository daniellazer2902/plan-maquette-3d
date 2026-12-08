import * as THREE from "three";
import { MapControls } from "three/addons/controls/MapControls.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { CSS2DRenderer, CSS2DObject } from "three/addons/renderers/CSS2DRenderer.js";
import { DATA } from "./data.js";

// repère : plan (x, y) en mètres -> three (x, hauteur, -y)
const V = (x, y, h = 0) => new THREE.Vector3(x, h, -y);
const LEVELS = DATA.levels;
const ORDER = LEVELS.map((L) => L.id);
const SLAB = DATA.slab;
const OPEN = DATA.open;

const ROOM_PLAN = {
  sejour: "#f2dcc0", studio: "#f2dcc0", chambre: "#d9e6f2", cours: "#ece0ef", cuisine: "#dcecd5", sdb: "#d3ecee", wc: "#d3ecee",
  entree: "#ece7dc", palier: "#e6e3dc", hall: "#e6e3dc", degagement: "#e6e3dc", boutique: "#f4ead0", reserve: "#e9dfcd",
  cave: "#e5dccd", comble: "#dcd8cf", cour: "#e1eedd", inconnu: "#eeeeee",
};
const ROOM_FLOOR = {
  sejour: "#c39c6d", studio: "#c39c6d", chambre: "#c9a678", cours: "#b99368", cuisine: "#e2e0da", sdb: "#dfe4e6", wc: "#dfe4e6",
  entree: "#d6cfc0", palier: "#cfc8b8", hall: "#cfc8b8", degagement: "#b9b2a6", boutique: "#e4dccd", reserve: "#bdb6aa",
  cave: "#b4ad9f", comble: "#b9b2a6", cour: "#a9a59a", inconnu: "#cccccc",
};

// ------------------------------------------------------------------ rendu
const host = document.getElementById("view");
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.shadowMap.enabled = false;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.outputColorSpace = THREE.SRGBColorSpace;
host.appendChild(renderer.domElement);
const css = new CSS2DRenderer();
css.domElement.style.position = "absolute";
css.domElement.style.inset = "0";
css.domElement.style.pointerEvents = "none";
host.appendChild(css.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color("#f6f4ef");
scene.add(new THREE.HemisphereLight("#ffffff", "#bdb6a8", 1.7));
const sun = new THREE.DirectionalLight("#fff6e8", 1.9);
sun.position.set(-12, 16, 9);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
Object.assign(sun.shadow.camera, { left: -20, right: 20, top: 20, bottom: -20, near: 1, far: 80 });
sun.shadow.bias = -0.0004;
sun.shadow.normalBias = 0.03;
scene.add(sun);

// cadrage sur le RDC
const box = new THREE.Box2();
for (const [x, y] of LEVELS.find((L) => L.id === (DATA.ref || "rdc")).outer.ext) box.expandByPoint(new THREE.Vector2(x, y));
const C = box.getCenter(new THREE.Vector2());
const S = box.getSize(new THREE.Vector2());
sun.target.position.copy(V(C.x, C.y, 0));
scene.add(sun.target);

const ortho = new THREE.OrthographicCamera(-1, 1, 1, -1, -100, 200);
ortho.position.copy(V(C.x, C.y, 60)).add(new THREE.Vector3(0, 0, 0.001));
const persp = new THREE.PerspectiveCamera(40, 1, 0.1, 500);
const mapc = new MapControls(ortho, renderer.domElement);
mapc.enableRotate = false;
mapc.screenSpacePanning = true;
mapc.zoomToCursor = true;
mapc.touches.TWO = THREE.TOUCH.DOLLY_PAN;
mapc.target.copy(V(C.x, C.y, 0));
mapc.minZoom = 0.02;
mapc.maxZoom = 8;
const orbit = new OrbitControls(persp, renderer.domElement);
orbit.enableDamping = true;
orbit.zoomToCursor = true;
orbit.maxPolarAngle = Math.PI * 0.495;
orbit.enabled = false;

// ------------------------------------------------------------------ géométrie
function shape(r) {
  const s = new THREE.Shape(r.ext.map(([x, y]) => new THREE.Vector2(x, y)));
  for (const h of r.holes || []) s.holes.push(new THREE.Path(h.map(([x, y]) => new THREE.Vector2(x, y))));
  return s;
}
function flat(r, y, mat) {
  if (r.tri) return new THREE.Mesh(triGeo(r, y, y, true, false), mat);
  const g = new THREE.ShapeGeometry(shape(r));
  g.rotateX(-Math.PI / 2);
  const m = new THREE.Mesh(g, mat);
  m.position.y = y;
  return m;
}
// volumes à partir de la triangulation faite en amont (faces sans défaut, même pour les murs à trous)
function triGeo(r, z0, z1, caps = true, sides = true) {
  const p = [];
  const t = r.tri;
  for (let i = 0; i < t.length; i += 6) {
    let a = [t[i], t[i + 1]], b = [t[i + 2], t[i + 3]], c = [t[i + 4], t[i + 5]];
    if ((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) < 0) [b, c] = [c, b];
    if (caps) {
      for (const q of [a, b, c]) p.push(q[0], z1, -q[1]);
      if (z1 > z0) for (const q of [a, c, b]) p.push(q[0], z0, -q[1]);
    }
  }
  if (sides && z1 > z0) {
    for (const ring of [r.ext, ...(r.holes || [])]) {
      for (let i = 0; i < ring.length; i++) {
        const a = ring[i], b = ring[(i + 1) % ring.length];
        p.push(a[0], z0, -a[1], b[0], z0, -b[1], b[0], z1, -b[1], a[0], z0, -a[1], b[0], z1, -b[1], a[0], z1, -a[1]);
      }
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(p, 3));
  g.computeVertexNormals();
  return g;
}
function prism(r, z0, z1, mat) {
  let m;
  if (r.tri) {
    m = new THREE.Mesh(triGeo(r, z0, z1), mat);
  } else {
    const g = new THREE.ExtrudeGeometry(shape(r), { depth: Math.max(z1 - z0, 0.001), bevelEnabled: false });
    g.rotateX(-Math.PI / 2);
    m = new THREE.Mesh(g, mat);
    m.position.y = z0;
  }
  m.castShadow = true;
  m.receiveShadow = true;
  return m;
}
function lines(segs, y, color, opts = {}) {
  const pts = [];
  for (const [a, b] of segs) pts.push(V(a[0], a[1], y), V(b[0], b[1], y));
  const g = new THREE.BufferGeometry().setFromPoints(pts);
  const mat = opts.dashed
    ? new THREE.LineDashedMaterial({ color, dashSize: 0.12, gapSize: 0.08 })
    : new THREE.LineBasicMaterial({ color, transparent: !!opts.opacity, opacity: opts.opacity ?? 1 });
  const l = new THREE.LineSegments(g, mat);
  if (opts.dashed) l.computeLineDistances();
  return l;
}
function ringSegs(pts) {
  return pts.map((p, i) => [p, pts[(i + 1) % pts.length]]);
}
function inside(p, ring) {
  let c = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if ((yi > p[1]) !== (yj > p[1]) && p[0] < ((xj - xi) * (p[1] - yi)) / (yj - yi) + xi) c = !c;
  }
  return c;
}
const inRoom = (p, L) => L.rooms.some((r) => inside(p, r.ext) && !(r.holes || []).some((h) => inside(p, h)));
const add = (a, b, k = 1) => [a[0] + b[0] * k, a[1] + b[1] * k];

const matCache = {};
const M = (color, o = {}) => (matCache[color + JSON.stringify(o)] ||= new THREE.MeshStandardMaterial({ color, roughness: 0.85, ...o }));
const B = (color, o = {}) => (matCache["b" + color + JSON.stringify(o)] ||= new THREE.MeshBasicMaterial({ color, ...o }));
const lowerOf = (s) => (s.z0 < s.z1 ? s.de : s.a);

// battant : charnière, sens et angle calculés en amont pour ne toucher aucun mur
const leafDir = (f, deg) => {
  const a = (deg * Math.PI) / 180;
  return [Math.cos(a) * f.du[0] + Math.sin(a) * f.dn[0], Math.cos(a) * f.du[1] + Math.sin(a) * f.dn[1]];
};

// ------------------------------------------------------------------ plans 2D
const planGroups = {}, g3 = {}, labels = {}, scans = {}, roomMeshes = {}, capGroups = {};
for (const L of LEVELS) {
  const G = new THREE.Group();
  G.add(flat(L.outer, 0, B("#fbfaf7")));
  roomMeshes[L.id] = [];
  for (const r of L.rooms) {
    for (const fl of r.floor) {
      const m = flat(fl, 0.002, B(ROOM_PLAN[r.type] || "#eee"));
      m.userData.room = r;
      roomMeshes[L.id].push(m);
      G.add(m);
    }
  }
  for (const w of [...L.walls_cut, ...(L.walls_bas || []).map((b) => b.poly)]) G.add(flat(w, 0.01, B("#2b2926")));
  // garde-corps en plan : trait gris, plus léger qu'un mur
  for (const gc of L.garde_corps || []) for (const w of gc.poly) G.add(flat(w, 0.011, B("#8a857c")));
  const glass = [], frames = [], doorsL = [], arcs = [];
  for (const o of L.opens) {
    if (["fenetre", "petite", "vitrine", "porte_vitrine"].includes(o.type)) {
      for (const c of o.cut) frames.push(...ringSegs(c.ext));
      const h = o.w / 2;
      glass.push([add(o.c, o.u, -h), add(o.c, o.u, h)]);
    }
    if (o.leaf) {
      const f = o.leaf;
      doorsL.push([f.hinge, add(f.hinge, leafDir(f, f.ang), f.wl)]);
      const N = 18;
      for (let k = 0; k < N; k++) {
        const p = (deg) => add(f.hinge, leafDir(f, deg), f.wl);
        arcs.push([p((k / N) * f.ang), p(((k + 1) / N) * f.ang)]);
      }
    }
  }
  G.add(lines(frames, 0.012, "#3b82c4"), lines(glass, 0.013, "#3b82c4"), lines(doorsL, 0.013, "#7a7468"), lines(arcs, 0.013, "#a39d90"));
  // escaliers qui touchent ce niveau
  for (const s of DATA.stairs) {
    if (s.de !== L.id && s.a !== L.id) continue;
    const arriving = s.a === L.id && s.z1 > s.z0;
    // convention du plan : marches vues sous le plan de coupe en trait plein, le reste (au-dessus, ou caché sous le plancher) en tireté
    const segs = [], hid = [];
    for (const [k, st] of s.steps.entries()) {
      const seen = s.de === L.id ? Math.abs(st.z - L.z) < 1.5 : (s.vus && s.vus[L.id] ? s.vus[L.id].includes(k) : Math.abs(st.z - L.z) < 2.1);
      (seen ? segs : hid).push(...ringSegs(st.poly));
    }
    G.add(lines(segs, 0.015, arriving ? "#c9b49b" : "#9a6b3f"));
    if (hid.length) G.add(lines(hid, 0.0145, "#b9a993", { dashed: true }));
    if (!arriving) {
      const cen = s.steps.map((st) => st.poly.reduce((a, p) => [a[0] + p[0] / st.poly.length, a[1] + p[1] / st.poly.length], [0, 0]));
      const path = [];
      for (let k = 0; k < cen.length - 1; k++) path.push([cen[k], cen[k + 1]]);
      const e = cen[cen.length - 1], f = cen[cen.length - 2];
      const dx = e[0] - f[0], dy = e[1] - f[1], dl = Math.hypot(dx, dy) || 1;
      const ux = dx / dl, uy = dy / dl;
      path.push([e, [e[0] - ux * 0.18 - uy * 0.1, e[1] - uy * 0.18 + ux * 0.1]], [e, [e[0] - ux * 0.18 + uy * 0.1, e[1] - uy * 0.18 - ux * 0.1]]);
      G.add(lines(path, 0.016, s.z1 > s.z0 ? "#6e4a26" : "#2f6b4f"));
    }
  }
  for (const gc of L.gc) G.add(lines(gc.slice(0, -1).map((p, i) => [p, gc[i + 1]]), 0.014, "#8a847a"));
  for (const v of L.velux) G.add(lines(ringSegs(v), 0.014, "#6a8fbf", { dashed: true }));
  // calque du plan scanné
  const sc = L.scan;
  const o = sc.o, ux = sc.ux, vy = sc.vy;
  const q = [o, ux, [ux[0] + vy[0] - o[0], ux[1] + vy[1] - o[1]], vy];
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(q.flatMap(([x, y]) => [x, 0, -y]), 3));
  geo.setAttribute("uv", new THREE.Float32BufferAttribute([0, 1, 1, 1, 1, 0, 0, 0], 2));
  geo.setIndex([0, 2, 1, 0, 3, 2]);
  const tex = new THREE.TextureLoader().load(sc.src);
  tex.anisotropy = 8;
  const sm = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ color: "#d0115f", alphaMap: tex, transparent: true, opacity: 0, depthWrite: false, side: THREE.DoubleSide }));
  sm.position.y = 0.03;
  sm.renderOrder = 5;
  scans[L.id] = sm;
  G.add(sm);
  planGroups[L.id] = G;
  scene.add(G);

  // étiquettes
  labels[L.id] = L.rooms.map((r) => {
    const el = document.createElement("div");
    el.className = "lab";
    el.innerHTML = `<b>${r.nom}</b><em>${r.area.toFixed(1).replace(".", ",")} m²${r.lot ? " · lot " + r.lot : ""}</em>`;
    const ob = new CSS2DObject(el);
    ob.userData.lab = r.lab;
    scene.add(ob);
    return ob;
  });
}

// ------------------------------------------------------------------ maquette 3D
for (const L of LEVELS) {
  const G = new THREE.Group();
  const z = L.z, h = L.h_mur ?? L.h;
  for (const s of L.slab) G.add(prism(s, z - SLAB, z, M("#d8d2c6")));
  for (const r of L.rooms) {
    for (const fl of r.floor) {
      const f = flat(fl, z + 0.006, M(ROOM_FLOOR[r.type] || "#ccc", { side: THREE.DoubleSide }));
      f.receiveShadow = true;
      G.add(f);
    }
  }
  const wall = M("#f7f4ee", { side: THREE.DoubleSide });
  for (const w of L.walls_cut) G.add(prism(w, z, z + h, wall));
  // murs arasés sous un escalier
  for (const w of L.walls_bas || []) G.add(prism(w.poly, z, z + w.h, wall));
  // garde-corps de coursive : main courante, lisse basse et barreaux de métal noir, à 1 m
  const fer = M("#1f1e1c", { roughness: 0.5 });
  for (const gc of L.garde_corps || []) {
    for (const li of gc.lignes) {
      for (let k = 0; k < li.length - 1; k++) {
        const a = li[k], b = li[k + 1], len = Math.hypot(b[0] - a[0], b[1] - a[1]), ang = Math.atan2(b[1] - a[1], b[0] - a[0]);
        const mid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
        for (const [hz, th] of [[1.0, 0.04], [0.1, 0.03]]) {
          const r = new THREE.Mesh(new THREE.BoxGeometry(len, th, 0.04), fer);
          r.position.copy(V(mid[0], mid[1], z + hz));
          r.rotation.y = ang;
          G.add(r);
        }
        const nb = Math.max(1, Math.round(len / 0.12));
        for (let i = 0; i <= nb; i++) {
          const t = i / nb, p = [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
          const bar = new THREE.Mesh(new THREE.BoxGeometry(0.016, 0.9, 0.016), fer);
          bar.position.copy(V(p[0], p[1], z + 0.55));
          G.add(bar);
        }
      }
    }
  }
  const caps = new THREE.Group();
  for (const w of L.walls_cut) caps.add(flat(w, z + 1.499, B("#3a3732")));
  for (const w of L.walls_bas || []) if (w.h > 1.5) caps.add(flat(w.poly, z + 1.499, B("#3a3732")));
  for (const o of L.opens) if (OPEN[o.type][0] > 1.5) for (const c of o.cut) caps.add(flat(c, z + 1.499, B("#3a3732")));
  caps.userData.cap = true;
  G.add(caps);
  capGroups[L.id] = caps;
  for (const o of L.opens) {
    const [sill, head] = OPEN[o.type];
    for (const c of o.cut) {
      if (sill > 0) G.add(prism(c, z, z + sill, wall));
      if (head < h) G.add(prism(c, z + head, z + h, wall));
    }
    if (["fenetre", "petite", "vitrine", "porte_vitrine"].includes(o.type) && !(o.type === "porte_vitrine" && o.leaf && o.w - o.leaf.wl < 0.05)) {
      // porte de devanture : vitrage fixe seulement à côté du vantail
      let gw = o.w, gc = o.c;
      if (o.type === "porte_vitrine" && o.leaf) {
        gw = Math.max(o.w - o.leaf.wl, 0);
        const sgn = (o.leaf.hinge[0] - o.c[0]) * o.u[0] + (o.leaf.hinge[1] - o.c[1]) * o.u[1] < 0 ? 1 : -1;
        gc = add(o.c, o.u, sgn * o.leaf.wl / 2);
      }
      const gl = new THREE.Mesh(new THREE.BoxGeometry(gw, head - sill, 0.02), M("#a9c9e3", { transparent: true, opacity: 0.35, roughness: 0.1 }));
      gl.position.copy(V(gc[0], gc[1], z + (sill + head) / 2));
      gl.rotation.y = Math.atan2(o.u[1], o.u[0]);
      G.add(gl);
    }
    if (["porte", "porte_ext", "passage", "porte_vitrine"].includes(o.type)) {
      // encadrement (chambranle) : deux montants et une traverse, un peu plus épais que le mur
      const fr = M("#d9d1c3"), ang = Math.atan2(o.u[1], o.u[0]), dep = (o.t || 0.1) + 0.03, hh = head;
      for (const sg of [-1, 1]) {
        const j = new THREE.Mesh(new THREE.BoxGeometry(0.05, hh, dep), fr);
        const p = add(o.c, o.u, sg * (o.w / 2 - 0.025));
        j.position.copy(V(p[0], p[1], z + hh / 2));
        j.rotation.y = ang;
        G.add(j);
      }
      const tr = new THREE.Mesh(new THREE.BoxGeometry(o.w, 0.06, dep), fr);
      tr.position.copy(V(o.c[0], o.c[1], z + hh - 0.03));
      tr.rotation.y = ang;
      G.add(tr);
    }
    if (o.leaf) {
      const f = o.leaf, d = leafDir(f, f.ang), hh =(o.type === "porte_vitrine" ? 2.2 : head) - 0.02;
      // vantail bois clair : il doit se distinguer des murs blancs
      const leaf = new THREE.Mesh(new THREE.BoxGeometry(f.wl, hh, 0.04), o.type === "porte_vitrine" ? M("#a9c9e3", { transparent: true, opacity: 0.55, roughness: 0.1 }) : M(o.type === "porte_ext" ? "#5a3b2a" : "#d9c4a3"));
      const p = add(f.hinge, d, f.wl / 2 + 0.01);
      leaf.position.copy(V(p[0], p[1], z + hh / 2 + 0.01));
      leaf.rotation.y = Math.atan2(d[1], d[0]);
      leaf.castShadow = true;
      // poignée boule marron des deux côtés, à 1 m du sol et 7 cm du bord libre
      for (const sg of [-1, 1]) {
        const knob = new THREE.Mesh(new THREE.SphereGeometry(0.03, 16, 12), M("#6b4226", { roughness: 0.4 }));
        knob.position.set(f.wl / 2 - 0.07, 1.0 - hh / 2 - 0.01, sg * 0.05);
        knob.castShadow = true;
        leaf.add(knob);
      }
      G.add(leaf);
    }
  }
  for (const gc of L.gc) {
    for (let k = 0; k < gc.length - 1; k++) {
      const a = gc[k], b = gc[k + 1], len = Math.hypot(b[0] - a[0], b[1] - a[1]);
      const bar = new THREE.Mesh(new THREE.BoxGeometry(len, 0.05, 0.05), M("#4b4740"));
      bar.position.copy(V((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, z + 0.98));
      bar.rotation.y = Math.atan2(b[1] - a[1], b[0] - a[0]);
      G.add(bar);
    }
  }
  g3[L.id] = G;
  scene.add(G);
}
for (const s of DATA.stairs) {
  const G = g3[lowerOf(s)];
  const mat = M("#a57c52");
  for (const st of s.steps) G.add(prism({ ext: st.poly }, st.z - Math.abs(s.h) - 0.12, st.z, mat));
}

// ------------------------------------------------------------------ état et interface
let cur = Math.max(0, ORDER.indexOf(DATA.ref || "rdc")), mode = "plan", measuring = false, cutOn = true;
const cutPlane = new THREE.Plane(new THREE.Vector3(0, -1, 0), 0);
const $ = (id) => document.getElementById(id);
const levelsEl = $("levels");
for (const L of [...LEVELS].reverse()) {
  const b = document.createElement("button");
  b.dataset.id = L.id;
  b.innerHTML = `<span>${L.nom}</span><small>${L.rooms.length} pièces</small>`;
  b.onclick = () => setLevel(ORDER.indexOf(L.id));
  levelsEl.appendChild(b);
}
const hyp = $("hyp").querySelector("ol");
for (const t of DATA.hyp) {
  const li = document.createElement("li");
  li.textContent = t;
  hyp.appendChild(li);
}

function setLevel(i) {
  cur = Math.max(0, Math.min(ORDER.length - 1, i));
  const L = LEVELS[cur];
  levelsEl.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.id === L.id));
  $("title").textContent = `${L.nom} · ${mode === "plan" ? "vue de dessus" : "maquette"}`;
  const ul = $("rooms");
  ul.innerHTML = "";
  for (const r of [...L.rooms].sort((a, b) => (a.lot || 0) - (b.lot || 0) || b.area - a.area)) {
    const li = document.createElement("li");
    li.innerHTML = `<span class="sw" style="background:${ROOM_PLAN[r.type] || "#eee"}"></span><span>${r.nom}${r.lot ? ` <span class="lot">lot ${r.lot}</span>` : ""}</span><span class="a">${r.area.toFixed(1).replace(".", ",")} m²</span>`;
    li.onclick = () => focusRoom(r);
    ul.appendChild(li);
  }
  refresh();
}
function refresh() {
  const L = LEVELS[cur];
  const show3d = mode === "3d";
  const showModel = $("model").checked;
  for (const id of ORDER) {
    planGroups[id].visible = !show3d && id === L.id;
    g3[id].visible = show3d && showModel && ORDER.indexOf(id) <= cur;
    for (const c of planGroups[id].children) if (c !== scans[id]) c.visible = showModel;
    scans[id].material.opacity = $("op").value / 100;
    scans[id].visible = !show3d && id === L.id;
    const y = show3d ? L.z + 1.2 : 0.05;
    for (const ob of labels[id]) {
      ob.visible = id === L.id && $("labels").checked;
      ob.position.copy(V(ob.userData.lab[0], ob.userData.lab[1], show3d ? LEVELS[ORDER.indexOf(id)].z + 1.3 : 0.05));
    }
  }
  cutPlane.constant = L.z + 1.5;
  for (const id of ORDER) capGroups[id].visible = cutOn && id === L.id;
  renderer.clippingPlanes = show3d && cutOn ? [cutPlane] : [];
  $("cut").style.display = show3d ? "" : "none";
  clearMeasure();
  $("hint").textContent = show3d
    ? "Glisser : tourner · clic droit : déplacer · molette : zoomer"
    : "Glisser : déplacer · molette ou pincement : zoomer · ↑ ↓ : changer de niveau";
}

function setMode(m) {
  mode = m;
  document.querySelectorAll("#mode button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.m === m));
  mapc.enabled = m === "plan";
  orbit.enabled = m === "3d";
  $("scale").style.display = m === "plan" ? "" : "none";
  if (m === "3d") fit3d();
  setLevel(cur);
}
document.querySelectorAll("#mode button").forEach((b) => (b.onclick = () => setMode(b.dataset.m)));
$("op").oninput = refresh;
$("labels").onchange = refresh;
$("model").onchange = refresh;
$("cut").onclick = () => {
  cutOn = !cutOn;
  $("cut").setAttribute("aria-pressed", cutOn);
  refresh();
};
$("fit").onclick = () => (mode === "plan" ? fitPlan() : fit3d());
window.addEventListener("keydown", (e) => {
  if (e.key === "ArrowUp" || e.key === "PageUp") setLevel(cur + 1);
  if (e.key === "ArrowDown" || e.key === "PageDown") setLevel(cur - 1);
  if (e.key === "Escape") clearMeasure();
});
levelsEl.addEventListener("wheel", (e) => {
  e.preventDefault();
  setLevel(cur + (e.deltaY < 0 ? 1 : -1));
}, { passive: false });

function fitPlan() {
  const w = host.clientWidth, h = host.clientHeight;
  ortho.zoom = Math.min(w / (S.x + 3), h / (S.y + 3)) / (h / 2) * 1;
  mapc.target.copy(V(C.x, C.y, 0));
  ortho.position.copy(V(C.x, C.y, 60)).add(new THREE.Vector3(0, 0, 0.001));
  ortho.updateProjectionMatrix();
  mapc.update();
}
function fit3d() {
  const z = LEVELS[cur].z;
  orbit.target.copy(V(C.x, C.y, z + 1));
  persp.position.copy(V(C.x - 16, C.y - 20, z + 22));
  orbit.update();
}
function focusRoom(r) {
  const [x, y] = r.lab;
  if (mode === "plan") {
    const xs = r.ext.map((p) => p[0]), ys = r.ext.map((p) => p[1]);
    const w = Math.max(...xs) - Math.min(...xs) + 2, hgt = Math.max(...ys) - Math.min(...ys) + 2;
    ortho.zoom = Math.min(host.clientWidth / w, host.clientHeight / hgt) / (host.clientHeight / 2);
    ortho.zoom = Math.min(ortho.zoom, mapc.maxZoom);
    mapc.target.copy(V(x, y, 0));
    ortho.position.copy(V(x, y, 60)).add(new THREE.Vector3(0, 0, 0.001));
    ortho.updateProjectionMatrix();
    mapc.update();
  } else {
    const z = LEVELS[cur].z;
    orbit.target.copy(V(x, y, z + 1));
    persp.position.copy(V(x - 5, y - 7, z + 7));
    orbit.update();
  }
}

// ------------------------------------------------------------------ mesure et survol
const ray = new THREE.Raycaster();
const ndc = new THREE.Vector2();
let mp = [], mObjs = [];
function pick(e) {
  const r = renderer.domElement.getBoundingClientRect();
  ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
  ray.setFromCamera(ndc, mode === "plan" ? ortho : persp);
  const y = mode === "plan" ? 0 : LEVELS[cur].z;
  const p = new THREE.Vector3();
  return ray.ray.intersectPlane(new THREE.Plane(new THREE.Vector3(0, 1, 0), -y), p) ? p : null;
}
function clearMeasure() {
  for (const o of mObjs) scene.remove(o);
  mObjs = [];
  mp = [];
}
$("measure").onclick = () => {
  measuring = !measuring;
  $("measure").setAttribute("aria-pressed", measuring);
  renderer.domElement.style.cursor = measuring ? "crosshair" : "";
  if (!measuring) clearMeasure();
};
let down = null;
renderer.domElement.addEventListener("pointerdown", (e) => (down = [e.clientX, e.clientY]));
renderer.domElement.addEventListener("pointerup", (e) => {
  if (!measuring || !down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4) return;
  const p = pick(e);
  if (!p) return;
  if (mp.length === 2) clearMeasure();
  mp.push(p.clone().setY(p.y + 0.06));
  const dot = new THREE.Mesh(new THREE.SphereGeometry(0.05), B("#8c2f39"));
  dot.position.copy(mp[mp.length - 1]);
  scene.add(dot);
  mObjs.push(dot);
  if (mp.length === 2) {
    const l = new THREE.Line(new THREE.BufferGeometry().setFromPoints(mp), new THREE.LineBasicMaterial({ color: "#8c2f39" }));
    const el = document.createElement("div");
    el.className = "meas";
    el.textContent = mp[0].distanceTo(mp[1]).toFixed(2).replace(".", ",") + " m";
    const lab = new CSS2DObject(el);
    lab.position.copy(mp[0].clone().add(mp[1]).multiplyScalar(0.5));
    scene.add(l, lab);
    mObjs.push(l, lab);
  }
});
const tip = $("tip");
renderer.domElement.addEventListener("pointermove", (e) => {
  if (mode !== "plan" || e.buttons) {
    tip.style.display = "none";
    return;
  }
  const r = renderer.domElement.getBoundingClientRect();
  ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
  ray.setFromCamera(ndc, ortho);
  const hit = ray.intersectObjects(roomMeshes[ORDER[cur]])[0];
  if (!hit || !$("model").checked) {
    tip.style.display = "none";
    return;
  }
  const rm = hit.object.userData.room, L = LEVELS[cur];
  tip.innerHTML = `<b>${rm.nom}</b>${rm.lot ? " · lot " + rm.lot : ""}<br>${rm.area.toFixed(1).replace(".", ",")} m² · hauteur ${L.rampants ? "sous rampants" : L.h.toFixed(2).replace(".", ",") + " m (estimée)"}`;
  tip.style.display = "block";
  tip.style.left = e.clientX - r.left + 14 + "px";
  tip.style.top = e.clientY - r.top + 14 + "px";
});
renderer.domElement.addEventListener("pointerleave", () => (tip.style.display = "none"));

// ------------------------------------------------------------------ éditeur du relevé automatique
// Le relevé est en pixels du plan scanné ; les corrections (ajouts, suppressions, changements de type) sont gardées
// à part : la lecture automatique relancée ne les écrase pas.
const EDITABLE = LEVELS.some((L) => L.releve);
const TYPES = [["porte_ext", "Porte d'entrée"], ["porte", "Porte"], ["passage", "Passage"], ["fenetre", "Fenêtre"],
  ["vitrine", "Vitrine"], ["porte_vitrine", "Porte vitrée"], ["petite", "Petite fenêtre"]];
const CORR = {};
for (const L of LEVELS) CORR[L.id] = JSON.parse(JSON.stringify(L.corrections || {}));
const hist = [];
let editing = false, tool = "sel", pend = [], sel = null, editG = null;
const pxW = (L, p) => {
  const [ar, ai] = L.px.a, [br, bi] = L.px.b;
  const zr = ar * p[0] - ai * p[1] + br, zi = ar * p[1] + ai * p[0] + bi;
  return [(zr - L.px.a0[0]) / L.px.pxm, -(zi - L.px.a0[1]) / L.px.pxm];
};
const wPx = (L, w) => {
  const zr = w[0] * L.px.pxm + L.px.a0[0] - L.px.b[0], zi = -w[1] * L.px.pxm + L.px.a0[1] - L.px.b[1];
  const [ar, ai] = L.px.a, d = ar * ar + ai * ai;
  return [(zr * ar + zi * ai) / d, (zi * ar - zr * ai) / d];
};
const segDist = (p, a, b) => {
  const dx = b[0] - a[0], dy = b[1] - a[1], l2 = dx * dx + dy * dy || 1;
  const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2));
  return Math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy);
};
const mid = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
const libType = (t) => (TYPES.find((x) => x[0] === t) || [t, t])[1];

function corr() {
  const c = CORR[LEVELS[cur].id];
  for (const k of ["supprime", "MURS", "OUV", "ignore"]) c[k] = c[k] || [];
  return c;
}
function change(fn) {
  hist.push(JSON.stringify(CORR));
  fn(corr());
  $("estat").textContent = "Modifications non enregistrées : elles s'appliquent à la maquette après « Enregistrer ».";
  drawEdit();
}
// état du relevé vu par l'éditeur : relevé exporté + corrections faites depuis le chargement
function items() {
  const L = LEVELS[cur], R = L.releve, c = corr(), out = [];
  const gone = (p) => c.supprime.some((q) => Math.hypot(q[0] - p[0], q[1] - p[1]) < 0.3 * L.px.pxm);
  for (const o of R.ouv) {
    const m = mid(o[1], o[2]);
    if (gone(m) || c.OUV.some((x) => Math.hypot(...[0, 1].map((k) => mid(x[1], x[2])[k] - m[k])) < 0.4 * L.px.pxm)) continue;
    out.push({ k: "ouv", type: o[0], a: o[1], b: o[2], baie: o[3] === "baie" });
  }
  for (const o of c.OUV) out.push({ k: "ouv", type: o[0], a: o[1], b: o[2], baie: o[3] === "baie", ajout: true });
  for (const m of R.murs) {
    if (m[2] === "baie") continue;
    for (let i = 0; i < m[0].length - 1; i++) if (!gone(mid(m[0][i], m[0][i + 1]))) out.push({ k: "mur", a: m[0][i], b: m[0][i + 1], t: m[1] });
  }
  for (const m of c.MURS) out.push({ k: "mur", a: m[0][0], b: m[0][1], t: m[1], ajout: true });
  for (const d of R.doute || []) if (!c.ignore.some((q) => Math.hypot(q[0] - d.ou[0], q[1] - d.ou[1]) < 0.3 * L.px.pxm)) out.push({ k: "doute", p: d.ou, quoi: d.quoi });
  return out;
}
function drawEdit() {
  if (editG) scene.remove(editG);
  editG = new THREE.Group();
  if (!editing) return;
  const L = LEVELS[cur];
  const segs = { mur: [], murA: [], ouv: [], porte: [], sel: [] };
  const marks = [];
  for (const it of items()) {
    if (it.k === "doute") {
      const [x, y] = pxW(L, it.p), s = 0.12;
      marks.push([[x - s, y - s], [x + s, y - s]], [[x + s, y - s], [x + s, y + s]], [[x + s, y + s], [x - s, y + s]], [[x - s, y + s], [x - s, y - s]]);
      continue;
    }
    const a = pxW(L, it.a), b = pxW(L, it.b);
    const key = it.k === "mur" ? (it.ajout ? "murA" : "mur") : (["porte", "porte_ext", "passage", "porte_vitrine"].includes(it.type) ? "porte" : "ouv");
    segs[key].push([a, b]);
    if (sel && sel.a === it.a && sel.b === it.b) segs.sel.push([a, b]);
  }
  editG.add(lines(segs.mur, 0.08, "#d1242f"), lines(segs.murA, 0.08, "#7b3fd1"), lines(segs.ouv, 0.085, "#1d6fd1"),
    lines(segs.porte, 0.085, "#1a9a3a"), lines(marks, 0.09, "#f08c00"));
  if (segs.sel.length) editG.add(lines(segs.sel, 0.095, "#111111"));
  for (const p of pend) {
    const dot = new THREE.Mesh(new THREE.SphereGeometry(0.06), B("#7b3fd1"));
    dot.position.copy(V(...pxW(L, p), 0.1));
    editG.add(dot);
  }
  scene.add(editG);
}
function showSel() {
  const box = $("eopt");
  box.innerHTML = "";
  if (!sel) {
    $("einfo").textContent = tool === "sel" ? "Cliquer un mur, une ouverture ou un point orange." :
      tool === "mur" ? "Cliquer les deux bouts du mur." : "Cliquer les deux jambages de l'ouverture.";
    if (tool === "mur") box.innerHTML = `Épaisseur <input id="ept" type="number" value="7" min="3" max="80" style="width:58px"> cm`;
    if (tool === "ouv") box.innerHTML = `<select id="etyp">${TYPES.map((t) => `<option value="${t[0]}">${t[1]}</option>`).join("")}</select>`;
    return;
  }
  const L = LEVELS[cur];
  if (sel.k === "ouv") {
    $("einfo").textContent = `${libType(sel.type)}, ${(Math.hypot(sel.a[0] - sel.b[0], sel.a[1] - sel.b[1]) / L.px.pxm).toFixed(2).replace(".", ",")} m : changer en`;
    for (const [t, lib] of TYPES) {
      const b = document.createElement("button");
      b.textContent = lib;
      if (t === sel.type) b.className = "on";
      b.onclick = () => change((c) => {
        c.OUV = c.OUV.filter((x) => !(x[1] === sel.a && x[2] === sel.b));
        c.OUV.push([t, sel.a, sel.b].concat(sel.baie ? ["baie"] : []));
        sel = { ...sel, type: t };
        showSel();
      });
      box.appendChild(b);
    }
  } else if (sel.k === "mur") {
    $("einfo").textContent = `Mur de ${Math.round(sel.t * 100)} cm, ${(Math.hypot(sel.a[0] - sel.b[0], sel.a[1] - sel.b[1]) / L.px.pxm).toFixed(2).replace(".", ",")} m`;
  } else {
    $("einfo").textContent = `À valider : ${sel.quoi}`;
  }
  const del = document.createElement("button");
  del.textContent = sel.k === "doute" ? "Vu, ignorer" : "Supprimer";
  del.onclick = () => change((c) => {
    if (sel.k === "doute") c.ignore.push(sel.p);
    else if (sel.ajout && sel.k === "ouv") c.OUV = c.OUV.filter((x) => !(x[1] === sel.a && x[2] === sel.b));
    else if (sel.ajout) c.MURS = c.MURS.filter((x) => !(x[0][0] === sel.a && x[0][1] === sel.b));
    else c.supprime.push(mid(sel.a, sel.b));
    sel = null;
    showSel();
  });
  box.appendChild(del);
}
function setTool(t) {
  tool = t;
  pend = [];
  sel = null;
  document.querySelectorAll("#etool button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.t === t));
  showSel();
  drawEdit();
}
document.querySelectorAll("#etool button").forEach((b) => (b.onclick = () => setTool(b.dataset.t)));
if (EDITABLE) $("edit").style.display = "";
$("edit").onclick = () => {
  editing = !editing;
  $("edit").setAttribute("aria-pressed", editing);
  $("editp").hidden = !editing;
  if (editing && mode !== "plan") setMode("plan");
  if (editing && measuring) $("measure").click();
  renderer.domElement.style.cursor = editing ? "crosshair" : "";
  setTool("sel");
};
$("eundo").onclick = () => {
  if (!hist.length) return;
  const prev = JSON.parse(hist.pop());
  for (const k of Object.keys(prev)) CORR[k] = prev[k];
  sel = null;
  showSel();
  drawEdit();
};
$("esave").onclick = async () => {
  const body = JSON.stringify(CORR, null, 1);
  try {
    const r = await fetch("corrections", { method: "POST", headers: { "Content-Type": "application/json" }, body });
    if (!r.ok) throw new Error(r.status);
    $("estat").textContent = "Enregistré ; maquette reconstruite. Rechargement…";
    setTimeout(() => location.reload(), 600);
  } catch (e) {
    // page ouverte sans le serveur local : le fichier est téléchargé, à déposer dans vecto/
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([body], { type: "application/json" }));
    a.download = "corrections.json";
    a.click();
    $("estat").textContent = "Fichier corrections.json téléchargé : le déposer dans le dossier vecto puis relancer la construction.";
  }
};
renderer.domElement.addEventListener("pointerup", (e) => {
  if (!editing || mode !== "plan" || !down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4) return;
  const p = pick(e);
  if (!p) return;
  const L = LEVELS[cur], w = [p.x, -p.z], px = wPx(L, w);
  const tolPx = (14 / ((host.clientHeight / 2) * ortho.zoom)) * L.px.pxm;  // 14 pixels d'écran
  if (tool === "sel") {
    let best = null;
    for (const it of items()) {
      const d = it.k === "doute" ? Math.hypot(px[0] - it.p[0], px[1] - it.p[1]) : segDist(px, it.a, it.b) - (it.k === "ouv" ? 4 : 0);
      if (d < tolPx && (!best || d < best[0])) best = [d, it];
    }
    sel = best ? best[1] : null;
    showSel();
    drawEdit();
    return;
  }
  pend.push(px);
  if (pend.length === 2) {
    const [a, b] = pend;
    pend = [];
    if (tool === "mur") {
      const t = (parseFloat(($("ept") || {}).value) || 7) / 100;
      change((c) => c.MURS.push([[a, b], t, "hyp"]));
    } else {
      const t = ($("etyp") || {}).value || "porte";
      change((c) => c.OUV.push([t, a, b, "baie"]));
    }
  } else drawEdit();
});
const _setLevel = setLevel;
setLevel = (i) => { _setLevel(i); sel = null; pend = []; if (EDITABLE) { showSel(); drawEdit(); } };

// ------------------------------------------------------------------ boucle
function resize() {
  const w = host.clientWidth, h = host.clientHeight;
  renderer.setSize(w, h);
  css.setSize(w, h);
  ortho.left = -w / h;
  ortho.right = w / h;
  ortho.top = 1;
  ortho.bottom = -1;
  ortho.updateProjectionMatrix();
  persp.aspect = w / h;
  persp.updateProjectionMatrix();
}
window.addEventListener("resize", resize);
resize();
fitPlan();
setLevel(cur);
function scaleBar() {
  const ppm = (host.clientHeight / 2) * ortho.zoom;
  const nice = [0.1, 0.2, 0.5, 1, 2, 5, 10];
  const m = nice.find((v) => v * ppm >= 70) || 10;
  $("scalebar").style.width = m * ppm + "px";
  $("scalev").textContent = (m < 1 ? m * 100 + " cm" : m + " m");
}
// ------------------------------------------------------------------ façades : maquette et photo de rue
if ((DATA.facades || []).length) {
  $("facw").hidden = false;
  const facl = $("facl");
  const montre = (f, btn) => {
    facl.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", x === btn));
    if (mode !== "3d") setMode("3d");
    setLevel(ORDER.length - 1);  // tous les niveaux
    if (cutOn) { cutOn = false; $("cut").setAttribute("aria-pressed", false); }
    $("labels").checked = false;
    refresh();
    // le panneau photo occupe la droite : l'image 3D est recentrée sur la partie libre
    persp.setViewOffset(host.clientWidth, host.clientHeight, host.clientWidth * 0.22, 0, host.clientWidth, host.clientHeight);
    persp.updateProjectionMatrix();
    persp.position.copy(V(f.cam[0], f.cam[1], f.cam[2]));
    orbit.target.copy(V(f.cible[0], f.cible[1], f.cible[2]));
    orbit.update();
    $("fact").textContent = f.titre;
    $("facimg").innerHTML = "";
    for (const src of f.photos) {
      const im = document.createElement("img");
      im.src = src;
      im.alt = "Photo de rue : " + f.titre;
      im.onclick = () => window.open().document.write(`<img src="${src}" style="max-width:100%">`);
      $("facimg").appendChild(im);
    }
    $("facn").innerHTML = f.notes.map((t) => `<li>${t}</li>`).join("");
    $("facp").hidden = false;
  };
  for (const f of DATA.facades) {
    const b = document.createElement("button");
    b.innerHTML = `<span>${f.titre}</span><small>photo</small>`;
    b.onclick = () => montre(f, b);
    facl.appendChild(b);
  }
  $("facx").onclick = () => {
    $("facp").hidden = true;
    persp.clearViewOffset();
    persp.updateProjectionMatrix();
    facl.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", false));
  };
}
window.__cam = (px, py, pz, tx, ty, tz) => { persp.position.copy(V(px, py, pz)); orbit.target.copy(V(tx, ty, tz)); orbit.update(); };
window.__plan = (lv, x, y, zoom) => {
  if (mode !== "plan") setMode("plan");
  setLevel(ORDER.indexOf(lv));
  ortho.zoom = zoom; ortho.position.copy(V(x, y, 60)).add(new THREE.Vector3(0, 0, 0.001));
  mapc.target.copy(V(x, y, 0)); ortho.updateProjectionMatrix(); mapc.update();
};
renderer.setAnimationLoop(() => {
  if (mode === "3d") orbit.update();
  const cam = mode === "plan" ? ortho : persp;
  renderer.render(scene, cam);
  css.render(scene, cam);
  if (mode === "plan") scaleBar();
});
