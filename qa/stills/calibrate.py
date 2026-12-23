#!/usr/bin/env python3
"""calibrate: score stillcheck against frames with known faults (calibration_truth.json in each frame dir).

    $PY calibrate.py ROOT        -> ROOT/calibration.md, ROOT/calibration.json, <dir>/calibration.json (for index.html)

A known fault is HIT when a kept finding (not gaze) lies inside its box (grown by PAD). On known-good frames every kept
finding is a false alarm. On known-bad frames, kept findings outside every box are listed as "extra" (unverified: they
may be real faults nobody listed). The same scoring is shown for each model alone (all its findings, no consensus) and
for the consensus rule, so the rule's trade-off is visible.
"""
import glob, json, os, sys

PAD = 0.03


def inside(uv, box, pad=PAD):
    return box[0] - pad <= uv[0] <= box[2] + pad and box[1] - pad <= uv[1] <= box[3] + pad


def score(items, truth):
    """items: list of (uv, category). Returns hits(list of names), misses, extras(count)."""
    hits, misses = [], []
    used = set()
    for t in truth:
        ok = [i for i, (uv, cat) in enumerate(items) if cat != "gaze" and
              any(inside(u, t["box"]) for u in (uv if isinstance(uv[0], list) else [uv]))]
        (hits if ok else misses).append(t["name"])
        used |= set(ok)
    extras = len([i for i in range(len(items)) if i not in used])
    return hits, misses, extras


def main(root):
    rows = []
    for tj in sorted(glob.glob(os.path.join(root, "**", "calibration_truth.json"), recursive=True)):
        d = os.path.dirname(tj)
        fj = os.path.join(d, "findings.json")
        if not os.path.exists(fj):
            continue
        truth = json.load(open(tj))["faults"]
        r = json.load(open(fj))
        rel = os.path.relpath(d, root)
        # a kept finding is a cluster of reports: it hits a known fault when any of its reports lies in the box
        kept = [([x["uv"] for x in k["reports"]], k["category"]) for k in r["kept"]]
        h, m, e = score(kept, truth)
        per = {}
        allf = r["kept"] + r["unconfirmed"]
        for model in ("qwen", "gemma", "astra", "fable"):
            its = [(x["uv"], x["category"]) for k in allf for x in k["reports"] if x["model"] == model]
            per[model] = score(its, truth)
        g3 = [(f["uv"], f["cat"]) for f in r["guide_faults"] if f.get("visible")]
        per["3D guide"] = score(g3, truth)
        row = dict(frame=rel, good=not truth, n_truth=len(truth), hits=h, misses=m, extras=e, per={k: dict(hits=len(v[0]),
                   misses=len(v[1]), extras=v[2]) for k, v in per.items()}, models=r["models"], errors=r.get("errors"))
        rows.append(row)
        summ = (f"known good: {e} false alarm(s)" if not truth else
                f"caught {len(h)}/{len(truth)} known faults" + (f" (missed: {'; '.join(m)})" if m else "") +
                f"; {e} other finding(s)")
        json.dump(dict(summary=summ, **row), open(os.path.join(d, "calibration.json"), "w"), indent=1)
    bad = [r for r in rows if not r["good"]]
    good = [r for r in rows if r["good"]]
    nt = sum(r["n_truth"] for r in bad)
    nh = sum(len(r["hits"]) for r in bad)
    fa = sum(r["extras"] for r in good)
    L = ["# stillcheck calibration", "",
         f"Consensus rule (two models agree, or one model + 3D guide): **{nh}/{nt} known faults caught** on {len(bad)} "
         f"known-bad frames; **{fa} false alarm(s)** on {len(good)} known-good frames "
         f"({sum(r['extras'] for r in bad)} other findings on the bad frames, unverified).", "",
         "| frame | known | caught | missed | other kept findings | " + " | ".join(
             f"{k} alone (hit/fa)" for k in (rows[0]["per"] if rows else {})) + " |",
         "|---|---|---|---|---|" + "---|" * len(rows[0]["per"] if rows else {})]
    for r in rows:
        L.append(f"| {r['frame']} | {'good' if r['good'] else r['n_truth']} | {len(r['hits'])} | {'; '.join(r['misses']) or '-'} "
                 f"| {r['extras']} | " + " | ".join(f"{v['hits']}/{v['extras']}" for v in r["per"].values()) + " |")
    per_tot = {}
    for r in rows:
        for k, v in r["per"].items():
            t = per_tot.setdefault(k, [0, 0, 0])
            if r["good"]:
                t[1] += v["extras"]
            else:
                t[0] += v["hits"]
            t[2] += 0
    L += ["", "Each source alone, no consensus: " + "; ".join(f"{k} {v[0]}/{nt} caught, {v[1]} findings on good frames"
                                                         for k, v in per_tot.items()) + "."]
    open(os.path.join(root, "calibration.md"), "w").write("\n".join(L) + "\n")
    json.dump(dict(rows=rows, caught=nh, known=nt, false_alarms=fa, per_source=per_tot), open(os.path.join(root, "calibration.json"), "w"), indent=1)
    print("\n".join(L))


if __name__ == "__main__":
    main(sys.argv[1])
