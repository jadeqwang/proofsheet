# hard-shots

Method and tools for AI image/video shots that models usually get wrong: hands touching or holding things, bodies in
contact, occluded limbs, feet, exact patterns (piano keys), and continuity of sets, props and costumes across takes.

- **`PLAYBOOK.md`**: the method (master copy). Sections 0-4, 6 and 8 apply to any hard shot; 5, 5b and the hand
  checklist are for hands. Appendix A maps every step to toolkit tools; Appendix B is the reference project (Proof).
- **Claude skill:** `./sync_skill.sh` writes `~/.claude/skills/hard-shots/SKILL.md` = `skill_frontmatter.md` + `PLAYBOOK.md`.
  Edit `PLAYBOOK.md`, then re-run it. The skill holds no tools. If `private/PROOF_NOTES.md` exists (the reference film's
  worked examples and tool paths; git-ignored), it is appended to the skill too.
- **Setup:** `../setup_env.sh` (shared venv + node deps), then `./setup.sh` (MediaPipe hand model into `models/`,
  handsearch venv under `~/.local/share/hard-shots/`). The checks' judges call the `claude` CLI (Claude Code) on PATH.

## What you need for the method

| Step | Where |
|---|---|
| 3D set, rigged human bodies, guide renders (form / contour / lit / objid / depth), camera projection for layered paint-back, hold + clip physics checks | `../render/layout/` (or Blender + MPFB; see PLAYBOOK "Starting in a new project") |
| Painter (gpt-image via Cloudflare gateway or Codex in tmux) | `../gen/codex/kf.py`, `../gen/cloudflare/` (your own account ids / keys) |
| Video model (Seedance etc.) queue + spend cap | `../gen/cloudflare/gen.py` |
| Placement check of a painting against the 3D model | `tools/placecheck.py` |
| Motion check of a video take | `tools/motioncheck.py` (+ `motioncheck_synthcam.py` test clips; spec examples in `motionspecs/`) |
| Painting-to-guide contour fit before projecting | `tools/contourfit.py` |
| Registered paste of part of one take into another | `tools/regcomp.py` |
| Free-licence real hand photos as painter refs | `tools/handsearch/` (own README) |
| Stutter / still-tail QA of generated video | `../qa/generated-video/` |

## Project layout the checks expect

Run from the project root or pass `--root DIR` (env `HARDSHOTS_ROOT`). Without either they walk up from the current
directory to the first folder with `layout/render.mjs` or `media/layout/`.

- Guide renders: `<root>/media/layout/<set>/<SHOT>_{objid.png,objid.json,lit.png,depth.png,contour.png}`
  (`HARDSHOTS_LAYOUT_OUT` overrides the folder). Any renderer can write them; formats in each tool's docstring.
- Missing object maps are made with `node <root>/layout/render.mjs --set S --shots X --modes objid --nojson`
  (`HARDSHOTS_LAYOUT_RENDER` points at another renderer script).
- Motion specs: `<root>/media/gen/specs/`, `<root>/tools/kf/motionspecs/` or `<root>/motionspecs/`.

Exit codes for placecheck / motioncheck: 0 PASS, 3 WARN, 2 FAIL. contourfit `gate` and regcomp exit 1 on a misfit.

## Provenance

Copied 2026-12-17 from the reference film's `tools/kf/` and the old skill folder (`handsearch/`, `examples/`); changed to
find the project root generically, use this folder's hand model, and neutralise scene-specific names in comments. `../gen/codex/placecheck.py` and
`../qa/generated-video/motioncheck*.py` are symlinks here. Models: MediaPipe HandLandmarker (Google, Apache-2.0);
handsearch downloads CLIP ViT-L-14 (MIT) and DINOv2-base (Apache-2.0) on first run.
