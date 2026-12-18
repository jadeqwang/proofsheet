#!/usr/bin/env python3
"""Build the v6 lip-sync review page review/sing_v6/ from work/lipsync6/page_shots.json (read on every run).

    sing_page_v6.py              cut whatever is missing or stale (comp, t0, or sound changed), rebuild index.html
    sing_page_v6.py --only B2,G1 cut just those shots (forced), rebuild index.html with all shots
    sing_page_v6.py --force      recut everything
Per shot: <ID>.mp4 (v6 picture), <ID>_v5.mp4 (only if changed), <ID>_mix.m4a / <ID>_vocal.m4a (song window t0-1.0 s .. end+1.0 s,
media/sound/mix_v3c.wav and work/stems/vocals_v4.wav). v5 uses the same sound window (same t0) unless the entry has "v5_t0".
The page is fully regenerated (no hand edits kept); director's picks live in her browser (localStorage sing_v6_picks).
"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
PAGE = os.path.join(ROOT, "review/sing_v6"); CFG = os.path.join(ROOT, "work/lipsync6/page_shots.json")
CACHE = os.path.join(ROOT, "work/lipsync6/page_cache.json")
MIX = os.path.join(ROOT, "media/sound/mix_v3c.wav"); VOC = os.path.join(ROOT, "work/stems/vocals_v4.wav")
PAD = 1.0; FPS = 24


def sh(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("failed: %s\n%s" % (" ".join(cmd), r.stderr[-800:]))


def nframes(p):
    o = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v", "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", p], capture_output=True, text=True).stdout
    return int(o.strip().split(",")[0])


def mt(p): return round(os.path.getmtime(p), 3)


def main():
    a = sys.argv[1:]
    only = None
    if "--only" in a:
        only = set(a[a.index("--only") + 1].replace(" ", "").split(","))
    force = "--force" in a
    cfg = json.load(open(CFG))["shots"]
    if only and only - {c["id"] for c in cfg}: raise SystemExit("unknown id(s): %s" % sorted(only - {c["id"] for c in cfg}))
    os.makedirs(PAGE, exist_ok=True)
    cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    jobs = []; items = []

    def job(out, key, cmd, forced):
        if forced or cache.get(out) != key or not os.path.exists(os.path.join(PAGE, out)):
            jobs.append((out, key, cmd))

    for c in cfg:
        sid = c["id"]; forced = force or (only is not None and sid in only)
        src6 = os.path.join(ROOT, c["v6"])
        if not os.path.exists(src6):
            print("%-4s MISSING %s" % (sid, c["v6"])); continue
        t0 = c["t0"]; srcs = {"v6": src6}
        if c.get("changed") and c.get("v5"):
            if os.path.exists(os.path.join(ROOT, c["v5"])): srcs["v5"] = os.path.join(ROOT, c["v5"])
            else: print("%-4s v5 file missing %s" % (sid, c["v5"]))
        nf = {}
        for ver, src in srcs.items():
            out = sid + (".mp4" if ver == "v6" else "_v5.mp4")
            job(out, "%s|%s" % (mt(src), os.path.getsize(src)), ["ffmpeg", "-v", "error", "-y", "-i", src, "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "medium", "-r", "24", "-movflags", "+faststart", os.path.join(PAGE, out)], forced)
        # sound windows depend on the v6 length (v5 shares it unless v5_t0 given; use the longer of both files)
        n6 = nframes(src6); n5 = nframes(srcs["v5"]) if "v5" in srcs else 0
        nmax = max(n6, n5); dur = nmax / FPS + 2 * PAD
        variants = [("", t0)] + ([("_v5", c["v5_t0"])] if "v5_t0" in c and "v5" in srcs else [])
        for suf, tt in variants:
            for k, wav in (("mix", MIX), ("vocal", VOC)):
                out = "%s%s_%s.m4a" % (sid, suf, k)
                job(out, "%s|%s|%s|%s" % (tt, dur, mt(wav), nmax), ["ffmpeg", "-v", "error", "-y", "-ss", "%.4f" % (tt - PAD), "-t", "%.4f" % dur, "-i", wav, "-vn", "-c:a", "aac", "-b:a", "160k", os.path.join(PAGE, out)], forced)
        it = dict(id=sid, t0=round(t0, 4), changed=bool(c.get("changed")), slip_f=c.get("slip_f", 0), note=c.get("note", ""),
                  v6=dict(file=sid + ".mp4", mix=sid + "_mix.m4a", vocal=sid + "_vocal.m4a", frames=n6))
        if "v5" in srcs:
            s5 = "_v5" if "v5_t0" in c else ""
            it["v5"] = dict(file=sid + "_v5.mp4", mix=sid + s5 + "_mix.m4a", vocal=sid + s5 + "_vocal.m4a", frames=n5)
        items.append(it)

    def run(j):
        out, key, cmd = j; sh(cmd); return out, key
    with ThreadPoolExecutor(4) as ex:
        for out, key in ex.map(run, jobs):
            cache[out] = key; print("cut", out, flush=True)
    json.dump(cache, open(CACHE, "w"), indent=1)
    html = TEMPLATE.replace("/*SHOTS*/", json.dumps(items, ensure_ascii=False, indent=0).replace("\n", ""))
    open(os.path.join(PAGE, "index.html"), "w").write(html)
    print("page: %d shots (%d changed), %d files cut -> %s/index.html" % (len(items), sum(i["changed"] for i in items), len(jobs), PAGE))


TEMPLATE = r'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Singing shots v6: watch with sound, set the sync by ear</title>
<style>
  :root { --bg:#16140f; --panel:#211e17; --ink:#ece4d2; --dim:#a39a86; --line:#3a3528; --acc:#c8452c; --ok:#d9b45a; --good:#7fb069; }
  * { box-sizing: border-box; }
  body { margin:0; background:var(--bg); color:var(--ink); font:16px/1.5 Georgia, "Times New Roman", serif; }
  main { max-width: 1280px; margin: 0 auto; padding: 28px 20px 60px; }
  h1 { font-size: 24px; font-weight: normal; margin: 0 0 4px; }
  p.sub { color: var(--dim); margin: 0 0 22px; }
  .layout { display:grid; grid-template-columns: 250px 1fr; gap: 24px; align-items:start; }
  @media (max-width: 820px) { .layout { grid-template-columns: 1fr; } }
  #list { display:flex; flex-direction:column; gap:6px; }
  #list button { text-align:left; display:block; width:100%; padding:8px 10px; }
  #list button .top { display:flex; justify-content:space-between; gap:8px; }
  #list button .why { display:block; color:var(--dim); font-size:12px; line-height:1.3; margin-top:3px; }
  #list button.sel { border-color: var(--ok); }
  .badge { font-size:12px; padding:1px 7px; border-radius: 10px; border:1px solid var(--good); color: var(--good); white-space:nowrap; }
  .badge.chg { border-color: var(--ok); color: var(--ok); }
  .mark { color: var(--good); font-size: 12px; }
  .row { display:flex; flex-wrap:wrap; gap:10px; align-items:center; margin: 14px 0; }
  .label { color: var(--dim); min-width: 92px; font-size: 14px; }
  button { font: inherit; color: var(--ink); background: var(--panel); border:1px solid var(--line); border-radius: 6px; padding: 7px 14px; cursor:pointer; }
  button:hover { border-color: var(--dim); }
  button.on { border-color: var(--ok); color: var(--ok); }
  button.go { background: var(--acc); border-color: var(--acc); color:#fff; }
  video { width:100%; background:#000; border-radius: 8px; display:block; }
  .offset { display:flex; align-items:center; gap:12px; flex:1; min-width: 300px; }
  input[type=range] { flex:1; accent-color: var(--ok); }
  .val { font-variant-numeric: tabular-nums; min-width: 190px; }
  textarea { width:100%; height: 170px; background: var(--panel); color: var(--ink); border:1px solid var(--line); border-radius: 6px; padding: 10px; font: 14px/1.45 ui-monospace, Menlo, monospace; }
  .note { color: var(--dim); font-size: 14px; }
  .audit { background: var(--panel); border:1px solid var(--line); border-radius:8px; padding: 8px 12px; margin: 12px 0 0; font-size: 14px; }
  h2 { font-size: 20px; font-weight: normal; margin: 0; }
</style>
</head>
<body>
<main>
  <h1>Singing shots v6: watch with sound, set the sync by ear</h1>
  <p class="sub">Every clip plays with the song (full mix or vocal only), starting one second before the shot. The slider starts at 0, which is exactly the sync in that cut. Shots that changed since v5 have a v5 / v6 switch; each version has its own slider.</p>
  <div class="layout">
    <nav id="list"></nav>
    <section>
      <h2 id="title"></h2>
      <div class="audit" id="audit"></div>
      <div class="row" id="verRow"><span class="label">Version</span>
        <button class="ver" data-ver="v5">v5 (before)</button><button class="ver on" data-ver="v6">v6 (new cut)</button></div>
      <video id="v" muted playsinline preload="auto" style="margin-top:12px"></video>
      <p class="note" id="frameNo"></p>

      <div class="row">
        <span class="label">Sound</span>
        <div class="offset">
          <button id="minus" title="Sound one frame earlier">−1 frame</button>
          <input id="off" type="range" min="-24" max="24" step="1" value="0">
          <button id="plus" title="Sound one frame later">+1 frame</button>
        </div>
        <span class="val" id="offVal"></span>
      </div>

      <div class="row">
        <span class="label">Playback</span>
        <button id="play" class="go">Play (loop)</button>
        <button id="stop">Stop</button>
        <button class="spd on" data-s="1">Full speed</button>
        <button class="spd" data-s="0.5">Half speed</button>
        <button class="src on" data-a="mix">Full mix</button>
        <button class="src" data-a="vocal">Vocal only</button>
        <button id="lead" class="on" title="One second of the song before the shot, picture held on the first frame">1 s lead-in</button>
      </div>

      <div class="row"><span class="label">This shot</span>
        <button class="verdict" data-v="use">Use it</button>
        <button class="verdict" data-v="use with this offset">Use with this offset</button>
        <button class="verdict" data-v="retake">Retake</button>
        <button class="verdict" data-v="prefer v5">Prefer v5</button>
        <input id="why" placeholder="note (optional)" style="flex:1;min-width:220px;font:inherit;background:var(--panel);color:var(--ink);border:1px solid var(--line);border-radius:6px;padding:7px 10px">
      </div>

      <div class="row"><span class="label">Your picks</span><button id="copy">Copy everything</button><span class="note" id="copied"></span></div>
      <textarea id="out" readonly></textarea>
      <p class="note">+ frames = the sound plays later against the picture; − = earlier. One frame is 41.7 ms. The picture file is never changed here: the offset is only applied in your browser, and the number you pick is what gets built into the cut. Your picks are kept in this browser if you close the page.</p>
    </section>
  </div>
</main>
<script>
// Regenerated by tools/review/sing_page_v6.py from work/lipsync6/page_shots.json. Do not edit.
const SHOTS = /*SHOTS*/;
const PAD = 1.0, FPS = 24, KEY = "sing_v6_picks";

const v = document.getElementById("v"), a = new Audio();
let cur = 0, ver = "v6", off = 0, speed = 1, src = "mix", lead = true, playing = false, timer = null, loopT = null;
let picks = {};
try { picks = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) { picks = {}; }

const $ = id => document.getElementById(id);
const sgn = n => (n > 0 ? "+" : "") + n;
const V = () => SHOTS[cur][ver];
const DUR = () => V().frames / FPS;
const offOf = (id, vr) => ((picks[id] || {}).off || {})[vr] || 0;
function fmtOff() {
  const ms = Math.round(off / FPS * 1000);
  $("offVal").textContent = sgn(off) + " frames (" + sgn(ms) + " ms)" + (off === 0 ? " as in the " + ver + " cut" : off > 0 ? " sound later" : " sound earlier");
}
function drawList() {
  $("list").innerHTML = "";
  SHOTS.forEach((s, i) => {
    const b = document.createElement("button"); const p = picks[s.id];
    b.className = i === cur ? "sel" : ""; b.dataset.id = s.id;
    b.innerHTML = '<span class="top"><span>' + s.id + '</span>' + (s.changed ? '<span class="badge chg">changed</span>' : '<span class="badge">same</span>') + '</span>' +
      '<span class="why">' + (s.changed ? "picture " + s.slip_f + " f earlier than v5" : "not moved") + '</span>' + (p && p.verdict ? '<span class="mark">' + p.verdict + '</span>' : "");
    b.onclick = () => loadShot(i);
    $("list").appendChild(b);
  });
}
function loadShot(i, keepVer) {
  const was = playing; stopAll();
  cur = i; const s = SHOTS[i];
  if (!keepVer || !s[ver]) ver = "v6";
  $("verRow").style.display = s.changed && s.v5 ? "" : "none";
  document.querySelectorAll(".ver").forEach(b => b.classList.toggle("on", b.dataset.ver === ver));
  v.src = V().file; v.load();
  $("title").textContent = s.id + " " + ver + " (" + V().frames + " frames, song time " + s.t0.toFixed(2) + " s)";
  $("audit").innerHTML = (s.changed ? "<b>Changed since v5:</b> picture advanced " + s.slip_f + " f vs v5" : "Not changed since v5") + (s.note ? '<br><span class="note">' + s.note + '</span>' : "");
  const p = picks[s.id]; off = offOf(s.id, ver); $("off").value = off; fmtOff();
  document.querySelectorAll(".verdict").forEach(b => b.classList.toggle("on", !!p && p.verdict === b.dataset.v));
  $("why").value = p ? p.note : "";
  drawList(); showFrame();
  if (was) start();
}
function showFrame() {
  const f = Math.max(0, Math.min(V().frames - 1, Math.round(v.currentTime * FPS)));
  $("frameNo").textContent = "frame " + f + " of " + V().frames;
}
setInterval(showFrame, 40);
function start() {
  stopAll(); playing = true;
  const s = V();
  a.src = src === "mix" ? s.mix : s.vocal; a.playbackRate = speed; v.playbackRate = speed; a.preservesPitch = true;
  const pre = lead ? PAD : 0, shift = off / FPS;
  const run = () => {
    v.pause(); v.currentTime = 0;
    let aStart = PAD - shift - pre, vDelay = pre;
    if (aStart < 0) { vDelay += -aStart; aStart = 0; }
    a.currentTime = aStart;
    a.play().catch(e => console.warn("audio play", e.name));
    timer = setTimeout(() => { v.play().catch(e => console.warn("video play", e.name)); }, vDelay / speed * 1000);
    const total = (vDelay + DUR() + 0.35) / speed * 1000;
    loopT = setTimeout(() => { a.pause(); if (playing) run(); }, total);
  };
  a.addEventListener("canplaythrough", run, { once: true }); a.load();
}
function stopAll() { playing = false; clearTimeout(timer); clearTimeout(loopT); a.pause(); v.pause(); }
function lineFor(s) {
  const p = picks[s.id]; if (!p) return null;
  const o = p.off || {}; const parts = [];
  ["v6", "v5"].forEach(k => { if (s[k] && (o[k] || k === "v6")) parts.push(k + " sound offset " + sgn(o[k] || 0) + " f"); });
  return "- " + s.id + (s.changed ? " (picture " + s.slip_f + " f earlier than v5)" : "") + ": " + (p.verdict || "(no verdict)") + "; " + parts.join(", ") + (p.note ? "\n    note: " + p.note : "");
}
function text() {
  const lines = ["SINGING SHOTS v6: VERDICT, SOUND OFFSET, NOTE (+ = sound later than the picture; 0 = as in that cut)"];
  for (const k of SHOTS) { const l = lineFor(k); if (l) lines.push(l); }
  return lines;
}
function record(verdict) {
  const s = SHOTS[cur];
  const old = picks[s.id] || { off: {} };
  const o = Object.assign({}, old.off); o[ver] = off;
  picks[s.id] = { verdict: verdict || old.verdict || "", off: o, note: $("why").value.trim() };
  try { localStorage.setItem(KEY, JSON.stringify(picks)); } catch (e) {}
  $("out").value = text().join("\n");
  drawList();
}
function setOff(n) { off = Math.max(-24, Math.min(24, n)); $("off").value = off; fmtOff(); record(); if (playing) start(); }
$("off").oninput = e => setOff(+e.target.value);
$("minus").onclick = () => setOff(off - 1);
$("plus").onclick = () => setOff(off + 1);
$("play").onclick = start; $("stop").onclick = stopAll;
document.querySelectorAll(".ver").forEach(b => b.onclick = () => { ver = b.dataset.ver; loadShot(cur, true); });
document.querySelectorAll(".spd").forEach(b => b.onclick = () => { speed = +b.dataset.s; document.querySelectorAll(".spd").forEach(x => x.classList.toggle("on", x === b)); if (playing) start(); });
document.querySelectorAll(".src").forEach(b => b.onclick = () => { src = b.dataset.a; document.querySelectorAll(".src").forEach(x => x.classList.toggle("on", x === b)); if (playing) start(); });
$("lead").onclick = () => { lead = !lead; $("lead").classList.toggle("on", lead); if (playing) start(); };
document.querySelectorAll(".verdict").forEach(b => b.onclick = () => { document.querySelectorAll(".verdict").forEach(x => x.classList.toggle("on", x === b)); record(b.dataset.v); });
$("why").oninput = () => record();
$("copy").onclick = () => { navigator.clipboard.writeText($("out").value).then(() => { $("copied").textContent = "copied"; setTimeout(() => $("copied").textContent = "", 1500); }, () => { $("out").select(); $("copied").textContent = "select the text and copy it"; }); };
(function () { const l = text(); if (l.length > 1) $("out").value = l.join("\n"); })();
loadShot(0);
</script>
</body>
</html>
'''

if __name__ == "__main__":
    main()
