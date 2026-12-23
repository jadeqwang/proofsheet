#!/usr/bin/env python3
"""stillcheck: find anatomy and physics faults in a painted still (charcoal, keyframe) without enumerating them by hand.

    PY=/home/jade/Documents/video-toolkit/.venv/bin/python
    $PY stillcheck.py prep   FRAME.png --guide-json G.json --out DIR      tiles (2-3x zoom) + one crop per person
    $PY stillcheck.py ask    DIR --models qwen,astra,fable [--fable-mode alt|wait] [--jobs N]
    $PY stillcheck.py merge  DIR                                          consensus + annotated.jpg + findings.json/.md
    $PY stillcheck.py index  ROOT                                         ROOT/index.html over every DIR below ROOT
    $PY stillcheck.py run    FRAME.png --guide-json G.json --out DIR --models ...   prep + ask + merge

Why (Jade, 19 Dec 2026): "is there a model that can perceive these kinds of errors so that I don't have to enumerate
everything?" Painters copy whatever the guide shows and invent the rest: arms torn from sockets, hands through beams,
hats hovering over people. One vision model misses many of these and invents others, so:

  1. The frame is cut into overlapping tiles, each shown at ~2.4x, plus one crop per person (boxes from the 3D guide's
     projected skeleton, guidecheck.py), so small hands are big enough to count fingers on.
  2. Two or three different vision models answer the same fixed checklist per figure (CHECKLIST below):
       qwen   Qwen 3.8 27B on Cloudflare Workers AI (paid, ~$0.005/image; every call logged to SPEND.md)
       astra  OpenAI via `codex exec -i` (plan)
       fable  Claude Fable via the command-line alt account (`brief/fable.sh`, tmux), reading the crops with Read
  3. A finding is KEPT only if at least two different models flag it at the same place (within R_AGREE of the frame
     width; gaze only matches gaze), or one model flags it next to a fault the 3D guide check found (guide-backed).
     Single-model findings stay in findings.json as `unconfirmed` and are not drawn.
  4. Optional pose drift: MediaPipe Pose on each person crop against the guide's projected joints (advisory).
Output per frame: DIR/annotated.jpg (numbered red circles = kept findings, small orange G# = guide faults in view),
DIR/findings.json, DIR/findings.md. `index` writes one self-contained index.html (no server needed).
"""
import argparse, base64, concurrent.futures as cf_, hashlib, io, json, math, os, re, subprocess, sys, time, glob, shutil
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
TILE_ZOOM = 2.4          # tile side = frame width / TILE_ZOOM, shown at TILE_PX
TILE_PX = 1536
R_AGREE = 0.06           # findings within this fraction of the frame width are the same place
MAX_PEOPLE = 8
MAX_HANDS = 12
SPEND_MD = os.environ.get("STILLS_SPEND_MD", "/home/jade/Documents/industrial/film/iii/media/gen/SPEND.md")
SPEND_CAP = float(os.environ.get("STILLS_SPEND_CAP", "4.5"))   # USD, summed over STILLS_LEDGER
LEDGER = os.environ.get("STILLS_LEDGER", "/home/jade/Documents/industrial/brief/qa/stills/_spend.jsonl")
FABLE_SH = os.environ.get("STILLS_FABLE_SH", "/home/jade/Documents/industrial/brief/fable.sh")
FABLE_DIR = os.environ.get("STILLS_FABLE_DIR", "/home/jade/Documents/industrial/brief/fable")
CF_GEN = os.environ.get("STILLS_CF_GEN", "/home/jade/Documents/industrial/film/iii/tools/gen")
QWEN = "@cf/qwen/qwen3.8-27b"
QWEN_PRICE = (0.45, 3.2)  # USD per M input / output tokens (Workers AI catalog, 19 Dec 2026)
GEMMA = "@cf/google/gemma-4-26b-a4b-it"
GEMMA_PRICE = (0.10, 0.30)
CF_MODELS = {"qwen": (QWEN, QWEN_PRICE), "gemma": (GEMMA, GEMMA_PRICE)}

CATS = ["fingers", "arm_attach", "grip", "gaze", "floating", "limbs", "merged", "other"]
CHECKLIST = """Check EVERY human figure visible in the image (including partly visible ones) against this fixed checklist:
1. fingers: count the fingers on each visible hand. Flag a hand with more or fewer than five digits (allowing for
   fingers honestly hidden behind an object or the palm), fused or forked fingers, a thumb on the wrong side, or
   fingers of wildly wrong length.
2. arm_attach: each arm must attach to its OWN shoulder, at a natural angle. Flag an arm that comes out of the wrong
   place, is torn from or floats beside the shoulder socket, bends the wrong way, or has an impossible twist.
3. grip: a hand that should hold or touch something must really grip it. Flag a hand floating near the object it should
   hold, an object held by nothing, or a hand/fingers passing THROUGH an object (a beam, rope, tool, basket rim).
4. gaze: eyes should be aimed at a plausible target. Flag eyes that look in two directions, or a face whose eyes are
   aimed at nothing it could be attending to.
5. floating: anything that floats without support or passes through something solid (a hat hovering over someone's
   head/back, a prop through a body, a body part through furniture or machinery).
6. limbs: extra or missing limbs, hands or feet (allowing for honest occlusion), a limb that belongs to nobody.
7. merged: two bodies or a body and an object merged into one shape (shared limbs, a torso melting into a basket).
These drawings were made by an image model and often contain such errors; look sceptically. Report real, visible
errors a careful art director would point at. Charcoal texture, style, lighting and
period detail are NOT faults. Honest occlusion is NOT a fault. If everything is anatomically fine, return no faults."""

