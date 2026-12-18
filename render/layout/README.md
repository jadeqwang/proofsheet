# layout/ — 3D blockouts for the room shots

Three.js sets with figures at true heights, one camera per shot, rendered headless to guide images for the
image model (Chrome + SwiftShader via playwright-core, PNG data URLs out of the page). No generation, no cost.

Sets live in `layout/sets/<set>/{build.js,shots.js}` (plus `layout.js`, the single source of truth for dimensions and
lights). The toolkit ships the generic test sets `mtest` and `bodytest`:

```sh
node layout/render.mjs --set mtest --modes line,flat
node layout/render.mjs --set bodytest --modes form
```

Replace `mtest` / `bodytest` with your own set name in every command below.

Output: `media/layout/<set>/<SHOT>_{line,flat,depth,label,lit}.png` (1920x1080) + `media/layout/<set>/<SHOT>.json`
(sidecar), contact sheets `media/layout/_sheets/<set>.jpg`.

## Defaults (2026-11-26): mesh bodies + gaze ON

Every render now uses the rigged human meshes (`engine/humanMesh.js`, section "Rigged human meshes" below) and the
gaze / natural-wrist / hold pass (section "Gaze, natural wrists, held objects"); sidecars always carry `gaze`, `holds`,
`wrists`. The old paths stay reachable:

```sh
node layout/render.mjs --set mySet                          # mesh bodies + gaze (default)
node layout/render.mjs --set mySet --body mannequin         # or PROOF_BODY=mannequin: the old mannequins
node layout/render.mjs --set mySet --nogaze                 # or --gaze 0 / PROOF_GAZE=0: fixed dot eyes, no gaze/holds keys
PROOF_BODY=mannequin PROOF_GAZE=0 node layout/render.mjs ...   # exactly the pre-2026-11-26 renders
```

The page itself (`index.html?set=...`) follows the same defaults: `&body=mannequin`, `&gaze=0` turn them off.
`--gaze` / `--body mesh` / `PROOF_GAZE=1` / `PROOF_BODY=mesh` are still accepted (now no-ops).

## Render

```sh
node layout/render.mjs --set mySet                       # every shot, every mode, + sidecars
node layout/render.mjs --set mySet --shots S1,S2         # some shots
node layout/render.mjs --set mySet --shots S1 --modes line,label --nojson
sh layout/sheets.sh                                        # contact sheets from the label renders
REV=/tmp/x sh layout/review.sh mySet S1                  # 2x2 downscaled review sheet (label/line/flat/lit)
```

Needs: Three r170 at `/home/jade/Documents/merge-me-back-to-main/engine/node_modules/three` (override `THREE_DIR`),
playwright-core from moongazing (override `PLAYWRIGHT_CORE`), Chrome at `/opt/google/chrome/chrome` (`CHROME`),
ImageMagick for the sheets. A shot renders in about 0.3 s per mode.

Modes: `line` clean black lines (object ids + normal/depth discontinuities, hidden lines removed; designated cast
shadows on the page outlined and pale-filled) — the one to give the image model; `flat` greys with the shot's lights
as white lights and their shadows; `depth` linear, near white; `label` flat + names, the dashed blue 4:5 safe area,
the computed hand-shadow polygons (purple, dashed) and a header; `lit` mood preview (coloured lights, shadows, glow).

### Colour guide: `colour` (2026-11-29, opt-in, every set)

`node layout/render.mjs --set <set> --shots <ids> --modes colour --nojson`. Flat albedo: every surface in the colour and
texture the `lit` pass gives it (`look.col`, fixed art, skin, costume, projected paint), under one fixed neutral light
(white ambient 0.80 + a 0.22 headlight just above-right of the camera, no shadows), whatever the shot's own light is.
So a night shot and a day shot of one room show the same wall, wood and appliance colours. Why: `form` tints by object
class (walls grey, oak beige) and `lit` is near-black at night, so material colours reached the painter only as prompt
words and every take re-interpreted them (coherence diagnosis). Pass it with `contour`: contour fixes
the frame and outlines, colour fixes what colour each thing is; the light still comes from `light` / the prompt.
- Not drawn: light volumes and helper anchors (labels matching shaft / beam / cone / haze / "(anchor)", or
  `look.noColour: true`). Light sources show in their own colour, unbloomed. Glass as in `lit`.
