// node crewneck_flatten.mjs crew_raw.json out.json [preview.svg]
// The downloaded crewneck (crewneck_prep.py output: WORN pieces with their sewing-pattern UVs) LAID FLAT, front up,
// in the pattern coordinates of a set's sweatshirt_sim.js: x = the wearer's LEFT, y up, the hem at
// y = 0, the centre front at x = 0; z = which face of the simulated double-layer sheet a vertex rides on (+ = the front
// panel's outside, - = the back's) and how far out. The runtime (sweatshirt.js) carries every vertex on the simulated
// sheet: position = sheet(x, y) + sheet normal * z.
//   body pieces: their UV island IS the flat pattern piece (2.70 m per UV unit; front mirrored so x = wearer's left)
//   raglan sleeves: the island folded along its long axis (the overarm line); the half sewn to the front raglan seam
//     rides on the front face, the other on the back; placed by a 2D rigid fit of the sleeve's front raglan seam onto
//     the front piece's (vertex pairs that coincide in the worn garment)
//   trims (collar, cuffs, waistband; outer and inner layers): a local weighted affine fit WORN -> FLAT over the nearest
//     body/sleeve patch (augmented with normal offsets, so the fit is full rank), applied to each trim vertex
//   the side seams and the sleeves' fold lines are where the two faces meet: z tapers to 0 there (a closed, round edge)
import fs from 'node:fs';
const [, , SRC, DST, SVG] = process.argv;
const raw = JSON.parse(fs.readFileSync(SRC));
const K = 2.70, T = Number(process.env.THICK || 0.011), H2 = T / 2, TAPER = 0.012;
const P = {}; for (const [k, o] of Object.entries(raw)) P[k] = o;
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const crs = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], len = (a) => Math.hypot(...a);
const d3 = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
function vnormals(o) { const N = o.V.map(() => [0, 0, 0]);
  for (const [a, b, c] of o.F) { const n = crs(sub(o.V[b], o.V[a]), sub(o.V[c], o.V[a])); for (const v of [a, b, c]) for (let k = 0; k < 3; k++) N[v][k] += n[k]; }
  return N.map((n) => { const l = len(n) || 1; return n.map((x) => x / l); }); }
function boundary(o) { const cnt = new Map(), key = (a, b) => (a < b ? a + ',' + b : b + ',' + a);
  for (const [a, b, c] of o.F) for (const [p, q] of [[a, b], [b, c], [c, a]]) cnt.set(key(p, q), (cnt.get(key(p, q)) || 0) + 1);
  const s = new Set(); for (const [k, n] of cnt) if (n === 1) for (const v of k.split(',')) s.add(+v); return s; }
// outward normals: the worn garment's axis is vertical through (cx, cy); flip a piece whose normals point inward
for (const o of Object.values(P)) o.N = vnormals(o);
const ALL = Object.values(P).flatMap((o) => o.V), cx = ALL.reduce((s, v) => s + v[0], 0) / ALL.length, cy = ALL.reduce((s, v) => s + v[1], 0) / ALL.length;
for (const o of Object.values(P)) { let s = 0; o.V.forEach((v, i) => { const r = [v[0] - cx, v[1] - cy, 0];
    if (o.piece.startsWith('sleeve') || o.piece.startsWith('cuff')) { r[0] = 0; r[1] = 0; }   // arms: judged below
    s += dot(r, o.N[i]); });
  if (o.piece.startsWith('sleeve') || o.piece.startsWith('cuff')) { // outward from the arm's own axis (centroid per height slab)
    const zs = o.V.map((v) => v[2]); const z0 = Math.min(...zs), z1 = Math.max(...zs), nb = 12, cen = Array.from({ length: nb }, () => [0, 0, 0]);
    o.V.forEach((v) => { const b = Math.min(nb - 1, Math.floor((v[2] - z0) / (z1 - z0 + 1e-9) * nb)); cen[b][0] += v[0]; cen[b][1] += v[1]; cen[b][2]++; });
    s = 0; o.V.forEach((v, i) => { const b = Math.min(nb - 1, Math.floor((v[2] - z0) / (z1 - z0 + 1e-9) * nb)), c = cen[b]; if (!c[2]) return;
      s += (v[0] - c[0] / c[2]) * o.N[i][0] + (v[1] - c[1] / c[2]) * o.N[i][1]; }); }
  const want = o.layer === 'out' ? 1 : -1;    // inner layers: normals toward the body
  o.flipped = s * want < 0; if (o.flipped) { o.N = o.N.map((n) => n.map((x) => -x)); } }
