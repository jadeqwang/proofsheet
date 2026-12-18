// Interactive set viewer (r18c, 2026-11-29). viewer.html?set=mtest[&shot=cast_front]. Same build.js / shots.js / materials as the guide renders
// (ModeRenderer's colour and lit passes), drawn live: orbit + WASD fly, a top-down plan, hover / click names (cabinet bays
// numbered B1.. / U1.. via userData.bay), hide people, jump to any shot's camera. Local only (layout/serve_viewer.mjs).
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { ModeRenderer } from './render.js';
import { FIG2 } from './figure2.js';
import { HUMAN, loadBodies } from './humanMesh.js';

const q = new URLSearchParams(location.search);
const SET = q.get('set') || 'mtest';
const W = innerWidth, H = innerHeight;
FIG2.on = true; HUMAN.on = true; await loadBodies(); HUMAN.handFit = true; HUMAN.thumbFit = true;
const R = new ModeRenderer(W, H);
R.canvas.style.width = '100vw'; R.canvas.style.height = '100vh'; R.canvas.style.position = 'fixed'; R.canvas.style.left = '0'; R.canvas.style.top = '0'; R.canvas.style.zIndex = '-1';
const { build } = await import(`../sets/${SET}/build.js`);
const { SHOTS } = await import(`../sets/${SET}/shots.js`);
const SHOT = Object.fromEntries(SHOTS.map((s) => [s.id, s]));
document.getElementById('title').textContent = `Set viewer: ${SET}`;

function makeCam(c) {   // same convention as engine/main.js (35 mm lens across 36 mm)
  if (c.ortho) { const w = c.ortho.w, h = w * H / W; const cam = new THREE.OrthographicCamera(-w / 2, w / 2, h / 2, -h / 2, c.near ?? 0.05, c.far ?? 200);
    cam.position.set(...c.pos); cam.up.set(...(c.up || [0, 1, 0])); cam.lookAt(new THREE.Vector3(...c.target)); cam.updateMatrixWorld(); cam.updateProjectionMatrix(); return cam; }
  const hfov = 2 * Math.atan(18 / c.lens), vfov = 2 * Math.atan(Math.tan(hfov / 2) * H / W);
  const cam = new THREE.PerspectiveCamera(vfov * 180 / Math.PI, W / H, c.near ?? 0.05, c.far ?? 200);
  cam.position.set(...c.pos); cam.up.set(0, 1, 0); cam.lookAt(new THREE.Vector3(...c.target)); if (c.roll) cam.rotateZ(c.roll * Math.PI / 180);
  cam.updateMatrixWorld(); cam.updateProjectionMatrix(); return cam;
}

const HIDE = /\b(shaft|beam|cone|haze)\b|\(anchor\)|\(mask\)|cut-off/i;
let built = null, mode = 'colour', plan = false, people = true, ceil = true, shotId = q.get('shot') || (SHOT.K1_tell ? 'K1_tell' : SHOTS[0].id);
const free = new THREE.PerspectiveCamera(60, W / H, 0.03, 200);
const planCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 100);
let cam = free;
const controls = new OrbitControls(free, R.canvas); controls.enableDamping = true; controls.dampingFactor = 0.12; controls.screenSpacePanning = true;
const headlight = new THREE.Group(); const amb = new THREE.AmbientLight(0xffffff, 0.8 * Math.PI); const key = new THREE.DirectionalLight(0xffffff, 0.22 * Math.PI); headlight.add(amb, key, key.target);

const isPerson = (o) => { for (let p = o; p; p = p.parent) { if (p.userData.who || p.userData.fig) return true; if (built && Object.values(built.figs || {}).includes(p)) return true; } return /skirt/i.test(o.userData.label || ''); };
const isCeiling = (o) => /ceiling|upper cabinets|range hood|pendant|lamp/i.test(o.userData.label || '');   // hidden in plan view (so the base runs show)
function applyVis() {
  built.scene.traverse((o) => { if (!o.isMesh || !o.userData.look) return;
    let v = o.userData.viewerBase ?? o.visible; o.userData.viewerBase = v;
    if (HIDE.test(o.userData.label || '')) v = false;
    if (!people && isPerson(o)) v = false;
    if (plan && isCeiling(o)) v = false;
    if (!ceil && /ceiling/i.test(o.userData.label || '')) v = false;
    o.visible = v; });
}
function prep() {
  built.scene.traverse((o) => { if (o.isMesh) delete o.userData.viewerBase; });
  if (mode === 'colour') { R._prep(built.scene, 'colour', 'lit'); R._lights(built.scene, built, 'none'); built.scene.add(headlight); }
  else { built.scene.remove(headlight); R._prep(built.scene, 'lit', 'lit'); R._lights(built.scene, built, 'lit'); }
  applyVis();
}
function load(id, jump = true) {
  shotId = id; const shot = SHOT[id];
  built = build({ ...shot }, { makeCam, W, H }); built.scene.updateMatrixWorld(true); prep();
  if (jump && built.cam && built.cam.isPerspectiveCamera) {
    free.position.copy(built.cam.position); free.quaternion.copy(built.cam.quaternion); free.fov = built.cam.fov; free.updateProjectionMatrix();
    controls.target.copy(built.cam.position).add(built.cam.getWorldDirection(new THREE.Vector3()).multiplyScalar(2.0));
    setPlan(false);
  }
  for (const b of document.querySelectorAll('#shots button')) b.classList.toggle('on', b.dataset.id === id);
}
function setPlan(on) {
  plan = on; document.getElementById('bPlan').classList.toggle('on', on);
  if (on) { const w = 8.0, h = w * H / W; Object.assign(planCam, { left: -w / 2, right: w / 2, top: h / 2, bottom: -h / 2 }); planCam.position.set(-0.3, 12, -1.2); planCam.up.set(0, 0, -1); planCam.lookAt(-0.3, 0, -1.2); planCam.updateProjectionMatrix();
    cam = planCam; controls.object = planCam; controls.target.set(-0.3, 0, -1.2); controls.enableRotate = false; }
  else { cam = free; controls.object = free; controls.enableRotate = true; }
  if (built) applyVis();
}

