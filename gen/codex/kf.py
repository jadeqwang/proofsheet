#!/usr/bin/env python3
"""One image from one prompt, for Proof's sheets and keyframes. Writes the image and a .txt sidecar beside it.

    PY=/home/jade/Documents/video-toolkit/.venv/bin/python
    $PY tools/kf/kf.py --out media/keyframes/attic/x.jpg --prompt-file p.txt --ref a.jpg:"what it is" --ref b.jpg
                                                # DEFAULT route gpt26 = openai/gpt-image-2.6-sunburst (paid, ~$0.36-0.40)
    $PY tools/kf/kf.py --route gpt2  ...        # openai/gpt-image-2 on Cloudflare, 3072x1728, quality high (paid, ~$0.30)
    $PY tools/kf/kf.py --route codex ...        # Codex image_gen in tmux (on plan, <=5 refs)
    $PY tools/kf/kf.py --route nbp   ...        # google/nano-banana-pro 4K, at most 3 refs (paid)
    routes: gpt26 (default; alias gpt26s) | gpt2 | codex | auto | nbp | nb21 | seedream | flux | kling | krea
    (--dry prints the composed prompt)
    After a paint, the take is checked against the 3D model (tools/kf/placecheck.py) when a ref is a set render
    media/layout/<set>/<SHOT>_<mode>.png, or with --placecheck <set>/<SHOT>; --no-placecheck skips it. The verdict
    (PASS / FAIL + failed objects) is appended to the sidecar .txt; a FAIL take is not offered (repaint or fix it).

Routes
  gpt26   DEFAULT (Jade 2026-11-29: "Make gpt-image-2.6 the painter ... as the default for everything").
          openai/gpt-image-2.6-sunburst on Cloudflare: quality xhigh, complexity high, 3072x1728 (the catalog card lists only
          1536x1024 but 3072x1728 is accepted, so cf.py's schema check is skipped for this route), up to 16 refs, refs
          re-encoded to JPEG (q90, <= 2048 px) under work/kf_logs/_jpg/. On a refusal or error it falls back to gpt2 once,
          prints it, appends a line to work/kf_logs/fallback.jsonl and names both in the sidecar. Never falls back past the
          spend cap. Settings from a bake-off of the routes on one shot.
  codex   Codex's built-in image generation (on Jade's plan, no per-call cost), run inside tmux session `proof-kf`
          (one window per job, closed when done). Returns 1672x941. This script blocks until the file exists.
  others  Cloudflare unified catalog through tools/gen/cf.py (spend cap in tools/gen/spend.py).

Rules that hold for every call (HANDOFF.md): only generated sheets, renders of the 3D sets, or earlier outputs of this
script may be passed as --ref. Never anything under inputs/refs_chaosmonkey/source_refs or a real photograph, with one
exception: free-licence hand photos kept under an `_audit/hand_search/` folder (CC0 / CC BY / CC BY-SA, credited in
docs/credits_tools.md; see docs/HARD_SHOTS_PLAYBOOK.md). The sidecar .txt lists such refs as photos.
"""
import argparse
import json
import os
import shlex
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools", "gen"))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cloudflare"))   # toolkit: gen/cloudflare/{cf,cfauth}.py
LOGS = os.path.join(ROOT, "work", "kf_logs")
SESSION = os.environ.get("KF_SESSION", "proof-kf")   # KF_SESSION=proof-kf2 for a separate round
LIMIT_FLAG = os.path.join(LOGS, "CODEX_LIMIT_HIT")   # written when Codex reports its plan limit; --route auto then goes to gpt2
FORBIDDEN = ("source_refs", "/character sheets/", "private_photos", "refs_photos_", "art style inspo", "/_superseded/") + tuple(
    s for s in os.environ.get("KF_FORBIDDEN", "").split(":") if s)   # real photos, and sheets replaced by newer ones; extend with
                                                                       # KF_FORBIDDEN=path_part:path_part (any ref path containing one is refused)

PHOTO_OK = ("/_audit/hand_search/",)   # free-licence photo refs only; used just to label the sidecar, FORBIDDEN is unchanged

DEFAULT_ROUTE = "gpt26"
FALLBACK_ROUTE = "gpt2"
ALIASES = {"gpt26s": "gpt26"}
NOCHECK = {"gpt26"}      # cf.validate() would reject 3072x1728 (card lists 1536x1024); the gateway accepts it
JPEG_REFS = {"gpt26"}    # big PNG payloads caused HTTP 500s on the gateway

