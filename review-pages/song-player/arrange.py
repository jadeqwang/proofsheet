#!/usr/bin/env python3
"""Turn the director's song wall into an exact arrangement for the song player ("my arrangement" track).

    python3 arrange.py run SHELF_DIR RUN      RUN is a folder in SHELF_DIR/arrange/runs/ holding calls.json (from the button)
                                              or calls.txt (pasted "Copy my calls")
    python3 arrange.py prompt SHELF_DIR RUN   only write the agent's brief, RUN/prompt.md
    python3 arrange.py check SHELF_DIR RUN    only check RUN/arrangement.json

run: brief -> fresh agent with no tools, answers in JSON -> check, up to 2 corrections -> current.json -> page rebuilt.
The film, the scene shelf and the clips are never changed. Every run keeps its folder.
ARRANGE_AGENT replaces the agent command: it gets the brief on stdin and prints the JSON answer.
"""
import json, os, re, shlex, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import build as B
AGENT = 'claude -p --model claude-opus-5-6 --effort high --strict-mcp-config --tools "" --no-session-persistence'
SHELF = None      # set by main()


def page_data(): return B.page_data(os.path.join(SHELF, 'player.html'))


def parse_text(txt, D):
    """"Copy my calls" text -> the same shape as the browser's saved calls."""
    ids = {s['id']: s for s in D['wall']['scenes']}; secs = {x['label']: x['id'] for x in D['wall']['sections']}; secs['Anywhere yet'] = ''
    A, part = {}, ''
    put = lambda i, **k: A.setdefault(i, {}).update(k) if i in ids else None
    for ln in txt.splitlines():
        if ln.startswith('My card order'): part = 'order'
        elif ln.startswith('Pinned clips'): part = 'pins'
        if not ln.startswith('- '): continue
        if part == 'order':
            lab, rest = ln[2:].split(':', 1)
            if lab.strip() not in secs: continue
            for n, i in enumerate(re.findall(r'\[([a-z0-9_-]+)\]', rest)):
                put(i, order={'in': secs[lab.strip()], 'n': n})
                if i in ids and not ids[i]['span']: put(i, place=secs[lab.strip()])
        elif part == 'pins':
            m = re.match(r'- .*? \[([a-z0-9_-]+)\].*?: (\S+/\S+) \(', ln)
            if m and m[1] in ids: A.setdefault(m[1], {}).setdefault('pins', {})[m[2]] = {'on': True}
        else:
            m = re.match(r'- .*? \[([a-z0-9_-]+)\]: (.*)$', ln)
            if not m: continue
            body, _, note = m[2].partition('note: ')
            if note: put(m[1], note=note.strip())
            for b in body.split('; '):
                b = b.strip()
                if b == 'Rest it': put(m[1], call='rest')
                elif b.startswith('prefer '): put(m[1], take=b[7:])
                elif b.startswith('roughly: '): put(m[1], place=secs.get(b[9:], ''))
                elif 'would move to: ' in b: put(m[1], move=secs.get(b.split('would move to: ')[1], ''))
    return A


def load(run):
    D = page_data(); j, t = os.path.join(run, 'calls.json'), os.path.join(run, 'calls.txt')
    c = json.load(open(j)) if os.path.isfile(j) else dict(calls=parse_text(B.read(t), D), placed={}, pasted=True)
    return D, c


def film_sec(D, s):
    k = ''
    for x in D['wall']['sections']:
        if s['span'][0] >= x['t'] - 0.01: k = x['id']
    return k


def place(D, A, s):
    a = A.get(s['id'], {})
    if s['span']: return a['move'] if a.get('move') is not None else film_sec(D, s)
    for v in (a.get('place'), a.get('move'), s.get('section')):
        if v is not None: return v
    return ''


def wall(D, A):
    """[(section, [scenes in their order])], the unplaced last; the same rules as the Song wall."""
    out = []
    for x in D['wall']['sections'] + [dict(id='', label='Anywhere yet', t=None, words='')]:
        L = [s for s in D['wall']['scenes'] if place(D, A, s) == x['id'] and A.get(s['id'], {}).get('call') != 'rest']
        o = lambda s: A.get(s['id'], {}).get('order') or {}
        film = lambda s: s['span'][0] if s['span'] and A.get(s['id'], {}).get('move') in (None, film_sec(D, s)) else 1e9
        mine = sorted((s for s in L if o(s).get('in') == x['id']), key=lambda s: o(s)['n'])
        out.append((x, mine + sorted((s for s in L if s not in mine), key=film)))
    return out


