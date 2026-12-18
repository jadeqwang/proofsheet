// Page entry: index.html?set=mtest&w=1920&h=1080
//   window.shotList() -> [ids]; window.renderShot(id, mode) -> PNG data URL; window.sidecar(id) -> JSON object
import * as THREE from 'three';
import { ModeRenderer } from './render.js';
import { FIG2 } from './figure2.js';
import { drawGazeOverlay } from './gaze.js';

const q = new URLSearchParams(location.search);
const W = Number(q.get('w') || 1920), H = Number(q.get('h') || 1080), SET = q.get('set') || 'mtest';
FIG2.on = q.get('gaze') !== '0'; FIG2.body = q.get('body2') === '1';   // gaze + wrists: ON by default since 2026-11-26 (gaze=0 / PROOF_GAZE=0 = off) / mannequin body v2 (--body2)
import { HUMAN, HANDMARK, loadBodies } from './humanMesh.js';
if ((q.get('body') || 'mesh') === 'mesh') { HUMAN.on = true; await loadBodies(); }   // rigged human meshes: DEFAULT since 2026-11-26; body=mannequin (PROOF_BODY=mannequin) = the old mannequins
if (q.get('handmark') === 'web') HANDMARK.debugWeb = true;
if (q.get('handmark') === 'digits') HANDMARK.debugDigits = true;   // debug: each finger in its own colour (r12 hand debug sheets)
if (q.get('websmooth')) HANDMARK.webSmooth = Number(q.get('websmooth'));   // thumb-web smoothing passes (comparison renders)
if (q.get('handmark') === '0') { HANDMARK.on = false; HANDMARK.webSmooth = 0; HANDMARK.thenarSmooth = 0; }   // hand marks (nails, creases, palm tint, finger lines, thumb-web smoothing; 2026-11-27): handmark=0 (render.mjs --handmark 0) = off, for comparisons
HUMAN.handFit = q.get('handfit') !== '0'; HUMAN.thumbFit = !['0', 'palm'].includes(q.get('handfit'));   // palm fitted to the solver's knuckles (fit B, 2026-11-27); handfit=0 (render.mjs --handfit 0) = the old rigid hand and thumb, handfit=palm = palm fit without the thumb fit; for comparison renders
const R = new ModeRenderer(W, H);
const { build, buildV3 } = await import(`../sets/${SET}/build.js`);
const { SHOTS: SHOTS_V1 } = await import(`../sets/${SET}/shots.js`);
let SHOTS = SHOTS_V1;
try { const m = await import(`../sets/${SET}/shots_v3.js`); SHOTS = SHOTS_V1.concat(m.SHOTS); } catch (e) { if (!/Failed to fetch|404|not found/i.test(String(e))) throw e; }   // v3 setups (ids prefixed v3_)
try { const m = await import(`../sets/${SET}/shots_v4.js`); SHOTS = SHOTS.concat(m.SHOTS); } catch (e) { if (!/Failed to fetch|404|not found/i.test(String(e))) throw e; }   // v4 setups (ids prefixed v4_)
import { JOINTS } from './body.js';
const SHOT = Object.fromEntries(SHOTS.map((s) => [s.id, s]));

// 35 mm still-camera convention: lens in mm across a 36 mm wide frame
export function makeCam(c) {
  if (c.ortho) { // plan / elevation views: c.ortho = { w: metres across the frame }
    const w = c.ortho.w, h = w * H / W; const cam = new THREE.OrthographicCamera(-w / 2, w / 2, h / 2, -h / 2, c.near ?? 0.05, c.far ?? 200);
    cam.position.set(...c.pos); cam.up.set(...(c.up || [0, 1, 0])); cam.lookAt(new THREE.Vector3(...c.target)); cam.updateMatrixWorld(); cam.updateProjectionMatrix(); return cam; }
  const hfov = 2 * Math.atan(18 / c.lens), vfov = 2 * Math.atan(Math.tan(hfov / 2) * H / W);
  const cam = new THREE.PerspectiveCamera(vfov * 180 / Math.PI, W / H, c.near ?? 0.05, c.far ?? 200);
  cam.position.set(...c.pos); cam.up.set(0, 1, 0); cam.lookAt(new THREE.Vector3(...c.target));
  if (c.roll) cam.rotateZ(c.roll * Math.PI / 180);
  cam.updateMatrixWorld(); cam.updateProjectionMatrix();
  return cam;
}
const cache = new Map();
function get(id) {
  if (cache.has(id)) return cache.get(id);
  const shot = SHOT[id]; if (!shot) throw new Error('no shot ' + id);
  const b = (shot.v3 && buildV3 ? buildV3 : build)(shot, { makeCam, W, H });
  b.scene.updateMatrixWorld(true);
  cache.clear(); cache.set(id, b); return b;
}
const px = (p, cam) => { const v = p.clone().project(cam); const z = p.clone().applyMatrix4(cam.matrixWorldInverse).z;
  return { x: +((v.x * 0.5 + 0.5) * W).toFixed(1), y: +((-v.y * 0.5 + 0.5) * H).toFixed(1), front: z < 0 }; };