CF = {
    "gpt26": ("openai/gpt-image-2.6-sunburst", lambda p, refs: {"prompt": p, "size": "3072x1728", "quality": "xhigh", "complexity": "high", **({"images": refs} if refs else {})}, 16),
    "gpt2": ("openai/gpt-image-2", lambda p, refs: {"prompt": p, "size": "3072x1728", "quality": "high", **({"images": refs} if refs else {})}, 16),
    "nbp": ("google/nano-banana-pro", lambda p, refs: {"prompt": p, "aspect_ratio": "16:9", "image_size": "4K", **({"image_input": refs} if refs else {})}, 3),
    "nb21": ("google/nano-banana-2.1", lambda p, refs: {"prompt": p, "aspect_ratio": "16:9", "resolution": "4K", **({"image_input": refs} if refs else {})}, 3),
    "seedream": ("bytedance/seedream-5-pro", lambda p, refs: {"prompt": p, "size": "2560x1440", "watermark": False, **({"image": refs} if refs else {})}, 10),
    "flux": ("black-forest-labs/flux-2-max", lambda p, refs: {"prompt": p, "width": 1920, "height": 1088, **({"input_images": refs} if refs else {})}, 8),
    "kling": ("klingai/kling-v4-image", lambda p, refs: {"prompt": p, "aspect_ratio": "16:9", **({"images": refs} if refs else {})}, 10),
    "krea": ("krea/krea-3", lambda p, refs: {"prompt": p, "aspect_ratio": "16:9", "resolution": "2K", **({"image_urls": refs} if refs else {})}, 8),
}


def tmux(*a, check=True):
    return subprocess.run(["tmux", *a], capture_output=True, text=True, check=check)


def run_codex(prompt, refs, out, timeout=1500):
    os.makedirs(LOGS, exist_ok=True)
    job = os.path.splitext(os.path.basename(out))[0] + f"_{int(time.time()) % 100000}"
    png = os.path.splitext(out)[0] + ".codex.png"
    if os.path.exists(png):
        os.remove(png)
    order = "; ".join(f"attached image {i + 1} = {os.path.basename(p)}" for i, (p, _) in enumerate(refs))
    task = ("Use the built-in image_gen tool (do not write code to draw it) to make exactly ONE 16:9 landscape image at the "
            "largest size it offers." + (f" The attached images are references in this order: {order}." if refs else "")
            + f" Prompt for the image:\n\n{prompt}\n\nSave the generated image to {png} . Do not write or change any other "
            "file. Reply with the saved path only.")
    if os.environ.get("KF_VERBATIM") == "1":   # 2026-11-27 face-drift fix: no paraphrase, no ref subset
        if len(refs) > 5:
            raise SystemExit(f"codex image_gen takes at most 5 refs, got {len(refs)} ({out})")
        paths = ", ".join(json.dumps(os.path.abspath(p)) for p, _ in refs)
        task = ("Call the built-in image_gen tool exactly once (do not write code to draw it) to make exactly ONE 16:9 "
                "landscape image at the largest size it offers. Pass referenced_image_paths EXACTLY this list, all of them, "
                f"in this order: [{paths}]. Pass the prompt between the markers below as the image_gen prompt VERBATIM: "
                "copy it character for character; do not shorten, summarise, reword, reorder or add to it.\n\n"
                f"<<<PROMPT\n{prompt}\nPROMPT>>>\n\nSave the generated image to {png} . Do not write or change any other "
                "file. Reply with the saved path only.")
    tf = os.path.join(LOGS, job + ".task.txt")
    with open(tf, "w") as f:
        f.write(task)
    log, done = os.path.join(LOGS, job + ".log"), os.path.join(LOGS, job + ".done")
    cmd = "codex exec -s workspace-write --skip-git-repo-check -C " + shlex.quote(ROOT) + ' "$(cat ' + shlex.quote(tf) + ')"'
    for p, _ in refs:
        cmd += " -i " + shlex.quote(p)
    cmd += f" < /dev/null > {shlex.quote(log)} 2>&1; echo rc=$? > {shlex.quote(done)}"
    if tmux("has-session", "-t", SESSION, check=False).returncode != 0:
        tmux("new-session", "-d", "-s", SESSION, "-c", ROOT)
    tmux("new-window", "-d", "-t", SESSION + ":", "-n", job[:24], "-c", ROOT, cmd)
    t0 = time.time()
    while not os.path.exists(done):
        if time.time() - t0 > timeout:
            raise SystemExit(f"FAIL timeout {out} (log {log})")
        time.sleep(3)
    if not os.path.exists(png):
        tail = open(log, errors="replace").read()[-600:] if os.path.exists(log) else ""
        if "usage limit" in tail:
            with open(LIMIT_FLAG, "w") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M") + "\n" + tail)
            raise CodexLimit(tail)
        raise SystemExit(f"FAIL no image {out}: {tail}")
    if out.lower().endswith((".jpg", ".jpeg")):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", png, "-q:v", "2", out], check=True)
        os.remove(png)
    else:
        os.replace(png, out)
    return f"codex image_gen (headless codex exec in tmux session {SESSION}; on plan, $0)"


