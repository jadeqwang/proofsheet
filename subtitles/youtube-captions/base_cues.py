"""YouTube caption cues from the song timing. Writes design/subtitles/cues.json (id, start, end, singer, src, en).
Follows the film's lyric-layer rules (tools/cut/lyrics.py): parenthetical echoes and "(ps ps ps)" are not captioned.
Unlike the burned-in layer, 一通百通 IS captioned (viewers of a caption track cannot be assumed to read the inscription)."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/cut'))
sys.path.append(str(Path(__file__).resolve().parents[2] / 'edit' / 'cut-chaosmonkey'))   # toolkit: edit/cut-chaosmonkey/lyrics.py
from lyrics import RAP_ENGLISH
MIN_DUR, LINGER, GAP = 1.2, 0.35, 0.04
lines = json.loads((ROOT / 'analysis/timing_v4.json').read_text())['lines']
keep = [l for l in lines if not l['text'].strip().startswith('(')]
cues = []
for k, l in enumerate(keep):
    s = float(l['start']); e = max(float(l['end']) + LINGER, s + MIN_DUR)
    if k + 1 < len(keep):
        e = min(e, float(keep[k + 1]['start']) - GAP)
    cues.append(dict(id=l['id'], start=round(s, 3), end=round(e, 3), singer=l['singer'], section=l['section'],
                     src=l['text'], en=RAP_ENGLISH.get(l['text'], l['text'])))
out = ROOT / 'design/subtitles/cues.json'
out.write_text(json.dumps(cues, ensure_ascii=False, indent=1))
for c in cues: print(c['id'], c['start'], c['end'], round(c['end']-c['start'],2), c['singer'], '|', c['src'], '|', c['en'] if c['en']!=c['src'] else '')