const r2 = (a) => a.map((v) => +v.toFixed(4));
const SAFE = { x0: (W - H * 4 / 5) / 2, x1: (W + H * 4 / 5) / 2 };

function labelOverlay(b, canvas, shot) {
  const id = R.idPass(b); const stats = new Map();
  for (let y = 1; y < H; y += 3) for (let x = 1; x < W; x += 3) {
    const m = id.meshAt(x, y); if (!m || !m.userData.label) continue;
    const l = m.userData.label; let s = stats.get(l); if (!s) stats.set(l, (s = { n: 0, sx: 0, sy: 0, pts: [] }));
    s.n++; s.sx += x; s.sy += y; if (s.n % 7 === 1) s.pts.push([x, y]);
  }
  const g = canvas.getContext('2d');
  // the 4:5 safe area
  g.save(); g.setLineDash([12, 10]); g.strokeStyle = 'rgba(0,90,200,0.9)'; g.lineWidth = 2;
  g.strokeRect(SAFE.x0, 1, SAFE.x1 - SAFE.x0, H - 2); g.restore();
  const placed = [];
  const items = [...stats.entries()].filter(([, s]) => s.n > 12).sort((a, b) => b[1].n - a[1].n);
  g.font = '600 21px DejaVu Sans, sans-serif'; g.textBaseline = 'top';
  for (const [name, s] of items) {
    const cx = s.sx / s.n, cy = s.sy / s.n; let best = s.pts[0], bd = 1e18;
    for (const p of s.pts) { const d = (p[0] - cx) ** 2 + (p[1] - cy) ** 2; if (d < bd) { bd = d; best = p; } }
    const tw = g.measureText(name).width + 12, th = 28;
    const clampX = (x) => Math.min(Math.max(x, 4), W - tw - 4), clampY = (y) => Math.min(Math.max(y, 44), H - th - 4);
    const cands = [[10, -th - 6], [10, 8], [-tw - 10, -th - 6], [-tw - 10, 8], [10, -2 * th - 14], [-tw / 2, 16], [-tw / 2, -th - 18], [24, 2 * th], [-tw - 24, -2 * th - 10], [40, -3 * th]];
    let bx, by, ok = false;
    for (const [ox, oy] of cands) { bx = clampX(best[0] + ox); by = clampY(best[1] + oy); if (!placed.some((p) => bx < p.x + p.w && bx + tw > p.x && by < p.y + p.h && by + th > p.y)) { ok = true; break; } }
    if (!ok) { bx = clampX(best[0] + 10); by = clampY(best[1] - th - 6); for (let k = 0; k < 40; k++) { const hit = placed.find((p) => bx < p.x + p.w && bx + tw > p.x && by < p.y + p.h && by + th > p.y); if (!hit) break; by = hit.y + hit.h + 2; if (by > H - th) { by = 44; bx = clampX(bx + 80); } } }
    placed.push({ x: bx, y: by, w: tw, h: th });
    const who = s.pts.length && id.meshAt(best[0], best[1])?.userData.who;
    g.strokeStyle = who ? '#b0201a' : '#222'; g.lineWidth = 1.5; g.beginPath(); g.moveTo(best[0], best[1]); g.lineTo(bx + 4, by + th / 2); g.stroke();
    g.fillStyle = '#000'; g.beginPath(); g.arc(best[0], best[1], 3.5, 0, 7); g.fill();
    g.fillStyle = who ? 'rgba(255,236,230,0.92)' : 'rgba(255,255,255,0.88)'; g.fillRect(bx, by, tw, th);
    g.strokeRect(bx, by, tw, th); g.fillStyle = who ? '#8a120c' : '#111'; g.fillText(name, bx + 6, by + 4);
  }
  // header
  g.font = '700 26px DejaVu Sans, sans-serif'; const head = `${shot.id}  ${shot.lens} mm  ${b.header || ''}`;
  const hw = g.measureText(head).width + 20; g.fillStyle = 'rgba(0,0,0,0.75)'; g.fillRect(0, 0, hw, 40); g.fillStyle = '#fff'; g.fillText(head, 10, 7);
  if (FIG2.on) drawGazeOverlay(g, b, px, W, H);
  // hand-shadow polygons, as computed (dashed)
  if (b.shadowPolys) { g.save(); g.setLineDash([6, 5]); g.strokeStyle = '#7a00b0'; g.lineWidth = 2;
    for (const poly of b.shadowPolys.px) { g.beginPath(); poly.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y))); g.closePath(); g.stroke(); } g.restore(); }
}

