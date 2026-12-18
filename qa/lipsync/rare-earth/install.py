"""Put chosen re-shoot takes into the edit.

  python pipeline/sync/install.py rs02_yearning=8534eb04cc:-0.083 rs03_listen=...:LAG ...

For each SHOT=JOBSUFFIX:LAG it copies pipeline/reshoot/takes/<shot>__<suffix>.mp4 to pipeline/base_clips/, and adds a
select `<rsNN>` (the shot id up to its first underscore) to pipeline/selects.json and render/src/selects.js with
start = the take window's t0 and the measured lag. timeline.js then calls R('<rsNN>', t0, t1, t0, { start: ... }): with
`was` = the shot's own start, the in-point is (t0 - start + lag), i.e. the handle plus the lag, at full speed.
Guides still have to be extracted (pipeline/extract_guides.py rsNN --force) and timeline.js edited by hand.
"""
import json, os, re, shutil, subprocess, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
shots = {s["id"]: s for s in json.load(open(f"{ROOT}/pipeline/reshoot/shots.json"))["shots"]}
selp = f"{ROOT}/pipeline/selects.json"; sel = json.load(open(selp))
jsp = f"{ROOT}/render/src/selects.js"; js = open(jsp).read()
head, body = js[:js.index("export const SELECT = ") + len("export const SELECT = ")], js[js.index("export const SELECT = ") + len("export const SELECT = "):]
SEL = json.loads(body.rstrip().rstrip(";"))
for arg in sys.argv[1:]:
    sid, rest = arg.split("="); suf, lag = rest.split(":"); lag = float(lag)
    key = sid.split("_")[0]; fn = f"{sid}__{suf}.mp4"
    src = f"{ROOT}/pipeline/reshoot/takes/{fn}"; dst = f"{ROOT}/pipeline/base_clips/{fn}"
    if not os.path.exists(dst): shutil.copy2(src, dst)
    n = int(subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", dst], capture_output=True, text=True).stdout.strip().strip(","))
    t0 = shots[sid]["take_window"]["t0"]
    sel[key] = {"file": fn, "start": t0, "lag": round(lag, 6)}
    SEL[key] = {"start": t0, "lag": round(lag, 6), "dur": round(n / 24, 4)}
    print(key, fn, "start", t0, "lag", lag, "dur", round(n / 24, 4))
json.dump(sel, open(selp, "w"), indent=1)
open(jsp, "w").write(head + json.dumps(SEL, indent=1) + ";\n")