class CodexLimit(Exception):
    pass


class GenFailed(Exception):
    """A paid model call failed (refusal, moderation, HTTP error). Only this triggers the gpt26 -> gpt2 fallback."""


def jpg_ref(path):
    """JPEG copy of a ref (q90, longest side <= 2048), cached under work/kf_logs/_jpg/ (as _v1d_r15/paint.py does)."""
    from PIL import Image
    rel = os.path.relpath(path, ROOT) if path.startswith(ROOT) else path.lstrip("/")
    dst = os.path.join(LOGS, "_jpg", rel.replace("/", "__").rsplit(".", 1)[0] + ".jpg")
    if not os.path.exists(dst) or os.path.getmtime(dst) < os.path.getmtime(path):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        im = Image.open(path).convert("RGB")
        im.thumbnail((2048, 2048), Image.LANCZOS)
        tmp = dst + f".{os.getpid()}.tmp.jpg"
        im.save(tmp, quality=90)
        os.replace(tmp, dst)     # atomic: other agents may share the cache
    return dst


def run_cf(route, prompt, refs, out, tag):
    import cf
    model, build, cap = CF[route]
    if len(refs) > cap:
        raise SystemExit(f"{route} takes at most {cap} refs, got {len(refs)}")
    inp = build(prompt, ["file:" + (jpg_ref(p) if route in JPEG_REFS else p) for p, _ in refs])
    stem, ext = os.path.splitext(out)
    try:
        paths = cf.generate(model, inp, stem, tag=tag, check=route not in NOCHECK)          # extension sniffed
    except Exception as e:                                   # the model refused or errored (cf.py logged ok=false)
        raise GenFailed(f"{type(e).__name__}: {e}") from e
    got = paths[0]
    if os.path.splitext(got)[1].lower() != ext.lower():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", got, "-q:v", "2", out], check=True)
        os.remove(got)
    est, why = cf.estimate(model, inp)
    return f"{model} via Cloudflare (est ${est}: {why})"