- Background default `built.colourBg ?? 0xcfd4d8`. Engine: `engine/render.js` pass `colour`, `COLOUR_AMB` / `COLOUR_KEY`.
- A colour guide is only as true as the set's `col` values: put the painted canon in the model first (e.g. a per-set
  costume table in `shots.js`). Faces are the generic body's: blank them (`tools/kf/faceless.py`) or say in the
  prompt that faces come from the face images.
- Snapshots: `tools/kf/kf.py` records each ref's sha256 in the take's sidecar and copies set renders to
  `<take dir>/_guides/<sha12>_<name>`, because `media/layout/<set>/` is overwritten by every re-render.

### Painter guides: `form`, `contour`, `light` (2026-11-25, opt-in)

The image models misread the dark guides (grey cast-shadow fills in `line` read as extra objects; `flat` / `lit` of
dusk, night and basement shots leave whole areas near-black). Three extra modes keep form and light apart. They are
never in the default `--modes`; render them with `--modes form,contour,light --nojson`. The painter brief
(`docs/KEYFRAME_BRIEF.md` "The guides") passes these three instead of line + flat.

- `contour` = `line` without any shadow fill or terminator (no shadow-light pass): silhouettes, creases and object
  boundaries only, black on white. Mirrors as in `line`.
- `form` = evenly lit clay, no cast shadows, no set lights: per-pixel shade from the normal (soft key from above-left
  of the camera + hemisphere sky/ground), range-checked screen-space occlusion from the depth buffer (contact
  darkening, no halos past big depth jumps), contour lines in dark grey on top. Class tints (codes, not colours):
  people near-white clay with mid-grey hair caps (`look.grey <= 0.15` on a figure), furniture beige, small props
  pale blue-grey, the room shell grey; class = the world size of the mesh's label group (largest side > 2.6 m or
  diagonal > 3.4 m = room; > 0.45 m = furniture; else prop); each label gets a small value offset so neighbours
  separate, dark materials sit a little darker. Glass-look meshes are drawn as pale translucent cyan unless their
  label says beam / shaft / volume / sunlight / steam / blade / cone / light. Emitters near-white.
- `light` = the shot's real lights only: the `flat` rig minus ambient / hemisphere lights and minus shadowless
  directional fills, on white Lambert (half-float target), banded into lit (white, irradiance > `hi` 0.42),
  weak light (0.76, > `lo` 0.05) and shade (0.5), with wide smoothsteps so falloff reads as a ramp and shadow edges
  stay crisp; the form and contours faintly underneath (+-22 %). Per-set override: `built.lightGuide = { lo, hi }`.
  Emitters white. Its darkness is NOT the mood: the prompt words carry that.

Code: `engine/render.js` `_guide()`, `_formMat()`, `_classify()`, `guideMat` (composite shader).

#### Solo-lit hands, side key (2026-11-28, opt-in)

`soloLight` on a figure spec (engine/humanMesh.js) lights one hand on its own in the guides: no cast shadows on it, only
its own fingers occlude it in form. The array form `soloLight: ['R']` keys it from overhead (world up), which leaves a
palm-up hand nearly flat. The object form keys it from one SIDE of the hand, so each finger gets a lit and a shaded side
and the palm reads as a soft cup:

```js
soloLight: { hands: ['R'], side: 'thumb', lift: 40, fwd: -20, fill: 0.4 }
```

- `side`: `'thumb'` (default) or `'little'`, computed from the POSED hand bones (index_01 -> pinky_01 across the
  knuckles, perpendicular to wrist -> middle_01), so it is right for either hand; or a world vector `[x, y, z]`.
- `lift`: degrees up toward the palm normal (default 35); `fwd`: degrees toward the fingertips (negative = from the
  wrist; default 0); `fill`: shaded-side / lit-side brightness (default 0.4).
- form: `_formMat` define `SOLOKEY` (wrapped key, rim darkening). light: the hand's pixels (feat alpha 0.70) take
  their tone from that form shading (weak light to sun-white), so the grazing-sun blobs never appear and no post step
  is needed. lit / flat are unchanged (receiveShadow off, as the array form).
- Sets that use the array form render exactly as before.

### Opt-in clothed torso: `torso: 'real'` (2026-11-26)