// v2: every hand that grips / holds something, the object it holds (the engine's held cylinder, or the nearest small set
// object within 3 cm of the hand) as world points for a convex hull, and the capsules of every hand touching that object.
const GRIPS = new Set(['grip', 'pinch', 'cup']);
// Held objects for engine/holdcheck.mjs (Rapier). A hand is checked when its arm has a `hold`, a grip shape (grip / pinch /
// cup) or a grasp template (`grasp`, set by engine/grasp.js graspArms or by hand in a shot). The object: the arm's
// `object` (a label substring) if given, else the engine's held cylinder, else the nearest small set object within 3 cm,
// else (a hand closed on someone: forearm grabs) the nearest part of another figure, which is checked as FIXED (contact
// and penetration only: a body part is held up by its owner). Supports (hold-fix 2026-11-26): every other visible mesh
// that comes within 1 cm of the object (tables, counters, laps, the other figure's arms; not the hands, which are
// capsules) goes in as static triangles near the object, so an object resting on furniture rests on it.
function holdsFor(b) {
  const r4 = (v) => v.toArray().map((x) => +x.toFixed(4));
  const shown = (o) => { for (let q = o; q; q = q.parent) if (q.visible === false || q.userData.baseVisible === false) return false; return true; };
  const looksSolid = (o) => { const L = o.userData.look; return !!L && !(L.only && !L.only.includes('flat')); };
  const hands = [], handMeshes = new Set();
  for (const [who, f] of Object.entries(b.figs || {})) { const Pf = f.userData.P, spec = f.userData.spec;
    for (const n of ['L', 'R']) { const h = Pf.hands?.[n]; h?.group?.traverse((o) => { if (o.isMesh && !/held|cup/.test(o.userData.label || '')) handMeshes.add(o.uuid); });
      const a = spec[n]; if (!h?.capsules || !a || typeof a !== 'object') continue;
      const shape = typeof a.hand === 'string' ? a.hand : a.hand?.shape; if (!a.hold && !GRIPS.has(shape) && !a.grasp) continue;
      hands.push({ who, n, h, a, shape, held: Pf['held' + n] }); } }
  const all = [], cands = [];
  b.scene.traverse((o) => { if (!o.isMesh || !shown(o) || !looksSolid(o) || handMeshes.has(o.uuid)) return; const bb = new THREE.Box3().setFromObject(o); if (bb.isEmpty()) return;
    all.push({ o, bb }); const L = o.userData.look; if (L.glass) return;
    if (o.userData.who && !/held/.test(o.userData.label || '')) return; if (bb.getSize(new THREE.Vector3()).length() > 1.2) return; cands.push({ o, bb }); });
  const capsD = (h, bb) => Math.min(...h.capsules.map((c) => Math.min(bb.distanceToPoint(c.a), bb.distanceToPoint(c.b)) - c.r));
  const objs = new Map();
  for (const H of hands) { let best = null; const want = H.a.object;
    if (want && String(want).startsWith('figure:')) { // a part of another figure: 'figure:<who>[:<part>]' (part: a substring of the mesh's line group / label / its group's name, e.g. 'hand', 'forearm', 'arm')
      const [, fw, part] = String(want).split(':'); const pool = [];
      b.scene.traverse((o) => { if (!o.isMesh || o.userData.who !== fw || !shown(o) || !looksSolid(o)) return; const tag = [o.userData.idGroup, o.userData.label, o.name, o.parent?.name].join(' ');
        if (!part || tag.includes(part)) pool.push({ o, bb: new THREE.Box3().setFromObject(o) }); });
      for (const c of pool) { const d = capsD(H.h, c.bb); if (d < 0.1 && (!best || d < best.d)) best = { ...c, d, fixed: true }; } }
    else if (want) for (const c of all) { if (!String(c.o.userData.label || '').includes(want)) continue; const d = capsD(H.h, c.bb); if (d < 0.1 && (!best || d < best.d)) best = { ...c, d }; }
    if (!best && H.held) { H.h.group.traverse((o) => { if (o.isMesh && /held|cup/.test(o.userData.label || '') && o.geometry.type === 'CylinderGeometry') best = { o, bb: new THREE.Box3().setFromObject(o), d: 0 }; }); }
    if (!best) for (const c of cands) { if (c.o.userData.who) continue; const d = capsD(H.h, c.bb); if (d < 0.03 && (!best || d < best.d)) best = { ...c, d }; }
    if (!best) for (const c of all) { const w = c.o.userData.who; if (!w || w === H.who) continue; const d = capsD(H.h, c.bb); if (d < 0.01 && (!best || d < best.d)) best = { ...c, d, fixed: true }; }
    if (!best) { objs.set('none:' + H.who + H.n, { label: null, hands: [H], note: 'no object within 3 cm of the hand' }); continue; }
    // a group marked userData.holdWhole (an artichoke of bracts) is ONE held object: its same-label meshes are hulled together
    let whole = null; if (!best.fixed) for (let q = best.o.parent; q; q = q.parent) if (q.userData.holdWhole) { whole = q; break; }
    const k = (whole || best.o).uuid; if (!objs.has(k)) objs.set(k, { o: best.o, whole, bb: best.bb, fixed: !!best.fixed, label: best.o.userData.label || (best.fixed ? best.o.userData.who + ' (body)' : best.o.geometry.type), hands: [] }); objs.get(k).hands.push(H); }
  // triangles of a mesh that touch a box (world), capped
  const trisNear = (o, box, cap = 6000) => { const g = o.geometry, pos = g.attributes.position, idx = g.index; o.updateMatrixWorld();
    const W = (i) => new THREE.Vector3().fromBufferAttribute(pos, i).applyMatrix4(o.matrixWorld); const nT = idx ? idx.count / 3 : pos.count / 3;
    const P = [], I = [], map = new Map(); const tb = new THREE.Box3();
    for (let t = 0; t < nT && I.length / 3 < cap; t++) { const ii = [0, 1, 2].map((k) => (idx ? idx.getX(3 * t + k) : 3 * t + k)); const vs = ii.map(W); tb.setFromPoints(vs); if (!tb.intersectsBox(box)) continue;
      for (let k = 0; k < 3; k++) { if (!map.has(ii[k])) { map.set(ii[k], P.length / 3); P.push(...r4(vs[k])); } I.push(map.get(ii[k])); } }
    return I.length ? { pos: P, idx: I } : null; };
  const out = [];
  for (const e of objs.values()) {
    const rec = { object: e.label, note: e.note, fixed: e.fixed || undefined, hands: e.hands.map((H) => ({ who: H.who, arm: H.n, shape: H.shape, grasp: H.a.grasp || undefined, engine_held: !!H.held, capsules: H.h.capsules.map((c) => ({ part: c.part, a: r4(c.a), b: r4(c.b), r: +c.r.toFixed(4) })) })) };
    if (e.o) { // other hands touching the same object count as support too
      for (const [who, f] of Object.entries(b.figs || {})) for (const n of ['L', 'R']) { const h = f.userData.P.hands?.[n]; if (!h?.capsules || rec.hands.some((x) => x.who === who && x.arm === n)) continue;
        if (e.fixed && who === e.o.userData.who) continue;   // the held figure's own hands do not hold it up
        if (capsD(h, e.bb) < 0.01) rec.hands.push({ who, arm: n, shape: h.shape, touching_only: true, capsules: h.capsules.map((c) => ({ part: c.part, a: r4(c.a), b: r4(c.b), r: +c.r.toFixed(4) })) }); }
      if (e.fixed) { // a body part: its triangles round the hands
        const hb = new THREE.Box3(); for (const x of rec.hands) for (const c of x.capsules) { hb.expandByPoint(new THREE.Vector3(...c.a)); hb.expandByPoint(new THREE.Vector3(...c.b)); } hb.expandByScalar(0.02);
        rec.tris = trisNear(e.o, hb, 20000); rec.size_m = r4(e.bb.getSize(new THREE.Vector3())); }
      else {
        const parts = new Set([e.o]); if (e.whole) e.whole.traverse((o) => { if (o.isMesh && shown(o) && looksSolid(o) && !handMeshes.has(o.uuid)) parts.add(o); });
        const ubb = new THREE.Box3(); let nV = 0; for (const o of parts) { ubb.expandByObject(o); nV += o.geometry.attributes.position.count; }
        // every vertex up to 6000 (a fixed stride aliased with a cylinder's radial segments and dropped whole sides of a pencil)
        const step = nV <= 6000 ? 1 : Math.ceil(nV / 6000) | 1, pts = []; const v = new THREE.Vector3(); let kk = 0;
        for (const o of parts) { const pos = o.geometry.attributes.position; o.updateMatrixWorld(); for (let i = 0; i < pos.count; i++, kk++) if (kk % step === 0) { v.fromBufferAttribute(pos, i).applyMatrix4(o.matrixWorld); pts.push(r4(v)); } }
        rec.hull = pts; rec.size_m = r4(ubb.getSize(new THREE.Vector3())); if (e.whole) rec.parts = parts.size;
        const near = ubb.clone().expandByScalar(0.01), zone = ubb.clone().expandByScalar(0.02); rec.supports = [];
        // an object gripped by another hand (a pencil) does not carry this one; one a hand only rests on (a desk, a sheet) still does
        const heldElse = new Set([...objs.values()].filter((x) => x !== e && x.o && !x.fixed && x.hands.some((H) => !['restOn', 'tipOn'].includes(H.a.grasp))).map((x) => x.o));
        for (const c of all) { if (parts.has(c.o) || heldElse.has(c.o) || !c.bb.intersectsBox(near)) continue; if (e.o.parent && c.o.parent === e.o.parent && c.o.userData.label && c.o.userData.label === e.o.userData.label) continue;   // parts of the same object
          let tr = trisNear(c.o, zone);
          if (tr && c.o.userData.who) { // a body: drop its triangles within 25 mm of any hand (the mesh body's skin includes the hands, which are capsules here)
            const caps = Object.values(b.figs || {}).flatMap((f) => ['L', 'R'].flatMap((n) => (f.userData.P.hands?.[n]?.capsules || []).map((c) => ({ a: c.a.toArray(), b: c.b.toArray(), r: c.r })))), segD = (p, c) => { const a = new THREE.Vector3(...c.a), ab = new THREE.Vector3(...c.b).sub(a), t = THREE.MathUtils.clamp(p.clone().sub(a).dot(ab) / Math.max(ab.lengthSq(), 1e-12), 0, 1); return p.distanceTo(a.addScaledVector(ab, t)) - c.r; };
            const I = []; for (let t = 0; t < tr.idx.length; t += 3) { const C = new THREE.Vector3(); for (let k = 0; k < 3; k++) { const i = tr.idx[t + k] * 3; C.x += tr.pos[i] / 3; C.y += tr.pos[i + 1] / 3; C.z += tr.pos[i + 2] / 3; }
              if (!caps.some((c) => segD(C, c) < 0.025)) I.push(tr.idx[t], tr.idx[t + 1], tr.idx[t + 2]); }
            tr = I.length ? { pos: tr.pos, idx: I } : null; }
          if (tr) rec.supports.push({ label: c.o.userData.label || (c.o.userData.who ? c.o.userData.who + ' (body)' : c.o.geometry.type), ...tr }); }
      } }
    out.push(rec);
  }
  return out;
}