def run_paid(route, prompt, refs, out, tag):
    """run_cf, and for the default route a single logged fallback to gpt2 on a refusal or error (never on the spend cap,
    a bad argument or Ctrl-C: those raise SystemExit / KeyboardInterrupt and pass straight through)."""
    if route != DEFAULT_ROUTE:
        return run_cf(route, prompt, refs, out, tag)
    try:
        return run_cf(route, prompt, refs, out, tag)
    except GenFailed as e:
        err = str(e)[:600]
        print(f"{route} failed ({err}); falling back to {FALLBACK_ROUTE}", flush=True)
        os.makedirs(LOGS, exist_ok=True)
        with open(os.path.join(LOGS, "fallback.jsonl"), "a") as f:
            f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "out": os.path.relpath(out, ROOT), "tag": tag,
                                "from": CF[route][0], "to": CF[FALLBACK_ROUTE][0], "error": err}) + "\n")
        how = run_cf(FALLBACK_ROUTE, prompt, refs, out, tag)
        return f"{how} [FALLBACK: {CF[route][0]} failed: {err[:200]}]"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--route", default=DEFAULT_ROUTE, choices=["codex", "auto", *CF, *ALIASES],
                    help=f"default {DEFAULT_ROUTE} (openai/gpt-image-2.6-sunburst; falls back to gpt2 on refusal/error). "
                         "auto = codex until its plan limit is hit (flag file in work/kf_logs), then gpt26")
    ap.add_argument("--out", required=True)
    ap.add_argument("--prompt-file")
    ap.add_argument("--prompt")
    ap.add_argument("--ref", action="append", default=[], help="path[:what the image is for]")
    ap.add_argument("--tag", default="kf")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--no-snap", action="store_true", help="do not copy set-render refs (media/layout) beside the painting; hashes are still recorded")
    ap.add_argument("--placecheck", default="auto",
                    help="object-placement check of the take against the 3D model (tools/kf/placecheck.py), result appended to the "
                         "sidecar: 'auto' (default) = when a ref is a set render media/layout/<set>/<SHOT>_<mode>.png; "
                         "'<set>/<SHOT>' = that shot; 'off' = skip (also --no-placecheck)")
    ap.add_argument("--no-placecheck", dest="placecheck", action="store_const", const="off")
    a = ap.parse_args()
    out = a.out if os.path.isabs(a.out) else os.path.join(ROOT, a.out)
    body = a.prompt if a.prompt else open(a.prompt_file).read().strip()
    refs = []
    for r in a.ref:
        p, _, what = r.partition(":")
        p = p if os.path.isabs(p) else os.path.join(ROOT, p)
        if not os.path.exists(p):
            raise SystemExit(f"missing ref {p}")
        if any(x in p for x in FORBIDDEN):
            raise SystemExit(f"refused: {p} is a real-photo location and must not be sent to a service")
        refs.append((p, what))
    lead = ""
    if refs:
        lead = "REFERENCE IMAGES. " + " ".join(f"Image {i + 1}: {w or os.path.basename(p)}." for i, (p, w) in enumerate(refs)) + "\n\n"
    prompt = lead + body
    if a.dry:
        print(prompt)
        return
    if os.path.exists(out) and not a.force:
        raise SystemExit(f"exists: {out} (use --force, or bump the version in the name)")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    t0 = time.time()
    route = ALIASES.get(a.route, a.route)
    if route == "auto":
        route = DEFAULT_ROUTE if os.path.exists(LIMIT_FLAG) else "codex"
    try:
        how = run_codex(prompt, refs, out) if route == "codex" else run_paid(route, prompt, refs, out, a.tag)
    except CodexLimit as e:
        if a.route != "auto":
            raise SystemExit(f"FAIL codex usage limit {out}: {e}")
        print(f"codex plan limit hit; falling back to {DEFAULT_ROUTE}", flush=True)
        how = run_paid(DEFAULT_ROUTE, prompt, refs, out, a.tag)
    photos = [p for p, _ in refs if any(x in p for x in PHOTO_OK)]
    kind = ("generated sheets and set renders only, no photos" if not photos else
            f"{len(photos)} free-licence photo ref(s) marked [photo], the rest generated sheets and set renders")
    # 2026-11-29 (kitchen coherence): every ref gets its content hash in the sidecar, and set renders (media/layout/..., which
    # every re-render overwrites) are copied, content-addressed, to <out dir>/_guides/<sha12>_<name>, so the exact guides a
    # take was painted from stay beside it. --no-snap turns the copy off; the hashes are always written.
    import hashlib, shutil
    sha = {p: hashlib.sha256(open(p, "rb").read()).hexdigest()[:12] for p, _ in refs}
    snap = {}
    if not a.no_snap:
        for p, _ in refs:
            if os.sep + os.path.join("media", "layout") + os.sep in p:
                d = os.path.join(os.path.dirname(out), "_guides")
                os.makedirs(d, exist_ok=True)
                q = os.path.join(d, f"{sha[p]}_{os.path.basename(p)}")
                if not os.path.exists(q):
                    shutil.copy2(p, q)
                snap[p] = os.path.relpath(q, ROOT)
    with open(os.path.splitext(out)[0] + ".txt", "w") as f:
        f.write(f"route: {how}\ndate: {time.strftime('%Y-%m-%d %H:%M')}\nreferences ({kind}):\n"
                + "".join(f"  image {i + 1}: {os.path.relpath(p, ROOT)}" + ("  [photo]" if p in photos else "") + f"  sha256:{sha[p]}" + (f"  snapshot:{snap[p]}" if p in snap else "") + (f"  [{w}]" if w else "") + "\n" for i, (p, w) in enumerate(refs))
                + f"\n{prompt}\n")
    print(f"OK {os.path.relpath(out, ROOT)} ({time.time() - t0:.0f}s) {how}", flush=True)
    # 2026-11-29 (Jade, MG1b_mid_v5 "wrong furniture in the wrong place"): every take painted from a set render is checked
    # object by object against the 3D model before anyone offers it (docs/HARD_SHOTS_PLAYBOOK.md, "Placement check").
    pc = placecheck_target(a.placecheck, refs)
    if pc:
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import placecheck
            r = placecheck.run(out, pc[0], pc[1])
            line = (f"placecheck: {r['verdict']} vs {pc[0]}/{pc[1]} ({r['model']}, x{r['runs']}, ${r['cost_usd']})"
                    + (f" failed: {', '.join(r['failed_objects'])}" if r["failed_objects"] else "")
                    + (f" extras: {'; '.join(str(e.get('kind')) for e in r['extras'])}" if r["extras"] else "")
                    + f"  sheet: {r['sheet']}  json: {r['json']}\n")
        except Exception as e:  # noqa: BLE001  the check never loses a paid take
            line = f"placecheck: ERROR {type(e).__name__}: {str(e)[:300]}\n"
        with open(os.path.splitext(out)[0] + ".txt", "a") as f:
            f.write("\n" + line)
        print(line.strip(), flush=True)


def placecheck_target(spec, refs):
    """(set, shot) for the placement check, or None. spec: auto | off | <set>/<SHOT>."""
    if not spec or spec == "off":
        return None
    if spec != "auto":
        st, _, sh = spec.partition("/")
        return (st, sh) if sh else None
    import re
    for p, _ in refs:
        m = re.search(r"media/layout/([^/]+)/(?!beam_)(.+?)_(line|flat|depth|label|lit|form|contour|light|colour|objid)\.(png|jpg)$", p)
        if m:
            return m.group(1), m.group(2)
    return None


if __name__ == "__main__":
    main()