A figure spec may carry `torso: 'real', sex: 'f' | 'm'` (engine/mannequin.js, geometry in `engine/torso.js`). The
torso is then a clothed body instead of the swept capsule: separate front and back depths per height, a waist, hips
(wider for 'f', with a slightly larger pelvis), a bust under a sweater with the cloth tenting below it ('f') or a flat
pectoral shelf and lats ('m'), shoulder blades and a spine groove; the surface runs a little past the shoulder line so
the shoulders slope. Same spine frame, arms, clavicles and armpit folds. Default off: figures without the flag build
exactly as before (checked pixel-identical).

Also opt-in: `fringe: 'none'` drops the fringe plank of 'bob' / 'long' hair for a thin hairline shell over the forehead
(the plank reads as a headset when the head is bowed). Default unchanged.

### Gaze, natural wrists, held objects (2026-11-26, opt-in: `--gaze` or `PROOF_GAZE=1`)

The mannequins had two fixed dots for eyes, so the guides never showed where a figure looks, which cost many
keyframe corrections. OFF by default: without the switch every render and sidecar is byte-identical to before
(checked on several sets, all seven modes).

```sh
node layout/render.mjs --set mySet --shots S1 --gaze --out /tmp/x     # --out <dir>: write to <dir>/<set>/
node layout/engine/holdcheck.mjs /tmp/x/mySet                                # Rapier hold check over the sidecars
```

