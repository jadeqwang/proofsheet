#!/usr/bin/env python3
"""batch: run stillcheck over a list of frames (prep -> ask -> merge), a few frames at a time, then write index.html.

    $PY batch.py FRAMES.json [--models qwen,astra,fable] [--parallel 3] [--only SUBSTR] [--merge-only]

FRAMES.json: {"root": OUT_ROOT, "frames": [{"frame": PNG, "guide_json": JSON|null, "out": REL_DIR, "calibration": {...}|null}]}
Calibration entries carry the known faults ({"faults": [{"name", "box": [x0,y0,x1,y1] in 0..1, "cats": [...]}]}, empty list
= known good); calibrate.py scores them.
"""
import argparse, concurrent.futures as cf_, json, os, sys, time, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stillcheck as S  # noqa


def one(fr, root, models, merge_only):
    out = os.path.join(root, fr["out"])
    t0 = time.time()
    try:
        if not os.path.exists(os.path.join(out, "manifest.json")):
            S.prep(fr["frame"], fr.get("guide_json"), out)
        if not merge_only:
            S.ask(out, models, 4, os.environ.get("FABLE_MODE", "alt"))
        r = S.merge(out)
        if fr.get("calibration") is not None:
            json.dump(fr["calibration"], open(os.path.join(out, "calibration_truth.json"), "w"), indent=1)
        return f"{fr['out']}: {len(r['kept'])} kept, {len(r['unconfirmed'])} unconfirmed, errors {r.get('errors')} ({time.time()-t0:.0f}s)"
    except Exception:
        return f"{fr['out']}: FAILED\n" + traceback.format_exc()[-1500:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("frames")
    ap.add_argument("--models", default="qwen,astra,fable")
    ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument("--only")
    ap.add_argument("--merge-only", action="store_true")
    a = ap.parse_args()
    spec = json.load(open(a.frames))
    root = spec["root"]
    frames = [f for f in spec["frames"] if not a.only or any(x in f["out"] for x in a.only.split(","))]
    models = a.models.split(",")
    with cf_.ThreadPoolExecutor(a.parallel) as ex:
        for msg in ex.map(lambda f: one(f, root, models, a.merge_only), frames):
            print(time.strftime("%H:%M:%S"), msg, flush=True)
    print(S.index(root))


if __name__ == "__main__":
    main()