JSON_SPEC = """First look hard, then answer with JSON only, in exactly this shape. Fill "notes" FIRST: describe, for each
visible hand, how many fingers and thumbs you see and where each lies relative to what it touches (above, below, in
front, behind, through); for each arm, where it joins the body; where each face's eyes point; anything unsupported.
Then decide the faults from your notes.
{"notes": "<your description, 2-6 sentences>",
 "figures": <number of human figures you checked>,
 "faults": [{"category": one of %s,
             "figure": "which person, by position and clothing",
             "x": <0..1, horizontal position of the fault in THIS image>, "y": <0..1, vertical position, 0 = top>,
             "desc": "what exactly is wrong, in one sentence",
             "confidence": <0..1>}]}""" % json.dumps(CATS)


# ------------------------------------------------------------------ prep
def load_guide(gj):
    if gj and os.path.exists(gj):
        return json.load(open(gj))
    return None


def prep(frame, guide_json, out):
    os.makedirs(os.path.join(out, "crops"), exist_ok=True)
    im = Image.open(frame).convert("RGB")
    W, H = im.size
    side = int(round(W / TILE_ZOOM))
    side = min(side, H)
    crops = []

    def starts(L, s):
        n = max(1, math.ceil((L - s) / (s * 0.72)) + 1) if L > s else 1
        return [int(round(i * (L - s) / max(1, n - 1))) for i in range(n)]
    k = 0
    for y in starts(H, side):
        for x in starts(W, side):
            k += 1
            crops.append(dict(id=f"t{k}", kind="tile", box=[x, y, x + side, y + side]))
    g = load_guide(guide_json)
    people, hands = [], []
    UPPER = ("clav_l", "clav_r", "uarm_l", "uarm_r", "farm_l", "farm_r", "hand_l", "hand_r", "neck", "head", "head_tip",
             "chest", "middle3_l_tip", "middle3_r_tip")
    if g:
        for p in g.get("people", []):
            if p.get("frac_in_frame", 0) < 0.1:
                continue
            sk = p.get("skeleton_uv", {})
            pts = [sk[k][:2] for k in UPPER if k in sk and sk[k][2] > 0]
            pts = [q for q in pts if -0.05 <= q[0] <= 1.05 and -0.05 <= q[1] <= 1.05]
            if len(pts) >= 3:
                xs, ys = [q[0] for q in pts], [q[1] for q in pts]
                people.append((p["name"], (min(xs), min(ys), max(xs), max(ys))))
            for hk, hv in (p.get("parts_view") or {}).items():
                if hk.startswith("hand") and hv.get("in_frame"):
                    hands.append((p["name"], hk, hv))
        people.sort(key=lambda t: -(t[1][2] - t[1][0]) * (t[1][3] - t[1][1]))
        for name, (x0, y0, x1, y1) in people[:MAX_PEOPLE]:
            w = max((x1 - x0) * W * 1.5, 0.12 * W)
            h = max((y1 - y0) * H * 1.35, 0.12 * W)
            cx, cy = (x0 + x1) / 2 * W, (y0 + y1) / 2 * H
            bx = [int(max(0, cx - w / 2)), int(max(0, cy - h / 2)), int(min(W, cx + w / 2)), int(min(H, cy + h / 2))]
            crops.append(dict(id=f"p_{re.sub(r'[^A-Za-z0-9]+', '_', name)}", kind="person", person=name, box=bx))
        hands.sort(key=lambda t: (not t[2].get("visible"), -t[2].get("size", 0)))
        for name, hk, hv in hands[:MAX_HANDS]:
            side = max(0.085 * W, 3.4 * hv.get("size", 0.03) * W)
            cx, cy = hv["uv"][0] * W, hv["uv"][1] * H
            bx = [int(max(0, cx - side / 2)), int(max(0, cy - side / 2)), int(min(W, cx + side / 2)), int(min(H, cy + side / 2))]
            crops.append(dict(id=f"h_{re.sub(r'[^A-Za-z0-9]+', '_', name)}_{hk[-1]}", kind="hand", person=name,
                              hand="left" if hk.endswith("l") else "right", box=bx))
    for c in crops:
        x0, y0, x1, y1 = c["box"]
        sc = min(5.0 if c["kind"] == "hand" else 3.0, (1200 if c["kind"] == "hand" else TILE_PX) / max(x1 - x0, y1 - y0))
        sc = max(sc, 1.0)
        cr = im.crop((x0, y0, x1, y1)).resize((int((x1 - x0) * sc), int((y1 - y0) * sc)), Image.LANCZOS)
        c["file"] = os.path.join("crops", c["id"] + ".jpg")
        c["zoom"] = round(sc, 2)
        cr.save(os.path.join(out, c["file"]), quality=92)
    man = dict(frame=os.path.abspath(frame), size=[W, H], guide_json=os.path.abspath(guide_json) if guide_json else None,
               crops=crops, made=time.strftime("%Y-%m-%d %H:%M"))
    json.dump(man, open(os.path.join(out, "manifest.json"), "w"), indent=1)
    return man


# ------------------------------------------------------------------ parsing
def parse_json(text):
    if not text:
        return None
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    cand = [m.group(1)] if m else []
    i, j = text.find("{"), text.rfind("}")
    if i >= 0 and j > i:
        cand.append(text[i:j + 1])
    for c in cand:
        try:
            return json.loads(c)
        except Exception:
            try:
                return json.loads(re.sub(r",\s*([}\]])", r"\1", c))
            except Exception:
                pass
    return None