- **Eyes** (`engine/figure2.js` `buildFace`, the aim maths in `engine/gaze.js`). The head still takes only part of a
  look (`pitchK`, the 80 deg yaw clamp). The eyes take the rest: each eye aims at `P.lookAt` from its own centre,
  clamped to 35 deg yaw and 30 deg pitch of travel, with the upper lid following the eye pitch, so a figure looking
  down reads from above. They show in every mode: in `line` / `contour` the iris and pupil are drawn as circles; in
  form / flat / lit the white is light and the iris dark (`look.formTint` / `look.flatCol`). Who gets drawn eyes:
  `faceKind(who)`. That is `drawn` for the cast ids that have a face (see CAST.md). It is `blank` for everyone else: the face stays
  paper, with a brow ridge that drops with the gaze and a nose wedge aimed along the gaze (a CylinderGeometry, so the
  sets' `undraw()` keeps it). It is `none` for the faceless male bodies: no eyes, ever.
- **Label mode**: a dotted line from between the eyes to the look target, tagged `looks at: <target>`, magenta when
  the eyes cannot reach it or a pointing check fails. When there is no target it shows a short ray and `no look target`.
- **Sidecar** `gaze.<who>` holds: `look_target {name, world}`, `head_deg` (head vs chest), `eye_deg` (eyes vs head,
  wanted vs clamped), `gaze_error_deg`, `beyond_eye_range`, `points[]` (arms with `hand: 'point'`: target and
  `look_off_deg`), `reaches[]`, `eyes_px`, `target_px`. Warnings are prefixed `gaze:`: beyond eye travel, points but
  has no look target, or looks more than 15 deg away from where it points (self-targets are skipped).
- **Natural wrists** (`engine/wrist.js`): for every arm, `wristAngles` gives flexion (+ toward the palm), radial
  deviation and forearm twist against the elbow plane. Ranges are flexion / extension 60, radial 20 / ulnar 30, and
  supination 85 / pronation 80. For grips (`hold`, or the shapes grip / pinch / cup) the elbow swivels first (+-45 deg,
  +-25 when the shot gives `elbow`). It only moves for a real gain, and never into akimbo or above the shoulder.
  - A cylinder held along `hold.axis` may be taken the other way round (thumb toward the other end) when that keeps
    the wrist natural. Example: a cylinder grip where the wrists went from about 150 deg extension to in range.
  - A hand holding its own prop, or a free hand (no `tip`), is then turned toward the forearm until it is in range.
    A grip on a set object keeps the grip and is reported instead.
  - Sidecar keys: `wrists.<who>.<L|R>` and the `wrist:` warnings.
  - New arm option (not gated): `elbowAt: point`, the elbow bends toward a point (the pole is solved from it).
- **Held objects** (`engine/grasp.js`, `engine/holdcheck.mjs`).
  - `GRASPS` is the template table: power, mugHandle, pinch, paperEdge, palmUnder, twoHandsBelow, twoHandsSides and
    shoulderSeams.
  - `graspArms(name, objFrame)` gives arm specs that hold the object (fingers round it, or the palm under its weight).
    `objectFromHand(name, solvedHand)` places a prop from the solved hand. Wired into the shots in the hold pass (below).
  - The sidecar key `holds` has one entry per gripping hand: the object (the engine's held cylinder, or the nearest
    small set object within 3 cm) as world hull points, plus the capsules of every hand on it. The capsules are new
    data from `engine/hand.js` (`capsules`, `joints` on `P.hands[n]`); the render is unchanged.
  - `holdcheck.mjs` runs Rapier (`@dimforge/rapier3d-compat`, installed OUTSIDE the repo in
    `/home/jade/Documents/layout-deps`, override `RAPIER_DIR`). Hands are fixed capsules and the object is a dynamic
    convex hull, with 1 s of gravity.
  - Its flags are `adjacent` (no contact within 2 mm at t = 0), `penetrates` (a finger more than 3 mm; palm / thenar
    10 mm), `sinks into <support>` (more than 3 mm) and `falls / slides` (more than 1 cm).
- **Hold pass (2026-11-26)**: the grasp templates are wired into the shots, and every hold is checked against its supports.
  - `engine/hand.js`: held cylinders are wrapped with the pads pressed `SQUEEZE` = 1.2 mm into the surface (grip force:
    the overlap is what lets friction hold an object in Rapier); each finger wraps a tapered cup at its own radius (the
    mannequin passes the radius where the fingers are, not the rim); the thumb's phalanges are kept outside the cylinder
    (they cut ~9 mm into every held cup). `hand: { shape: 'pinch', thumb: { gap } }` leaves `gap` metres between the
    thumb and index pads (paper, a clipboard), so a pinch closes on the sheet, not through it.
  - `engine/grasp.js`: `graspArms` tags each arm with `grasp: <template>` and `object: <label>`; `paperEdge` takes
    `thick`; new templates `restOn` (hand on an object that rests on furniture) and `tipOn` (a fingertip on a point:
    key taps). Any arm with `grasp` (and optionally `object`, a label substring) is checked.
  - `engine/main.js` `holdsFor`: object = the arm's `object`, else the engine's held cylinder, else the nearest small set
    object within 3 cm, else the nearest part of another figure (forearm grabs: checked as FIXED, contact and
    penetration only). Supports: every visible mesh within 1 cm of the object (tables, counters, laps, arms; not hands)
    goes to the sidecar as static triangles near the object. Give a multi-mesh object's parts one label, or they count
    as supports.
  - `engine/main.js` also: a group with `userData.holdWhole` (e.g. a vegetable made of several meshes) is hulled as one object; an arm's
    `object: 'figure:<who>[:<part>]'` targets a part of another figure (fixed), whose own hands are then not counted as
    support; triangles of a body within 25 mm of any hand are not supports (the mesh body's skin includes the hands);
    an object gripped by another hand (a pencil) is not a support, one a hand only rests on (a desk) is.
  - `engine/hand.js` pinch: when the thumb cannot reach the index pad (it could not on the stock pinch: 5 mm apart on an
    adult, 1.5-2 mm on a child) the index curls until it can; the shadow-play `ring` is left as staged.
  - `engine/holdcheck.mjs`: hands are chains of balls (Rapier's capsule-vs-convex distance is off by up to 12 mm next to
    thin objects); contact and penetration are measured on the object's own convex hull planes (three's ConvexHull):
    Rapier's polyhedron distances were off by up to 2.5 mm on a capped cylinder; sheets (half-thickness < 0.5 mm) are
    measured against their plane and outline; supports are per-triangle 6 mm prisms extruded away from the object's
    nearest point (thin objects tunnel through a bare trimesh). `clamped`: an object pressed >= 0.2 mm from opposite
    faces (a pinched sheet or pencil) is held by friction and skips the drop test, since Rapier cannot hold a mm-scale
    squeeze (an ideal 8 x 8 x 1 mm slab squeezed 1.4 mm falls 3 m). Audit: `work/hold_audit.md`.
- Also built and STOPPED (rigged human meshes will replace the mannequins), behind its own switch `--body2` /
  `PROOF_BODY2=1`: a real torso for every figure (`torso.js` rows 'f', 'm' and a new 'c' for children), a shoulder
  girdle (trapezius into an ellipsoid deltoid cap, the arm in the torso's line group, slimmer child arms), costume
  colours in form / flat with a colour wash in contour / light, figure-against-figure outlines, and body.js taking the
  mannequin's body. Sidecar `costume`, `colour_separation` and `figure_frame_fraction` come with `--gaze`.
- For a mesh adapter: `engine/gaze.js` (eyeAim / gazeSplit for eye bones, gazeReport, drawGazeOverlay),
  `engine/wrist.js`, `engine/grasp.js` and `engine/holdcheck.mjs` (`checkHold({ hull, capsules })`) work on solved
  points only. Audits: `work/gaze_audit.md` and `work/costume_audit.md`.

## Files

```
render.mjs serve.mjs index.html   CLI, static server, page
engine/core.js        mesh helpers; every mesh carries userData.look {grey, col, emit, only, hide, glass, label}
engine/mannequin.js   CAST (heights, colours), hand shapes (HANDS), leg presets, buildFigure()
engine/book.js        the storybook (21 x 28 cm closed): closed or open, anchors for hands, page corners
engine/stage.js       two-pass staging (hands reach book/other figures), placeBook, headAt, solveCamera (orbit + aim),
                      hideParts (POV inserts), analytic shadow projection onto the spread
engine/aim.js         target that puts a world point at a screen position (u, v)
engine/render.js      the five modes + the three painter guides (form, contour, light), mirror compositing
engine/main.js        page API: renderShot(id, mode), sidecar(id)
engine/gaze.js engine/wrist.js engine/grasp.js engine/holdcheck.mjs engine/figure2.js   opt-in gaze / wrists / holds (above)
sets/<set>/layout.js  SINGLE SOURCE OF TRUTH: every dimension in metres + the light list
sets/<set>/build.js   room geometry from layout.js, figures, props, light rig per mode, set-specific targets
sets/<set>/shots.js   the camera table
```

## Add or change a camera

Each entry in `sets/<set>/shots.js`:

```js
{ id: 'S1', lens: 40,                                   // mm on a 36 mm-wide frame (film convention)
  orbit: { at: { mid: ['f_adult_d:eyes', 'f_child_5:eyes'] }, az: 18, el: 3, dist: 1.6 },   // or pos: [x, y, z]
  aim: [{ mid: ['f_adult_d:eyes', 'f_child_5:eyes'] }, 0.5, 0.44],   // put that point at (u, v) of the frame; or target: [x,y,z]
  sync: 'lip', singers: ['f_adult_d'], focus: [...],         // faces checked for the 4:5 safe area and for occlusion
  figs: { f_adult_d: {...}, f_child_5: {...} }, book: {...}, light: {...}, shadow: {...}, hideParts: { f_adult_d: ['head'] },
  header: 'one line', intent: 'what the frame is for' }
```

- `orbit.az` is degrees around the vertical (0 = +z, 90 = +x); with `rel: '<who>'` it is measured from that figure's
  face direction, positive toward the figure's left. `el` is elevation, `dist` metres.
- Points: `[x,y,z]`, `'who:part'` (head, eyes, nose, mouth, chin, forehead, earL/R, handL/R, shoulderL/R, elbowL/R,
  kneeL/R, knees, lap, hip, waist, chest), `'book:anchor'` (G, GT, GB, Lmid, Rmid, LO, RO, LOT, LOB, ROT, ROB, LT, RT,
  cover, L, R, T, B), `{ mid: [a, b] }`.
- After a render, read the console: `! <shot>: <who>'s face is blocked by ...` / `... outside the 4:5 safe area`.
- POV inserts over the book: hide the reader's head (`hideParts`) and keep `el` >= 64 or her chest fills the frame.

## Add a pose

Figure spec (see the header of `engine/mannequin.js`): `at` (pelvis, [x, z] or [x, y, z]), `yaw` (0 faces +z),
`pitch` (90 = face down), `roll`, `legs` (`stand kneel cross long knees seat oneLegUp side kick straight`,
`legOpts.ankleL/R` overrides), `spine {bend, side, twist}`, `head {look, turn, nod, tilt, pitchK}`, `headAt` (slide the
figure so its head lands on a point), and per arm `L`/`R`:
`{ to: point (palm centre), off: [dx,dy,dz], hand: shape | { shape, curl, spread, thumb }, fingers: dir, palm: dir,
thumb: dir, elbow: dir, tip, hold }` or the shortcuts `'side' 'lap' 'kneeL' 'kneeR'`. Hand shapes and the hand API:
see "Hands" below (hand frame: x = thumb side, y = fingers, z = palm normal). Directions: world `[x,y,z]` or `up down fwd back left
right in out` (figure-relative) or `'to:<point>'`. Reusable poses live as small functions at the top of each
`shots.js` (a seated reader, kneeling, floor, prone, seat, drive and so on).

### Hands (articulated, 2026-11-25; `engine/hand.js`)

Every hand has five fingers with three phalanges each (MCP, PIP, DIP joints) and a thumb with CMC, MCP and IP joints.
The arm API is unchanged: `to` is still the palm centre, `palm` / `fingers` / `thumb` / `elbow` still orient the
hand and arm, and the anchors `handL/R` (palm centre), `wristL/R`, `elbowL/R`, `indexL/R` and `thumbL/R` (fingertip
centres) mean what they meant. New anchors: `middleL/R`, `ringL/R`, `littleL/R` (tips), `knuckleL/R` (middle MCP),
`forearmL/R`, `upperArmL/R`, `hipL/R`, `heelL/R`, `toeL/R`, `neck`, and `heldL/R` (centre of a held object).

A named shape (`hand: 'grip'`) is a table of joint angles in `HANDS`:

```js
grip: { curl: { index: [58, 88, 46], middle: [64, 92, 48], ring: [68, 94, 50], little: [72, 96, 50] },   // [MCP, PIP, DIP] deg, + toward the palm
        spread: 0,                                                    // deg the fingers fan apart (index toward the thumb)
        thumb: { opp: 0.8, mcp: 22, ip: 20, touch: 'index.mid' } }    // opposition 0..1, joint flexion, contact
```

Thumb: `opp` 0 = beside the index in the palm plane, 0.5 = half out in front (rest), 1 = in front of the palm facing
the finger pads; `sweep` / `abd` (deg) override the metacarpal direction that `opp` gives; `mcp`, `ip` flex it.
`touch: 'index'` solves the thumb so its pad meets the index pad (pinch, ring); `touch: 'middle.mid'` lays it on the
back of that curled phalanx (fist, point, two; grip uses `'index.mid'`).
Shapes: `flat relax palmUp cup grip pinch point fist ring switch monkeyHead monkeyPaw two thumbsUp`.

Per-shot override, any arm: `hand: { shape: 'grip', curl: { index: [10, 20, 10] }, spread: 5, fan: { little: -8 },
thumb: { opp: 0.6, mcp: 10 } }`. `curl` may be `{ all: [m, p, d] }` or one number per finger (= `[n, n, 0.7n]`).
The sidecar's `hands.<who>.<L|R>.shape` is the shape name.

Two arm options place a hand by what it does, not by its palm:
- `tip: { finger: 'thumb' | 'index' | ..., at: point, off }`: the engine moves the palm so that fingertip lands on the
  point (e.g. thumb tips on the cheeks). Give `palm` and `fingers` with it.
- `hold: { r, h, label, look, taper }` (or `hold: r`): a cylinder of radius r metres held across the palm (its axis is
  the thumb side); the fingers and thumb wrap round it. With `fingers: 'fwd', palm: 'in'` it stands upright like a
  cup (a `cupArm` helper).

Hand size: `PROP[kind].hand` of height (adult 0.108; children 0.106-0.112). Children get rounder fingers and a broader palm (`handProfile`), and rounder limbs (`girthK`).

Body (`engine/mannequin.js` + `engine/anatomy.js`): one torso surface swept along the spine (waist to chest, bends
with `spine`), pelvis, trapezius, clavicles, deltoid caps that follow the humerus, armpit folds that appear as the arm
rises, tapered limbs whose joints are shared spheres (no pinch or gap at any bend), a flattened wrist, feet with
heel, sole and toe box. Pieces of one limb share a line-mode id (`userData.idGroup`, `engine/render.js`), so line renders
show silhouettes and real creases, not the seams between primitives. Test sheets: `sets/mtest/` (`sh layout/sets/mtest/sheet.sh`).

Sets may define their own targets, e.g. `'ray:<point>:<d>'` (d metres from a point toward a light: a hand there
throws its shadow onto that point).

## Object id map (`--modes objid`, 2026-11-29)

`node layout/render.mjs --set S --shots X --modes objid --nojson` writes `<SHOT>_objid.png` (one index per labelled object,
index = R + 256*G, 0 = nothing; figures as `person:<who>`) and `<SHOT>_objid.json` (legend with pixel counts and world boxes,
camera position / right / forward). Read by `tools/kf/placecheck.py`, the placement check every painted take gets before it is
offered (docs/HARD_SHOTS_PLAYBOOK.md section 8).

## Sidecar schema (`<SHOT>.json`)

| key | content |
|---|---|
| `camera` | position, target, lens_mm, hfov/vfov, roll, near/far, `matrixWorld`, `viewMatrix`, `projectionMatrix` (three.js column-major), pixel convention |
| `safe45_px` | x range of the centred 4:5 area |
| `book` | `state`; open: `spread`, `left`, `right` = 4 corners each in px, order TL, TR, BR, BL **as the page is read** (so a painted page maps straight on), `spread_world`, `behind_camera`; closed: `cover` |
| `panes` | named glass quads: px + world corners (TL, TR, BR, BL as seen from inside), `behind_camera` flags; names are set-specific |
| `heads` | per figure: head/eyes/mouth px, `in_frame`, `visible` (id buffer), `facing_camera_deg`, `blocked_by` |
| `hands` | per hand: palm px, shape, in_frame, visible |
| `lights` | name, kind, on, colour, world, px, `travel_dir_px` (screen direction the light travels at the subject), `toward_camera` (+1 = backlight into the lens) |
| `hand_shadow` | (shots with a shadow caster) hull polygons of the casters projected from the light onto the spread: px and spread uv (u 0..1 left->right, v 0..1 top->bottom), bbox |
| `mirror` | (mirror shots) mirror pane, normal, `reflected_faces` (px of each face's reflection, inside the glass or not) |
| `camera_move` | end of the move |
| `intent`, `desc`, `warnings`, `figure_report` | staging notes; arm/leg reach (>1 = over-reach, clamped) |

## v3 setups (see docs/LAYOUT_V3.md)

```sh
node layout/render.mjs --set mySet --prefix v3_          # only the v3 setups (v1 files are never touched)
sh layout/sheets_v3.sh                                     # v3 sheets
```

`sets/<set>/shots_v3.js` holds the v3 camera tables (ids `v3_*`, `v3: true`); `build.js` takes the v3 path for them.

```
engine/lap.js         the lap storytime pose (lapPose) and the eight shared setups (lapCameras), pushEnd, levelRoll
engine/props.js       coverBlanket (blanket pulled over a sleeper), monkeyCard / cardOverPage, handShadows (sidecar)
assets/monkey_silhouette.json   design/characters/monkey/handshadow_silhouette.jpg traced to a polygon (unit = its height)
sets/<set>/v3.js      set-specific v3 props (signs, light sources, hook rails, book stacks)
```

New shot fields: `sign {z, x0, x1, ...}` (override the blade), `hooks: 'empty'|'hung'`, `textbooks {at, n, mode:
'stack'|'topple'|'scatter', dir}`, `cards [{on: book anchor, h, lift, who}]`, `push {fromShot, fill}`, `levelBook: k`,
`orbit.relBody`, `orbit.off`, blankets `pull` (with `upTo`) / `aside` / `heap`, bedroom-set `pull {who, upTo}` and
`bedBlanket: false`, figure `noApron`, legs `lapV`. New targets: `hook:<i>`, `card:<i>:base|centre`,
`lift:<book anchor>:<h>` and `lift:page:<L|R>:<a>:<b>:<h>` (h metres above the page on the ray to the light).
New sidecar keys: `sign`, `hooks`, `push`, `seating`, `blanket`, `serves`, and a richer `hand_shadow`
(`casters[]` with hand, foot, polygon, offset, elevation, magnification, soft edge).

## Multi-set projects: shared files

Larger projects keep several sets under `sets/`, each with its own `NOTES.md`. Shared between them:

```
sets/_cast.js    the one cast table (CAST.md); addCast() for set-local extras; spec.costume for per-shot looks
sets/_beam.js    beam geometry (beamSolid, prismSolid, coneSolid, splitAtTop) and the mask (applyBeamMask, maskTwins)
sets/_sheet.sh   sh layout/sets/_sheet.sh <set> [mode ...]  -> media/layout/_sheets/<set>_<mode>.jpg and <set>_beam.jpg
```

```sh
node layout/render.mjs --set mySet --exclude beam_                          # the shots, five modes + sidecars
node layout/render.mjs --set mySet --prefix beam_ --modes flat --nojson   # the beam masks (white = in the light)
```

## Rigged human meshes: `--body mesh` (2026-11-26, opt-in)

`node layout/render.mjs --set <set> --body mesh [--gaze] --out <scratch>` (or `PROOF_BODY=mesh`) replaces every
mannequin with a rigged MakeHuman body (`assets/bodies/`, CC0, built headless in Blender + MPFB2; see its README).
Off = the mannequins exactly as before (checked: line / flat / form, 0 px difference).

- `engine/humanMesh.js`; the hook is one line at the end of `mannequin.js` `buildFigure` (`dressFigure`) and the
  loader in `main.js` (`?body=mesh`). The pose solver is unchanged: the adapter reads the solved joints (P.*) and aims
  each bone along its segment (stretched to the solved length; twist from the chest frame, the elbow plane turning
  toward the hand frame along the forearm, the knee / foot direction), places the hand on the solver's hand frame and
  every finger bone on the solver's finger joints (tips land where the hold check expects them), the feet on the foot
  frame, the head rigidly on the solver's head frame **by its eyes** (neck stretch capped at +30 %; any rest moves
  P.eyes / nose / mouth / chin / ears with the mesh face, and the report says how far: `figure_report.<who>.body`).
  Eyes: the `eye_l` / `eye_r` bones are aimed with `gaze.js eyeAim` at `head.look`.
- The skinned mesh is baked on the CPU into ordinary static meshes, so every mode (line, contour, form, flat, lit,
  label, depth, light) and the beam masks work unchanged; shadows, ids, raycasts and `hideParts` (head and neck skin
  and hair are their own meshes; hands sit in the hand groups) see plain meshes.
- Clothing (pass 2): real garment meshes (MakeHuman CC0 clothes fitted to each body: crew top + jeans, tee + jeans,
  skirt), trimmed per costume (sleeves long / pushed / short / none, dress), coloured, the body hidden under them; the
  apron is the garment's front panel lifted 6 mm; socks are the foot colour. Decals: `chestPoint(fig, u, v)` finds the
  cloth; a raycast can find the top by its `:torso` line id. Regions: top (torso, arms to the sleeve length:
  long / pushed / short / none), legs, socks, band, apron, dress; skin elsewhere. Region borders are cut through the
  triangles (clean hems in line mode). Costume colours tint form / flat (as figure2's costumeLook). Hair: MakeHuman
  CC0 hair proxies by `hairStyle`, lifted 4 mm off the scalp. Mesh idGroups `…:legL/R`, `…:footL/R` keep
  a set's `footwear()` working.
- Faces: bodies with a drawn face get eyeballs + brows; the others (and the faceless male bodies) have the front of the
  head faired smooth (no eyes, nose or mouth). Hair per the cast sheets (assets/bodies/README.md): the stepped layered
  cut, the children's cut-to-length hair with a parted fringe and half-ponytail, buns.
- Test set: `sets/bodytest/` (hands, child arms, cast line-up front and back).

Mesh fixes (2026-11-26, re-render pass 2):
- `stage.js casterMeshes(who.head)` on a mesh body (POV `hideParts: { who: ['head'] }`) hides exactly the head and neck
  skin, hair (tufts, buns), brows and eyes; arms and hands stay (the old bounding-box test took a crouched child's bare
  arms and missed long hair).
- `humanMesh.js`: hair below the neck that sits inside the top garment is pushed out through its back (`hairOutOfCloth`);
  hair fitted over a covered ear is put back on the surrounding hair sphere and the ear pulled in under it
  (`earsUnderHair`); the kids' half-ponytail is a tie + short tail high on the crown and the bun sits higher and further
  out (both read as ear discs from behind); eyes pivot about and classify the iris from the eyeball's own centre
  (`eyeBall`; the bone head sat off the ball and turned eyes read cross- or wall-eyed), the ball 5 % smaller so a turned
  cornea stays behind the lids; `chestPoint` takes the farthest front-facing hit (the chest, not a sleeve in front of it).