const out = {};
// ---- body pieces
const F = P['front:out'], B = P['back:out'];
function bodyFlat(o, sgn) { const us = o.UV.map((u) => u[0]), vs = o.UV.map((u) => u[1]);
  const uc = (Math.min(...us) + Math.max(...us)) / 2, v0 = Math.min(...vs);
  o.flat = o.UV.map(([u, v]) => [sgn * (u - uc) * K, (v - v0) * K]); }
bodyFlat(F, -1); bodyFlat(B, +1);
// ---- the waistband's flat height (finished, worn): from the worn band
const band = P['band:out'], bandH = Math.max(...band.V.map((v) => v[2])) - Math.min(...band.V.map((v) => v[2]));
// body pieces start above the band: the band's top overlaps the body's bottom by the seam (measured: body bottom z - band bottom z)
const zBandBot = Math.min(...band.V.map((v) => v[2]));
const lift = (o) => { const zb = Math.min(...o.V.map((v) => v[2])); o.flat.forEach((p) => { p[1] += zb - zBandBot; }); return zb - zBandBot; };
// both body pieces sit on the waistband at the same height (worn, the front hem rides higher over the belly; flat, the side
// seams are equal): the band's flat height BAND, its top seam overlapping the pieces' bottoms by 1 cm
const BAND = Number(process.env.BAND || 0.075), liftF = BAND - 0.01, liftB = BAND - 0.01;
for (const o of [F, B]) o.flat.forEach((p) => { p[1] += BAND - 0.01; });
void lift;
F.side = F.V.map(() => 1); B.side = B.V.map(() => -1);
// ---- sleeves
function nearestIn(o, p, idxs) { let best = -1, bd = 1e9; for (const i of idxs ?? o.V.keys()) { const d = d3(o.V[i], p); if (d < bd) { bd = d; best = i; } } return [best, bd]; }
function kabsch2(A, Bp, ok = () => true) { // rigid (rotation, maybe reflection) + translation: A -> Bp, least squares; returns f(p)
  const n = A.length, ca = [0, 0], cb = [0, 0]; for (let i = 0; i < n; i++) { ca[0] += A[i][0] / n; ca[1] += A[i][1] / n; cb[0] += Bp[i][0] / n; cb[1] += Bp[i][1] / n; }
  let best = null;
  for (const refl of [1, -1]) { let sxx = 0, sxy = 0; for (let i = 0; i < n; i++) { const a = [A[i][0] - ca[0], refl * (A[i][1] - ca[1])], b = [Bp[i][0] - cb[0], Bp[i][1] - cb[1]];
      sxx += a[0] * b[0] + a[1] * b[1]; sxy += a[0] * b[1] - a[1] * b[0]; }
    const th = Math.atan2(sxy, sxx), c = Math.cos(th), s = Math.sin(th);
    const f = (p) => { const a = [p[0] - ca[0], refl * (p[1] - ca[1])]; return [c * a[0] - s * a[1] + cb[0], s * a[0] + c * a[1] + cb[1]]; };
    let err = 0; for (let i = 0; i < n; i++) { const q = f(A[i]); err += (q[0] - Bp[i][0]) ** 2 + (q[1] - Bp[i][1]) ** 2; }
    err = Math.sqrt(err / n); const good = ok(f); if (!best || (good && !best.good) || (good === best.good && err < best.err)) best = { f, err, th, refl, good }; }
  return best; }
