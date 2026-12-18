// THE SHARED CAST TABLE (example). Every recurring figure is defined ONCE here, with one height and one key; sets import
// this file instead of registering their own figures. The format is documented in layout/CAST.md.
// Set-specific extras stay in their set's build.js / shots.js and are added with addCast() below.
//
// Cast keys that equal a body id in assets/bodies/bodies.json (f_child_7, f_adult_b, m_adult_a, ...) render with that
// rigged body (engine/humanMesh.js bodyFor); any other key can name one with `body: '<id>'`, else adult_f / adult_m by sex.
// The engine's own entries (engine/mannequin.js CAST: f_adult_d, f_child_5, f_adult_c, f_child_4a) are part of the table and
// are NOT redefined here. A per-shot costume change that does not deserve a key goes through the figure spec:
//   figs: { f_child_7: { ..., costume: { sock: 0xe6b996, sleeves: 'short' } } }      (engine/mannequin.js, spec.costume)
import { CAST, PROP } from '../engine/mannequin.js';

// child proportions (fractions of height), following the engine's child5 / child4 entries
export const CHILD_PROP = {
  child3: { hip: 0.43, sh: 0.76, head: 0.198, shW: 0.112, hipW: 0.052, ua: 0.166, fa: 0.134, hand: 0.112, foot: 0.155, wk: 0.82, chestW: 0.195, chestD: 0.15 },
  child7: { hip: 0.48, sh: 0.795, head: 0.158, shW: 0.114, hipW: 0.053, ua: 0.176, fa: 0.142, hand: 0.107, foot: 0.155, wk: 0.78, chestW: 0.185, chestD: 0.13 },
  child10: { hip: 0.50, sh: 0.80, head: 0.152, shW: 0.112, hipW: 0.054, ua: 0.18, fa: 0.142, hand: 0.106, foot: 0.152, wk: 0.76, chestW: 0.19, chestD: 0.13 },
};
Object.assign(PROP, CHILD_PROP);

// Hand and foot size as absolute lengths (metres): the engine's adult proportions with only hand / foot changed, so a
// figure can have larger or smaller hands than typical for its height (hand = wrist crease to fingertip; foot = heel to toe).
const HAND = 0.187, FOOT = 0.251;
const adultWith = (h) => ({ ...PROP.adult, hand: HAND / h, foot: FOOT / h });
PROP.adultH163 = adultWith(1.63); PROP.adultH165 = adultWith(1.65); PROP.adultH178 = adultWith(1.78);

// Example per-character settings on the engine's own entries: hair style, one canonical glasses frame
// (engine/glasses.js FRAMES) and one canonical brow (engine/brows.js BROWS) per wearer.
CAST.f_adult_d.hairStyle = 'perm';
CAST.f_adult_d.glasses = 'f_adult_d';
CAST.f_adult_c.glasses = 'f_adult_b';
CAST.f_adult_d.brows = 'f_adult_d'; CAST.f_adult_c.brows = 'f_adult_b';

const DARK_HAIR = 0x2b2420;      // a deep, neutral dark brown
const SLACKS = 0x1c1c1e;         // black trousers, lifted off pure black so folds read in the lit / form passes
export const LIGHT_BROWN_HAIR = 0x9a6840;
const KID = { skin: 0xe6b996, hair: 0x14110f, legs: 0x4b5a7a, hairStyle: 'bob' };

export const SHARED_CAST = {
  // ---- children
  f_child_3: { name: 'girl, 3', h: 0.95, kind: 'child3', ...KID, top: 0xe3a090, legs: 0x5a6a8a, sleeves: 'long' },
  f_child_7: { name: 'girl, 7', h: 1.22, kind: 'child7', ...KID, top: 0xb8c4d8, sleeves: 'long' },
  f_child_10: { name: 'girl, 10', h: 1.38, kind: 'child10', ...KID, top: 0xf1efe8, band: 0xe8792c, sleeves: 'pushed' },
  // ---- adults
  f_adult_a: { name: 'woman, 1.63 m', h: 1.63, kind: 'adultH163', skin: 0xe3b692, hair: 0x0e0d0f, top: 0x8a94a8, legs: 0x2c3140, hairStyle: 'long', sleeves: 'long', glasses: 'f_adult_a', brows: 'f_adult_a' },
  f_adult_b: { name: 'woman, 1.65 m', h: 1.65, kind: 'adultH165', skin: 0xe3b692, hair: 0x0e0d0f, top: 0xd9543a, legs: 0x2c3140, hairStyle: 'long', sleeves: 'short', glasses: 'f_adult_b', brows: 'f_adult_b' },
  m_adult_a: { name: 'man, 1.72 m', h: 1.72, kind: 'adult', skin: 0xd2a07a, hair: 0x15110f, top: 0xc8ccd0, legs: 0x3a3e48, hairStyle: 'short', sleeves: 'long', glasses: 'aviator', brows: 'm_adult_a' },
  // m_adult_b / m_adult_c: bodies built with no face (bodies.json face 'none'), for figures only ever seen from behind
  m_adult_b: { name: 'man, 1.78 m (no face, slim)', h: 1.78, kind: 'adultH178', skin: 0xd9ab88, hair: DARK_HAIR, top: 0x5a6a58, legs: SLACKS, hairStyle: 'short', sleeves: 'long', footSettle: -0.010 },
  m_adult_c: { name: 'man, 1.78 m (no face)', h: 1.78, kind: 'adultH178', skin: 0xd9ab88, hair: DARK_HAIR, top: 0x4a5a6a, legs: SLACKS, hairStyle: 'short', sleeves: 'long', footSettle: -0.010 },
  m_adult_d: { name: 'man, 1.85 m (face undrawn)', h: 1.85, kind: 'adult', sex: 'm', body: 'm_adult_d', skin: 0xd9b499, hair: LIGHT_BROWN_HAIR, top: 0x9a7a52, legs: 0x3a3e48, hairStyle: 'shag', sleeves: 'pushed', guest: true },
};
Object.assign(CAST, SHARED_CAST);          // authoritative: overwrites anything registered under these keys

// set-local extras: additive only, and never over a shared key
export function addCast(cast, prop = {}) {
  for (const [k, v] of Object.entries(prop)) if (!PROP[k]) PROP[k] = v;
  for (const [k, v] of Object.entries(cast)) { if (SHARED_CAST[k] || ['f_adult_d', 'f_child_5', 'f_adult_c', 'f_child_4a'].includes(k)) throw new Error(`cast key "${k}" belongs to the shared table (sets/_cast.js)`); if (!CAST[k]) CAST[k] = v; }
}
export { CAST, PROP };
