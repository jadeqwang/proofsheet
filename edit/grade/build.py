#!/usr/bin/env python3
"""Build the HALYS grade from docs/grade.json (the only place the look is set).

    .venv/bin/python tools/grade/build.py            # LUTs + docs/picks.json phase_grades + docs/picks_grade.json
    .venv/bin/python tools/grade/build.py --format   # same, and re-lays docs/grade.json out as a table first
    .venv/bin/python tools/edit/merge_picks.py       # lays docs/picks_grade.json over the picks
    .venv/bin/python tools/edit/assemble.py --name grade_v1 --profile preview --audio media/audio/halys_mix.wav

Writes:
  work/grade/luts/print.cube              the film print, over every graded shot (assemble: phase_grades["print"])
  work/grade/luts/phase_<phase>.cube      one look per light phase
  work/grade/luts/shot_<ID>.cube          shots with trims: the trim, then the shot's phase look, in one LUT
  work/grade/luts/shot_<ID>_to.cube       the end state of a time-varying shot (C11, I1)
  work/grade/luts/shot_<ID>_matte.cube    a secondary inside the shot's matte (C6; mattes from tools/grade/matte.py)
  docs/picks.json -> "phase_grades"       (only that key is touched)
  docs/picks_grade.json                   per-shot {"grade", "phase_grade", "grain"} for merge_picks.py
A LUT file is rewritten only when its content changes, so assemble's cache re-renders only the shots that moved.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import look  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
GRADE = ROOT / 'docs' / 'grade.json'
PICKS = ROOT / 'docs' / 'picks.json'
FRAG = ROOT / 'docs' / 'picks_grade.json'


def cube(rel, fn, n, title):
    p = ROOT / rel
    tmp = p.with_name(p.name + '.new')
    look.write_cube(tmp, fn, n, title)
    if p.exists() and p.read_bytes() == tmp.read_bytes():
        tmp.unlink()
        return 'same'
    tmp.replace(p)
    return 'written'


def dumps(o, ind=0):
    """JSON with short leaves on one line (curves, tints, qualifiers), so docs/grade.json reads as a table.
    `build.py --format` rewrites docs/grade.json in this layout (content unchanged)."""
    flat = json.dumps(o)
    if not isinstance(o, (dict, list)) or len(flat) + ind <= 118:
        return flat
    pad = ' ' * (ind + 1)
    if isinstance(o, list):
        return '[\n' + ',\n'.join(pad + dumps(v, ind + 1) for v in o) + '\n' + ' ' * ind + ']'
    return '{\n' + ',\n'.join(f'{pad}{json.dumps(k)}: {dumps(v, ind + 1)}' for k, v in o.items()) + '\n' + ' ' * ind + '}'


def clean(d):
    return {k: v for k, v in d.items() if not k.startswith('_')} if isinstance(d, dict) else d


def main():
    g = json.loads(GRADE.read_text())
    if '--format' in sys.argv:
        GRADE.write_text(dumps(g) + '\n')
    n = int(g.get('lut_size', 33))
    ld = g.get('lut_dir', 'work/grade/luts')
    phases = {k: clean(v) for k, v in g['phases'].items() if not k.startswith('_')}
    shots_doc = json.loads((ROOT / 'docs' / 'shots.json').read_text())['shots']
    phase_of = {s['id']: s.get('phase') for s in shots_doc}
    stat = {}

    pg = {'_doc': 'Built by tools/grade/build.py from docs/grade.json: edit that file, not this key. Each phase is a '
                  '3D LUT (+ grain); "print" is applied over every graded shot after its phase and shot grade, '
                  'and carries the film grain and halation model (tools/edit/README.md).'}
    pr = clean(g['print'])
    stat['print'] = cube(f'{ld}/print.cube', look.chain(clean(pr.get('look', {}))), n, 'HALYS print')
    pg['print'] = {'lut': f'{ld}/print.cube', 'grain': clean(pr.get('grain')), 'halation': clean(pr.get('halation'))}
    for name, p in phases.items():
        stat[name] = cube(f'{ld}/phase_{name}.cube', look.chain(clean(p.get('look', {}))), n, f'HALYS {name}')
        e = {'lut': f'{ld}/phase_{name}.cube'}
        for k in ('grain_scale', 'grain_size'):
            if k in p:
                e[k] = p[k]
        pg[name] = e

    frag = {'_doc': 'Built by tools/grade/build.py from docs/grade.json "shots" (do not edit by hand). Merged by '
                    'tools/edit/merge_picks.py.', 'picks': {}}
    shots = {k: clean(v) for k, v in g.get('shots', {}).items() if not k.startswith('_')}
    unknown = set(shots) - set(phase_of)
    if unknown:
        sys.exit(f'grade.json names unknown shots: {sorted(unknown)}')
    leave = set(g.get('leave', []))
    # every shot gets an entry (so removing a trim from grade.json also removes it from the picks), except "leave"
    for sid in [s['id'] for s in shots_doc if s['id'] not in leave]:
        s = shots.get(sid, {})
        ph = s.get('phase', phase_of.get(sid))           # "phase": null = no phase look (rendered skies)
        base = clean(phases[ph].get('look', {})) if ph else {}
        entry = {}
        if 'trim' in s or 'to' in s:
            trim = clean(s.get('trim', {}))
            stat[sid] = cube(f'{ld}/shot_{sid}.cube', look.chain(trim, base), n, f'HALYS {sid}')
            gr = {'lut': f'{ld}/shot_{sid}.cube'}
            if 'to' in s:
                to = clean(s['to'])
                to_base = clean(phases[to['phase']].get('look', {})) if to.get('phase') else base
                stat[sid + '_to'] = cube(f'{ld}/shot_{sid}_to.cube', look.chain(clean(to.get('trim', {})), to_base),
                                         n, f'HALYS {sid} end')
                gr['to'] = {'lut': f'{ld}/shot_{sid}_to.cube'}
                for k in ('ease', 'span'):
                    if k in to:
                        gr[k] = to[k]
            entry['phase_grade'] = False
        else:
            gr = {}
            entry['phase_grade'] = bool(ph)
        if 'matte' in s:                                  # secondary inside a SAM matte (tools/grade/matte.py)
            stat[sid + '_matte'] = cube(f'{ld}/shot_{sid}_matte.cube', look.chain(clean(s['matte']['look'])), n,
                                        f'HALYS {sid} matte')
            gr['mattes'] = [{'dir': f'work/grade/mattes/{sid}', 'pattern': 'm*.png',
                             'lut': f'{ld}/shot_{sid}_matte.cube'}]
        for k in ('blur', 'print', 'halation', 'window'):
            if k in s:
                gr[k] = s[k]
        entry['grade'] = gr
        if 'grain' in s:
            entry['grain'] = s['grain']
        if 'crop' in s:                                   # a punch-in (merge_picks lays it over the pick's crop)
            entry['crop'] = s['crop']
        frag['picks'][sid] = entry

    d = json.loads(PICKS.read_text())
    d['phase_grades'] = pg
    PICKS.write_text(json.dumps(d, indent=1))
    FRAG.write_text(json.dumps(frag, indent=1) + '\n')
    w = [k for k, v in stat.items() if v == 'written']
    print(f'{len(stat)} LUTs ({len(w)} changed: {", ".join(w) or "none"}); {len(frag["picks"])} shot entries -> '
          f'{FRAG.relative_to(ROOT)}; phase_grades -> {PICKS.relative_to(ROOT)}')


if __name__ == '__main__':
    main()
