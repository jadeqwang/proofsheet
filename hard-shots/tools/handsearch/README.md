# handsearch: free-licence hand reference photos

Finds real, freely licensed photos of a hand in roughly a given pose, to send to an image model as
references for painted hands (hard-shots skill, section 5b). Project-independent: every path is an
argument; the only fixed location is the tool home `~/.local/share/hard-shots/` (override with
`HARD_SHOTS_HOME`).

Layout: `venv/` (Python 3.12 env), `models/hand_landmarker.task` (MediaPipe model) under the home;
scripts and `requirements.txt` here.

## Install (recreate; never copy a venv)

```
uv venv -p 3.12 ~/.local/share/hard-shots/venv
VIRTUAL_ENV=~/.local/share/hard-shots/venv uv pip install --index-strategy unsafe-best-match \
    -r /home/jade/Documents/video-toolkit/hard-shots/tools/handsearch/requirements.txt
mkdir -p ~/.local/share/hard-shots/models
curl -L -o ~/.local/share/hard-shots/models/hand_landmarker.task \
  https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task
```

- `--index-strategy unsafe-best-match` is needed because requirements.txt adds the CPU-only PyTorch
  index (smaller than CUDA wheels; CPU is enough).
- Model: MediaPipe HandLandmarker float16, Google, Apache-2.0
  (https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker). Other models used:
  OpenAI CLIP ViT-L-14 via open_clip (MIT), facebook/dinov2-base (Apache-2.0); both download from the
  Hugging Face hub on first run (cached in `~/.cache/huggingface`, needs network the first time).
- Versions pinned in `requirements.txt` are the ones used 2026-11-28.

Run everything as `PY=~/.local/share/hard-shots/venv/bin/python; $PY -I <script> ...`
(`-I` so downloaded folders cannot shadow imports; run from a scratch dir, not a download dir).

## Method

1. **Crop** the painted (or guide) hand and its cuff only, about 1024 px wide: `query_crop.jpg`.
2. **Gather** free-licence candidates (Openverse + Wikimedia Commons; no keys): `gather.py`.
3. **Re-rank** by CLIP and DINOv2 similarity to the crop AND its mirror, plus MediaPipe pose distance and
   finger-extension pattern: `rank.py`. The ranking finds "a palm photo", not the exact pose, and drawings
   and engravings rank high (the query is a painting).
4. **Eye pass** over the top 25-30 with `sheet.py`. Drop drawings, back-of-hand shots, watermarked
   images, and photos with other people's hands (crop or inpaint them out).
5. **Handedness check on the UNMIRRORED photo** with `hands.py`. MediaPipe Tasks labels the subject's own
   hand on an unmirrored image; a mirrored image reads the opposite. Confirm on a hand you know (e.g.
   the painting of a known rig hand), and cross-check with the 2D thumb-side rule (`2Dcross +` = left
   hand, palm to camera). If a second person's hand is detected instead (a baby on a palm), inpaint it
   out and retest.
6. **Mirror** the photo if its hand is the wrong one for the shot (not for POV shots of the subject's own
   hands: search for the offering gesture and rotate 180 degrees instead).
7. **Calibrate finger curls**: `hands.py` prints per-finger MCP/PIP/DIP bend angles and extension.
   Use them (direction only; the numbers are noisy) to pose the 3D rig's fingers, then re-render guides.
8. **Credit and record**: keep `meta.jsonl` / rank.json (licence, creator, page URL) and credit each
   photo used.

## Scripts

- `gather.py OUTDIR ["query one|query two"]`: writes `OUTDIR/meta.jsonl` and `OUTDIR/<id>.jpg`
  thumbnails (Openverse licences by, by-sa, cc0, pdm; Commons CC0/PD/BY/BY-SA, NC/ND dropped). Default
  queries are palm-up hand phrases; the optional second arg replaces them. Keep the sleeps: Commons 429s.
  Use a fresh empty OUTDIR.
- `rank.py QUERY.jpg CANDDIR OUT.json [MODEL.task|none]`: CPU, about 3 min per 440 images. Model defaults
  to `$HARD_SHOTS_HOME/models/hand_landmarker.task`; `none` skips MediaPipe. OUT.json has
  `query_hands` and `rows` (clip, dino, embed, combined, pose_dist, ext, mp_hand, licence, urls...).
- `sheet.py RANK.json KEY N OUT.jpg [id,id,...]`: contact sheet of top N by KEY (`embed`, `clip`, `dino`,
  `combined`, `pose_dist`) or of the listed ids.
- `hands.py [--model M] [--debug-dir DIR] IMG...`: handedness (original and mirror, 4 rotations), palm
  cross sign, per-finger curl angles and extension. `--debug-dir` writes skeleton overlays.
- `final.py RANK.json BIGDIR QUERY.jpg OUTDIR PICKS.json [TITLE]`: result sheet and the chosen
  full-size photos copied out. PICKS.json format in the docstring; example in
  `examples/picks_example.json`.

## Licence and credit caveats

- Only CC0, PD, CC BY and CC BY-SA candidates are gathered; the search filter is not proof. Check the
  source page, and watch for laundered licences (watermarked "CC" copies, re-uploads by other users).
  Prefer the original uploader's page.
- CC BY / BY-SA need credit; BY-SA derivatives must stay BY-SA. CC0/PD need none (credit anyway).
- Stock previews (Shutterstock, iStock, etc.), NC and ND images are look-only: never send to a model.
- Unsplash, Pexels and Pixabay refuse scripted search; browse them by hand.
- Photos of identifiable people: crop to the hand only.
- MediaPipe landmarks detect in only ~13% of stock photos and finger ratios are noisy; treat as hints.
- Routes not done: reverse image search (Google Lens, Bing Visual Search) needs a manual upload.