HAND_Q = """Examine the hand at the CENTRE of this image and whatever it touches:
a) fingers: how many fingers and thumbs are visible? Are any fused, forked, missing, extra, or of impossible length or shape?
b) grip: if the hand holds or rests on an object, does it really grip it, or does the object pass THROUGH the hand or
   fingers, or does the hand float off it? Is an object it should hold floating beside it?
c) arm_attach: is the wrist bent naturally, and does this hand belong to an arm that leads back to a body?
If no hand is visible at the centre (hidden behind something), say so with no faults: hidden is not a fault."""


def crop_prompt(c, man):
    if c["kind"] == "tile":
        return (f"This image is a {c['zoom']}x enlargement of one tile of a finished charcoal drawing (a film still) made by an "
                f"image model. Figures may be cut off at the tile edges; that is NOT a fault.")
    if c["kind"] == "hand":
        return (f"This image is a {c['zoom']}x enlargement of a small region of a finished charcoal drawing (a film still) made "
                f"by an image model, centred on where a {c.get('hand', '')} hand of one person should be.")
    return (f"This image is a {c['zoom']}x enlargement of the head, shoulders and arms of one person in a finished charcoal "
            f"drawing (a film still) made by an image model; other people and props may be cut off at the edges, which is "
            f"NOT a fault. Check mainly the central person (each arm attached to its own shoulder, hands, gaze), but report "
            f"any clear fault you see.")


def crop_question(c):
    return HAND_Q if c["kind"] == "hand" else CHECKLIST


# ------------------------------------------------------------------ spend
def spent():
    if not os.path.exists(LEDGER):
        return 0.0
    return sum(json.loads(l).get("usd", 0) for l in open(LEDGER) if l.strip())


def log_spend(model, usd, basis, purpose, ok):
    os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
    with open(LEDGER, "a") as fh:
        fh.write(json.dumps(dict(ts=time.strftime("%Y-%m-%dT%H:%M:%S"), model=model, usd=usd, basis=basis, purpose=purpose, ok=ok)) + "\n")
    with open(SPEND_MD, "a") as fh:
        fh.write(f"| {time.strftime('%Y-%m-%d %H:%M', time.gmtime())} | {model} | Cloudflare Workers AI /ai/run (stillcheck) "
                 f"| {usd:.5f} | {basis} | {purpose} | {'yes' if ok else 'no (error)'} |\n")


# ------------------------------------------------------------------ model: qwen (Workers AI)
def _cf():
    if CF_GEN not in sys.path:
        sys.path.insert(0, CF_GEN)
    if not os.environ.get("CF_ACCOUNT_ID"):
        for p in ("/home/jade/Documents/proof/work/cf_account_id.txt",):
            if os.path.exists(p):
                os.environ["CF_ACCOUNT_ID"] = open(p).read().split()[0]
    import cfauth  # noqa
    return cfauth


def ask_qwen(img_path, prompt, purpose, which="qwen"):
    import urllib.request, urllib.error
    if spent() >= SPEND_CAP:
        raise RuntimeError(f"spend cap reached ({spent():.2f} >= {SPEND_CAP})")
    cfauth = _cf()
    b64 = base64.b64encode(open(img_path, "rb").read()).decode()
    body = {"messages": [{"role": "user", "content": [
        {"type": "text", "text": prompt},
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b64}}]}],
        "max_completion_tokens": 6000, "reasoning_effort": "medium", "temperature": 0.2}
    MODEL, PRICE = CF_MODELS[which]
    if which != "qwen":
        body.pop("reasoning_effort", None)
    url = f"{cfauth.API}/ai/run/{MODEL}"
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                         headers=cfauth.headers({"Content-Type": "application/json"}))
            with urllib.request.urlopen(req, timeout=300) as r:
                d = json.loads(r.read())
            res = d.get("result", d)
            u = res.get("usage") or {}
            pin, pout = u.get("prompt_tokens", 0), u.get("completion_tokens", 0)
            usd = pin * PRICE[0] / 1e6 + pout * PRICE[1] / 1e6
            log_spend(MODEL, usd, f"{pin} in + {pout} out tokens", purpose, True)
            ch = (res.get("choices") or [{}])[0].get("message", {})
            text = ch.get("content") or res.get("response") or ""
            if isinstance(text, list):
                text = " ".join(t.get("text", "") for t in text if isinstance(t, dict))
            return text
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}: {e.read()[:500]!r}"
        except Exception as e:  # noqa
            last = repr(e)
        time.sleep(5 * (attempt + 1))
    log_spend(MODEL, 0.0, "error, not billed", purpose + " " + str(last)[:120], False)
    raise RuntimeError(last)


# ------------------------------------------------------------------ model: astra (codex exec)
ASTRA_CHUNK = 8


