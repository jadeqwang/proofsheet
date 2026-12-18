# Hard shots playbook

_Master copy: `video-toolkit/hard-shots/PLAYBOOK.md` (https://github.com/jadeqwang/video-toolkit). The Claude skill `hard-shots` (~/.claude/skills/hard-shots/SKILL.md) is generated from it by `hard-shots/sync_skill.sh`: edit this file, then run that script. Tools: `video-toolkit/hard-shots/tools/` (README.md beside this file). The reference project is Proof; paths like `tools/kf/...`, `layout/...` and `media/...` in the examples are inside the Proof repo._

**What this is:** a method for making shots that AI image and video models usually get wrong, so filmmakers cut around them. Examples are hands touching or holding things, two bodies in contact, and anything partly hidden behind something else.

**Where it comes from:** one shot made on 2026-11-27, a close-up of two people's hands. She lays her hand across his, their fingers fold into a clasp, and he covers both with his other hand.

**How it's organised:** sections 0–4, 6 and 8 apply to any hard shot (section 8 is continuity across takes and shots). Sections 5, 5b and the hand checklist are specific to hands. This project's tools are kept in the appendix, so the main text works with any renderer and any image or video model.

## Terms

- **Guide:** a render from a 3D scene, passed to an image model as a reference image to copy. We render three versions of each guide:
  - **Form:** plain shaded clay, so the model sees the 3D shape. Each person is in their costume colours, and props are in one neutral clay tint.
  - **Contour:** black lines on white, drawn where surfaces turn away from the camera and where one object overlaps another.
  - **Lit:** a 3D render of the scene in its true colours under real lighting. It is not a painting.
- **Painter:** the image model that turns guides into a finished still.
- **Rig and pose:** a rigged human body mesh whose joints are rotated to make a pose. In our engine, a small solver (inverse kinematics) places the hand from a target position plus finger bend angles. Any rigged character in Blender or Unity works the same way.
- **Projection:** stretching a finished painting back over the 3D model from the camera it was painted from, like a slide projector, so the next render shows the painted surface.
- **Occluder:** whatever sits in front of and hides the part you care about, e.g. her hand on top of his.
- **Director:** the person making the film, who judges every result.
- **Last frame:** the final frame of an approved clip, saved as an image (e.g. `ffmpeg -sseof -0.05 -i clip.mp4 -frames:v 1 last.jpg`).
- **Contour overlay:** the contour guide recoloured red and laid over a painting, so you can see where the painting departs from the pose.

## Pipeline at a glance

1. **Build the scene:** pose rigged bodies in 3D from reference photos of the real gesture. Look at the photos. Photos that aren't freely licensed (stock previews, NC, ND: iStock, CC BY-NC-ND) stay look-only; free-licence photos may go to the painter as refs (section 5b).
2. **Render guides:** form, contour and lit. Also make a close-up of any small critical area: render the whole frame at double resolution, then crop that area.
3. **Paint the still:** give the painter the guides, a style reference and a prompt. For tangled or hidden parts, paint in layers (section 4).
4. **Animate:** give a video model the approved still as the start frame, and chain clips from real last frames (section 6). Write a motion spec first (what moves, what must stay still, prints, material look) and run the motion check on every take before offering it.

Example guides from this project's repo, 3D renders only, for the clip's start frame: `cast/first_love/_prompts/v10/guide_hb/H3b_guide_{form,contour,lit}.png`, and the close-up `H3b_hold_zoom_pair.png` in the same folder.

## 0. Repainting from an existing guide

Most of the work is repainting shots whose guides already exist, not building a new hard shot. For each one:
0. Audit the existing guide before trusting it: render the finger-identity map, run the hold check (physics drop test) and the mesh clip check, read the wrist report, and put the current painting beside the guide. If the painting does not follow the guide, suspect the guide first: a painter that ignores a guide is often routing round a bad pose.
1. Zoom-check the guide's hands (nails, palm tone, overlap lines) before painting. Also check the on-screen finger lengths and widths, the contour guide at every contact (section 1) and the finger-identity map (hand checklist, item 4).
2. If the hand is small in the frame, add a crop of it rendered at double resolution as a reference. Check that the crop holds every fingertip of the hands it is about.
3. Paint 2 takes.
4. Zoom-check every finger in both takes, for count, thumb side and relative finger lengths.
5. Only if both takes fail, diagnose (section 1), then move to a better camera (section 3) or a layered paint-back (section 4).

In this project's round-4 repaint, no hand shot got past step 4: the hands held from the guides.

## 1. Diagnose before you retry

- Put each bad painting next to the exact guide images it was given, zoomed in on the problem. Decide which of three things went wrong:
  - **Geometry:** the 3D pose is wrong.
  - **Readability:** the pose is right but ambiguous.
  - **The painter:** the guide is clean, but the model still got it wrong. Re-roll.
- **Most still-image failures were geometry or readability.** For a still, prompt wording almost never fixed anatomy; changing the guide did.
- **Prompts do matter for video,** because motion isn't in any guide (section 6).
- **Check the guide first when a painting shows something odd.** A spike on a thumb, a wrinkle, or a horn-shaped thumb tip each turned out to be the painter faithfully copying an artefact in our own render.
- **Measure the subject's size in the take against the guide** (e.g. hand length / frame width). Painters can enlarge one small subject (a child's hands) while keeping the frame, so neither "do not widen" nor the contour overlay catches it; it reads as the wrong age. Fix it with a camera that shows the subject larger (section 3), not with prompt words. The same complaint can have different causes in different shots (one a pose fault, one painter scaling): diagnose each.
- **Zoom-check the contour guide at every contact, not just the clay,** for spikes, wedges and slivers. Anything sharp that isn't a fingertip or a nail is a geometry artefact: fix the pose, never add prompt words. (A hovering thumb's edge-on underside drew a "thorn" in the contour; the painter copied it as thumb in every take.)

