"""Stills of the lyric layer on a cut's clean twin (calligraphy already in the picture), for before/after checks.
    LYRICS_VERSION=v6 python tools/cut/lyric_still.py --clean media/cut/preview_v5_clean.mp4 --frames 2244,2250 --out DIR/after
Writes DIR/after_<frame>.png (full frame, lyric painted as the layer would at assembly; look decided over the whole shot)."""
import argparse, json, sys
from pathlib import Path
import av, numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import lyrics as LY
ROOT = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser()
ap.add_argument('--clean', required=True); ap.add_argument('--frames', required=True); ap.add_argument('--out', required=True)
A = ap.parse_args()
shots = json.load(open(ROOT / 'docs/shots.json'))['shots']
layer = LY.LyricLayer(shots, 960, 540)
want = [int(x) for x in A.frames.split(',')]
frames = {}
with av.open(str(ROOT / A.clean)) as c:
    for f, fr in enumerate(c.decode(video=0)):
        sh = next((s for s in shots if s['in_frame'] <= f < s['out_frame']), None)
        if sh is not None and any(sh['in_frame'] <= w < sh['out_frame'] for w in want):
            frames[f] = fr.to_image().convert('RGB')
for w in want:
    sh = next(s for s in shots if s['in_frame'] <= w < s['out_frame'])
    plan = layer.plan(sh)
    stats = [layer.measure(plan, np.asarray(frames[f]), f - sh['in_frame']) if f in frames else None
             for f in range(sh['in_frame'], sh['out_frame'])]
    look = layer.decide(plan, stats, None)
    img = layer.painter(plan, look)(frames[w], w - sh['in_frame'])
    img.save(f'{A.out}_{w}.png'); print('wrote', f'{A.out}_{w}.png', look['runs'])