def ask_astra(out, man, crops):
    """codex exec, ASTRA_CHUNK crops per call (one call with every crop answered lazily: all empty)."""
    out = os.path.abspath(out)
    res, errs = {}, []
    for k in range(0, len(crops), ASTRA_CHUNK):
        part = crops[k:k + ASTRA_CHUNK]
        try:
            res.update(_astra_call(out, man, part, k // ASTRA_CHUNK))
        except Exception as e:  # noqa
            errs.append(str(e))
    if not res:
        raise RuntimeError("; ".join(errs) or "astra: nothing")
    return res


def _astra_call(out, man, crops, n):
    prompt = [CHECKLIST, "", "For images of kind HAND (ids starting h_), answer this instead:", HAND_Q, "",
              "You are given %d images, in this order:" % len(crops)]
    for i, c in enumerate(crops):
        prompt.append(f"  image {i+1} = id {c['id']}: " + crop_prompt(c, man))
    prompt += ["", "Look at every image closely (zoom in on every hand). For each image write its notes FIRST (describe each "
               "hand's digits and what they touch, where each arm joins its body, where the eyes point), then decide its faults. "
               "Answer with JSON only:",
               '{"images": [{"id": "<image id>", "notes": "...", "figures": <n>, "faults": [ {"category": ..., "figure": ..., '
               '"x": 0..1, "y": 0..1, "desc": ..., "confidence": 0..1} ]}]}',
               "x, y are positions inside THAT image (0,0 = top-left). Categories: " + ", ".join(CATS) + ".",
               "Do not run any commands and do not write files; just look at the attached images and answer."]
    pf = os.path.join(out, f"astra_prompt_{n}.txt")
    open(pf, "w").write("\n".join(prompt))
    raw_p = os.path.join(out, f"astra_raw_{n}.md")
    args = ["codex", "exec", "--skip-git-repo-check", "-s", "read-only", "-c", 'model_reasoning_effort="high"', "-o", raw_p]
    for c in crops:
        args += ["-i", os.path.join(out, c["file"])]
    args += ["-"]
    env = dict(os.environ, TMPDIR=os.path.join(out, "tmp"))
    os.makedirs(env["TMPDIR"], exist_ok=True)
    with open(pf) as fin, open(os.path.join(out, f"astra_{n}.log"), "w") as flog:
        p = subprocess.run(args, stdin=fin, stdout=flog, stderr=subprocess.STDOUT, cwd=out, env=env, timeout=3600)
    raw = open(raw_p).read() if os.path.exists(raw_p) else ""
    d = parse_json(raw)
    if not d:
        raise RuntimeError(f"astra chunk {n}: no JSON (exit {p.returncode})")
    return {im.get("id"): im for im in d.get("images", [])}


# ------------------------------------------------------------------ model: fable (claude CLI alt account, tmux)
def fable_brief(out, man, crops, result_path):
    L = [f"Anatomy QA of one film still (stillcheck). Read each image below with your Read tool, look closely (every hand,"
         f" every shoulder), then WRITE your answer as JSON to {result_path} with your Write tool. Do not edit any other file.",
         "", CHECKLIST, "", "For images of kind HAND (ids starting h_), answer this instead:", HAND_Q, "", "Images:"]
    for c in crops:
        L.append(f"- id {c['id']}: {os.path.join(out, c['file'])}  ({crop_prompt(c, man)})")
    L += ["", "JSON shape:",
          '{"images": [{"id": "<image id>", "notes": "<describe FIRST: the digits of each hand and what they touch, where each arm joins its body, gaze, anything unsupported>", "figures": <n>, "faults": [ {"category": ..., "figure": ..., "x": 0..1, '
          '"y": 0..1, "desc": ..., "confidence": 0..1} ]}]}',
          "x, y = position inside THAT image (0,0 top-left, 1,1 bottom-right). Categories: " + ", ".join(CATS) + ".",
          "Every image id must appear once, with an empty faults list if it is fine. Then reply DONE."]
    return "\n".join(L)


def ask_fable(out, man, crops, mode="alt", wait=5400):
    out = os.path.abspath(out)
    tag = "qa_stills_" + hashlib.sha1(out.encode()).hexdigest()[:10]
    result = os.path.join(out, "fable_result.json")
    if os.path.exists(result) and parse_json(open(result).read()):
        d = parse_json(open(result).read())
        return {im.get("id"): im for im in d.get("images", [])}
    open(os.path.join(FABLE_DIR, tag + ".txt"), "w").write(fable_brief(out, man, crops, result))
    open(os.path.join(out, "fable_tag.txt"), "w").write(tag)
    for f in (".md", ".err", ".done"):
        try:
            os.remove(os.path.join(FABLE_DIR, tag + f))
        except FileNotFoundError:
            pass
    if mode == "alt":
        subprocess.run(["tmux", "new-window", "-d", "-t", "qa-stills", "-n", tag[-6:], f"bash {FABLE_SH} {tag}"], check=False)
        if subprocess.run(["tmux", "has-session", "-t", "qa-stills"]).returncode:
            subprocess.run(["tmux", "new-session", "-d", "-s", "qa-stills", "-n", tag[-6:], f"bash {FABLE_SH} {tag}"])
    if mode == "file":     # answers written by an in-session Fable agent; nothing to launch
        raise RuntimeError("fable: no fable_result.json yet")
    t0 = time.time()
    while time.time() - t0 < wait:
        if os.path.exists(os.path.join(FABLE_DIR, tag + ".done")) or os.path.exists(result):
            time.sleep(3)
            break
        time.sleep(10)
    md = open(os.path.join(FABLE_DIR, tag + ".md")).read() if os.path.exists(os.path.join(FABLE_DIR, tag + ".md")) else ""
    if "limit" in md.lower() and not os.path.exists(result):
        raise RuntimeError("fable: " + md.strip()[:200])
    d = parse_json(open(result).read()) if os.path.exists(result) else parse_json(md)
    if not d:
        raise RuntimeError("fable: no JSON")
    return {im.get("id"): im for im in d.get("images", [])}


# ------------------------------------------------------------------ ask
def norm_faults(model, c, d, man):
    """Map a model's per-image faults into frame uv."""
    W, H = man["size"]
    x0, y0, x1, y1 = c["box"]
    out = []
    for f in (d or {}).get("faults", []) or []:
        try:
            x, y = float(f.get("x", 0.5)), float(f.get("y", 0.5))
        except Exception:
            x, y = 0.5, 0.5
        if x > 1.5 or y > 1.5:     # pixels instead of fractions
            x, y = x / ((x1 - x0) * c["zoom"]), y / ((y1 - y0) * c["zoom"])
        x, y = min(max(x, 0), 1), min(max(y, 0), 1)
        cat = str(f.get("category", "other")).strip().lower().replace(" ", "_")
        cat = cat if cat in CATS else next((k for k in CATS if k in cat), "other")
        out.append(dict(model=model, crop=c["id"], category=cat, figure=str(f.get("figure", ""))[:120],
                        desc=str(f.get("desc", ""))[:400], confidence=f.get("confidence"),
                        uv=[round((x0 + x * (x1 - x0)) / W, 4), round((y0 + y * (y1 - y0)) / H, 4)]))
    return out


def ask(out, models, jobs=4, fable_mode="alt"):
    man = json.load(open(os.path.join(out, "manifest.json")))
    crops = man["crops"]
    res_path = os.path.join(out, "answers.json")
    ans = json.load(open(res_path)) if os.path.exists(res_path) else {}
    errors = ans["_errors"] = {}

    import threading
    lock = threading.Lock()

    def save():
        with lock:
            for _ in range(20):
                try:
                    txt = json.dumps(ans, indent=1)
                    break
                except RuntimeError:      # another thread added an answer mid-dump
                    time.sleep(0.1)
            with open(res_path + ".tmp", "w") as fh:
                fh.write(txt)
            os.replace(res_path + ".tmp", res_path)

    def run_cf(which):
        got = ans.setdefault(which, {})
        todo = [c for c in crops if c["id"] not in got]
        frame = os.path.basename(man["frame"])

        def one(c):
            p = crop_prompt(c, man) + "\n\n" + crop_question(c) + "\n\n" + JSON_SPEC
            txt = ask_qwen(os.path.join(out, c["file"]), p, f"stillcheck {frame} {c['id']}", which)
            return c, txt
        with cf_.ThreadPoolExecutor(jobs) as ex:
            for fut in cf_.as_completed([ex.submit(one, c) for c in todo]):
                try:
                    c, txt = fut.result()
                    d = parse_json(txt)
                    got[c["id"]] = dict(raw=txt[-4000:], parsed=d)
                except Exception as e:  # noqa
                    errors.setdefault(which, []).append(str(e)[:300])
        save()

    def run_multi(name, fn):
        if name in ans and ans[name]:
            return
        try:
            r = fn()
            ans[name] = {cid: dict(parsed=v) for cid, v in r.items()}
        except Exception as e:  # noqa
            errors[name] = str(e)[:300]
        save()

    th = []
    with cf_.ThreadPoolExecutor(4) as ex:
        for w in ("qwen", "gemma"):
            if w in models:
                th.append(ex.submit(run_cf, w))
        if "astra" in models:
            th.append(ex.submit(run_multi, "astra", lambda: ask_astra(out, man, crops)))
        if "fable" in models:
            th.append(ex.submit(run_multi, "fable", lambda: ask_fable(out, man, crops, fable_mode)))
        for t in th:
            t.result()
    save()
    return ans


# ------------------------------------------------------------------ merge
GUIDE_CAT = {"joint": "arm_attach", "sleeve": "arm_attach", "limb_len": "limbs", "intersect": "floating",
             "contact": "grip", "support": "floating"}


def guide_cat(f):
    if f["kind"] == "joint":
        j = f.get("joint", "")
        if any(j.startswith(x) for x in ("thumb", "index", "middle", "ring", "pinky")):
            return "fingers"
        if j.startswith("wrist"):
            return "grip"
        if j == "neck":
            return "gaze"
        if j in ("hip", "knee"):
            return "limbs"
    if f["kind"] == "intersect" and f.get("group") == "hand":
        return "grip"
    return GUIDE_CAT.get(f["kind"], "other")


def compatible(a, b):
    if "gaze" in (a, b):
        return a == b
    return True


def describe_guide(f):
    k = f["kind"]
    who = f.get("person") or "-"
    if k == "joint":
        return f"{who}: {f.get('joint')} {f.get('side') or ''} {f.get('measure')} {f.get('value')} deg (normal {f.get('range')})"
    if k == "limb_len":
        return f"{who}: {f.get('limb')} lengths differ by {f.get('value')} % (shorter: {f.get('side')})"
    if k == "sleeve":
        return f"{who}: {f.get('garment')} stands {f.get('value')} mm off the body at the {f.get('side')} shoulder"
    if k == "intersect":
        return f"{who}: {f.get('part')} {f.get('value')} mm inside {f.get('other_person') or f.get('prop')}"
    if k == "contact":
        return f"{who}: hand ({f.get('part')}) {f.get('verdict')} {f.get('prop')}, {f.get('value')} {f.get('unit')}"
    if k == "support":
        return f"floating group {', '.join(f.get('objects', [])[:3])}: {f.get('value')} mm from anything"
    return json.dumps(f)[:200]


def merge(out, min_models=2):
    man = json.load(open(os.path.join(out, "manifest.json")))
    ans = json.load(open(os.path.join(out, "answers.json"))) if os.path.exists(os.path.join(out, "answers.json")) else {}
    W, H = man["size"]
    asp = H / W
    crops = {c["id"]: c for c in man["crops"]}
    raw = []
    models_used = [m for m in ("qwen", "gemma", "astra", "fable") if ans.get(m)]
    for m in models_used:
        for cid, v in ans[m].items():
            if cid in crops:
                raw += norm_faults(m, crops[cid], v.get("parsed"), man)
    g = load_guide(man.get("guide_json"))
    gf = [f for f in (g or {}).get("faults", []) if f.get("in_frame") and f.get("uv")]
    for f in gf:
        f["cat"] = guide_cat(f)

    def dist(a, b):
        return math.hypot(a[0] - b[0], (a[1] - b[1]) * asp)
    # cluster: greedy single-link on place + compatible category
    clusters = []
    for f in sorted(raw, key=lambda f: -(f.get("confidence") or 0.5) if isinstance(f.get("confidence"), (int, float)) else -0.5):
        best = None
        for cl in clusters:
            if any(dist(f["uv"], x["uv"]) < R_AGREE and compatible(f["category"], x["category"]) for x in cl):
                best = cl
                break
        if best is None:
            clusters.append([f])
        else:
            best.append(f)
    kept, unconf = [], []
    for cl in clusters:
        ms = sorted(set(x["model"] for x in cl))
        uv = [float(np.mean([x["uv"][0] for x in cl])), float(np.mean([x["uv"][1] for x in cl]))]
        cats = [x["category"] for x in cl]
        cat = max(set(cats), key=cats.count)
        near_g = [f for f in gf if f.get("visible") and dist(f["uv"], uv) < R_AGREE * 1.5 and compatible(f["cat"], cat)]
        uv = [float(np.median([x["uv"][0] for x in cl])), float(np.median([x["uv"][1] for x in cl]))]
        ext = [min(x["uv"][0] for x in cl), min(x["uv"][1] for x in cl), max(x["uv"][0] for x in cl), max(x["uv"][1] for x in cl)]
        item = dict(uv=[round(uv[0], 4), round(uv[1], 4)], extent=[round(v, 4) for v in ext], category=cat, models=ms, n=len(cl),
                    reports=[dict(model=x["model"], crop=x["crop"], category=x["category"], figure=x["figure"],
                                  desc=x["desc"], confidence=x["confidence"], uv=x["uv"]) for x in cl],
                    guide=[dict(id=f["id"], text=describe_guide(f), severity=f["severity"]) for f in near_g])
        if len(ms) >= min(min_models, max(1, len(models_used))) and len(ms) >= 2:
            item["basis"] = "models agree (" + "+".join(ms) + ")"
            kept.append(item)
        elif near_g:
            item["basis"] = f"{ms[0]} + 3D guide check"
            kept.append(item)
        else:
            unconf.append(item)
    kept.sort(key=lambda k: (-len(k["models"]), k["uv"][1], k["uv"][0]))
    for i, k in enumerate(kept):
        k["n_id"] = i + 1
    # pose drift (advisory)
    drift = []
    try:
        drift = pose_drift(man, g)
    except Exception as e:  # noqa
        drift = [dict(error=str(e)[:200])]
    res = dict(frame=man["frame"], size=man["size"], models=models_used, errors=ans.get("_errors", {}),
               kept=kept, unconfirmed=unconf, guide_faults=[dict(id=f["id"], kind=f["kind"], cat=f["cat"], uv=f["uv"],
                                                                  visible=f.get("visible"), severity=f["severity"],
                                                                  text=describe_guide(f)) for f in gf],
               pose_drift=drift, guide_camera=(g or {}).get("camera"), guide_frame=(g or {}).get("frame"))
    json.dump(res, open(os.path.join(out, "findings.json"), "w"), indent=1)
    annotate(man, res, os.path.join(out, "annotated.jpg"))
    write_md(res, os.path.join(out, "findings.md"))
    return res


def annotate(man, res, path):
    im = Image.open(man["frame"]).convert("RGB")
    W, H = im.size
    d = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", max(16, W // 70))
        small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", max(12, W // 110))
    except Exception:
        font = small = ImageFont.load_default()
    for f in res["guide_faults"]:
        if not f.get("visible") or f["severity"] != "fail":
            continue
        x, y = f["uv"][0] * W, f["uv"][1] * H
        r = W * 0.012
        d.ellipse([x - r, y - r, x + r, y + r], outline=(255, 150, 0), width=2)
        d.text((x + r + 2, y - r), f"G{f['id']}", fill=(255, 150, 0), font=small)
    R = W * 0.028
    for k in res["kept"]:
        x, y = k["uv"][0] * W, k["uv"][1] * H
        d.ellipse([x - R, y - R, x + R, y + R], outline=(230, 20, 20), width=max(3, W // 400))
        t = str(k["n_id"])
        bx = [x + R * 0.6, y - R * 1.3, x + R * 0.6 + font.size * (0.7 * len(t) + 0.6), y - R * 1.3 + font.size * 1.3]
        d.rectangle(bx, fill=(230, 20, 20))
        d.text((bx[0] + font.size * 0.3, bx[1] + font.size * 0.1), t, fill="white", font=font)
    im.save(path, quality=88)


def write_md(res, path):
    L = [f"# stillcheck: {os.path.basename(res['frame'])}", "",
         f"Frame `{res['frame']}`. Models: {', '.join(res['models']) or 'none'}"
         + (f"; errors: {res['errors']}" if res.get("errors") else "") + ".",
         f"Guide: camera {res.get('guide_camera')}, frame {res.get('guide_frame')}.", "",
         "## Kept findings (numbered red circles)", ""]
    if not res["kept"]:
        L.append("None: no fault was flagged by two models or backed by the 3D check.")
    for k in res["kept"]:
        L.append(f"{k['n_id']}. **{k['category']}** at ({k['uv'][0]:.2f}, {k['uv'][1]:.2f}), {k['basis']}.")
        for r in k["reports"][:4]:
            L.append(f"   - {r['model']} ({r['crop']}): {r['figure']}: {r['desc']}")
        for gtxt in k["guide"][:3]:
            L.append(f"   - 3D G{gtxt['id']}: {gtxt['text']}")
    L += ["", "## 3D guide faults in view (orange G#, fails only drawn)", ""]
    vis = [f for f in res["guide_faults"] if f.get("visible")]
    if not vis:
        L.append("None.")
    for f in sorted(vis, key=lambda f: (f["severity"] != "fail", f["id"])):
        L.append(f"- G{f['id']} [{f['severity']}] {f['text']} at ({f['uv'][0]:.2f}, {f['uv'][1]:.2f})")
    if res.get("pose_drift"):
        L += ["", "## Pose drift against the guide skeleton (MediaPipe, advisory)", ""]
        for p in res["pose_drift"]:
            L.append("- " + (p.get("error") or f"{p['person']}: {p['joint']} moved {p['shift']:.2f} of body height "
                                               f"(guide {p['guide_uv']}, painting {p['paint_uv']})"))
    L += ["", f"## Single-model findings, not counted ({len(res['unconfirmed'])})", ""]
    for k in res["unconfirmed"]:
        r = k["reports"][0]
        L.append(f"- {r['model']}: {k['category']} at ({k['uv'][0]:.2f}, {k['uv'][1]:.2f}): {r['figure']}: {r['desc']}")
    open(path, "w").write("\n".join(L) + "\n")


# ------------------------------------------------------------------ pose drift (MediaPipe)
POSE_MODEL = os.environ.get("STILLS_POSE_MODEL", os.path.join(HERE, "models", "pose_landmarker_full.task"))
MP_JOINTS = {11: "uarm_l", 12: "uarm_r", 13: "farm_l", 14: "farm_r", 15: "hand_l", 16: "hand_r",
             23: "thigh_l", 24: "thigh_r", 25: "calf_l", 26: "calf_r", 27: "foot_l", 28: "foot_r"}


def pose_drift(man, g):
    if not g or not os.path.exists(POSE_MODEL):
        return []
    import mediapipe as mp
    from mediapipe.tasks.python import vision, BaseOptions
    det = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=POSE_MODEL), num_poses=1, min_pose_detection_confidence=0.5))
    W, H = man["size"]
    people = {p["name"]: p for p in g.get("people", [])}
    out = []
    frame = Image.open(man["frame"]).convert("RGB")
    for c in man["crops"]:
        if c["kind"] != "person" or c["person"] not in people:
            continue
        p = people[c["person"]]
        x0, y0, x1, y1 = c["box"]
        arr = np.asarray(frame.crop((x0, y0, x1, y1)))
        r = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(arr)))
        if not r.pose_landmarks:
            continue
        lm = r.pose_landmarks[0]
        bb = p.get("bbox_uv", [0, 0, 1, 1])
        hgt = max(1e-3, (bb[3] - bb[1]))
        sk = p.get("skeleton_uv", {})
        for i, key in MP_JOINTS.items():
            if key not in sk or lm[i].visibility < 0.8:
                continue
            gu = sk[key][:2]
            if not (0 <= gu[0] <= 1 and 0 <= gu[1] <= 1):
                continue
            pu = [(x0 + lm[i].x * (x1 - x0)) / W, (y0 + lm[i].y * (y1 - y0)) / H]
            shift = math.hypot(pu[0] - gu[0], (pu[1] - gu[1]) * H / W) / (hgt * H / W)
            if shift > 0.2:
                out.append(dict(person=c["person"], joint=key, shift=round(shift, 3), guide_uv=[round(v, 3) for v in gu],
                                paint_uv=[round(v, 3) for v in pu]))
    return out