const report = { K, T, bandH: +bandH.toFixed(4), liftF: +liftF.toFixed(4), liftB: +liftB.toFixed(4) };
for (const S of ['sleeveL', 'sleeveR']) { const o = P[S + ':out'], bd = boundary(o);
  // the sleeve's seam vertices that coincide with the front / back pieces
  const fb = [...boundary(F)], bb = [...boundary(B)], pf = [], pb = [];
  for (const i of bd) { const [jf, df] = nearestIn(F, o.V[i], fb), [jb, db] = nearestIn(B, o.V[i], bb);
    if (df < 0.006 && df <= db) pf.push([i, jf]); else if (db < 0.006) pb.push([i, jb]); }
  // fold axis in UV: principal axis of the island through its centroid
  const n = o.UV.length, c = o.UV.reduce((s, u) => [s[0] + u[0] / n, s[1] + u[1] / n], [0, 0]);
  let sxx = 0, syy = 0, sxy = 0; for (const u of o.UV) { const a = u[0] - c[0], b = u[1] - c[1]; sxx += a * a; syy += b * b; sxy += a * b; }
  const th = 0.5 * Math.atan2(2 * sxy, sxx - syy), ax = [Math.cos(th), Math.sin(th)], pe = [-ax[1], ax[0]];
  // which side of the axis the front seam is on
  const sideOf = (i) => Math.sign((o.UV[i][0] - c[0]) * pe[0] + (o.UV[i][1] - c[1]) * pe[1]);
  const fs_ = Math.sign(pf.reduce((s, [i]) => s + sideOf(i), 0));
  // folded coords (s along, w >= 0 across), in metres
  const fold = (u) => { const a = (u[0] - c[0]) * ax[0] + (u[1] - c[1]) * ax[1], b = ((u[0] - c[0]) * pe[0] + (u[1] - c[1]) * pe[1]) * fs_; return [a * K, Math.abs(b) * K, b >= 0 ? 1 : -1]; };
  const sx = S === 'sleeveL' ? 1 : -1, sSeam = pf.reduce((a, [i]) => a + fold(o.UV[i])[0], 0) / pf.length, cuffEnd = o.UV.reduce((m, u) => (Math.abs(fold(u)[0] - sSeam) > Math.abs(fold(m)[0] - sSeam) ? u : m), o.UV[0]);   // the sleeve must lie OUTSIDE the raglan seam
  // the seam line on the front piece (endpoints of the matched seam points); the sleeve's centroid must lie on the far
  // side of it from the body's centre
  const sp = pf.map(([, j]) => F.flat[j]), a0 = sp.reduce((m, p) => (p[1] > m[1] ? p : m)), a1 = sp.reduce((m, p) => (p[1] < m[1] ? p : m));
  const sideL = (p) => Math.sign((a1[0] - a0[0]) * (p[1] - a0[1]) - (a1[1] - a0[1]) * (p[0] - a0[0])), bodyS = sideL([0, 0.3]);
  const cU = [o.UV.reduce((s, u) => s + u[0], 0) / o.UV.length, o.UV.reduce((s, u) => s + u[1], 0) / o.UV.length];
  const fit = kabsch2(pf.map(([i]) => fold(o.UV[i])), pf.map(([, j]) => F.flat[j]), (f) => sideL(f(fold(cU))) === -bodyS && f(fold(cuffEnd))[0] * sx > 0.3);
  if (!fit.good) console.error('WARNING', S, 'no placement outside the raglan seam');
  if (process.env.DBG) for (const [i, j] of pf) console.error(S, 'pair', fold(o.UV[i]).map((x) => x.toFixed(3)).join(' '), '->', F.flat[j].map((x) => x.toFixed(3)).join(' '), 'fit', fit.f(fold(o.UV[i])).map((x) => x.toFixed(3)).join(' '));
  const fitB = kabsch2(pb.map(([i]) => fold(o.UV[i])), pb.map(([, j]) => B.flat[j]));
  // residual of the back seam under the FRONT fit (the faces must coincide: one transform for both halves)
  let eb = 0; for (const [i, j] of pb) { const q = fit.f(fold(o.UV[i])); eb += (q[0] - B.flat[j][0]) ** 2 + (q[1] - B.flat[j][1]) ** 2; }
  // droop: turned DROOP deg further down about the top (neck end) of the raglan seam, as a raglan sweatshirt lies flat
  // (the rigid seam fit leaves the sleeves near horizontal and a see-through gap at the armpit)
  const DROOP = Number(process.env.DROOP ?? 12) * Math.PI / 180 * (S === 'sleeveL' ? -1 : 1), pv = a0, cD = Math.cos(DROOP), sD = Math.sin(DROOP);
  const rot = (q) => [pv[0] + cD * (q[0] - pv[0]) - sD * (q[1] - pv[1]), pv[1] + sD * (q[0] - pv[0]) + cD * (q[1] - pv[1])];
  o.flat = o.UV.map((u) => rot(fit.f(fold(u)))); o.side = o.UV.map((u) => fold(u)[2]);
  o.axisDeg = (() => { const a = rot(fit.f([sSeam, 0])), b = rot(fit.f([fold(cuffEnd)[0], 0])); return Math.atan2(b[1] - a[1], Math.abs(b[0] - a[0])) * 180 / Math.PI; })();
  o.w = o.UV.map((u) => fold(u)[1]); o.wmax = Math.max(...o.w);
  o.pf = pf; o.pb = pb;
  report[S] = { seamPairsFront: pf.length, seamPairsBack: pb.length, fitErrFront: +fit.err.toFixed(4), fitErrBack: +fitB.err.toFixed(4),
    backUnderFrontFit: +Math.sqrt(eb / Math.max(1, pb.length)).toFixed(4), angleDeg: +(fit.th * 180 / Math.PI).toFixed(1), axisDeg: +o.axisDeg.toFixed(1), widthFlat: +o.wmax.toFixed(3) }; }
