# qa/stills: automatic anatomy and physics check for painted stills

Built 19 Dec 2026 for the Industrial Revolution charcoals. Jade asked: "is there a model that can perceive these kinds
of errors so that I don't have to enumerate everything?" This folder holds the answer. A 3D check of the guide scene is
combined with several vision models reading zoomed crops of the painting. A finding counts only when two independent
sources agree.

| file | what |
|---|---|
| `guidecheck.py` | Blender, headless. Runs once per guide render; a guide is about 3-12 s. It finds every rigged human: an armature with a skinned body, UE/MPFB game-engine or MPFB default bone names. It measures the checks below and projects each fault to the guide camera as `uv`, in 0..1 of the frame. It also writes each person's projected skeleton, box and hand/head visibility. Camera, frame and scene come from the guide PNG's Blender metadata. |
| `run_guides.sh` | Runs `guidecheck.py` for every `sets/*/out/X.png` that has an `X_charcoal*.png`. It tries `set.blend` first, then the other blends in `out/` (exit 3 means the camera is not in that blend). Load: `nice`, `-t 4`, at most 2 of its own Blenders. |
| `stillcheck.py` | Checks the painted frame. `prep` makes the crops. `ask` sends them to the models. `merge` applies the consensus rule and writes `annotated.jpg`, `findings.json` and `findings.md`. `index` writes `index.html`. `run` does prep, ask and merge in one go. |
| `batch.py` | Runs a frame list (`frames.json`) a few frames at a time, then writes the index. |
| `calibrate.py` | Scores the frames that carry `calibration_truth.json` (the known faults as boxes). Writes `calibration.md`. |
| `models/pose_landmarker_full.task` | MediaPipe Pose (Apache-2.0), used for the optional pose-drift check. |

## 3D guide check (`guidecheck.py`)

- **joint:** angles against normal active range of motion, plus about 10 degrees of tolerance (`LIMITS`). Severity is warn up to 15 degrees over, fail beyond that.
  - Shoulder: extension behind the body, adduction across the body.
  - Elbow and knee: signed, so hyperextension shows as negative.
  - Wrist: flexion and deviation, in the forearm frame.
  - Fingers: MCP, PIP and DIP bend, signed about the hand's flexion axis; MCP spread; thumb as unsigned bend.
  - Hip: flexion and abduction.
  - Neck: flexion, lateral bend and rotation, head against chest.
  - The anatomical axes come from the rest pose: forward from the eye bones, palm side from the finger curl.
- **limb_len:** left and right arm or leg chain length differ by more than 3 %.
- **sleeve:** an open edge of a worn garment within 10 cm of the shoulder stands more than 15 mm off the skin and every other garment of that person.
- **intersect:** the body passes into a prop or another body. Uses BVH overlap, then the signed depth of the overlapping body vertices. Flagged at more than 10 mm, fail at more than 25 mm. Also checks a hand or forearm inside the person's own torso. Worn garments are skipped: objects that hug the skin, or have garment names, even when they are not parented to the rig.
- **contact:** for each hand near a prop, real contact is 0-5 mm with no deep penetration.
  - A hand more than 10 mm inside a prop is `through`.
  - A hand whose nearest prop is 5-25 mm away, touching nothing, is `hovering`.
- **support:** a contact graph of every visible object in frame, with 5 mm tolerance. A connected group with no anchor is reported if its nearest gap is at least 12 mm. Anchors are anything large, floor, wall or ground, a person, or anything crossing the frame edge.

## Painted-frame check (`stillcheck.py`)

1. **Crops.**
   - Six overlapping tiles at about 2.2-2.4x.
   - For each person (up to 8): a head, shoulders and arms crop, boxed from the guide's projected skeleton.
   - For each in-frame hand (up to 12): a crop at up to 5x, visible hands first.
   - Frames without a guide get tiles only.