# ------------------------------------------------------------------ index
def index(root, title="Stills anatomy check"):
    rows = []
    for fj in sorted(glob.glob(os.path.join(root, "**", "findings.json"), recursive=True)):
        d = os.path.dirname(fj)
        r = json.load(open(fj))
        rel = os.path.relpath(d, root)
        cal = json.load(open(os.path.join(d, "calibration.json"))) if os.path.exists(os.path.join(d, "calibration.json")) else None
        rows.append(dict(rel=rel, frame=r["frame"], kept=r["kept"], guide=[f for f in r["guide_faults"] if f.get("visible")],
                         unconf=len(r["unconfirmed"]), models=r["models"], errors=r.get("errors"), cal=cal,
                         drift=r.get("pose_drift", [])))
    summ = os.path.join(root, "calibration.md")
    cal_html = ""
    if os.path.exists(summ):
        import html as H_
        cal_html = "<details open><summary><b>Calibration</b></summary><pre>" + H_.escape(open(summ).read()) + "</pre></details>"
    data = json.dumps(rows)
    html = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>%s</title><style>
body{font:14px/1.45 system-ui,sans-serif;margin:24px;background:#f6f3ee;color:#222}h1{font-size:22px}
.card{background:#fff;border:1px solid #ddd;border-radius:8px;margin:16px 0;padding:12px;display:grid;grid-template-columns:minmax(300px,58%%) 1fr;gap:16px}
.card img{width:100%%;border-radius:4px;cursor:zoom-in}.card h2{font-size:16px;margin:0 0 6px}
ol{padding-left:22px;margin:4px 0}li{margin:4px 0}.cat{font-weight:600;color:#b00}.m{color:#666;font-size:12px}
.g{color:#a60;font-size:13px}.tag{display:inline-block;padding:1px 6px;border-radius:9px;background:#eee;font-size:12px;margin-right:4px}
.cal{background:#e8f0ff}.ok{color:#080}pre{white-space:pre-wrap;background:#fff;padding:10px;border:1px solid #ddd}
#f{margin:8px 0}</style></head><body><h1>%s</h1>
<p>Numbered red circles: faults at least two vision models agree on, or one model plus the 3D guide check. Orange G#: 3D guide
faults (fail) in view. Click a picture to open it full size. Each card links its findings.md and findings.json.</p>
%s<div id="f"><label><input type="checkbox" id="onlyf" > only frames with findings</label></div><div id="list"></div>
<script>const ROWS=%s;
function esc(s){return String(s==null?'':s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]))}
function draw(){const only=document.getElementById('onlyf').checked;let h='';
for(const r of ROWS){if(only&&!r.kept.length)continue;
h+='<div class="card'+(r.cal?' cal':'')+'"><div><a href="'+r.rel+'/annotated.jpg" target="_blank"><img loading="lazy" src="'+r.rel+'/annotated.jpg"></a></div><div>';
h+='<h2>'+esc(r.rel)+'</h2><div class="m">'+esc(r.frame)+'<br>models: '+esc(r.models.join(', '))+(r.errors&&Object.keys(r.errors).length?' · errors: '+esc(JSON.stringify(r.errors)):'')+'</div>';
if(r.cal)h+='<div><span class="tag">calibration</span>'+esc(r.cal.summary)+'</div>';
h+=r.kept.length?'<ol>':'<p class="ok">No agreed faults.</p>';
for(const k of r.kept){h+='<li><span class="cat">'+esc(k.category)+'</span> <span class="m">('+esc(k.basis)+')</span><br>'+esc(k.reports[0].figure)+': '+esc(k.reports[0].desc);
 if(k.reports.length>1)h+='<br><span class="m">'+esc(k.reports[1].model)+': '+esc(k.reports[1].desc)+'</span>';
 for(const g of k.guide.slice(0,2))h+='<br><span class="g">3D: '+esc(g.text)+'</span>';h+='</li>'}
if(r.kept.length)h+='</ol>';
const gf=r.guide.filter(g=>g.severity=='fail');if(gf.length){h+='<div class="g"><b>3D guide fails in view:</b><br>'+gf.slice(0,8).map(g=>'G'+g.id+' '+esc(g.text)).join('<br>')+'</div>'}
if(r.drift&&r.drift.length&&!r.drift[0].error)h+='<div class="m">pose drift: '+r.drift.map(d=>esc(d.person+' '+d.joint+' '+d.shift)).join(', ')+'</div>';
h+='<div class="m">'+r.unconf+' single-model findings not counted · <a href="'+r.rel+'/findings.md">findings.md</a> · <a href="'+r.rel+'/findings.json">json</a></div></div></div>'}
document.getElementById('list').innerHTML=h}
document.getElementById('onlyf').onchange=draw;draw();</script></body></html>""" % (title, title, cal_html, data)
    open(os.path.join(root, "index.html"), "w").write(html)
    return os.path.join(root, "index.html")


# ------------------------------------------------------------------ cli
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    for name in ("prep", "run"):
        p = sp.add_parser(name)
        p.add_argument("frame")
        p.add_argument("--guide-json")
        p.add_argument("--out", required=True)
        if name == "run":
            p.add_argument("--models", default="qwen,astra,fable")
            p.add_argument("--jobs", type=int, default=4)
            p.add_argument("--fable-mode", default="alt")
    p = sp.add_parser("ask")
    p.add_argument("out")
    p.add_argument("--models", default="qwen,astra,fable")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--fable-mode", default="alt")
    p = sp.add_parser("merge")
    p.add_argument("out")
    p = sp.add_parser("index")
    p.add_argument("root")
    a = ap.parse_args()
    if a.cmd == "prep":
        print(json.dumps(prep(a.frame, a.guide_json, a.out)["crops"], indent=0)[:2000])
    elif a.cmd == "ask":
        ask(a.out, a.models.split(","), a.jobs, a.fable_mode)
    elif a.cmd == "merge":
        r = merge(a.out)
        print(f"{len(r['kept'])} kept, {len(r['unconfirmed'])} unconfirmed -> {a.out}/annotated.jpg")
    elif a.cmd == "index":
        print(index(a.root))
    elif a.cmd == "run":
        prep(a.frame, a.guide_json, a.out)
        ask(a.out, a.models.split(","), a.jobs, a.fable_mode)
        r = merge(a.out)
        print(f"{len(r['kept'])} kept, {len(r['unconfirmed'])} unconfirmed -> {a.out}/annotated.jpg")


if __name__ == "__main__":
    main()