// ---- close the raglan seams: the body pieces' raglan edges are pulled onto the placed sleeves' (the back raglan curve
// differs from the front one the sleeve was fitted to: a wedge-shaped gap up to 3 cm at the back neck otherwise); the pull
// falls off over ~4 cm into the body piece
for (const [body, key] of [[F, 'pf'], [B, 'pb']]) { const pins = [];
  for (const S of ['sleeveL', 'sleeveR']) { const o = P[S + ':out']; for (const [i, j] of o[key]) pins.push([body.flat[j].slice(), [o.flat[i][0] - body.flat[j][0], o.flat[i][1] - body.flat[j][1]]]); }
  const disp = body.flat.map((p) => { let ws = 0, dx = 0, dy = 0; for (const [q, d] of pins) { const w = Math.exp(-(((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2) / 0.02 ** 2)); ws += w; dx += w * d[0]; dy += w * d[1]; }
    return ws > 1e-9 ? [dx / ws * Math.min(1, ws), dy / ws * Math.min(1, ws)] : [0, 0]; });
  body.flat.forEach((p, i) => { p[0] += disp[i][0]; p[1] += disp[i][1]; });
  report['seamClose_' + body.piece] = +Math.max(...disp.map((d) => Math.hypot(...d))).toFixed(4); }
// ---- z with the fold taper: fold vertices = body side seams (front/back coincide worn) and sleeve over/underarm lines
const MAIN = ['front:out', 'back:out', 'sleeveL:out', 'sleeveR:out'].map((k) => P[k]);
const foldPts = [];
for (const [o, other] of [[F, B], [B, F]]) { const ob = [...boundary(other)]; for (const i of boundary(o)) { const [, d] = nearestIn(other, o.V[i], ob); if (d < 0.006 && Math.abs(o.flat[i][0]) > 0.2) foldPts.push(o.flat[i]); } }
for (const S of ['sleeveL', 'sleeveR']) { const o = P[S + ':out']; o.flat.forEach((p, i) => { if (o.w[i] < 0.004 || o.w[i] > o.wmax - 0.004) foldPts.push(p); }); }
// spatial hash for the fold points
const hash = new Map(), hk = (x, y) => Math.floor(x / 0.02) + ',' + Math.floor(y / 0.02);
for (const p of foldPts) { const k = hk(p[0], p[1]); if (!hash.has(k)) hash.set(k, []); hash.get(k).push(p); }
const dFold = (p) => { let bd = 1; const i0 = Math.floor(p[0] / 0.02), j0 = Math.floor(p[1] / 0.02);
  for (let i = i0 - 1; i <= i0 + 1; i++) for (let j = j0 - 1; j <= j0 + 1; j++) for (const q of hash.get(i + ',' + j) || []) bd = Math.min(bd, Math.hypot(p[0] - q[0], p[1] - q[1])); return bd; };
const sstep = (x) => (x <= 0 ? 0 : x >= 1 ? 1 : x * x * (3 - 2 * x));
for (const o of MAIN) { const extra = o.piece.startsWith('sleeve') ? 0.0008 : 0;   // sleeves a hair outside the body where the raglan seam overlaps
  o.flat3 = o.flat.map((p, i) => [p[0], p[1], o.side[i] * (H2 + extra) * (0.15 + 0.85 * sstep(dFold(p) / TAPER))]); }
// inner layers of the body pieces and sleeves: the outer surface 2.5 mm in (toward the sheet's middle), flipped
// ---- trims: weighted local affine WORN -> FLAT3
function solve4(A, b) { // 4x4 Gaussian elimination
  const M = A.map((r, i) => [...r, b[i]]);
  for (let c = 0; c < 4; c++) { let p = c; for (let r = c + 1; r < 4; r++) if (Math.abs(M[r][c]) > Math.abs(M[p][c])) p = r; [M[c], M[p]] = [M[p], M[c]];
    const d = M[c][c] || 1e-12; for (let r = 0; r < 4; r++) if (r !== c) { const f = M[r][c] / d; for (let k = c; k < 5; k++) M[r][k] -= f * M[c][k]; } }
  return M.map((r, i) => r[4] / (r[i] || 1e-12)); }
const mainIdx = MAIN.flatMap((o) => o.V.map((v, i) => [o, i]));
// each trim is fitted to the pieces it is sewn to (worn, the cuffs hang beside the waistband: never fit across)
const PARENTS = { band: ['front', 'back'], cuffL: ['sleeveL'], cuffR: ['sleeveR'], collar: ['front', 'back', 'sleeveL', 'sleeveR'] };
function trimMap(p, trim, R = 0.04) {
  let best = null, bd = 1e9; for (const [o, i] of mainIdx) { if (!PARENTS[trim].includes(o.piece)) continue; const d = d3(o.V[i], p); if (d < bd) { bd = d; best = [o, i]; } }
  const [o, i0] = best, s0 = o.side[i0], pts = [];
  o.V.forEach((v, i) => { if (o.side[i] !== s0) return; const d = d3(v, o.V[i0]); if (d < R) pts.push([i, Math.exp(-((d / (R / 2)) ** 2))]); });
  // rows: worn (x,y,z,1) -> flat3; augmented with +-1 cm along the worn normal -> +-1 cm along z * side
  const rows = []; for (const [i, w] of pts) { const v = o.V[i], n = o.N[i], f = o.flat3[i];
    rows.push([v, f, w]); for (const e of [0.01, -0.01]) rows.push([[v[0] + n[0] * e, v[1] + n[1] * e, v[2] + n[2] * e], [f[0], f[1], f[2] + s0 * e], w]); }
  const A = [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]], bs = [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]];
  for (const [v, f, w] of rows) { const x = [v[0], v[1], v[2], 1]; for (let a = 0; a < 4; a++) { for (let b = 0; b < 4; b++) A[a][b] += w * x[a] * x[b]; for (let k = 0; k < 3; k++) bs[k][a] += w * x[a] * f[k]; } }
  for (let a = 0; a < 4; a++) A[a][a] += 1e-9;
  const co = bs.map((b) => solve4(A, b)); return co.map((c) => c[0] * p[0] + c[1] * p[1] + c[2] * p[2] + c[3]); }