2. **Models.** Each crop gets the same fixed checklist (`CHECKLIST`; `HAND_Q` for hand crops). Answers are JSON faults with a category and a position in the crop, mapped back to the frame. Categories: fingers, arm_attach, grip, gaze, floating, limbs, merged, other.
   - `gemma`: Gemma 4 26B on Cloudflare Workers AI. Very cheap, and the most sensitive judge, but also the most generous.
   - `qwen`: Qwen 3.8 27B on Cloudflare Workers AI. Paid, about $0.003 per crop. Every call is logged to `SPEND.md` and `_spend.jsonl`, with a hard cap (`STILLS_SPEND_CAP`, default $4.50).
   - `astra`: OpenAI through `codex exec -i ...`, one call per frame with every crop attached. Runs on the plan.
   - `fable`: Claude Fable. When the alt account is out of limit, run `FABLE_MODE=file` and have in-session Fable agents follow each frame's `fable_brief.txt`; they write `fable_result.json` (19 Dec run). Otherwise it runs on the command-line alt account (`brief/fable.sh` in tmux session `qa-stills`). It reads the crop paths with Read and writes `fable_result.json`. Runs on the plan.
3. **Consensus.** Findings within `R_AGREE` (6 % of frame width) are clustered; gaze only matches gaze. A cluster is **kept** when two different models flag it, or one model plus a visible 3D guide fault within 1.5 x R. Everything else stays in `findings.json` as `unconfirmed` and is listed at the end of `findings.md`.
4. **Pose drift** (advisory). MediaPipe Pose on each person crop, against the guide's projected shoulders, elbows, wrists, hips, knees and ankles. A joint more than 0.2 body-heights away is listed.

## Run it (industrial)

    PY=/home/jade/Documents/video-toolkit/.venv/bin/python; T=/home/jade/Documents/video-toolkit/qa/stills
    $T/run_guides.sh /home/jade/Documents/industrial/brief/sets /home/jade/Documents/industrial/brief/qa/stills/_guide
    cd /home/jade/Documents/industrial/brief/qa/stills
    $PY $T/batch.py frames.json --parallel 3            # all frames, all three models
    $PY $T/calibrate.py .                                 # hit rate / false alarms on the calibration frames
    $PY $T/stillcheck.py index .                          # index.html (open from the file, no server)
    # one new frame:
    $PY $T/stillcheck.py run NEW_charcoal.png --guide-json _guide/<set>__hero.json --out <set>/NEW_charcoal

Answers are cached in each frame's `answers.json`. Re-running `ask` only asks for what is missing. Delete a model's
key to re-ask it.

## Calibration (19 Dec 2026, `brief/qa/stills/calibration.md`)

The calibration frames were ginhouse v2-v5, atelier v2 and pressroom v2/v3, with the current ginhouse, atelier and pressroom frames as known-good. The consensus rule caught **9 of 11** known faults. It missed the young man's torn arm in ginhouse v4 and the long pinch hand in pressroom v3. It raised **6 kept findings on the known-good frames**: 5 on ginhouse, 1 on pressroom. Most are "indistinct or fused small hand" calls, and some of them are arguably real.

Astra (codex, gpt-6.3-astra) flagged nothing on any frame, even with describe-first prompts and 8-image chunks. Its notes are sensible, but its verdicts are always clean, so in practice it is a non-voter. Gemma is the most sensitive single source (11/11). The prompts make every model describe the hands first; that raised both the Qwen and the codex sensitivity on the test hand.

## Limits

- The 3D check measures the guide, not the painting. A guide fault is where the painter is most likely to go wrong, and it is what backs a single-model painted finding.
- The models are weakest on small hands seen whole-frame. That is why the hand crops exist: on the calibration frames, the weigher's hand through the beam was invisible to Qwen at tile scale and found at once in a 4x hand crop.
- Old versions of a frame are checked against the current guide's person and hand boxes, which is fine while the camera is unchanged.

## Spend cap
Jade, 19 Dec 2026: the checker budget for the industrial project is raised to $20 in total (Workers AI). Spent so far is in /home/jade/Documents/industrial/brief/qa/stills/_spend.jsonl; log runs in film/iii/media/gen/SPEND.md.