def media(s, path): return next((m for m in s['media'] if m['path'] == path), None)


HOLD = .3      # seconds a scene stays on screen after its hit, at least


def hits(D, A):
    """[(scene id, on screen from, hit, what)]: moments that must land on the music, e.g. a door that slams on the drum. `hits` in
    scenes.json: song second, `lead` = seconds of run-up that must be seen first. Only for a chosen take timed by its own music."""
    out = []
    for x, L in wall(D, A):
        for s in L if x['id'] else []:
            m = media(s, A.get(s['id'], {}).get('take')) or (s['media'] or [{}])[0]
            for h in s.get('hits') or []:
                if m.get('video') and m.get('at') is not None and m['at'] <= h['song'] + .02 and h['song'] + HOLD <= m['at'] + m['dur']:
                    out.append((s['id'], round(max(m['at'], h['song'] - h.get('lead', 0)), 3), h['song'], h['what']))
    return out


def slots(D, A):
    """{id: (start, end)} for the pinned scenes on the wall. The film time, but when the chosen take is longer and matches the
    song beyond it, the slot grows with the take as far as the wall leaves that stretch free. Without this a longer take was
    cut to the old film slot."""
    W = [(x, s) for x, L in wall(D, A) if x['id'] for s in L]; Z = D['wall']['sections']; out = {}
    stays = lambda s: s['span'] and (s.get('pin') or A.get(s['id'], {}).get('move') in (None, film_sec(D, s)))
    held = [(s['id'], *s['span']) for x, s in W if stays(s)]
    for x, s in W:      # a scene with no film time there may need any part of its section
        if not stays(s):
            k = Z.index(next(z for z in Z if z['id'] == x['id'])); held.append((s['id'], x['t'], Z[k + 1]['t'] if k + 1 < len(Z) else D['duration']))
    for x, s in W:
        if not (s.get('pin') and s['span']): continue
        a, b = s['span']; m = media(s, A.get(s['id'], {}).get('take')) or (s['media'] or [{}])[0]
        if m.get('video') and m.get('at') is not None and m['at'] < b and m['at'] + m['dur'] > a:
            lo = max([0] + [min(q, a) for i, p, q in held if i != s['id'] and p < a]); hi = min([D['duration']] + [max(p, b) for i, p, q in held if i != s['id'] and q > b])
            a, b = max(lo, min(a, m['at'])), min(hi, max(b, m['at'] + m['dur']))
        out[s['id']] = (round(a, 3), round(b, 3))
    for i, on, t, _ in hits(D, A):      # the run-up to a hit belongs to the scene that hits
        for k, (a, b) in out.items():
            if k == i and on < a <= t + .05: out[k] = (on, b)
            elif k != i and a < on < b <= t + HOLD: out[k] = (a, on)
    return out


def film_only(D):
    """pictures in the film that no shelf scene owns (titles, cards)"""
    sp = [s['span'] for s in D['wall']['scenes'] if s['span']]
    return [e for e in D['plan'] if not any(a < e['end'] - .05 and b > e['t'] + .05 for a, b in sp)]


