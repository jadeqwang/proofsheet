#!/usr/bin/env python3
"""Build an offline, responsive review gallery for every rendered Short."""
import html
import json
from pathlib import Path
from urllib.parse import quote

from qa import ROOT, load_spec, hook_text

GROUPS = [('orbital-', 'Orbital Sunrise'), ('rare-earth-', 'Rare Earth'),
          ('moongazing-', 'Moongazing'), ('rewind-', 'Rewind'), ('makingof-', 'Making of')]


def esc(value):
    return html.escape(str(value), quote=True)


def seconds(value):
    try:
        return f'{float(value):.2f}s'
    except (TypeError, ValueError):
        return 'unknown'


def main():
    review = ROOT / 'review'
    review.mkdir(exist_ok=True)
    try:
        qa = {r['id']: r for r in json.loads((review / 'qa.json').read_text())['results']}
    except (OSError, ValueError, KeyError, TypeError):
        qa = {}
    groups = {title: [] for _, title in GROUPS}
    groups['Other'] = []
    for path in sorted((ROOT / 'out').glob('*.mp4')):
        if path.name.endswith('_preview.mp4'):
            continue
        spec, error = load_spec(path.stem)
        report = qa.get(path.stem, {})
        status = report.get('status', 'UNCHECKED')
        try:
            stat = path.stat()
            if report and (stat.st_mtime_ns != report.get('file_mtime_ns') or stat.st_size != report.get('file_size')):
                status = 'STALE'
        except OSError:
            status = 'UNAVAILABLE'
        segments = spec.get('segments', [])
        segment_text = ', '.join(f"{seconds(s.get('in'))} → {seconds(s.get('out'))}" for s in segments)
        duration = report.get('duration') if status not in ('STALE', 'UNAVAILABLE') else None
        duration_text = seconds(duration) if duration is not None else 'awaiting QA'
        if duration is None:
            try:
                duration_text += f" (spec: {seconds(sum(float(s['out']) - float(s['in']) for s in segments))})" if segments else ''
            except (ValueError, TypeError, KeyError):
                pass
        hold = ''
        if 'hold' in spec:
            hold = f'<p class="hold"><strong>HOLD</strong> — {esc(spec["hold"])}</p>'
        issues = ''.join(f'<li><strong>{esc(i["level"])}</strong>: {esc(i["message"])}</li>' for i in report.get('issues', []))
        title = next((title for prefix, title in GROUPS if path.stem.startswith(prefix)), 'Other')
        badge_class = status.lower() if status in ('PASS', 'WARN', 'FAIL', 'HOLD', 'SKIP') else 'unchecked'
        groups[title].append(f'''<article>
<video controls preload="metadata" playsinline aria-label="{esc(path.stem)}" src="../out/{quote(path.name, safe='')}"></video>
<div class="details"><h3>{esc(path.stem)}</h3><span class="badge {badge_class}">{esc(status)}</span>
{hold}<p><strong>Duration:</strong> {esc(duration_text)}</p>
<p><strong>Segments:</strong> {esc(segment_text or 'unavailable')}</p>
<p class="hook">{esc(hook_text(spec) or 'Caption unavailable')}</p>
{f'<p class="muted">{esc(error)}</p>' if error else ''}
{f'<ul class="issues">{issues}</ul>' if issues else ''}
<a href="{quote(path.stem, safe='')}_sheet.jpg">Open contact sheet</a></div></article>''')
    sections = ''.join(f'<section><h2>{esc(title)} <span class="count">{len(cards)}</span></h2><div class="grid">{"".join(cards)}</div></section>' for title, cards in groups.items() if cards)
    page = '''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Shorts · Review gallery</title><style>
:root{color-scheme:dark;font-family:system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;background:#141416;color:#eee}
*{box-sizing:border-box}body{margin:0 auto;padding:32px 24px 64px;max-width:1560px}h1{margin:0 0 8px;font-size:32px}h2{font-size:24px;margin:36px 0 16px}h3{font-size:17px;margin:0 0 12px;overflow-wrap:anywhere}
a{color:#b4d3ff}a:focus-visible,video:focus-visible{outline:3px solid #b4d3ff;outline-offset:4px}.muted,.count{color:#aaa}.count{font-size:15px;font-weight:400}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,290px),1fr));gap:24px;align-items:start}
article{border:1px solid #39393e;border-radius:12px;background:#202023;overflow:hidden}video{display:block;width:270px;max-width:100%;height:auto;aspect-ratio:9/16;object-fit:contain;background:#080809;margin:16px auto 0}.details{padding:20px}p{font-size:14px;line-height:1.5;overflow-wrap:anywhere}.hook{font-size:16px}.badge{display:inline-block;border:1px solid currentColor;border-radius:5px;padding:3px 8px;font-size:12px;font-weight:700;letter-spacing:.05em}.pass{color:#9ce0b1}.warn,.skip{color:#f1d18d}.fail,.hold{color:#ffacac}.unchecked{color:#c5c5ce}.hold{background:#3c2528;padding:10px;border-radius:6px}.issues{padding-left:18px;font-size:13px;line-height:1.6;overflow-wrap:anywhere}
</style></head><body><header><h1>Shorts review</h1><p class="muted">Local renders, grouped by film. QA reflects the last checker run; re-run both scripts after renders finish.</p><a href="QA.md">QA report</a> · <a href="qa.json">QA data</a></header>'''
    (review / 'index.html').write_text(page + (sections or '<p>No rendered Shorts yet.</p>') + '</body></html>\n')
    print(review / 'index.html')


if __name__ == '__main__':
    main()