function namedPt(t, b) { const [w, part] = t.split(':'); if (w === 'book') return b.book.anchors[part].clone(); return b.figs[w].userData.P[part].clone(); }
window.shotList = () => SHOTS.map((s) => s.id);
window.renderShot = (id, mode) => {
  const b = get(id); const c = R.render(b, mode === 'label' ? 'label' : mode);
  if (mode === 'label') labelOverlay(b, c, SHOT[id]);
  return c.toDataURL('image/png');
};
// 2026-11-29 (tools/kf/placecheck.py): per-object id map. One index per object key (figure meshes -> 'person:<who>',
// everything else -> its userData.label), written into R (low byte) + G (high byte), B 0; index 0 = no mesh. The legend
// lists key -> index and pixel count. Read by placecheck.py to know which object the model puts where in the frame.
window.objectMap = (id) => {
  const b = get(id); const idp = R.idPass(b); const keys = new Map(); const legend = [];
  const c = document.createElement('canvas'); c.width = W; c.height = H; const g = c.getContext('2d'); const im = g.createImageData(W, H); const d = im.data;
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    const k = ((H - 1 - y) * W + x) * 4; const o = (y * W + x) * 4; d[o + 3] = 255;
    const m = idp.byId.get((idp.buf[k] << 16) | (idp.buf[k + 1] << 8) | idp.buf[k + 2]); if (!m) continue;
    const key = m.userData.who ? 'person:' + m.userData.who : (m.userData.label || '(unlabelled ' + (m.geometry?.type || 'mesh') + ')');
    let e = keys.get(key); if (!e) { e = { index: legend.length + 1, key, who: m.userData.who || null, n: 0 }; keys.set(key, e); legend.push(e); }
    e.n++; d[o] = e.index & 255; d[o + 1] = (e.index >> 8) & 255;
  }
  g.putImageData(im, 0, 0);
  // world box per key (world-axis aligned, metres) and the camera's right / forward vectors: placecheck.py words each
  // object's long side as running ACROSS the frame or RECEDING into depth
  const wb = new Map(); b.scene.traverse((o) => { if (!o.isMesh || o.userData.who || !o.userData.label || !keys.has(o.userData.label)) return;
    const bb = new THREE.Box3().setFromObject(o); if (bb.isEmpty()) return; const k = o.userData.label; if (!wb.has(k)) wb.set(k, bb.clone()); else wb.get(k).union(bb); });
  for (const e of legend) if (wb.has(e.key)) { const bb = wb.get(e.key); e.world_box = [bb.min.toArray().map((v) => +v.toFixed(3)), bb.max.toArray().map((v) => +v.toFixed(3))]; }
  const cam = b.cam; const right = new THREE.Vector3(1, 0, 0).applyQuaternion(cam.quaternion), fwd = new THREE.Vector3(0, 0, -1).applyQuaternion(cam.quaternion);
  return { png: c.toDataURL('image/png'), legend, w: W, h: H, camera: { position: cam.position.toArray().map((v) => +v.toFixed(3)), right: right.toArray().map((v) => +v.toFixed(3)), forward: fwd.toArray().map((v) => +v.toFixed(3)) } };
};
window.sidecar = (id) => {
  const b = get(id), cam = b.cam, shot = SHOT[id];
  const P = (v) => { const p = px(v, cam); return [p.x, p.y]; };
  const idp = R.idPass(b);
  const visOf = (p, who) => { const m = idp.meshAt(p.x, p.y); return !!m && m.userData.who === who; };
  const out = { shot: id, set: b.set, w: W, h: H, desc: shot.desc || '',
    camera: { position: r2(cam.position.toArray()), target: shot.target, lens_mm: shot.lens, frame_width_mm: 36,
      hfov_deg: shot.ortho ? null : +(2 * Math.atan(18 / shot.lens) * 180 / Math.PI).toFixed(3), vfov_deg: shot.ortho ? null : +cam.fov.toFixed(3), ortho: shot.ortho || null, roll_deg: shot.roll || 0,
      near: cam.near, far: cam.far, matrixWorld: r2(cam.matrixWorld.elements), viewMatrix: r2(cam.matrixWorldInverse.elements), projectionMatrix: r2(cam.projectionMatrix.elements),
      note: 'three.js column-major 4x4; world units metres, y up; pixel = ((ndc.x+1)/2*w, (1-ndc.y)/2*h)' },
    safe45_px: [SAFE.x0, SAFE.x1], book: null, panes: {}, heads: {}, hands: {}, lights: [], warnings: [] };
  if (b.book) {
    const bk = b.book;
    if (bk.pages) out.book = { state: 'open', spread: bk.pages.spread.map(P), left: bk.pages.left.map(P), right: bk.pages.right.map(P), corner_order: 'TL,TR,BR,BL as the page is read',
      spread_world: bk.pages.spread.map((v) => r2(v.toArray())) };
    else out.book = { state: 'closed', cover: bk.cover.map(P), corner_order: 'TL,TR,BR,BL as the cover is read' };
  }
  const behind = (cs) => cs.map((v) => !px(v, cam).front);
  for (const [name, cs] of Object.entries(b.panes || {})) out.panes[name] = { px: cs.map(P), world: cs.map((v) => r2(v.toArray())), behind_camera: behind(cs) };
  if (out.book && b.book.pages) out.book.behind_camera = behind(b.book.pages.spread);
  for (const [who, f] of Object.entries(b.figs || {})) {
    const Pf = f.userData.P; const hp = px(Pf.head, cam);
    const inFrame = hp.front && hp.x >= 0 && hp.x <= W && hp.y >= 0 && hp.y <= H;
    out.heads[who] = { px: [hp.x, hp.y], eyes: P(Pf.eyes), mouth: P(Pf.mouth), in_frame: inFrame, visible: inFrame && (visOf(px(Pf.eyes, cam), who) || visOf(hp, who)),
      facing_camera_deg: +(Math.acos(THREE.MathUtils.clamp(Pf.headFwd.dot(cam.position.clone().sub(Pf.head).normalize()), -1, 1)) * 180 / Math.PI).toFixed(0) };
    for (const n of ['L', 'R']) { const hp2 = px(Pf['hand' + n], cam); out.hands[`${who}.${n}`] = { px: [hp2.x, hp2.y], shape: Pf.hands[n].shape, in_frame: hp2.front && hp2.x >= 0 && hp2.x <= W && hp2.y >= 0 && hp2.y <= H, visible: visOf(hp2, who) }; }
    if (shot.sync === 'lip' && (shot.singers || []).includes(who) && inFrame && (hp.x < SAFE.x0 || hp.x > SAFE.x1)) out.warnings.push(`${who}'s face is outside the 4:5 safe area`);
    // what blocks the line of sight from the camera to this face?
    if (inFrame) { const eye = Pf.eyes; const d = eye.clone().sub(cam.position); const rc = new THREE.Raycaster(cam.position, d.clone().normalize(), 0.01, d.length() - Pf.headH * 0.45);
      const hits = rc.intersectObjects(b.scene.children, true).filter((h) => h.object.visible && h.object.userData.baseVisible !== false && h.object.userData.look && !h.object.userData.look.glass && !(h.object.userData.look.only && !h.object.userData.look.only.includes('flat')));
      if (hits.length) { const o = hits[0].object; out.heads[who].blocked_by = (o.userData.who ? o.userData.who + ' ' : '') + (o.userData.label || ''); if ((shot.singers || []).includes(who) || (shot.focus || []).includes(who)) out.warnings.push(`${who}'s face is blocked by ${out.heads[who].blocked_by}`); } }
  }
  const subj = b.subject || (b.book ? b.book.at : new THREE.Vector3(0, 0.5, 0));
  for (const L of b.lights || []) {
    const p = px(L.pos, cam); const e = { name: L.name, kind: L.kind, on: L.on, color: L.color, world: r2(L.pos.toArray()), px: [p.x, p.y], in_front: p.front };
    // direction the light travels across the frame, measured at the subject
    const s0 = px(subj, cam), dir = subj.clone().sub(L.pos).normalize(); const s1 = px(subj.clone().addScaledVector(dir, 0.05), cam);
    const dx = s1.x - s0.x, dy = s1.y - s0.y, n = Math.hypot(dx, dy) || 1; e.travel_dir_px = [+(dx / n).toFixed(3), +(dy / n).toFixed(3)];
    e.toward_camera = +dir.dot(cam.position.clone().sub(subj).normalize()).toFixed(3);
    if (L.aim) e.aim_world = r2(L.aim.toArray());
    out.lights.push(e);
  }
  if (b.shadowPolys) out.hand_shadow = { light: b.shadowPolys.light, receiver: b.shadowPolys.receiver, polygons_px: b.shadowPolys.px, polygons_page_uv: b.shadowPolys.uv, bbox_page_uv: b.shadowPolys.bbox, note: b.shadowPolys.note };
  if (b.mirror) out.mirror = b.mirror.report(cam, P, idp);
  if (shot.move) out.camera_move = { ...shot.move, note: 'the shot moves from camera.position/target to these over its length; the guide shows the start' };
  if (shot.intent) out.intent = shot.intent;
  if (b.extra) Object.assign(out, b.extra(cam, P));
  if (shot.v4) {
    // every labelled object the camera sees: visible pixel count, screen box, centroid; world box of the object
    const st = new Map();
    for (let y = 0; y < H; y += 2) for (let x = 0; x < W; x += 2) { const m = idp.meshAt(x, y); if (!m || !m.userData.label) continue;
      const key = (m.userData.who ? m.userData.who + ':' : '') + m.userData.label; let e = st.get(key); if (!e) st.set(key, (e = { n: 0, x0: 1e9, y0: 1e9, x1: -1, y1: -1, sx: 0, sy: 0, who: m.userData.who || null, label: m.userData.label }));
      e.n++; e.sx += x; e.sy += y; e.x0 = Math.min(e.x0, x); e.y0 = Math.min(e.y0, y); e.x1 = Math.max(e.x1, x); e.y1 = Math.max(e.y1, y); }
    const wb = new Map(); b.scene.traverse((o) => { if (!o.isMesh || !o.userData.label || o.userData.who || o.userData.baseVisible === false) return; const L = o.userData.look; if (L && (L.glass || (L.only && !L.only.includes('flat')))) return;
      const bb = new THREE.Box3().setFromObject(o); const k = o.userData.label; if (!wb.has(k)) wb.set(k, bb.clone()); else wb.get(k).union(bb); });
    const tot = (W / 2) * (H / 2);
    out.objects = [...st.values()].filter((e) => e.n >= 6).sort((a, c) => c.n - a.n).map((e) => ({ label: e.label, figure: e.who, frame_fraction: +(e.n / tot).toFixed(5),
      bbox_px: [e.x0, e.y0, e.x1 + 2, e.y1 + 2], centroid_px: [+(e.sx / e.n).toFixed(0), +(e.sy / e.n).toFixed(0)],
      world_box: wb.has(e.label) && !e.who ? [wb.get(e.label).min.toArray().map((v) => +v.toFixed(3)), wb.get(e.label).max.toArray().map((v) => +v.toFixed(3))] : undefined }));
    out.joints = {}; for (const [who, f] of Object.entries(b.figs || {})) { const Pf = f.userData.P; out.joints[who] = {};
      for (const j of JOINTS) if (Pf[j]) { const p = px(Pf[j], cam); out.joints[who][j] = { px: [p.x, p.y], in_frame: p.front && p.x >= 0 && p.x <= W && p.y >= 0 && p.y <= H, visible: visOf(p, who), w: Pf[j].toArray().map((v) => +v.toFixed(4)) }; } }
    for (const f of Object.values(b.figs || {})) for (const v of f.userData.report?.violations || []) out.warnings.push('joint limit: ' + v);
    if (shot.contacts) out.contacts = shot.contacts.map(([a, c2, tol = 3]) => { const pa = namedPt(a, b), pc = namedPt(c2, b); const d = pa.distanceTo(pc) * 100;
      if (d > tol) out.warnings.push(`contact ${a} -> ${c2} is ${d.toFixed(1)} cm apart (tolerance ${tol})`); return { a, b: c2, distance_cm: +d.toFixed(1), ok: d <= tol, a_px: P(pa), b_px: P(pc) }; });
    out.layout_version = 4;
  }
  if (FIG2.on) { // v2: gaze per figure (look target, head / eye split, error, pointing check) and the costume colours in use
    out.gaze = {}; out.costume = {};
    for (const [who, f] of Object.entries(b.figs || {})) { const Pf = f.userData.P; if (!Pf.gaze) continue;
      const gz = Pf.gaze; out.gaze[who] = { ...gz, eyes_px: P(Pf.gazeInfo.eyes), target_px: Pf.lookAt ? P(Pf.lookAt) : null, target_in_front: Pf.lookAt ? px(Pf.lookAt, cam).front : null };
      for (const w of gz.warnings) out.warnings.push('gaze: ' + w);
      out.costume[who] = Pf.costume;
      if (Pf.wrists) { (out.wrists ||= {})[who] = Pf.wrists;
        for (const [n, w] of Object.entries(Pf.wrists)) if (w.hand_turned_deg) out.warnings.push(`wrist: ${who} ${n} hand turned ${w.hand_turned_deg} deg toward the forearm to keep the wrist in range (was flex ${w.before.flex_deg}, radial ${w.before.radial_deg})`);
        for (const [n, w] of Object.entries(Pf.wrists)) if (w.out_of_range.length) out.warnings.push(`wrist: ${who} ${n} ${w.hold ? 'grip cannot be reached naturally' : 'beyond the wrist range'} (${w.out_of_range.join(', ')}; flex ${w.flex_deg}, radial ${w.radial_deg}, twist ${w.twist_deg}, after an elbow swivel of ${w.elbow_swivel_deg} deg)`); } }
    out.holds = holdsFor(b);   // held objects + hand capsules for engine/holdcheck.mjs (Rapier)
    // close two-person frames: figures that fill the frame, and how far apart their main (top) colours are
    const area = {}; for (let y = 1; y < H; y += 4) for (let x = 1; x < W; x += 4) { const m = idp.meshAt(x, y); const w = m?.userData.who; if (w) area[w] = (area[w] || 0) + 1; }
    const tot = (W / 4) * (H / 4), big = Object.entries(area).filter(([, n]) => n / tot > 0.04).map(([w]) => w);
    const lab = (h) => { const c = new THREE.Color(h); const f = (v) => (v > 0.04045 ? ((v + 0.055) / 1.055) ** 2.4 : v / 12.92); const r = f(c.r), gg = f(c.g), bb = f(c.b);
      const X = (0.4124 * r + 0.3576 * gg + 0.1805 * bb) / 0.9505, Y = 0.2126 * r + 0.7152 * gg + 0.0722 * bb, Z = (0.0193 * r + 0.1192 * gg + 0.9505 * bb) / 1.089;
      const t = (v) => (v > 0.008856 ? Math.cbrt(v) : 7.787 * v + 16 / 116); return [116 * t(Y) - 16, 500 * (t(X) - t(Y)), 200 * (t(Y) - t(Z))]; };
    out.figure_frame_fraction = Object.fromEntries(Object.entries(area).map(([w, n]) => [w, +(n / tot).toFixed(4)]));
    out.colour_separation = [];
    for (let i = 0; i < big.length; i++) for (let j = i + 1; j < big.length; j++) { const A = out.costume[big[i]], B = out.costume[big[j]]; if (!A || !B) continue;
      const la = lab(A.top), lb = lab(B.top), dE = Math.hypot(la[0] - lb[0], la[1] - lb[1], la[2] - lb[2]);
      const e = { a: big[i], b: big[j], top_a: A.top, top_b: B.top, deltaE_top: +dE.toFixed(1), close: dE < 20 }; out.colour_separation.push(e);
      if (e.close) out.warnings.push(`costume: ${big[i]} and ${big[j]} both fill the frame and their tops are close in colour (dE ${e.deltaE_top}: ${A.top} vs ${B.top})`); }
  }
  out.figure_report = Object.fromEntries(Object.entries(b.figs || {}).map(([w, f]) => [w, f.userData.report]));
  return out;
};
// r4 (2026-11-26): body / world triangles + joint angles for engine/clipcheck.mjs (additive; nothing else calls it)
import { clipDump } from './clipdump.js';
window.clipDump = (id) => clipDump(get(id), SHOT[id]);
// a shot object that is not in the set's table (pose / camera searches): built fresh, not cached; returns the clip dump,
// the solved camera and, with opts.px, named world points projected to pixels
window.clipDumpSpec = (shot, opts = {}) => { const s = JSON.parse(JSON.stringify(shot)); const b = (s.v3 && buildV3 ? buildV3 : build)(s, { makeCam, W, H }); b.scene.updateMatrixWorld(true);
  const out = clipDump(b, s); out.camera = { pos: s.pos, target: s.target }; if (opts.px) out.px = Object.fromEntries(Object.entries(opts.px).map(([k, p]) => { const q = px(new THREE.Vector3(...p), b.cam); return [k, [q.x, q.y, q.front]]; })); return out; };
