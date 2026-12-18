#!/usr/bin/env python3
"""Grade mattes: SAM 2.1 video mattes (tools/comp/seg.py) for a shot-grade secondary ("mattes" in a grade dict).

    .venv/bin/python tools/grade/matte.py C6

Prompts are per-shot constants in docs/grade.json -> shots.<ID>.matte {"objects": [{"prompts": [{frame, points, labels}, ...]}, ...], "look": {...}}
(1920x1080 coordinates of the edit's conformed frames); "objects" is a list of SAM objects (max-combined);
optional "temporal": k averages each matte over +-k frames (near-locked shots whose matte flickers). The plate is re-decoded through the edit's own conform
(tools/edit/assemble.py sources, the pick in docs/picks.json: video, still or frames). Writes work/grade/mattes/<ID>/m%04d.png (8-bit,
soft) and check.jpg (matte over the plate, first / middle / last frame). Re-run when the take or prompts change.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools' / 'edit'))
sys.path.insert(0, str(ROOT))
sys.path.append(str(Path(__file__).resolve().parent.parent / 'pipeline'))   # toolkit: edit/pipeline/assemble.py


def main(sid):
    import assemble
    from tools.comp import seg
    g = json.loads((ROOT / 'docs' / 'grade.json').read_text())
    spec = g['shots'][sid]['matte']
    pick = json.loads((ROOT / 'docs' / 'picks.json').read_text())['picks'][sid]
    shot = next(s for s in json.loads((ROOT / 'docs' / 'shots.json').read_text())['shots'] if s['id'] == sid)
    n = shot['out_frame'] - shot['in_frame']
    frames = list(assemble.SOURCES[pick['kind']](pick, n, 1920, 1080))
    total = np.zeros((n, 1080, 1920), np.float32)
    for obj in spec['objects']:                       # one SAM object per entry; mattes are max-combined
        ms = seg.video_matte(frames, obj['prompts'])
        total = np.maximum(total, np.stack(ms))
    k = int(spec.get('temporal', 0))                 # running mean over +-k frames: steadies a matte that flickers
    if k:                                             # (only for near-locked shots)
        total = np.stack([total[max(0, i - k):i + k + 1].mean(0) for i in range(n)])
    out = ROOT / 'work' / 'grade' / 'mattes' / sid
    out.mkdir(parents=True, exist_ok=True)
    for i, m in enumerate(total):
        Image.fromarray((np.clip(m, 0, 1) * 255 + 0.5).astype(np.uint8)).save(out / f'm{i:04d}.png')
    tiles = []
    for i in (0, n // 2, n - 1):
        f = frames[i] * (1 - 0.6 * total[i][..., None]) + np.array([1, 0, 0.6]) * 0.6 * total[i][..., None]
        tiles.append(Image.fromarray((np.clip(f, 0, 1) * 255).astype(np.uint8)).resize((640, 360)))
    sheet = Image.new('RGB', (1920, 360))
    for k, t in enumerate(tiles):
        sheet.paste(t, (640 * k, 0))
    sheet.save(out / 'check.jpg', quality=88)
    print(f'{sid}: {n} mattes -> {out.relative_to(ROOT)}')


if __name__ == '__main__':
    for a in sys.argv[1:]:
        main(a)