RULES = """You are placing the scenes of a finished-song music video on the song's timeline. The director sorted scene cards into song sections, in order, on a "song wall". Turn that into exact start and end times. This is a preview arrangement for a viewer page; it does not change the film. You have no tools: everything you need is below. Reply with ONE JSON object and nothing else.

Reply format:
{"summary": "two or three plain sentences on what this arrangement does",
 "shots": [{"id": "...", "path": "...", "t": 0.0, "end": 4.0, "from": 0.0, "speed": 1.0, "why": "short plain reason, shown on the card"}],
 "not_placed": [{"id": "...", "why": "..."}],
 "questions": ["only decisions the director must make, one short plain sentence or two each, most important first"]}

Fields:
- "t"/"end": song seconds. "path": one of that scene's takes, copied exactly. "from": the clip's own start second. "speed": 1 is as made.
- To show a scene exactly as the film has it (only for scenes with a film time), leave out "path"; "from" is then the film second to start at (default: its film start).
- For a film picture that no scene owns, use id "film" with "from" as the film second.

Rules, most important first:
1. The song wall wins: each scene goes in its section, in the wall's order. Where the wall disagrees with an older film time, follow the wall and say what gives way.
2. Follow the director's notes literally (a clip that "begins at" a lyric starts when that lyric starts; if they ask about varying speed, choose a sensible speed and say what it does to the length).
3. Scenes whose section has not changed keep their film time and film clip unless a neighbour needs the room. Scenes marked FIXED keep their time, and fill all of it; only trim one when the wall itself puts another scene in the same stretch, then trim by whole beats and add a question. A FIXED scene moved to the next section because most of it plays there stays at its film time.
4. A clip marked LIP-SYNC must run at exactly its given song time, at speed 1, whole. Other shots give way. The same goes for a scene marked MUST LAND: it is on screen, at its own song time and speed 1, for the whole stretch given there. The shot before it ends where that stretch starts, even if that shortens a film time or the end of a sung word.
5. Use the take marked PREFERRED. Otherwise prefer a pinned moving clip, then the first take. Never use a take labelled rejected, do not use, compare, or reference for something else. A clip marked "machine/beat clip" (it has a song time) should keep its phase: shift it by whole beats, keep speed 1. Clips without that may run at speed 0.5 to 2.
6. Cut on beats, best on downbeats, or on the start of a sung word. Do not cut within 0.3 s after a sung line starts.
7. No shot under 0.7 s; aim for 1.5 s or more. If a section holds more than it can show, shorten stills first, then trim clips; only leave a scene out (not_placed) if it cannot get 0.7 s. A video never runs past its own end; a still can be any length, but do not stretch one past about 5 s to hide a gap.
8. Leave real gaps empty: never add scenes from "Anywhere yet" and never invent material. If a scene moved away and nothing took its place, that stretch is a gap.
9. Film pictures no scene owns stay where they are only if the wall leaves that stretch free. If they are pushed out, add a question.
10. Quotes and scenes the director placed at exact times keep those exact times, on top; others give way.
Write for the director in plain words, times as m:ss. Shots must not overlap."""