for (const [k, o] of Object.entries(P)) { if (MAIN.includes(o)) continue; o.flat3 = o.V.map((v) => trimMap(v, o.piece));
  // where each vertex's visible side faces, flat: the fit applied to a point 4 mm along its (worn) visible-side normal
  o.nflat = o.V.map((v, i) => { const q = trimMap([v[0] + o.N[i][0] * 0.004, v[1] + o.N[i][1] * 0.004, v[2] + o.N[i][2] * 0.004], o.piece); return [0, 1, 2].map((j) => q[j] - o.flat3[i][j]); }); }
for (const o of MAIN) o.nflat = o.side.map((sd) => [0, 0, sd]);
// the waistband's height from its own pattern (a clean rectangle; the local fit copies the worn band's gathers): V across
// the band, its top (the seam to the body) = the end nearer the worn body
for (const k of ['band:out', 'band:in']) { const o = P[k], vs = o.UV.map((u) => u[1]), v0 = Math.min(...vs), v1 = Math.max(...vs);
  let c = 0; o.V.forEach((p, i) => { c += (p[2] - 1.0) * (o.UV[i][1] - (v0 + v1) / 2); });
  o.flat3.forEach((p, i) => { const f = (o.UV[i][1] - v0) / (v1 - v0); p[1] = (c > 0 ? f : 1 - f) * BAND;
    // the face from the worn side (forward = -y): the fit can pick the wrong face near the side seams
    const side = o.V[i][1] < cy ? 1 : -1; p[2] = side * Math.max(Math.abs(p[2]), 0.3 * H2); }); }
// laid flat, the rib tubes (waistband, cuffs) lie on the sheet like the body (the local fit extrapolates their worn
// roundness into +-6-8 cm of z); the collar may stand a little
for (const o of Object.values(P)) { if (MAIN.includes(o)) continue; const cap = o.piece === 'collar' ? 0.018 : H2 + 0.002;
  o.flat3.forEach((p) => { if (Math.abs(p[2]) > cap) p[2] = Math.sign(p[2]) * cap; }); }
