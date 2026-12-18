#!/usr/bin/env python3
"""ATTIC v6 review page with sound: review/attic_v6/index.html (+ <ID>_<ver>.mp4, <ID>_mix.m4a, <ID>_vocal.m4a).
Same player as review/f1_ab/ (offset slider in frames, full mix / vocal only, half speed, 1 s lead-in, verdict + copy box),
plus a shot selector and a version selector (v4 as shipped in preview_v4, v5 candidates).

    $PY work/attic5/review_page.py          # (re)cut every picture and sound window listed in SHOTS, write the page
Sound windows start 1.0 s before the shot's first frame and end 1.0 s after its last (media/sound/mix_v3c.wav = the cut's mix,
work/stems/vocals_v4.wav). Pictures are re-encoded H.264 + silent (the page plays the sound from the m4a)."""
import json, os, subprocess
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(ROOT)
OUT = 'review/attic_v6'
MIX, VOC, PAD = 'media/sound/mix_v3c.wav', 'work/stems/vocals_v4.wav', 1.0
# id: (song t0 of frame 0, frames, lyric, [(version label, source mp4, note)])
SHOTS = json.load(open('work/attic6/review_shots.json'))


def sh(c):
    r = subprocess.run(c, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stderr[-600:])


def main():
    os.makedirs(OUT, exist_ok=True)
    page = []
    for sid, d in SHOTS.items():
        t0, n = d['t0'], d['frames']
        for a, src in (('mix', MIX), ('vocal', VOC)):
            st, lead = max(0.0, t0 - PAD), max(0.0, PAD - t0)          # A1 starts at song 0: pad the lead-in with silence
            sh(['ffmpeg', '-y', '-v', 'error', '-ss', f'{st:.4f}', '-t', f'{n / 24 + 2 * PAD - lead:.4f}', '-i', src, '-ac', '2',
                '-af', f'adelay={int(lead * 1000)}:all=1', '-c:a', 'aac', '-b:a', '192k', f'{OUT}/{sid}_{a}.m4a'])
        vers = []
        for k, (label, mp4, note) in enumerate(d['versions']):
            f = f'{sid}_{k}.mp4'
            sh(['ffmpeg', '-y', '-v', 'error', '-i', mp4, '-an', '-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
                f'{OUT}/{f}'])
            vers.append({'id': label, 'file': f, 'note': note})
        page.append({'id': sid, 'frames': n, 'lyric': d.get('lyric', ''), 'what': d.get('what', ''), 'versions': vers})
    html = open('work/attic6/review_template.html').read().replace('/*SHOTS*/[]', json.dumps(page, ensure_ascii=False, indent=1))
    open(f'{OUT}/index.html', 'w').write(html)
    print(f'{OUT}/index.html', [p['id'] for p in page])


if __name__ == '__main__':
    main()
