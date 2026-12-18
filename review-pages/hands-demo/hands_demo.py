#!/usr/bin/env python3
"""Tricky-shots tech demo page for the hand scenes.
Run: python3 tools/kf/hands_demo.py  ->  media/hands_demo/index.html
Add a shot: append a dict to ENTRIES (see the first one). Paths are repo-relative.
Images are thumbnailed (ffmpeg) into media/hands_demo/img/; videos are linked in place
(relative paths), so open the page from disk. Re-run any time; missing files are warned about.
status: "final" (approved, shows the final media big) or "wip" (in progress, preview only)."""
import os, subprocess, html, hashlib, sys
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "media", "hands_demo")
# Example entries (made up): replace with your own shots. Missing files are listed as MISSING, not fatal.
ENTRIES = [
  dict(group="Hand holds and touch"),
  dict(
    title="Two hands, one hold", shot="HOLD_1", time="0:42.00", status="final",
    blurb="Two hands meet on a table. Posed in 3D from a free-licence reference photo, each hand painted separately, "
          "then projected back before the next one was added.",
    final=[("media/keyframes/example/hold/hold_final.mp4", "Final clip as the cut plays it")],
    also=[("media/keyframes/example/hold/hold_alt.mp4", "An earlier approved take")],
    stages=[
      ("3D guide", "media/keyframes/example/hold/guide.jpg", "Rigged hands at the final framing, eyes on the hands."),
      ("Master painting", "media/keyframes/example/hold/paint.jpg", "Painted over the guide."),
      ("Contour fit", "media/keyframes/example/hold/fit.jpg", "Automatic score: how far the painted edges sit from the guide."),
    ],
    after=("What this shot taught: real photos first",
      ["Prompt-only takes drew mittens and tangles; a free-licence photo search (CC0 / CC BY), re-ranked by visual "
       "similarity and mirrored to the right handedness, gave the painter real proportions and finger curl. "
       "The 3D guide still sets the pose."],
      [("media/keyframes/example/hold/hand_search_results.jpg", "Similarity-ranked free-licence photos for a painted hand")])),
  dict(group="Exact actions"),
  dict(
    title="Piano: note-accurate playing", shot="PIANO_1", time="1:10.00", status="wip",
    blurb="A deterministic warp of the painting driven by the song's MIDI: every key goes down on its note's frame.",
    preview=("media/keyframes/example/piano/preview.jpg", "Work in progress"),
    table=("Key check", ["Note", "Frame", "Result"],
           [["C4", "120", "Correct"], ["E4", "132", "Late by 1 frame"]], "Rows marked Correct pass the automatic key check.")),
]

INTRO = ("Hands touching are the shots filmmakers usually cut around, and AI image models are worse: they invent "
 "fingers, merge overlapping hands, and draw piano keys in the wrong pattern. The method: a rigged 3D hand as the "
 "guide, real free-licence hand photos (mirrored to match) as references, each hand painted separately and projected "
 "back in 3D before the next is added, and video chained from real last frames. Where an exact action matters, a "
 "video model is not trusted: piano playing is a deterministic warp of the painting driven by the song's own MIDI, "
 "every key down on its note's frame. Backgrounds (pages, frost, paper keys, walls) are locked plates with the hands "
 "matted on top, so nothing redraws under a finger, and every frame passes automatic checks (placement, motion, "
 "matte hygiene, straight key lines) before it is shown.")

warnings = []
def ref(rel):
    p = os.path.join(ROOT, rel)
    if not os.path.exists(p): warnings.append(rel); return None
    return p
WORKER = os.path.join(ROOT, "work", "hands_demo_worker", "public")
BUNDLE = []  # (src, dst-relative-to-WORKER) for the deployable copy
MODE = ["local"]
def href(p):
    if MODE[0] == "local": return os.path.relpath(p, OUT)
    sub = "clips" if p.lower().endswith(".mp4") else "img"
    dst = sub + "/" + os.path.basename(p)
    BUNDLE.append((p, dst)); return dst
def thumb(rel):
    p = ref(rel)
    if not p: return None
    if p.lower().endswith(".mp4"): return p
    os.makedirs(os.path.join(OUT, "img"), exist_ok=True)
    name = hashlib.md5(rel.encode()).hexdigest()[:10] + "_" + os.path.splitext(os.path.basename(rel))[0] + ".jpg"
    dst = os.path.join(OUT, "img", name)
    if not os.path.exists(dst) or os.path.getmtime(dst) < os.path.getmtime(p):
        subprocess.run(["ffmpeg","-v","error","-y","-i",p,"-vf","scale='min(1100,iw)':-2","-q:v","3",dst],check=True)
    return dst
e = html.escape
def media(rel, big=False):
    p = thumb(rel)
    if not p: return '<div class="missing">missing: %s</div>' % e(rel)
    if p.endswith(".mp4"):
        return '<video controls loop muted playsinline preload="metadata" src="%s#t=0.5"></video>' % e(href(p))
    return '<a href="%s"><img loading="lazy" src="%s"></a>' % (e(href(p)), e(href(p)))

