# Cast format

A **cast entry** describes one figure the layout engine can place in a shot: its height, proportions, costume colours,
hair and (optionally) glasses, brows and rigged body. Entries live in three places:

- `engine/mannequin.js` `CAST`: the engine's built-in entries (`f_adult_d`, `f_child_5`, `f_adult_c`, `f_child_4a`).
- `sets/_cast.js` `SHARED_CAST`: figures shared by every set (an example table ships with the toolkit).
- a set's own `build.js` / `shots.js`: set-local extras, added with `addCast({...})` (additive only; a shared key throws).

A shot places figures by key: `figs: { f_adult_b: { at: [0, 0], legs: 'stand', yaw: 0, L: 'side', R: 'side' } }`, and
targets name points on them: `'f_adult_b:chest'`, `'f_child_7:head'`.

## Fields

| field | meaning |
|---|---|
| `name` | label shown in label mode and in the sidecar |
| `h` | standing height, metres (sole to crown) |
| `kind` | proportion set in `PROP` (`adult`, `child3`, `child4`, `child5`, `child7`, `child10`, or your own, e.g. `adultH165`) |
| `sex` | `'f'` / `'m'`: picks `adult_f` / `adult_m` when no body is named |
| `body` | rigged body id from `assets/bodies/bodies.json`; a key that already equals a body id needs no `body` |
| `skin`, `hair`, `top`, `legs`, `sock`, `apron`, `band` | colours (hex) for the flat / form / costume passes |
| `hairStyle` | `bob`, `long`, `short`, `bun`, `perm`, `pigtails`, `shag`, `crew`, `kidbob`, `fl` (stepped layered cut) |
| `sleeves` | `long`, `short`, `pushed` |
| `dress`, `tights` | dress costume (bare legs unless `tights`) |
| `glasses`, `brows` | a frame key in `engine/glasses.js` `FRAMES` / a brow key in `engine/brows.js` `BROWS` |
| `footSettle` | metres to sink the feet (mesh shoe / sole fit) |
| `undrawn`, `guest` | face left featureless; background figure |

Per-shot costume changes go through the figure spec: `figs: { f_child_7: { ..., costume: { sleeves: 'short' } } }`.

## Example entries

```js
export const SHARED_CAST = {
  f_child_7: { name: 'girl, 7', h: 1.22, kind: 'child7', skin: 0xe6b996, hair: 0x14110f, top: 0xb8c4d8, legs: 0x4b5a7a, hairStyle: 'bob', sleeves: 'long' },
  f_adult_b: { name: 'woman, 1.65 m', h: 1.65, kind: 'adultH165', skin: 0xe3b692, hair: 0x0e0d0f, top: 0xd9543a, legs: 0x2c3140, hairStyle: 'long', sleeves: 'short', glasses: 'f_adult_b' },
  m_adult_a: { name: 'man, 1.72 m', h: 1.72, kind: 'adult', skin: 0xd2a07a, hair: 0x15110f, top: 0xc8ccd0, legs: 0x3a3e48, hairStyle: 'short', sleeves: 'long', glasses: 'aviator' },
};
// a set-local extra on an existing body
addCast({ shopper: { name: 'shopper', h: 1.70, kind: 'adult', body: 'm_adult_h', skin: 0xd9b499, top: 0x55606a, legs: 0x2c2c34, hairStyle: 'short', sleeves: 'long', guest: true } });
```

## Bodies

Body ids are role-neutral: `<sex>_<agegroup>_<letter or age>` (`f_child_7`, `f_adult_b`, `m_senior_a`, `f_toddler_a`), plus
the generic fallbacks `adult_f` / `adult_m`. See `assets/bodies/README.md` and `assets/bodies/bodies.json` for each
body's height, age and build. `m_adult_b` / `m_adult_c` are built with no face (`face: 'none'`) for figures seen only
from behind; bodies with `face: 'blank'` have no marks inside the face; `drawn` bodies have eyes aimed by `engine/gaze.js`.