def prompt(run):
    D, c = load(run); A = c['calls']; W = wall(D, A); SL = slots(D, A); HT = hits(D, A); L = [RULES, '', '# The song', 'Length on screen %.1f s; singing and music end at %.2f s.' % (D['duration'], D['song_end']), '', 'Sung lines (start, end):']
    L += ['- %.2f to %.2f  %s' % (l['t'], l['end'], l['text']) for l in D['lines']]
    beats, bar = D['beats'], D['bar']
    if beats: L += ['', 'Beats; each line is one bar, downbeat first:'] + ['bar %d: %s' % (i // bar + 1, ', '.join('%.2f' % b for b in beats[i:i + bar])) for i in range(0, len(beats), bar)]
    else: L += ['', 'No beat times are listed. Cut on the sung words, section starts and clip starts; do not invent beats.']
    L += ['', '# The song wall']
    for k, (x, S) in enumerate(W):
        end = D['wall']['sections'][k + 1]['t'] if k + 1 < len(D['wall']['sections']) else D['duration']
        L += ['', '## %s' % x['label'] + (' (%.2f to %.2f) %s' % (x['t'], end, x['words']) if x['id'] else ': NOT to be used')]
        if not x['id']:
            L.append(', '.join('%s [%s]%s' % (s['title'], s['id'], ' (its film time %.2f to %.2f is now free)' % tuple(s['span']) if s['span'] else '') for s in S)); continue
        for n, s in enumerate(S, 1):
            a = A.get(s['id'], {}); f = '%.2f to %.2f' % SL.get(s['id'], tuple(s['span'])) if s['span'] else 'not in the film'
            L.append('%d. %s, id "%s". Goes with: %s. Film time: %s%s.%s' % (n, s['title'], s['id'], s['line'], f, ', MOVED here by the director' if s['span'] and a.get('move') is not None and a['move'] != film_sec(D, s) else '', ' FIXED.' if s.get('pin') else ''))
            L += ['   MUST LAND: %s at %.2f. On screen from %.2f to at least %.2f.' % (w, t, on, t + HOLD) for i, on, t, w in HT if i == s['id']]
            if a.get('note'): L.append('   DIRECTOR\'S NOTE: ' + a['note'])
            if s.get('now'): L.append('   Status: ' + s['now'])
            pins = {p for p, v in (a.get('pins') or {}).items() if v.get('on')}
            show = [m for q, m in enumerate(s['media']) if q < 4 or m['path'] == a.get('take') or m['path'] in pins]
            for m in show:
                b = ['video %.2f s' % m['dur'] if m['video'] else 'still']
                if 'at' in m: b.append('its music matches song time %.2f, machine/beat clip' % m['at'])
                if s.get('at') is not None and m['video']: b.append('LIP-SYNC, must start at %.2f' % s['at'])
                if m['path'] == a.get('take'): b.append('PREFERRED')
                if m['path'] in pins: b.append('pinned by the director')
                L.append('   - %s | %s | %s' % (m['path'], m['label'], '; '.join(b)))
    L += ['', '# Film pictures no scene owns'] + ['- id "film", from %.2f, %.2f to %.2f: %s' % (e['t'], e['t'], e['end'], e['label']) for e in film_only(D)]
    put = [(i, p) for i, p in (c.get('placed') or {}).items() if p]
    if put: L += ['', '# Placed by the director at exact times'] + ['- id "%s": %.2f to %.2f' % (i, p['t'], p['t'] + p['len']) for i, p in put]
    off = [i for i, p in (c.get('placed') or {}).items() if not p]
    if off: L += ['', 'Taken off by the director, do not use: ' + ', '.join(off)]
    open(os.path.join(run, 'prompt.md'), 'w').write('\n'.join(L) + '\n')
    return D, c


def check(run, D, c):
    """-> (errors, arrangement ready for the page)"""
    A, bad = c['calls'], []
    try: X = json.load(open(os.path.join(run, 'arrangement.json')))
    except (OSError, ValueError) as e: return ['not valid JSON: %s' % e], None
    S = {s['id']: s for s in D['wall']['scenes']}; O = {o['id']: o for o in D['clips']}; putd = {i: p for i, p in (c.get('placed') or {}).items() if p}
    if not isinstance(X, dict) or not isinstance(X.get('shots'), list) or not X['shots']: return ['no list of shots'], None
    try:
        shots = [dict(id=str(q['id']), path=q.get('path') or None, t=round(float(q['t']), 3), end=round(float(q['end']), 3), speed=float(q.get('speed') or 1), why=str(q.get('why') or ''),
                      **({'from': round(float(q['from']), 3)} if q.get('from') is not None else {})) for q in X['shots']]
        X = dict(summary=str(X.get('summary') or ''), questions=[str(q) for q in X.get('questions') or []], not_placed=[dict(id=str(q['id']), why=str(q.get('why') or '')) for q in X.get('not_placed') or []])
    except (KeyError, TypeError, ValueError, AttributeError) as e: return ['a field is missing or not a number: %r' % e], None
    shots.sort(key=lambda q: q['t']); sec = {s['id']: (k, n) for k, (x, L) in enumerate(wall(D, A)) if x['id'] for n, s in enumerate(L)}; prev = None
    for q in shots:
        n = '%s at %.2f' % (q['id'], q['t']); ln = q['end'] - q['t']
        if q['t'] < 0 or q['end'] > D['duration'] + .01 or ln < .69: bad.append('%s: bad length or outside the film (%.2f to %.2f)' % (n, q['t'], q['end']))
        if prev and q['t'] < prev['end'] - .005: bad.append('%s overlaps %s' % (n, prev['id']))
        prev = q
        if not .5 <= q['speed'] <= 2: bad.append('%s: speed %.2f is outside 0.5 to 2' % (n, q['speed']))
        s = S.get(q['id'])
        if q['id'] == 'film' or (s and not q['path']):
            if s and not s['span']: bad.append('%s: not in the film, so it needs a path' % n); continue
            q['film'] = q.pop('from', s['span'][0] if s else q['t']); q['speed'] = 1.0
            if q['film'] < 0 or q['film'] + ln > D['duration'] + .05: bad.append('%s: runs outside the film track' % n)
            if s and (q['film'] < s['span'][0] - .05 or q['film'] + ln > s['span'][1] + .05): bad.append('%s: longer than its film stretch %.2f to %.2f from %.2f' % (n, *s['span'], q['film']))
        elif q['id'] in O:
            q['from'] = q.get('from', 0.0)
            if q['id'] not in putd: bad.append('%s: the director did not place this extra clip' % n)
            if q['from'] + ln * q['speed'] > O[q['id']]['dur'] + .6: bad.append('%s: runs past the end of the clip (%.2f s)' % (n, O[q['id']]['dur']))
        elif not s: bad.append('%s: no such scene' % n); continue
        else:
            m = media(s, q['path']); q['from'] = q.get('from', 0.0)
            if not m: bad.append('%s: no such take: %s' % (n, q['path'])); continue
            if m['video'] and (q['from'] < 0 or q['from'] + ln * q['speed'] > m['dur'] + .06): bad.append('%s: runs past the end of its clip (%.2f s)' % (n, m['dur']))
            if s.get('at') is not None and m['video'] and (abs(q['t'] - q['from'] - s['at']) > .02 or q['speed'] != 1): bad.append('%s: lip-sync clip must play from %.2f at speed 1' % (n, s['at']))
            take = A.get(s['id'], {}).get('take')
            if take and take != q['path'] and media(s, take): bad.append('%s: the preferred take is %s' % (n, take))
        if s and s['id'] not in sec and s['id'] not in putd: bad.append('%s: this scene is resting or under "Anywhere yet", leave it out' % n)
    SL = slots(D, A)
    for i, (a, b) in SL.items():      # a fixed scene may only be short where something else plays
        mine = [q for q in shots if q['id'] == i]
        if not mine: continue
        for x, y in ((a, mine[0]['t']), (mine[-1]['end'], b)):
            free = y - x - sum(max(0, min(y, q['end']) - max(x, q['t'])) for q in shots if q['id'] != i)
            if y - x > .15 and free > .15: bad.append('%s is cut short: it is fixed to %.2f to %.2f, and %.2f to %.2f is left empty' % (i, a, b, x, y))
    for i, on, t, w in hits(D, A):
        at = lambda q: (media(S[i], q['path']) or {}).get('at') if q.get('path') else None
        if any(q['id'] == i for q in shots) and not any(q['id'] == i and at(q) is not None and q['t'] <= on + .02 and q['end'] >= t + HOLD - .02 and q['speed'] == 1 and abs(q['t'] - q['from'] - at(q)) <= .03 for q in shots):
            bad.append('%s: "%s" must land at %.2f, so it has to be on screen from %.2f to at least %.2f at its own song time; end the shot before it at %.2f' % (i, w, t, on, t + HOLD, on))
    first = {}
    for q in shots:
        if q['id'] in sec and q['id'] not in putd: first.setdefault(q['id'], q['t'])
    for a, b in zip(list(first), list(first)[1:]):
        if sec[a] > sec[b]: bad.append('order: %s plays before %s, but the wall has them the other way round' % (a, b))
    Z = D['wall']['sections']
    for i, t in first.items():
        k = sec[i][0]; lo, hi = Z[k]['t'], Z[k + 1]['t'] if k + 1 < len(Z) else D['duration']
        if S[i].get('pin') and min(abs(t - S[i]['span'][0]), abs(t - SL[i][0])) < .05: continue      # fixed to its film time, wherever the card sits
        if not lo - 1.6 <= t < hi: bad.append('%s starts at %.2f, outside its section %s (%.2f to %.2f)' % (i, t, Z[k]['label'], lo, hi))
    out = {q['id'] for q in X['not_placed']}
    for i in sec:
        if i not in first and i not in out and i not in putd and S[i]['media']: bad.append('%s is on the wall but neither placed nor listed under not_placed' % i)
    for i, p in putd.items():
        if not any(q['id'] == i and abs(q['t'] - p['t']) < .02 and abs(q['end'] - p['t'] - p['len']) < .02 for q in shots): bad.append('%s must play at exactly %.2f to %.2f' % (i, p['t'], p['t'] + p['len']))
    X['not_placed'] = [q for q in X['not_placed'] if q['id'] in S or q['id'] in O]
    return bad, dict(X, shots=shots)


def state(run, **k):
    f = os.path.join(run, 'state.json'); s = json.load(open(f)) if os.path.isfile(f) else dict(id=os.path.basename(run), started=time.time())
    s.update(k); open(f + '.tmp', 'w').write(json.dumps(s)); os.replace(f + '.tmp', f)


def ask(run, text, n):
    env = {k: v for k, v in os.environ.items() if k != 'CLAUDECODE'}      # lets the agent start from inside another session
    r = subprocess.run(shlex.split(os.environ.get('ARRANGE_AGENT') or AGENT), input=text, capture_output=True, text=True, cwd=run, env=env, timeout=1500)
    open(os.path.join(run, 'reply_%d.txt' % n), 'w').write(r.stdout + ('\n--- stderr\n' + r.stderr if r.stderr else ''))
    if r.returncode: raise RuntimeError('the agent could not run: ' + (r.stdout + ' ' + r.stderr).strip()[:300])
    a, b = r.stdout.find('{'), r.stdout.rfind('}')
    open(os.path.join(run, 'arrangement.json'), 'w').write(r.stdout[a:b + 1])


def run_all(run):
    try:
        state(run, state='working', step='Reading your song wall')
        err = build(run)       # newest takes from the shelf first
        if err: raise RuntimeError('the page did not rebuild: ' + err)
        D, c = prompt(run); base = text = B.read(os.path.join(run, 'prompt.md'))
        for n in (1, 2, 3):
            state(run, step='A fresh agent is timing the scenes to the song' if n == 1 else 'Fixing timing mistakes')
            ask(run, text, n); bad, X = check(run, D, c)
            if not bad: break
            open(os.path.join(run, 'problems_%d.txt' % n), 'w').write('\n'.join(bad))
            text = base + '\n\n# Your last answer\n' + B.read(os.path.join(run, 'arrangement.json')) + '\n\nIt failed these checks. Fix them all and reply with the whole JSON object again:\n- ' + '\n- '.join(bad)
        else: raise RuntimeError('the timing still had mistakes after three tries: ' + '; '.join(bad[:3]))
        install(run, c, X)
        state(run, state='done', step='Ready', ended=time.time())
    except Exception as e:      # shown on the page; the last good arrangement stays
        state(run, state='failed', step=str(e)[:400], ended=time.time()); raise


def build(run):
    r = subprocess.run([sys.executable, os.path.join(HERE, 'build.py'), SHELF], capture_output=True, text=True, timeout=900)
    open(os.path.join(run, 'build.log'), 'a').write(r.stdout + r.stderr)
    return r.stderr.strip()[-250:] or 'unknown error' if r.returncode else ''


def install(run, c, X):
    state(run, step='Rebuilding the page'); cur = os.path.join(SHELF, 'arrange', 'current.json')
    X.update(made=time.strftime('%Y-%m-%d %H:%M'), run=os.path.basename(run), sig=c.get('sig'), pasted=bool(c.get('pasted')))
    old = B.read(cur) if os.path.isfile(cur) else None
    open(cur + '.tmp', 'w').write(json.dumps(X, ensure_ascii=False, indent=1)); os.replace(cur + '.tmp', cur)
    open(os.path.join(run, 'installed.json'), 'w').write(B.read(cur))      # to go back: copy this over current.json, run build.py
    err = build(run)
    if err:
        if old is None: os.remove(cur)
        else: open(cur, 'w').write(old)
        raise RuntimeError('the page did not rebuild: ' + err)


if __name__ == '__main__':
    if len(sys.argv) != 4 or sys.argv[1] not in ('run', 'prompt', 'check'): sys.exit(__doc__)
    SHELF, R = os.path.realpath(sys.argv[2]), os.path.realpath(sys.argv[3])
    if sys.argv[1] == 'run': run_all(R)
    elif sys.argv[1] == 'prompt': prompt(R)
    else:
        b, _ = check(R, *load(R)); print('\n'.join(b) or 'OK'); sys.exit(bool(b))