// UI
const sb = document.getElementById('shots');
const MAIN = ['cast_front'];
const order = [...MAIN.filter((i) => SHOT[i]), ...SHOTS.map((s) => s.id).filter((i) => !MAIN.includes(i) && !i.startsWith('beam_'))];
for (const id of order) { const b = document.createElement('button'); b.textContent = id; b.dataset.id = id; b.onclick = () => load(id); sb.appendChild(b); }
document.getElementById('bMode').onclick = (e) => { mode = mode === 'colour' ? 'lit' : 'colour'; e.target.textContent = mode; prep(); };
document.getElementById('bPlan').onclick = () => setPlan(!plan);
const toggleCeil = () => { ceil = !ceil; const b = document.getElementById('bCeil'); b.textContent = ceil ? 'ceiling: shown' : 'ceiling: hidden'; b.classList.toggle('on', ceil); applyVis(); };
document.getElementById('bCeil').onclick = toggleCeil;
window.addEventListener('keydown', (e) => { if (e.key === 'c' || e.key === 'C') toggleCeil(); });
document.getElementById('bPeople').onclick = (e) => { people = !people; e.target.textContent = people ? 'people: shown' : 'people: hidden'; e.target.classList.toggle('on', people); applyVis(); };
document.getElementById('bFree').onclick = () => { setPlan(false); };

// hover / click names
const ray = new THREE.Raycaster(), ndc = new THREE.Vector2(), tip = document.getElementById('tip');
const shown = (o) => { for (let p = o; p; p = p.parent) if (!p.visible) return false; return true; };
function nameAt(ev) {
  ndc.set(ev.clientX / innerWidth * 2 - 1, -(ev.clientY / innerHeight) * 2 + 1); ray.setFromCamera(ndc, cam);
  for (const h of ray.intersectObject(built.scene, true)) { const o = h.object; if (!o.isMesh || !shown(o)) continue;
    let lab = null, bay = null; for (let p = o; p && !lab; p = p.parent) { lab = p.userData.label || null; bay = bay || p.userData.bay || null; }
    if (!lab) continue; return { text: (bay ? bay + ' · ' : '') + lab, p: h.point }; }
  return null;
}
R.canvas.addEventListener('pointermove', (ev) => { const n = built && nameAt(ev); if (!n) { tip.style.display = 'none'; return; }
  tip.textContent = n.text; tip.style.display = 'block'; tip.style.left = ev.clientX + 14 + 'px'; tip.style.top = ev.clientY + 10 + 'px'; });
let down = null; R.canvas.addEventListener('pointerdown', (ev) => { down = [ev.clientX, ev.clientY]; });
R.canvas.addEventListener('pointerup', (ev) => { if (!down || Math.hypot(ev.clientX - down[0], ev.clientY - down[1]) > 4) return; const n = nameAt(ev);
  document.getElementById('pick').textContent = n ? `${n.text}  @ x ${n.p.x.toFixed(2)}, y ${n.p.y.toFixed(2)}, z ${n.p.z.toFixed(2)} m` : ''; });

// WASD fly
const keys = new Set(); addEventListener('keydown', (e) => keys.add(e.key.toLowerCase())); addEventListener('keyup', (e) => keys.delete(e.key.toLowerCase()));
let last = performance.now();
function frame(t) {
  const dt = Math.min(0.05, (t - last) / 1000); last = t;
  if (!plan && keys.size) { const sp = (keys.has('shift') ? 3.0 : 1.0) * dt, f = free.getWorldDirection(new THREE.Vector3()), r = new THREE.Vector3().crossVectors(f, free.up).normalize(), m = new THREE.Vector3();
    if (keys.has('w')) m.add(f); if (keys.has('s')) m.sub(f); if (keys.has('d')) m.add(r); if (keys.has('a')) m.sub(r); if (keys.has('e')) m.y += 1; if (keys.has('q')) m.y -= 1;
    if (m.lengthSq()) { m.normalize().multiplyScalar(sp); free.position.add(m); controls.target.add(m); } }
  controls.update();
  if (built) { if (mode === 'colour') { headlight.position.copy(cam.position); key.position.copy(cam.position).add(new THREE.Vector3(0.6, 1.2, 0).applyQuaternion(cam.quaternion)); key.target.position.copy(cam.position).add(cam.getWorldDirection(new THREE.Vector3()).multiplyScalar(3)); headlight.updateMatrixWorld(true); }
    R.r.setRenderTarget(null); R.r.setClearColor(mode === 'colour' ? (built.colourBg ?? 0xcfd4d8) : (built.litBg ?? 0x05060a), 1); R.r.clear(); R.r.render(built.scene, cam); }
  requestAnimationFrame(frame);
}
load(shotId); requestAnimationFrame(frame);
window.__viewerReady = true;
