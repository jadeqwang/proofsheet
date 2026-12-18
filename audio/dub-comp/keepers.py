"""keepers: one row per unit for a decisions file - the picked source, its scores, the listener's grade, and whether a
higher-scoring unpicked take exists. Written by `report --decisions <file>` as keepers.md / keepers.json.
Listener grades: config "listener_json": [files, oldest first], each {"units": {uid: {"pick", "grade", "confidence",
"ranking": [{"take", "note"}]}}}; the newest round that ranks the picked take wins; the grade is shown only when that
round's pick is the picked take (otherwise the take's rank and note in that round)."""
import os
from common import jload, jdump


def keepers(cfg, decisions):
    sc = jload(cfg.out('analysis', 'scores.json')); dfile = jload(cfg.p(decisions)); dec = dfile['units']
    units = cfg.lines(); UN = {u['id']: u for u in units}
    tk = {t['id']: t for t in cfg.d['takes']}
    lab = lambda t: f"{t} ({os.path.basename(tk[t].get('src', ''))})" if t in tk else t
    rounds = []
    for f in cfg.d.get('listener_json', []):
        if os.path.exists(cfg.p(f)):
            rounds.append((os.path.basename(f), jload(cfg.p(f)).get('units', {})))

    def listener(uid, take):
        for name, R in reversed(rounds):
            e = R.get(uid)
            if not e:
                continue
            rk = [r.get('take') for r in e.get('ranking', [])]
            if e.get('pick') == take or take in rk:
                note = next((r.get('note', '') for r in e.get('ranking', []) if r.get('take') == take), '')
                if e.get('pick') == take:
                    return dict(round=name, grade=e.get('grade'), confidence=e.get('confidence'), note=note)
                return dict(round=name, grade=None, rank=rk.index(take) + 1, listener_pick=e.get('pick'), note=note)
        return None

    rows = []
    for u in units:
        d = dec.get(u['id'], {})
        parts = d.get('parts') or [d]
        for i, pd in enumerate(parts):
            uid = u['id'] if len(parts) == 1 else f"{u['id']} ({i + 1}/{len(parts)})"
            words = pd.get('words') or u.get('text') or ' '.join(w['w'] for w in u['words'])
            r = dict(unit=uid, start=round(u['start'], 2), text=words, section=u.get('section'))
            if pd.get('take'):
                su = pd.get('from_unit', u['id']); A = sc['units'][su]['attempts']
                a = next(x for x in A if x['take'] == pd['take'] and x['attempt'] == pd.get('attempt', 1))
                r.update(source=lab(pd['take']), take=pd['take'], scored_as=su if su != u['id'] else None, composite=a['composite'], verdict=a['verdict'],
                         lyrics=a['sub'].get('lyrics'), pitch=a['sub'].get('pitch'), pct_within_50=a['pitch'].get('pct_within_50'), timing=a['sub'].get('timing'), breaks=a['sub'].get('breaks'))
                here = sc['units'].get(u['id'], {}).get('attempts', []) if su == u['id'] else A
                better = sorted([x for x in here if x['take'] != pd['take'] and x['composite'] > a['composite']], key=lambda x: -x['composite'])
                r['higher_unpicked'] = [dict(take=x['take'], composite=x['composite']) for x in better[:3]]
                r['listener'] = listener(su, pd['take']) if su != u['id'] and not listener(u['id'], pd['take']) else listener(u['id'], pd['take'])
            elif pd.get('source') == 'reference' or u['source'] == 'reference':
                r.update(source='Suno', take=None, composite=None); r['listener'] = None
            else:
                r.update(source='(none)', take=None, composite=None); r['listener'] = None
            rows.append(r)
    for x in dfile.get('extra_regions', []):
        rows.append(dict(unit=x.get('id', 'extra'), start=x['t0'], text=x.get('note', ''), source='Suno (kept stretch of the lead stem)', take=None, composite=None, listener=None))
    rows.sort(key=lambda r: r['start'])

    def line(r):
        if r.get('composite') is None:
            return f"| {r['unit']} | {r['text'][:46]} | {r['source']} | - | - | - | - | - | - | - |"
        li = r.get('listener'); g = '-'
        if li:
            g = (f"**{li['grade']}**" + (f" ({li['confidence']})" if li.get('confidence') else '') if li.get('grade') else f"ranked {li['rank']} (listener pick {li['listener_pick']})") + f" - {li['note']} [{li['round']}]"
        hb = ', '.join(f"{x['take']} {x['composite']:.0f}" for x in r['higher_unpicked']) or 'no'
        sa = f" *(sung as {r['scored_as']})*" if r.get('scored_as') else ''
        return f"| {r['unit']} | {r['text'][:46]} | {r['source']}{sa} | {r['composite']:.0f} {r['verdict'][0].upper()} | {r['lyrics']} | {r['pitch']} ({r['pct_within_50']}%) | {r['timing']} | {r['breaks']} | {g} | {hb} |"

    head = "| Unit | Words | Picked source | Composite | Lyrics | Pitch (% within 50 c) | Timing | Breaks | Listener | Higher-scoring unpicked take |\n|---|---|---|---|---|---|---|---|---|---|"
    scored = [r for r in rows if r.get('composite') is not None]
    L = [f"# Keepers: {cfg.d.get('song', '')} - {os.path.basename(decisions)}\n",
         "One row per unit, the source actually picked. Scores are the numeric sub-scores (0-100; G good, U usable, W weak); they measure "
         "agreement with the reference lead (words, note, timing, breaks), not expressiveness - the listener column is the by-ear judgement. "
         "A higher-scoring unpicked take is normal where the listener or the artist chose by ear.\n",
         f"{len(scored)} sung units/parts from takes, {len(rows) - len(scored)} kept as Suno. "
         f"Listener grades from: {', '.join(n for n, _ in rounds) or 'none configured'}.\n",
         "## Song order\n", head] + [line(r) for r in rows] + ["\n## Weakest first (by composite)\n", head] + [line(r) for r in sorted(scored, key=lambda r: r['composite'])]
    open(cfg.out('keepers.md'), 'w').write('\n'.join(L) + '\n')
    jdump(dict(decisions=decisions, rows=rows), cfg.out('keepers.json'))
    print(f"keepers: {len(rows)} rows -> keepers.md, keepers.json; no listener entry for: {[r['unit'] for r in scored if not r.get('listener')]}")