LABEL = {"final": "in the film", "wip": "in progress", "dropped": "not used"}
def card(en):
    if "group" in en: return '<h1 class="group">%s</h1>' % e(en["group"])
    s = '<section id="%s"><h2>%s <span class="tag %s">%s</span></h2>' % (e(en["shot"].split()[0]), e(en["title"]), en["status"], LABEL[en["status"]])
    s += '<p class="meta">%s%s</p><p>%s</p>' % (e(en["shot"]), (" &middot; song " + e(en["time"])) if en["time"] else "", e(en["blurb"]))
    if en.get("final"):
        for rel, cap in en["final"]:
            s += '<div class="big">%s<p class="cap">%s</p></div>' % (media(rel), e(cap))
    if en.get("also"):
        s += '<div class="also">' + "".join('<div>%s<p class="cap">%s</p></div>' % (media(rel), e(cap)) for rel, cap in en["also"]) + '</div>'

    if en.get("preview"):
        s += '<div class="mid">%s<p class="cap">%s</p></div>' % (media(en["preview"][0]), e(en["preview"][1]))
    if en.get("table"):
        cap, head, rows, foot = en["table"]
        s += '<h3>%s</h3><table><tr>%s</tr>%s</table><p class="cap">%s</p>' % (e(cap), "".join("<th>%s</th>" % e(h) for h in head),
            "".join("<tr%s>%s</tr>" % (' class="ok"' if r[-1].startswith("Correct") else "", "".join("<td>%s</td>" % e(c) for c in r)) for r in rows), e(foot))
    if en.get("stages"):
        s += '<h3>How it was made</h3><div class="strip">'
        for lab, rel, cap in en["stages"]:
            s += '<figure>%s<figcaption><b>%s</b><br>%s</figcaption></figure>' % (media(rel), e(lab), e(cap))
        s += '</div>'
    if en.get("after"):
        h, paras, imgs = en["after"]
        s += '<h3>%s</h3>' % e(h) + "".join('<p class="prose">%s</p>' % e(x) for x in paras) + '<div class="also">' + "".join(
            '<div>%s<p class="cap">%s</p></div>' % (media(rel), e(cap)) for rel, cap in imgs) + '</div>'
    return s + '</section>'

CSS = """body{background:#111;color:#ddd;font:15px/1.5 system-ui,sans-serif;margin:0 auto;max-width:1300px;padding:28px}
h1{font-weight:500}h2{font-weight:500;margin-top:56px;border-top:1px solid #333;padding-top:24px}h3{font-weight:500;color:#aaa}
.meta{color:#888;margin:0}.tag{font-size:12px;padding:2px 8px;border-radius:9px;vertical-align:middle;margin-left:8px}
.final{background:#2d5a3a}.wip{background:#5a4a1d}.dropped{background:#444}
h1.group{margin-top:72px;color:#cbb994}.also{display:grid;grid-template-columns:repeat(auto-fill,minmax(420px,1fr));gap:18px}
img,video{width:100%;border-radius:4px;background:#000;display:block}.big{max-width:1100px}.mid{max-width:640px;margin-top:16px}
.cap,figcaption{font-size:12.5px;color:#999;margin:6px 0 0}figcaption b{color:#ccc}
.strip{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:18px}figure{margin:0}
table{border-collapse:collapse;font-size:13.5px;max-width:1100px}th,td{border:1px solid #333;padding:7px 10px;text-align:left;vertical-align:top}
th{color:#aaa;font-weight:500}tr.ok td{background:#1d3324}.prose{max-width:820px}
.missing{border:1px dashed #744;padding:30px;color:#c88;font-size:12px}
footer{margin-top:64px;border-top:1px solid #333;padding-top:16px;color:#888;font-size:13px}a{color:#8ab}"""

def build():
  body = "".join(card(x) for x in ENTRIES)
  return ('<!doctype html><meta charset="utf-8"><title>Tricky shots: hands</title><style>%s</style>'
 '<h1>Tricky shots tech demo: hands</h1><p style="max-width:820px">%s</p>%s'
 '<footer>%s</footer>') % (CSS, e(INTRO), body, footer())
def footer():
  if MODE[0] != "local": return "Method: the project's hard-shots playbook. "
  return 'Method: <a href="%s">docs/HARD_SHOTS_PLAYBOOK.md</a>. Regenerate with tools/kf/hands_demo.py.' % e(href(os.path.join(ROOT, "docs/HARD_SHOTS_PLAYBOOK.md")))

os.makedirs(OUT, exist_ok=True)
open(os.path.join(OUT, "index.html"), "w").write(build())
print("wrote", os.path.join(OUT, "index.html"))
# Deployable copy for the Cloudflare Worker (tricky-shots-hands): cd work/hands_demo_worker && npx wrangler deploy
import shutil
MODE[0] = "worker"; warnings_before = len(warnings)
doc = build(); del warnings[warnings_before:]
for sub in ("img", "clips"):
    shutil.rmtree(os.path.join(WORKER, sub), ignore_errors=True); os.makedirs(os.path.join(WORKER, sub))
for src, dst in BUNDLE:
    if os.path.getsize(src) > 25 * 2**20: print("TOO BIG for Workers assets (25 MiB):", src)
    shutil.copy2(src, os.path.join(WORKER, dst))
open(os.path.join(WORKER, "index.html"), "w").write(doc)
print("wrote", WORKER, len(set(BUNDLE)), "files")
for w in warnings: print("MISSING", w)
