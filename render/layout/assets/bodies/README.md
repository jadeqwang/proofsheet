# Rigged body meshes (--body mesh)

Rigged human bodies used by `layout/engine/humanMesh.js` when the layout renders with `--body mesh` (the default).
`--body mannequin` renders the older ball-and-slab mannequins instead.

## Source and licence

- MakeHuman base mesh, targets, eyes, eyebrows, hair proxies and clothes from the **MakeHuman system assets** pack (CC0),
  via **MPFB2 2.0.18** (MakeHuman for Blender, extensions.blender.org) in **Blender 4.5.17 LTS**. Both installed outside
  the repo; the asset pack is unpacked in MPFB's user data folder. See `../CREDITS.md`.
- No network access during the build; no paid service.

## Rebuild

```sh
blender -b --offline-mode --python layout/assets/bodies/make_bodies.py                          # all bodies
blender -b --offline-mode --python layout/assets/bodies/make_bodies.py -- f_adult_b m_adult_a  # some
blender -b --offline-mode --python layout/assets/bodies/make_bodies_pg23.py                     # f_child_4b, m_child_7, m_senior_a
```

About 25 s a body. Writes `<id>.glb` and `meta.json` / `meta_pg23.json` (per body: measured height, rest bones in
Blender z-up, eye and mouth landmarks, hair styles, MPFB macros).

## Settings (bodies.json)

Per body: sex, age (MakeHuman age macro: 1 yr = 0, 11 = 0.1875, 25 = 0.5, 90 = 1), exact height (the rig and meshes are
scaled so sole-to-crown is the cast height, soles at y = 0), weight and muscle macros (0.5 = average), race-macro blend,
face, hair styles, optional extra MakeHuman targets.

Ids are role-neutral: `<sex>_<agegroup>_<letter or age>`.

| ids | sex | age | h (m) | face |
|---|---|---|---|---|
| f_toddler_a | f | 1.7 | 0.82 | blank |
| f_child_3, f_child_4h, f_child_5, f_child_7, f_child_10 | f | 3, 4.5, 5, 7, 10 | 0.95 - 1.38 | drawn |
| f_child_4a (skirt), f_child_4b (skirt), f_child_6 | f | 4, 4, 6 | 1.02, 1.09, 1.15 | blank, drawn, drawn |
| m_child_7, m_child_8 | m | 6.75, 8 | 1.32, 1.28 | drawn |
| f_adult_a .. f_adult_d | f | 19 - 40 | 1.60 - 1.65 | drawn (f_adult_d: perm) |
| f_adult_e, f_adult_f | f | 38, 40 | 1.58, 1.65 | blank |
| f_adult_g .. f_adult_j | f | 38 - 56 | 1.57 - 1.66 | drawn |
| f_senior_a, f_senior_b, f_senior_c | f | 68, 66, 71 | 1.51, 1.58, 1.50 | blank, drawn, drawn |
| m_adult_a | m | 37 | 1.72 | drawn |
| m_adult_b, m_adult_c | m | 19, 27 | 1.78 | **none** (hair `fl`) |
| m_adult_d, m_adult_e, m_adult_f, m_adult_g | m | 27 - 40 | 1.70 - 1.85 | blank (m_adult_d: `shag`, m_adult_e: `crew`) |
| m_adult_h, m_adult_i | m | 50, 40 | 1.76, 1.72 | drawn |
| m_senior_a, m_senior_b, m_senior_c | m | 67, 74, 73 | 1.72, 1.70, 1.66 | drawn |
| adult_f (skirt), adult_m | f / m | 32, 35 | 1.64, 1.76 | blank: the fallback for any cast key without a body |

Faces: `drawn` = MakeHuman eyes (eyeballs on their own bones `eye_l` / `eye_r`, aimed by `engine/gaze.js`) and eyebrows;
`blank` = eyes and mouth smoothed over; `none` = eyes, nose tip and mouth cut, the whole front of the face faired.
All bodies: the nipples are pressed flat (clothes cover the chest; the region colours are painted on the body).

Garments (MakeHuman CC0 clothes, fitted and rigged to each body by MPFB): `garment_long` (male_casualsuit02: a crew-neck
long-sleeved top and jeans), `garment_short` (female_casualsuit01 / male_casualsuit04: a tee and jeans), `garment_skirt`
(the lower half of female_elegantsuit01). Each is two pieces (top, trousers); the engine trims them to the costume
(sleeve length, trouser length, dress) along exact region borders, colours them and hides the body under them.

Hair (`hairBuild` in bodies.json; `build_hair` in the script) is grown from the body's own scalp where no MakeHuman hair fits:
- `fl` (stepped layered cut): a long top layer with a centre part over an even short buzz (`hair_fl__buzz`), a visible
  step from the fringe tip back above the ear and round the back, finger-combed pieces and uneven point-cut ends.
- `shag`: MakeHuman bob01 re-cut into a choppy point-cut chin-length shag (curtain fringe, shorter top layer, crown volume).
- `crew`: one shell, 4 mm on the sides and back growing to 15 mm on top.
- `kidbob` + `__fringe`: MakeHuman long01 cut to length (chin / shoulders / shoulder blades / mid-back) and a light
  parted fringe well above the brows; the engine adds a small half-ponytail.
- `bun`: close pulled-back hair over the scalp (`cap`) and the bun itself as `hair_bun__knot`, rigid with the head.
- `perm`: a jaw-length side-parted perm (inflated head shell, convex hull, face cut out, voxel-remeshed, curl lumps).

Rig: MPFB `game_engine` skeleton (pelvis, spine_01-03, neck_01, head, clavicles, arms, hands with three bones per finger
and thumb, legs, feet, balls) plus `eye_l` / `eye_r`. GLB: positions, normals, 4 joint influences, no materials, no UVs.
Mesh nodes: `body`, `eyes`, `brows`, `garment_*`, `hair_<style>` and its `hair_<style>__<piece>` pieces.

Any cast entry may name its body with `body: '<id>'`; a cast key equal to a body id uses that body (engine/humanMesh.js
bodyFor). bodytest only: a figure spec's `debugBody: 'nude' | 'garment'` renders the body alone / the garments alone.
