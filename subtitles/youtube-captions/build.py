"""Build YouTube caption files from design/subtitles/cues.json + design/subtitles/tr/<lang>.json.

    python3 tools/subs/build.py                 # every language in tr/ -> previews/subtitles/chaosmonkey.<lang>.srt (+ .vtt)
    python3 tools/subs/build.py --check ja ko   # validate only: ids, line count, line length, reading speed
"""
import json
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SUB = ROOT / 'design/subtitles'
OUT = ROOT / 'previews/subtitles'
MAXLINE = {'zh-Hans': 16, 'zh-Hant': 16, 'ja': 16, 'ko': 20}      # others: 42
MAXCPS = {'zh-Hans': 9, 'zh-Hant': 9, 'ja': 9, 'ko': 12}          # others: 17 (advisory; the rap is fast)


def width(s):
    return sum(1 for ch in s if not unicodedata.combining(ch) and unicodedata.category(ch) != 'Mn')


def stamp(t, sep):
    ms = round(t * 1000)
    return f'{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}{sep}{ms % 1000:03d}'


def check(lang, cues, tr):
    errs, warns = [], []
    ids = [str(c['id']) for c in cues]
    for k in ids:
        if k not in tr or not str(tr[k]).strip():
            errs.append(f'missing id {k}')
    for k in tr:
        if k not in ids:
            errs.append(f'unknown id {k}')
    for c in cues:
        t = tr.get(str(c['id']))
        if not t:
            continue
        rows = t.split('\n')
        if len(rows) > 2:
            errs.append(f"id {c['id']}: {len(rows)} lines")
        if '<' in t or '♪' in t or t != t.strip():
            errs.append(f"id {c['id']}: tag, note or stray whitespace: {t!r}")
        lim = MAXLINE.get(lang, 42)
        for r in rows:
            if width(r) > lim:
                errs.append(f"id {c['id']}: line {width(r)} > {lim}: {r}")
        cps = width(t.replace('\n', '')) / (c['end'] - c['start'])
        if cps > MAXCPS.get(lang, 17):
            warns.append(f"id {c['id']}: {cps:.1f} chars/s over {c['end'] - c['start']:.2f} s: {t!r}")
    return errs, warns


def main():
    args = sys.argv[1:]
    only_check = '--check' in args
    langs = [a for a in args if not a.startswith('--')] or sorted(p.stem for p in (SUB / 'tr').glob('*.json'))
    cues = json.loads((SUB / 'cues.json').read_text())
    bad = 0
    for lang in langs:
        tr = json.loads((SUB / 'tr' / f'{lang}.json').read_text())
        errs, warns = check(lang, cues, tr)
        print(f'{lang}: {len(errs)} errors, {len(warns)} speed warnings')
        for e in errs:
            print('  ERROR', e)
        for w in warns:
            print('  warn ', w)
        bad += len(errs)
        if only_check or errs:
            continue
        OUT.mkdir(parents=True, exist_ok=True)
        srt, vtt = [], ['WEBVTT', '']
        for n, c in enumerate(cues, 1):
            t = tr[str(c['id'])]
            srt += [str(n), f"{stamp(c['start'], ',')} --> {stamp(c['end'], ',')}", t, '']
            vtt += [f"{stamp(c['start'], '.')} --> {stamp(c['end'], '.')}", t, '']
        (OUT / f'chaosmonkey.{lang}.srt').write_text('\n'.join(srt), encoding='utf-8')
        (OUT / f'chaosmonkey.{lang}.vtt').write_text('\n'.join(vtt), encoding='utf-8')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