// render a shot object that is not in the table (searches; previews): PNG data URL
window.renderSpec = (shot, mode = 'form') => { const s = JSON.parse(JSON.stringify(shot)); const b = (s.v3 && buildV3 ? buildV3 : build)(s, { makeCam, W, H }); b.scene.updateMatrixWorld(true);
  const c = R.render(b, mode === 'label' ? 'label' : mode); if (mode === 'label') labelOverlay(b, c, s); return c.toDataURL('image/png'); };
// camera searches: visible pixels per label (substring) or per figure part ('who' or 'who:handR' via the hand groups),
// sampled every 3 px, and named world points / figure points in pixels (with occlusion: is that point the nearest surface?)
window.visSpec = (shot, { labels = [], points = {} } = {}) => { const s = JSON.parse(JSON.stringify(shot)); const b = (s.v3 && buildV3 ? buildV3 : build)(s, { makeCam, W, H }); b.scene.updateMatrixWorld(true);
  const id = R.idPass(b), cnt = Object.fromEntries(labels.map((l) => [l, 0]));
  for (let y = 1; y < H; y += 3) for (let x = 1; x < W; x += 3) { const m = id.meshAt(x, y); if (!m) continue; const tagS = (m.userData.label || '') + '|' + (m.userData.who || '') + '|' + (m.userData.idGroup || '').split(':').pop();
    for (const l of labels) if (tagS.includes(l)) cnt[l]++; }
  const pts = {}; for (const [k, t] of Object.entries(points)) { let p; if (Array.isArray(t)) p = new THREE.Vector3(...t); else { const [w, part] = t.split(':'); p = b.figs[w]?.userData.P[part]?.clone(); } if (!p) continue;
    const q = px(p, b.cam); const rc = new THREE.Raycaster(b.cam.position, p.clone().sub(b.cam.position).normalize(), 0.01, p.distanceTo(b.cam.position) - 0.03);
    const hits = rc.intersectObjects(b.scene.children, true).filter((h) => h.object.visible && h.object.userData.baseVisible !== false && h.object.userData.look && !h.object.userData.look.glass && !(h.object.userData.look.only && !h.object.userData.look.only.includes('flat')));
    pts[k] = { px: [q.x, q.y], front: q.front, blocked_by: hits.length ? (hits[0].object.userData.who ? hits[0].object.userData.who + ' ' : '') + (hits[0].object.userData.label || '') + '|' + (hits[0].object.userData.bodyRegion || (hits[0].object.userData.idGroup || '').split(':').pop()) : null }; }
  return { counts: cnt, points: pts, camera: { pos: s.pos, target: s.target } }; };
window.__ready = Promise.resolve(true);