// ---- inner layers for the body pieces and sleeves (the outer surface pulled in 2.5 mm toward the sheet's middle)
for (const o of MAIN) { const inn = { piece: o.piece, layer: 'in', F: o.F.map(([a, b, c]) => [a, c, b]),
    flat3: o.flat3.map(([x, y, z], i) => [x, y, z - o.side[i] * Math.min(0.0025, Math.abs(z) * 0.5)]) };
  inn.nflat = o.side.map((sd) => [0, 0, -sd]); P[o.piece + ':in'] = inn; }
// every triangle wound so its normal (flat pose) points to the visible side: out of the garment for outer layers, into
// it for inner layers (the inner layers' normals were set toward the body above)
let flips = 0;
for (const o of Object.values(P)) o.F = o.F.map(([a, b, c]) => { const A = o.flat3[a], B = o.flat3[b], C = o.flat3[c];
  const n = crs(sub(B, A), sub(C, A)), m = [0, 1, 2].map((j) => o.nflat[a][j] + o.nflat[b][j] + o.nflat[c][j]);
  if (dot(n, m) < 0) { flips++; return [a, c, b]; } return [a, b, c]; });
report.windingFlips = flips;
// ---- output
for (const [k, o] of Object.entries(P)) {
  // triangle winding: outward-facing for 'out' layers, as seen in the flat pose (front face +z, back face -z)
  out[k] = { piece: o.piece, layer: o.layer, V: o.flat3.map((p) => p.map((x) => +x.toFixed(5))), F: o.F, UV: o.UV ? o.UV.map(([u, v]) => [+(u * K).toFixed(4), +(v * K).toFixed(4)]) : undefined }; }
const allF = Object.values(out).flatMap((o) => o.V);
report.bbox = [0, 1, 2].map((j) => [Math.min(...allF.map((v) => v[j])).toFixed(3), Math.max(...allF.map((v) => v[j])).toFixed(3)]);
// neckline: front piece's top-centre and back piece's, collar inner edge
const topAt = (o, x0) => Math.max(...o.flat.filter((p) => Math.abs(p[0] - x0) < 0.01).map((p) => p[1]));
const lowAt = (o, x0) => { const c = o.flat.filter((p) => Math.abs(p[0] - x0) < 0.008); return Math.min(...c.filter((p) => p[1] > 0.4).map((p) => p[1])); };
report.frontNeckCentreY = +topAt(F, 0).toFixed(3); report.backNeckCentreY = +topAt(B, 0).toFixed(3);
report.frontTopAtX = [0.05, 0.08, 0.1, 0.12, 0.15, 0.2, 0.25, 0.28].map((x) => [x, +topAt(F, x).toFixed(3), +topAt(B, x).toFixed(3)]);
fs.writeFileSync(DST, JSON.stringify({ about: 'crewneck_flatten.mjs: the benski77 crewneck laid flat in sweatshirt_sim.js pattern coords (m); z = face offset', report, pieces: out }));
console.log(JSON.stringify(report, null, 1));
if (SVG) { const W = 1.9, H = 1.0; let s = `<svg xmlns="http://www.w3.org/2000/svg" width="1900" height="1000" viewBox="${-W / 2} ${-0.95} ${W} ${H}"><rect x="${-W / 2}" y="-0.95" width="${W}" height="${H}" fill="white"/>`;
  const colr = { front: '#d22', back: '#22d', sleeveL: '#2a2', sleeveR: '#a2a', collar: '#f80', cuffL: '#088', cuffR: '#088', band: '#666' };
  for (const o of Object.values(out)) { if (o.layer !== 'out') continue; for (const [a, b, c] of o.F) { const p = [a, b, c].map((i) => o.V[i]); const zf = p[0][2] >= 0;
      s += `<polygon points="${p.map((q) => q[0].toFixed(4) + ',' + (-q[1]).toFixed(4)).join(' ')}" fill="${colr[o.piece]}" fill-opacity="${zf ? 0.25 : 0.08}" stroke="none"/>`; } }
  s += `<rect x="-0.29" y="-0.69" width="0.58" height="0.69" fill="none" stroke="black" stroke-width="0.002"/>`;
  fs.writeFileSync(SVG, s + '</svg>'); }
