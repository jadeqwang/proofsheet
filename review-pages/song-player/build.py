#!/usr/bin/env python3
"""Build the song player: every scene on the scene shelf, played with the song at its own place.

    python3 build.py SHELF_DIR [--film film.json]        (needs ffmpeg/ffprobe; numpy to time clips by their own music)

SHELF_DIR holds a built scene shelf (../scene-shelf): scenes.json, index.html, thumbs/. Writes SHELF_DIR/player.html.
Read-only on the shelf and all media. The data format is described in README.md.
"""
import argparse, json, os, secrets, subprocess, sys, time
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import measure as M

DATA = 'const D = '


def die(msg):
    sys.exit('song-player: ' + msg)


def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


def page_data(path):
    s = read(path)
    return json.JSONDecoder().raw_decode(s[s.index(DATA) + len(DATA):])[0]


def seconds(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path], capture_output=True, text=True, check=True)
    return round(float(r.stdout), 3)


def build(shelf, film_path=None):
    shelf = os.path.abspath(shelf)
    cfg_path, index = os.path.join(shelf, 'scenes.json'), os.path.join(shelf, 'index.html')
    for p in (cfg_path, index):
        if not os.path.isfile(p):
            die('no %s: build the scene shelf first' % p)
    cfg, D = json.loads(read(cfg_path)), page_data(index)
    if not cfg.get('song'):
        die('scenes.json has no song')
    root = os.path.abspath(os.path.join(shelf, cfg.get('root', '.')))
    url = lambda p: quote(os.path.relpath(os.path.join(root, p), shelf).replace(os.sep, '/'))
    song = os.path.join(root, cfg['song']['path'])
    song_end = seconds(song)
    film_path = film_path or os.path.join(shelf, 'film.json')
    film = json.loads(read(film_path)) if os.path.isfile(film_path) else {}
    dur = float(film.get('duration') or max([song_end] + [s['span'][1] for s in cfg['scenes'] if s.get('span')]))      # a film can run longer than its song

    sections = cfg['song']['sections']
    raw = cfg['song'].get('lines', [])
    lines = [dict(text=l['text'], t=l['t'], end=l.get('end') or min([l['t'] + 6, dur] + [x['t'] for x in raw if x['t'] > l['t']])) for l in raw]

    order = [s['id'] for s in cfg['stages']]
    finished = set(order[-2:])          # the last two stages (e.g. painted still, moving clip) are finished work, earlier ones are drafts
    scenes, clips = [], {}
    for sc in D['scenes']:
        media = []
        for st in reversed(order):
            for m in sc['stages'][st]['media']:
                tag = 'wgrey' if st not in finished else 'wmove' if m['video'] else 'wstill'
                media.append(dict(path=m['path'], label=m.get('label', ''), video=m['video'], src=m['src'], dur=m.get('dur'), thumb=m['thumb'], stage=st, tag=tag, compare=bool(m.get('compare'))))
                if m['video'] and m.get('audio'):
                    clips[m['path']] = os.path.join(root, m['path'])
        play = sc.get('play')
        if play:                        # the take to play for this scene, and the takes it replaces (they stay on the shelf)
            lead = next((m for m in media if m['path'] == play['path']), None)
            if not lead:
                die('%s: play names a take that is not on the shelf: %s' % (sc['id'], play['path']))
            media = [lead] + [m for m in media if m is not lead and m['path'] not in play.get('instead_of', [])]
        media.sort(key=lambda m: m['compare'])                      # stable: only pushes comparisons to the end
        best = media[0] if media else None
        cell = sc['stages'][best['stage']] if best else {}
        e = dict(id=sc['id'], title=sc['title'], line=sc.get('line', ''), now=sc.get('now', ''), updated=sc.get('updated', ''), span=sc.get('span'), suggest=sc.get('suggest'), media=media,
                 tag=best['tag'] if best else 'wgrey', finished=bool(best and best['stage'] == order[-1]), approved=bool(cell.get('approved')), doing=cell.get('state') == 'doing')
        for k in ('section', 'pin', 'at', 'hits'):
            if sc.get(k) is not None:
                e[k] = sc[k]
        if e.get('pin') and not e['span']:
            die('%s: pin needs a span' % sc['id'])
        scenes.append(e)

    try:
        found = M.measure(song, clips, os.path.join(shelf, 'measured.json')) if clips else {}
    except ImportError:
        found = {}
        print('  numpy is missing: clips are not timed by their own music. Scenes without a span get no exact place.')
    for s in scenes:
        for m in s['media']:
            r = found.get(m['path'], {})
            if r.get('t') is not None and r['score'] >= M.MIN_SCORE:
                m['at'] = r['t']
        if s['span']:
            s['time'] = dict(t=s['span'][0], end=s['span'][1], how='film')
            continue
        src = next((m for m in s['media'] if 'at' in m and not m['compare']), None)
        if src:                         # a silent newer take uses the position of the scene's nearest take that has sound
            lead = s['media'][0]
            s['time'] = dict(t=src['at'], end=round(src['at'] + ((lead['dur'] if lead['video'] else 0) or src['dur']), 3), how='music', src=src['src'], label=src['label'], own=src is lead)

    # the film track: film.json `shots`, and for spans it does not cover, the scene's lead take
    plan = []
    for q in film.get('shots', []):
        video = q['path'].lower().endswith(('.mp4', '.webm', '.mov', '.m4v'))
        if not os.path.isfile(os.path.join(root, q['path'])):
            die('film.json: no such file ' + q['path'])
        plan.append(dict(t=q['t'], end=q['end'], kind='video' if video else 'still', id=q.get('id') or os.path.basename(q['path']), label=q.get('label', ''), note=q.get('note', ''), pick=q['path'],
                         **({'vsrc': url(q['path'])} if video else {'img': url(q['path'])}), c0=q.get('from', 0)))
    listed = list(plan)
    for s in sorted((s for s in scenes if s['span'] and s['media']), key=lambda s: not s.get('pin')):       # pinned scenes first
        hit = next((e for e in plan if e['t'] < s['span'][1] - .05 and e['end'] > s['span'][0] + .05), None)
        if hit and hit not in listed:
            print('  %s shares its film time with "%s", which plays on the film track' % (s['id'], hit['id']))
        if not hit:
            m, (a, b) = s['media'][0], s['span']
            plan.append(dict(t=a, end=b, kind='video' if m['video'] else 'still', id=s['title'], label=s['line'], note='', pick=m['path'], **({'vsrc': m['src']} if m['video'] else {'img': m['src']}),
                             c0=max(0, a - m['at']) if 'at' in m and m['at'] + (m['dur'] or 0) > a else 0))
    plan.sort(key=lambda e: e['t'])
    for a, b in zip(plan, plan[1:]):
        if b['t'] < a['end'] - .05:
            die('the film track overlaps at %.2f s: %s and %s. Fix the spans, or list the film in film.json' % (b['t'], a['id'], b['id']))
    for e in plan:
        e.update(tag='film', segs=[[0, 999, e.pop('c0'), 999]], rate=1)

    extra = []                          # film.json `clips`: quotes, cards and spare shots
    for c in film.get('clips', []):
        n, src = seconds(os.path.join(root, c['path'])), url(c['path'])
        extra.append(dict(id=c['id'], title=c['title'], line=c.get('line', ''), card=bool(c.get('card')), src=src, thumb=url(c['thumb']) if c.get('thumb') else '', dur=n,
                          home=c.get('home') or [-1, -1], placed=c.get('placed')))

    arr = os.path.join(shelf, 'arrange')
    os.makedirs(arr, exist_ok=True)
    tok = os.path.join(arr, 'token.txt')
    if not os.path.isfile(tok):
        with os.fdopen(os.open(tok, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as f:
            f.write(secrets.token_urlsafe(32))
    port = int(os.environ.get('ARRANGE_PORT', 8791))
    data = dict(title=cfg['title'], key=cfg['key'], built=time.strftime('%Y-%m-%d %H:%M'), duration=dur, song_end=song_end, audio=url(cfg['song']['path']), shelf='index.html', plan=plan, clips=extra,
                lines=lines, sections=[[x['t'], x['label']] for x in sections], beats=cfg['song'].get('beats', []), bar=cfg['song'].get('bar', 4),
                wall=dict(key='scene-shelf-' + D['key'], sections=sections, scenes=scenes),
                helper=dict(url='http://127.0.0.1:%d' % port, token=read(tok).strip(), start='python3 "%s" "%s"' % (os.path.join(HERE, 'helper.py'), shelf)))
    cur = os.path.join(arr, 'current.json')
    if os.path.isfile(cur):
        data['arrangement'] = json.loads(read(cur))
    blob = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
    out = os.path.join(shelf, 'player.html')
    with open(out + '.tmp', 'w', encoding='utf-8') as f:
        f.write(read(os.path.join(HERE, 'template.html')).replace('/*__DATA__*/null', blob))
    os.replace(out + '.tmp', out)
    print('wrote %s: %d scenes, %d on the film track' % (out, len(scenes), len(plan)))
    return data


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('shelf')
    ap.add_argument('--film')
    a = ap.parse_args()
    build(a.shelf, a.film)