## 2. A correct guide can still be unreadable

Image models read guides coarsely, so give them unambiguous cues:
- **Show which way a hand faces:** fingernails on the backs of the fingertips, and palms slightly lighter and warmer than the backs of the hands. Without these, a palm-up hand looks like a palm-down one.
- **Give hidden parts their own shading:** a hand lying in another hand's shadow has no light-and-dark modelling, so it paints as featureless stumps.
  - Turn off shadow casting from the occluder onto that part, and light the part on its own.
  - Darken only the contact edges.
- **Light a hand on its own:** a palm facing the lens and lit from the camera is one flat tone; a grazing low sun makes hard-edged blobs in the light map that aren't shadows (surface tilted away from the sun drops to zero). Light the hand with its own key, replace blobs in the light map with smooth form shading, leave a blotchy lit render out of the refs, and prefer a side key from the thumb side, so each finger has a lit and a shaded side.
- **Draw lines only where they are real:** at actual joints and at every edge where one part overlaps another. Every extra line gets painted, so a crease where there's no joint becomes an extra finger segment.
- **Remove render artefacts at the source:** mesh folds and faceted shading usually come from an extreme joint angle. Adjust the pose, or smooth the normals in that region.
- **Enlarge small critical details:** also pass a close-up of the region. Render the frame at double resolution and crop the region out; don't enlarge a normal render.
- **Lock colours:** if the form guide colours objects by type rather than by real colour (ours renders all props blue-grey), also pass the lit render, and name the must-keep colours in the prompt.
- **Keep two people distinct:** give them different costume colours, keep each on the same side of the frame as in the references, and name both in the prompt. Otherwise the model swaps them.
- **The main character drifts towards the camera:** a painter will move the main character to wherever her face shows, even swapping her with someone else. If the guide has her facing away, say so in words and describe exactly what is visible (e.g. "only her temple, brow and the corner of her glasses; don't turn her towards the lens"). Name what the other person shows too: their face if the shot calls for it, or the back of their head if their face must stay hidden. Never give a face-forward pose to someone whose face must stay hidden.
- **POV of a character's own hands:** hide the head (no face in frame), name whose hands they are and which side each is on ("her LEFT hand on the left"). Costume cues (cuffs, sleeves) are the only identity in frame: keep them in frame if you can.
- **No blank surfaces:** give every visible object one fixed, fully textured look in the model, on every visible side: furniture wood, upholstery, hardware, a watch face, a costume print. A plain surface invites the painter to invent something new there (a bookshelf painted into the plain back of an armchair), and details that change between shots are a tell-tale sign of AI.
- **Faces come from the face image, never from the guide** (round 4 of this project: every face drifted into "a new cast", as if actors had been cast from a verbal description). Four causes stacked up: the painter took at most 5 images and silently dropped or replaced the rest, often the face sheet; the agent driving the painter rewrote the prompt in its own words; the guides drew the 3D body's generic face, which the painter copied; and long verbal face descriptions competed with the image. Rules:
  - never send more images than the painter takes (Codex image_gen: 5, re-tested 2026-12-08 on the pro plan: 6+ refs are rejected with "referenced_image_paths must contain at most 5 paths"), and check its log for what it actually received. If a job needs more references than that, don't drop or tile them: route it to a painter that takes them all (here gpt-image-2.6 through Cloudflare, up to 16 images; paid; in vibesong Jade pre-approved it when needed (2026-12-08), elsewhere ask first);
  - send a tight crop of each visible person's face (front and three-quarter heads), not the whole character sheet, and put it in slot 1;
  - blank the face inside the head outline in the form and contour guides, but keep the eyes (whites, irises, pupils) aimed at the look target, plus the glasses; drop the brows, nose and mouth. Without eyes the gaze drifts (a girl looked at the lens instead of her fingertip). Name the gaze target in words too;
  - name each face image in the prompt, describe hair, glasses and age in words, but not the face itself;
  - make the driving agent pass the prompt and the image list verbatim;
  - never use an earlier painting as a face reference: drift compounds from shot to shot.
- **One cue that backfired:** a fine skin texture on the palm, meant to show curvature the way bricks show a wall receding. Painters read its lines as extra finger joints.

## 3. Choose the camera that shows the hard part

From a three-quarter view, only the curled fingertips of the hand underneath showed, and every painter turned them into stubs however well they were shaded. Looking straight down, the whole fingers showed and painted correctly at once.

If a body part keeps failing, find the angle where it is seen at full length before adding more cues. This is often the cheapest fix of all.

A small subject the painter keeps enlarging (section 1) also wants a camera change: move the camera closer or orbit round the subject so the guide shows it large. Then the painter no longer "needs" to zoom.

A wider lens that shows the hard part also shows more set: check that the new background is modelled (section 8) and does not outweigh the subject.

## 4. Paint in layers

This is the most reliable fix for anything hidden or tangled, once the camera is right.

1. **Paint the hidden part alone:** render it with the occluder hidden, from the final camera, and paint it. On its own, it paints correctly.
2. **Project it back:** put that painting back onto the part in 3D from the same camera, applied only to that part's mesh so nothing else picks it up. Any renderer that can project a texture from a camera can do this; three.js and Blender both can. Re-render the guides. The part now appears as finished paint, and everything else is still clean 3D.
3. **Add the next layer:** put the next occluder (her hand) back in 3D and paint again. The painter copies the painted region instead of reinventing it.
4. **Repeat** for each further layer (his covering hand).

Layering also **locks framing and object geometry**, not only hidden anatomy: use it whenever later graphics must land on painted detail (labels, counts, numerals), or a pattern must be exact. The pattern can be its own layer: redraw it from the real geometry fitted to the painting, have the painter restyle crops of that composite to match, and paste back only the pattern (never the hands over it).

**Caveats:**
- **The contour overlay checks fidelity, not anatomy:** when the guide itself is wrong (a ring-sized little finger) the overlay passes. Pair it with the on-screen proportion check (hand checklist, item 3) before projecting a layer.
- **Adding a layer can hide the one below:** re-check that every digit of the lower layer is still visible, or hidden on purpose, and say which in the prompt.
- **A repaint or edit pass can re-break proportions** (one edit evened out the four fingers). Count and compare relative finger lengths in every take, not only layer 1.
- **One camera only:** a projection is valid only from the camera it was painted from. A new camera angle or a moving camera means starting again at step 1.
- **Errors get locked in:** a horn-shaped thumb in the first layer carried through every later layer. Before projecting a layer, put the contour overlay on it and check every digit. If the overlay shows a uniform zoom or shift, ALIGN the painting to the guide contour (grid search on scale + shift, chamfer distance) before projecting; cropping is not enough for a layer.
- **Projection halo:** the painted part is usually a few px narrower than the mesh silhouette, so the projected rim carries the painting's outline and background as a pale or dark border that the next layer copies. Mask the projection to the painted part (or shrink the mesh mask a few px); bleeding colour outward gave jagged edges.
- **New pose, new layer:** if a later frame needs a lower layer in a different pose, repaint that layer instead of reusing the old projection.
- **Re-posing the mesh invalidates its projection; measure before you project or paste** (round 19, an older man's hands): a layer-1 painting projected onto a hand that had since been re-posed (and whose painter had drifted 7 px) put painted finger gaps down the middle of mesh fingers and cut painted tips at the mesh edge, and every later painter copied the forked fingertips. Gate every projection and every composite with a numeric fit: contour chamfer of the painting against the guide lines (Proof: `tools/kf/contourfit.py gate`, PASS <= 4 px at 1080p) and, before pasting part of one take into another, an affine registration plus a seam check in the feather band (`tools/kf/regcomp.py`; a mask edge that cuts something that moved, e.g. a watch, draws it twice).

## 5. Gesture: direct actors, not layers

Correct anatomy is not yet a natural gesture. The director noticed that the layered stills looked "stacked". Real hands overlap at angles, fingers wrap around each other, wrists turn, and skin presses in.

- Picture how two actors would play the moment beat by beat. Find reference photos of that exact grip.
- Pose each beat as a keyframe, with a few millimetres of soft overlap at contacts rather than surfaces just touching.
- Leave the in-between motion to the video model.

## 5b. Real free-licence hand photos as painter refs (hand close-ups)

Approved by the director 2026-11-28. A painted hand with three mirrored free-licence photos as refs "reads as clearly natural, like wow" (a two-hand close-up).
- **Licence:** look-only for anything not freely licensed (stock previews, NC, ND). CC0, Pexels/Unsplash licence, CC BY and CC BY-SA photos MAY be sent. Credit each in the project's credits list. Crop out other people and hands (inpaint if needed).
- **Label in the prompt:** "real <left/right> hand, reference for proportions, finger curl and skin only; follow the guide for pose and placement".
1. **Find candidates:** free-licence text search (Openverse and Wikimedia Commons APIs), re-ranked by CLIP/DINOv2 similarity to the painted (or guide) hand crop and its mirror (`video-toolkit/hard-shots/tools/handsearch/`; gather, rank, sheet, hands, final; README has install and usage). Then an eye pass: the ranking matches "a palm photo", not the exact pose, and drawings rank high. Drop drawings, back-of-hand shots and watermarked images.
2. **Verify handedness** of each photo AND of the shot's hand before use. MediaPipe HandLandmarker's label is the subject's own hand on an unmirrored image; confirm on a hand you know. Cross-check with the thumb-side rule (palm to camera) and the rig's `--handmark digits`. Mirror photos to match the shot's hand.
3. **Calibrate the 3D finger curls** to the photos (MediaPipe per-finger extension, direction only). In relaxed open hands the index and ring are usually a bit less extended than the middle and little. Re-pose, re-render the guides.
- **POV of the subject's own hands:** mirroring is the wrong transform. Search for the OFFERING gesture (someone holding the object out to the camera in the same grip) and rotate it 180 degrees: that is the holder's view, palms and all. Front views of the grip are posing refs only.
- **No photo of the exact gesture** (niche actions, e.g. a toddler tearing paper): use the closest action plus age- and view-matched hand photos, and say so in the labels (proportions, skin only).
4. **Paint with photos + guide** (mind the painter's ref cap). Check the fingers aren't painted longer than the guide (the test ran 5-8% long) and every take for five digits and the right thumb side.

## 6. Video models

- **Chain clips from real frames:** start each clip from the actual last frame of the previous approved clip, never from a separately painted keyframe. An end frame painted from an older pose forces the subject to rearrange itself mid-clip.
- **Start and end frames together produce a flat, linear glide.** The most natural motion came from a start frame alone, plus a prompt describing how a real person moves:
  - an arc, with easing as it arrives;
  - which part makes contact first;
  - the fingers settling one by one;
  - a small squeeze;
  - a slight give in whatever is pressed.
  Too much of this over-acts.
- **Name every limb by its costume and side:** for example, "his right hand, green sleeve, from the lower left". Longer prompts made the model attach the moving hand to the wrong arm, or change a sleeve.
- **The start frame sets the style.** Asking for "photorealistic" did not override a painted start frame.
- **Reversed clips, to land on or pass through a painted frame.** Video models drift from the start frame they're given, and they ignore end frames. To make a clip END exactly on an approved still, generate the motion leaving the still (start frame only) and play it backwards. To make a motion PASS THROUGH the still (e.g. bringing an object closer, or a gesture that arrives and continues), make two clips from the same still: one moving one way, played forward, and one moving the other way, played reversed. Then join them: reversed clip, then forward clip. The join is the painted still itself, so the cut is seamless, and the motion is continuous through it. Used for an arrival (reversed take), a crane move over a piano and a look toward a held object.
  - Before using it, check that the motion reads naturally backwards: no gravity drops, pours, splashes, speech or lip-sync, walking, or cloth settling after a stop. Breathing, blinks, slow reaches, camera moves and objects carried by hand all reverse well.
  - Match the speed and easing of the two halves at the join (retime one if needed), and watch the join at full speed.
- **Look up the real motion before prompting it.** For any physical action (tearing, spinning poi, pouring, placing an object down from a pinch), search reference footage first: free stock video (Pexels, Pixabay, Wikimedia Commons), slow-motion or tutorial videos (frames looked at only), mocap libraries (CMU, Mixamo, Rokoko) for timing and arcs, and burst photos. Write a beat list: which hand leads, which way each hand tilts, timing, what the material does (thin paper tears easily rather than stretching), and what the "still" hand does (micro-movement from muscle tension). Prompt from the list and judge takes against the reference. Motion invented from first principles came out wrong repeatedly: stretching paper, robotic poi arms, frozen figures.
- **Background hands are alive too.** When several hands are in frame, only one usually does the focal action. Every other hand still moves subtly: grip shifts, fingers flex, the wrist settles, the hand rides with breathing. Holding a position takes constant muscle tension; a real hand never freezes like a paused video call. Name each hand in the prompt with its own motion, and never composite a pixel-still hand layer into a moving shot. Watch each hand separately, and re-time or cut any stretch where every hand stops.
- **Write the interiority of each main character before directing them.** This applies to any character who is (1) the only character in the frame, or (2) one of the 1-2 main characters in the frame. Extras follow the background-actors rule below instead. For each character in scope, before directing them, write what they are trying to accomplish, how they interpret the situation (what the others just said or did), and why they act as they do. Then direct their body language from that (posture, gaze, hands, timing, small expressions) and prompt from it, together with the reference-footage beat list. Without it, video models give generic or blank acting, and characters do nothing purposeful. (Jade, 2026-12-01, on a supporting character: "what should she be doing?")
- **Background actors get direction too:** list every visible person in the prompt or motion spec, each with one small, plausible task (sip, snack, converse, react to what was just said). Skilled actions (poi, cooking, instruments) must look loose and human, not robotic. Extras never cross the frame, turn to the lens, or appear from nowhere. Nobody is ever perfectly still, the subject's listeners included.
- **Limbs entering from off-screen tend to pop in and pause.** "Already in motion from the first frame, sliding in from beyond the edge, never pausing" fixed it.
- **Motion check on every video take, before it is offered (Jade, 2026-11-29):** whoever generates a clip runs `tools/kf/motioncheck.py` on it and rejects, fixes or names any FAIL before a person sees it. Why: three Chorus 1 clips went to the director with faults a computer can see. The printed ducks on a supporting character's sweatshirt floated and turned their heads ("it's a pattern that's part of her clothing. she can breathe though"). Her finger was already in frame at the cut and bounced, instead of "gently entering the frame and then point to the face". The window frost grew new fern fronds along the tracing finger ("the ice stays still. her finger moves. is there a way that an AI could have checked for that instead of me?").
  - **Write a motion spec before generating:** `media/gen/specs/<tag>.motion.json` (or `.yaml`; a `_t2` retake uses the base tag's). It lists:
    - `objid`: the shot's 3D object map;
    - `movers`: who may move (default every `person:`);
    - `prints`: printed patterns on moving cloth, as a box on the start frame;
    - `materials`: static textures the model likes to animate (frost, signage, a printed sheet), each with the look it must keep (`look` / `not_look`);
    - `hands`: each moving hand, with `enter` (`top` / `in_frame`...), `settle`, `max_reversals`;
    - `action`: one sentence of what happens.
    Write the same words into the video prompt. Examples: `media/gen/specs/c1_*.motion.json`; `media/gen/` is not in git, so the tracked copies live in `tools/kf/motionspecs/`, which is also searched.
  - **What it checks (free, about 5 s a clip):**
    - Allowed movers come from the 3D object map, snapped to the painting with GrabCut, carried along dense optical flow (OpenCV DIS) and re-cut on each sampled frame. MediaPipe hand hulls are added.
    - Static objects are compared with frame 0, outside where a mover is now or was at frame 0, using:
      - a cluster of NEW strokes: black-hat line work, densest 32 px patch. Growth is local, beside the finger, so a whole-region average misses it;
      - net line-work gain;
      - SSIM tiles;
      - flow path.
      Objects the spec names are held to tight thresholds and can FAIL. The rest only WARN.
    - Prints: motion against the fabric ring round them, deformation inside them, and redraw (1-SSIM after following the fabric) at 8 times. If the print box moves far with a limb while its ring stays put (the box covers a whole sleeve, so the ring is the floor), the ring is not the fabric: the print is judged against the limb's own tracked motion instead, and WARNs at most. A tighter box, or an `on` fabric key from the object map, measures sliding on the cloth properly.
    - Hands: MediaPipe index-tip tracks, median-filtered (painted hands give jittery landmarks). It flags:
      - a hand in frame at the cut when the spec says it enters;
      - missing at the cut when it should be there;
      - a pop-in mid-frame;
      - bounce: direction reversals larger than 8 % of the hand's size, over the spec's allowance.
      A pop-in or "missing at the cut" is corroborated before it FAILs (2026-11-30): MediaPipe misses painted hands, e.g. two small hands together over the paper in the V1d_1 tear. The hand region is followed back to frame 0 along the optical flow. Only a broken trail FAILs: the flow cannot explain its pixels from the frame before, or the place looked different at the start. An unbroken trail is a detector miss (a note). A trail that leaves the frame means the hand entered from an edge.
    - **Camera moves (2026-11-30):** a push-in, zoom-out, crane or arc used to FAIL on the whole frame, and hands growing into view read as pop-ins (the r17d piano clips). Now `--camera auto` (the default; spec `"camera_motion"`, or `shift` / `homography` to force) checks whether the frame corners deviate from a pure shift. If they do, it uses a homography per frame pair: fitted with RANSAC to the dense flow of the textured background, movers masked, chained and re-registered against keyframes (sub-pixel on synthetic zooms). Then:
      - each static region is compared with the earliest frame within 1.3x zoom, detail matched across the zoom, the smooth parallax field removed, new strokes counted with hysteresis;
      - spec boxes, masks, print boxes and judge crops follow the camera;
      - fingertip paths are measured in the track's first frame;
      - a hand that grows in from the frame edge is a reveal, not a pop.
      Where a big 3D move leaves parallax a homography cannot model, or the object is mostly hidden behind the movers, static metrics only WARN ("check by eye"); the judge can still raise them to FAIL. Static-camera clips take the original path, verdicts and numbers unchanged. Set `"camera_fixed": false` in the spec when the move is intended, or it WARNs "the camera moves".
  - **The judge (Claude Haiku via `claude -p`, 3 runs, about 2 cents):** sees frames at 0/25/50/75/100 % plus zoomed crops of every print and material, and answers yes/no questions generated from the spec:
    - does the print move, turn or get redrawn on the cloth;
    - does the material grow or gain strokes;
    - does it read as its `look`?
    A judge failure plus a metric warning on the same region FAILs; a lone judge failure WARNs. Its verdict on the `action` sentence is a note only: it was too noisy to gate.
  - **Validation on Chorus 1 (2026-11-29):**
    - All three of Jade's rejects FAIL, each for her reason:
      - geese: up to 44 % redrawn; the judge saw them "change pose";
      - BO2: in frame at the cut, 3 reversals;
      - frost: a cluster of new strokes at 7 % of a patch against at most 3 % on clean takes; the judge said "ferns ... rather than ice".
    - Her accepted PC4 and WL_out (both cuts) PASS.
    - It also FAILs the takes Fable had rejected: BO1 t1 drew a square in the gap and arrived late; BO2 t1 redrew the print.
    - It PASSes Fable's frost-held retake.
    - One take Jade did not comment on, BO1 t2, FAILs on a wobbling finger (5 reversals): look at it.
    - Thresholds rest on these few takes: the frost margin is about 2x. Keep calibrating as verdicts come in.
  - **Validation of the camera and corroboration changes (2026-11-30, free):**
    - The r17d piano push-in (A, zoom 3.7x with an arc) and crane (B t2, and B reversed) went from FAIL to WARN. What is left are rough-compensation WARNs to check by eye.
    - V1d_1 tear B1/B2 went from FAIL to WARN: gingham judged on the moving sleeve; the "missing hand" is noted as a MediaPipe miss (trail residual 2/255 against 28/255 for a real pop).
    - Known-bad takes still FAIL, both as shot and with a synthetic push-in of 1.3-1.35x (`tools/kf/motioncheck_synthcam.py`): frost growth (AD_trace), the redrawn handout (BO2), the redrawn geese (X_sw), and a real pop-in (BO2 with the entry cut out).
    - Clean takes pushed in only WARN for the camera: PC4 at 1.4x with rotation, a wide shot at 1.5x.
    - Static clips keep the same verdict, reasons and numbers: PC4, WL_out and the wide shot PASS; AD_trace, BO2, X_sw and a reversed take FAIL.
  - **How:**
    - `$PY tools/kf/motioncheck.py CLIP.mp4 [--spec S.motion.json] [--no-vlm] [--camera auto|shift|homography]`, with `PY=~/.local/share/hard-shots/venv/bin/python`. Exit 0 PASS, 3 WARN, 2 FAIL.
    - The sheet (`_motioncheck/<clip>_motioncheck.jpg`) shows:
      - frames with the mover outline and fingertip;
      - the flow outside the movers;
      - change against frame 0;
      - the fingertip path in hand sizes.
    - `tools/gen/gen.py wait|collect` runs it, judge included, on every collected clip BY DEFAULT and writes `<clip>.motioncheck.json` beside it. Opt out with `--no-motioncheck` or `GEN_MOTIONCHECK=0`; `GEN_MOTIONCHECK_NOVLM=1` skips the judge. `gen.py motioncheck CLIP` re-runs it.
    - It does not replace watching at full speed. It misses what the spec does not name, and its action judgement is advisory.
- **Static textures the model animates: composite the painted layer back.** Frost on glass, prints on paper or cloth, signage and lettering:
  - prompt them still, and say so in the motion spec;
  - if the take still moves them, put the painted still's layer back over every frame with the moving actor matted out. Examples: `_chorus1_fable/print_restore.py` (the sheet's print, outside the hands) and the frost-held AD_trace retake;
  - for a print on breathing cloth, warp the painted print with the fabric's own flow (the ring round it) instead of pasting it flat;
  - then run motioncheck again on the composite.

Example video prompt, the one that was chosen:
> From the very first frame his right hand is already in motion: it slides in from beyond the lower-left edge of the picture in one continuous movement and never stops or pauses until it lands. The two clasped hands stay holding each other. His right hand (hairy forearm, green sleeve) travels in a soft arc, slows as it arrives, and lowers onto their clasped hands: the heel of his palm lands first, then his palm settles, then his fingers relax and drape over her hand one after another, with a small gentle squeeze at the end. The clasped hands respond with a slight give. The camera is locked overhead.

## 7. How to work

- **Experiment one variable at a time:** run small groups of takes in parallel, changing one thing per group. For example: guide only; then plus zoom crops and an orientation note; then plus the lit render. The comparison shows what actually helped.
- **Review tools:**
  - the contour overlay, for accuracy;
  - a strip of frames, for a quick read of a video;
  - an HTML page with the clips side by side and a "play from the cut" button, for the final judgement at full speed.
- **Feedback loop:** the director names what feels off ("stubby", "horn", "flat motion", "over-acted"). The pipeline's job is to turn each note into a change in the scene, the camera, or the layer order.
- **When to stop:** if a part still fails after you've checked readability, tried a better camera and painted it in layers, the pose itself is probably unreadable from that angle. Restage it, or then cut around it. In this shot every failure was fixed by one of those three.

## 8. Continuity across takes and shots: the guide is the canon

The painter copies whatever the guide shows, and invents whatever it leaves out, differently in every take. Most continuity drift in round 4 of this project traced back to a gap or a placeholder in the guide, not to the painter.
- **Model everything the camera can see:** wall art, furniture, upholstery, floors, costume prints, watches. Give each one canonical texture, fully textured on every visible side. A blank wall, a plain chair back or a flat-coloured couch gets filled with something new in each take.
- **The guide's frame is the final frame:** anything outside the guide's edges gets invented. In this project the classroom cabinet, clock and posters moved between takes because the guide was framed tighter than the paintings. Render the guide at the final framing and tell the painter "match the guide's framing exactly; do not widen". Label any ref with a different framing (a face crop, an earlier painting) as "not framing".
- **Identity details come from the model, matched to the cast sheet:** glasses (frame shape, rim, colour), brow shape, hair, accessories. Crude placeholders get copied faithfully: torus-ring glasses and thick bar brows produced browline frames and heavy brows. Match the 3D shape to the painted reference side by side (front, three-quarter, profile), and follow the drawing, not the sheet's caption. If something can't be modelled to match, blank it in the guide and send a tight crop of the sheet instead (as with faces, section 2).
- **Things that change over time get one canonical version per era,** assigned by set (e.g. a parent's 1990s aviators versus their present-day frame).
- **Check what the painter actually received:** reference caps silently drop images, and a driving agent may reword the prompt. Read the log.
- **Review continuity before picking:**
  - put the same landmarks (wall art, furniture, accessory, glasses, brows) side by side across all takes, and across all shots of the same set;
  - use the contour overlay to catch a take that has re-framed the shot;
  - pick for consistency with the neighbouring shots, not only for the best single image.
- **Partial reroll: repaint ONE object, keep every other pixel (Jade, 2026-11-29: "repaint just the sweater part the way that suno lets you just reroll part of a song"):** when one object in an otherwise approved painting is wrong, don't repaint the frame. (1) Render that object's own close-up guide from the model (a reference camera near the shot's, raised or zoomed so the hard part reads, e.g. the seal wrapping a fold) and pass its canonical decal / texture image as refs (section 8's logo rule). (2) Ask the painter for an EDIT of the approved painting that changes only that object (and the hands touching it). (3) Build the mask from the guide's object id map (`render.mjs --modes objid`), dilated, unioned with where the painting has the object now, and widened to whole forearms / sleeves if the hands change (a mask edge across an arm the painter moved fails the seam test). (4) Register and paste with `tools/kf/regcomp.py` (refuses on a poor fit or a seam where something moved across the mask edge). (5) Audit the repainted part (zoom: lettering, hands) and run the placement check. MG1b_mid_v9: 3 takes, the 2 with the worst lettering also failed the seam test. Small lettering (a few px per letter) comes out exact when the painter edits a 5x crop of just that area and the result is downscaled and pasted (MG1b_mid_v10, MG1b_end_v6, MG1b_v4: 7 of 7 takes read exactly). **Read every word before offering (Jade's coordinator, 2026-11-29):** zoom each printed word (logo, seal, sign) to at least 60 px letter height and read it letter by letter against the canonical decal's text; one doubled letter (MG1b_end_v6 "BEAUTTY") fails the take. A glance at the sheet is not enough.
- **Placement check on every take, before it is offered (Jade, 2026-11-29):** whoever calls the image model runs an object-placement check of each take against the 3D model and rejects or repaints a take that fails, before anyone sees it. Why: MG1b_mid_v5 went to the director with the couch turned to face the camera, her legs showing where the couch arm should hide them, a big coffee table where a small side table belongs and an open, enlarged piano; the people looked right, so nobody looked at the room, and the take had already survived one round. How (`video-toolkit/hard-shots/tools/placecheck.py`; Proof's copy `tools/kf/placecheck.py`):
  - ground truth = a per-object id map rendered from the model at the guide's camera (`render.mjs --modes objid`: one index per labelled object, plus world boxes), so the check knows which object the model puts where, how big it is, which way its long side runs (across the frame or receding) and who hides whom (from the depth render);
  - the judge = a cheap vision model (Claude Haiku through `claude -p`, ~5-7 cents a check): first a BLIND inventory of the painting's furniture (it has not seen the model, so it cannot just agree), then a per-object comparison of the numbered guide, the painting, and the painting with the model's outlines drawn on it, plus "extras" (furniture with no counterpart in the model). 3 runs, majority vote: single Haiku runs flip on about one object in fifteen;
  - verdict by how much of the frame is broken (major failures on people and floor-standing furniture, plus added furniture): FAIL at 8 % or more (reject, repaint), WARN below that (look at the sheet, fix or name it when offering), PASS. Wall art, windows, drapes, props and prints only WARN: other audits own them. Calibrated on the director's verdicts: the broken take scored 21-36 %, the two she called good 0-6 %;
  - `kf.py` runs it automatically when a ref is a set render (`media/layout/<set>/<SHOT>_<mode>.png`) or with `--placecheck <set>/<SHOT>`, and appends the verdict to the take's sidecar; the sheet (painting with green / orange / red outlines, numbered guide, table) goes to `_placecheck/` beside the painting;
  - it does not replace looking: it misses small props, and a reframed but correct painting can WARN.

## Mapping to other hard shots

| Shot | Hidden or tangled part, painted first | Camera choice | Contact cues |
|---|---|---|---|
| Hand holding a cup | The fingers wrapped around the far side of the cup (paint the hand alone, then add the cup) | Show at least two finger segments and the thumb | Fingertip pads flatten slightly against the cup; the cup sits in the hand, it doesn't float |
| Two people hugging | The arm across the far back (paint each body alone, then combine) | Over the shoulder of the person whose arms read most clearly | Fabric compresses where an arm presses in; hands spread on the back |
| Feet in a shot | Toes (or put socks on, unless bare feet are the point: image models garble toes) | Low enough to see the big toe separate from the rest | Weight shown as a flattened sole and spread toes |

## Starting in a new project

The method needs four pieces of tooling. Set them up before the first shot:
1. **A 3D scene with rigged human bodies.** Two options:
   - Reuse the three.js engine in `video-toolkit/render/layout/` (Proof's `layout/` is the reference; read `layout/engine/` and one set such as Proof's `layout/sets/fl_hands/`). It's fine to copy it.
   - Or use Blender with MakeHuman/MPFB rigs.
   Get props from CC0 libraries (Poly Haven, Kenney, Sketchfab CC0), scaled to real size.
2. **Guide renders:** form (flat shading), contour (Freestyle in Blender, or an edge pass), and lit.
3. **Camera projection** of a painting back onto chosen meshes: in Blender, the UV Project modifier from the shot camera; in three.js, a projective-texture material (see `layout/engine/paint.js`).
4. **A painter and a video model:** gpt-image-2.6 (the default painter here since 2026-11-29; gpt-image via Codex for small free jobs, see the user's global CLAUDE.md, "Codex via tmux"), and a start-frame video model.
   Paid generation needs the user's explicit OK.

Until the 3D tooling exists, you can already start on the gesture, the reference photos and the camera plan.

## Props, liquids and things that move between keyframes

These are untested suggestions; prove them on the first shot that needs them.
- **Held objects:** layer order follows what hides what, from the back forward. Paint the hand alone (the object hidden), project it, then add the object and paint again. Fingers that wrap behind the object are the hidden part. A handle grip (teapot, mug) is a hand-alone layer first.
- **Liquids, steam and glass:** model a simple stand-in (a stream mesh, a liquid surface inside the cup) so the painter knows where they are. Paint them last, since they rarely go wrong in shape and they hide detail. Let the video model animate flow and steam rather than painting every state.
- **A new keyframe with new poses** needs its own layered paint-back. Projections don't carry over to new poses.
- **Children's hands:** proportionally shorter fingers, a fuller palm, and no visible tendons or knuckle wrinkles. Use the engine's child body proportions; don't scale an adult hand down. Painters age small hands up (knuckle creases, veins, hair): say they are a child's, and show it, with age-matched free-licence photos (short plump fingers, dimpled knuckles) and a finished painting of the same child.
- **Faces out of frame:** still name each person by costume colour and screen side in every prompt.

## Hand checklist

1. Find stock photos of the gesture, and pick the 3 poses that best fit the scene emotionally. Use them as look-only reference for posing; for a hand close-up, also find free-licence photos to send as painter refs (section 5b).
   For a relaxed palm-up hand, pose the finger cascade from the photo: the little finger tucks beside the ring (curling it on a palm-up hand lifts it toward the lens).
2. Pose them in 3D with rigged bodies, with soft contact of 1–4 mm. Measure contact on the RENDERED mesh, not the solver's capsules (they can disagree by centimetres), and zoom-check every claimed contact in a 2x render. Run the physics drop test on every held object while posing, not only at the end: a hold that "looks right" often fails it (a tilted object's weight sits behind palms placed "under the base"). Sweep the few grip parameters against the hold check and wrist report in one batch.
   Render the held object from the shot camera and check it is visible and readable: a thin object (paper, card, leaf) posed edge-on is invisible in the guide and the painter will invent it. Turn it to face the camera where the grip allows.
3. Check the proportions against a real hand, in the rig and as the camera sees them:
   - the palm (wrist crease to the middle knuckle) is a little over half the hand's length, roughly 0.55;
   - the knuckle row is no wider than the palm;
   - the thumb's three bones keep natural ratios;
   - on screen, the middle finger is longest and the little finger clearly shortest (about 0.7 of the ring, ending near the ring's last joint). Foreshortening can make a correct rig read wrong: a splayed little finger lying across the view reads ring-sized;
   - fingers pointing about 40 degrees toward the lens read at about 0.64 of their length beside a full-width palm: a wide palm with short fat fingers, which reads as uncanny. Pose the fingers across the view, matched to a real stock photo: finger length about the palm's length, width about 1/5 of it.
4. Render a finger-identity colour map for yourself, not the painter (digits mode: a distinct colour per finger), and review it before painting: every digit visible, whose finger is whose where two hands meet, relative lengths.
5. Add the readability cues from section 2.
6. Choose a camera that shows every important finger at full length.
7. Paint in layers. Check every finger with the contour overlay before projecting each layer (and see the section 4 caveats).
8. Where a hand touches a repeated pattern (piano keys, a grid, a row of buttons), count the pattern in a zoomed crop of each take and compare it with the guide. Painters add or drop repeats. Send a straight-on diagram of the correct pattern plus a 2x render of it from the camera. If it must be exact, finish with the pattern as its own layer (section 4).
9. For motion, chain from the real last frame, use no end frame and a prompt that describes the motion, and name every limb by its costume and side.

## Appendix A: the toolkit (any project)

Everything below lives in `video-toolkit/` (https://github.com/jadeqwang/video-toolkit). Setup: `./setup_env.sh` (shared venv + node deps), then `hard-shots/setup.sh` (hand model, handsearch venv). Python: `video-toolkit/.venv/bin/python`.

- **3D guides:** `render/layout/` (three.js + Rapier/Jolt, rigged MakeHuman cast, render modes form/contour/lit/objid/depth, props pipeline, camera projection in `engine/paint.js`, hold and clip checks in `engine/holdcheck.mjs` / `engine/clipcheck.mjs`).
- **Painter:** `gen/codex/kf.py` (+ `r4lib.py`, `face_crops.py`, `faceless.py`) and `gen/cloudflare/gen.py` (Cloudflare gateway queue, spend cap). Account ids and secrets stay in each project.
- **Checks (`hard-shots/tools/`)** — run from the project root, or pass `--root DIR`. They read `<root>/media/layout/<set>/<SHOT>_*` (override `HARDSHOTS_LAYOUT_OUT`) and make missing object maps with `node <root>/layout/render.mjs` (override `HARDSHOTS_LAYOUT_RENDER`). Exit 0 PASS, 3 WARN, 2 FAIL unless noted:
  - `placecheck.py PAINTING --set S --shot X` (section 8); `claude` CLI for the judge.
  - `motioncheck.py CLIP [--spec S.motion.json] [--objid S/X] [--no-vlm]` (section 6); specs from `<root>/media/gen/specs/`, `<root>/tools/kf/motionspecs/` or `<root>/motionspecs/`; examples in `hard-shots/motionspecs/`. `motioncheck_synthcam.py` makes synthetic push-in test clips.
  - `contourfit.py check|align|gate PAINT CONTOUR` (section 4: fit before projecting; gate exits 1 on a misfit).
  - `regcomp.py BASE SRC MASK OUT` (register and paste one take's region into another; exits 1 on a poor fit or seam).
  - `handsearch/` (section 5b): free-licence hand photos, CLIP/DINOv2 re-rank, handedness and finger curl audit. Own venv under `~/.local/share/hard-shots/`.
- **Video QA:** `qa/generated-video/` (stutter scan, destutter, still-tail trim); `qa/` lip-sync measures.

## Appendix B: reference project

The method was built on one film (Proof). Its worked examples (full debugging logs, costs) and its own tool paths are kept privately with the owner; the toolkit tools above are the generic versions of the same tools.
