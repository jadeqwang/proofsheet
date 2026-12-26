#!/usr/bin/env python3
"""Build a scene shelf: every scene of a film, the picture it has at each production stage, and no timecodes needed.

    python3 build.py scenes.json [--out DIR]      (needs ffmpeg and ffprobe on PATH)

Writes DIR/index.html and DIR/thumbs/ (DIR defaults to the folder of scenes.json). Source media is never copied or
changed: the page links to it by relative path. The data format is described in README.md.
"""
import argparse, glob, hashlib, json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, unquote

HERE = os.path.dirname(os.path.abspath(__file__))
VIDEO = ('.mp4', '.webm', '.mov', '.m4v')
IMAGE = ('.png', '.jpg', '.jpeg', '.webp')
STATES = ('done', 'doing', 'todo', 'skip')
WAITING = ('you', 'active', 'work', 'nobody')
# files that set takes beside each other: listed after the takes, so they never look like the newest one
COMPARE_FILE = re.compile(r'compar|side_by_side|before_after|_vs_', re.I)
COMPARE_LABEL = re.compile(r'side by side|before and after', re.I)


def die(msg):
    sys.exit('scene-shelf: ' + msg)


def made(m, path, where):
    """When this take was rendered or painted: `made` in scenes.json if given, else the file's own time."""
    if 'made' not in m:
        return time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(os.path.getmtime(path)))
    try:
        return time.strftime('%Y-%m-%d %H:%M:%S', time.strptime(m['made'], '%Y-%m-%d %H:%M'))
    except (TypeError, ValueError):
        die('%s: made must look like "2026-12-20 02:38", not %r' % (where, m['made']))


def film_files(page):
    """Files on the film track of a built keyframe player (its D.plan), as real paths."""
    s = open(page, encoding='utf-8').read()
    mark = 'const D = '
    if mark not in s:
        die('film_page has no keyframe-player data: ' + page)
    plan = json.JSONDecoder().raw_decode(s[s.index(mark) + len(mark):])[0].get('plan', [])
    return {os.path.realpath(os.path.join(os.path.dirname(page), unquote(e[k]))) for e in plan for k in ('vsrc', 'img') if e.get(k)}


def probe(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration:stream=codec_type,width,height',
                        '-of', 'json', path], capture_output=True, text=True, check=True)
    d = json.loads(r.stdout)
    v = next((s for s in d['streams'] if s['codec_type'] == 'video'), {})
    return dict(w=v.get('width'), h=v.get('height'), dur=round(float(d.get('format', {}).get('duration', 0) or 0), 2),
                audio=any(s['codec_type'] == 'audio' for s in d['streams']))


def thumb(path, out, at):
    st = os.stat(path)
    name = hashlib.sha1(('%s|%d|%d|%s' % (path, st.st_mtime_ns, st.st_size, at)).encode()).hexdigest()[:16] + '.jpg'
    dst = os.path.join(out, 'thumbs', name)
    if not os.path.isfile(dst):
        tmp = '%s.%d.tmp.jpg' % (dst[:-4], threading.get_ident())
        seek = ['-ss', '%.2f' % at] if at else []
        subprocess.run(['ffmpeg', '-v', 'error', *seek, '-i', path, '-frames:v', '1', '-vf',
                        "scale='min(640,iw)':-2:flags=lanczos,format=yuvj420p", '-q:v', '4', '-y', tmp], check=True)
        os.replace(tmp, dst)
    return 'thumbs/' + name


def build(cfg_path, out):
    cfg = json.load(open(cfg_path, encoding='utf-8'))
    root = os.path.abspath(os.path.join(os.path.dirname(cfg_path), cfg.get('root', '.')))
    os.makedirs(os.path.join(out, 'thumbs'), exist_ok=True)
    url = lambda p: quote(os.path.relpath(p, out).replace(os.sep, '/'))
    stage_ids = [s['id'] for s in cfg['stages']]
    seen, jobs = set(), []
    film = cfg.pop('film_page', None)
    if film and not os.path.isfile(os.path.join(root, film)):
        print('  no film_page %s yet: takes in the film are not marked' % film)
        film = None
    in_film = film_files(os.path.join(root, film)) if film else set()
    for sc in cfg['scenes']:
        sid = sc['id']
        if sid in seen:
            die('two scenes are called ' + sid)
        seen.add(sid)
        if sc.get('waiting', 'nobody') not in WAITING:
            die('%s: waiting must be one of %s' % (sid, ', '.join(WAITING)))
        listed, newest = set(), 0
        sc['stages']['_extra'] = {'state': 'done', 'media': sc.pop('extra', [])}   # comparisons, contact sheets
        for st in stage_ids + ['_extra']:
            cell = sc['stages'].setdefault(st, {'state': 'todo'})
            if cell['state'] not in STATES:
                die('%s/%s: state must be one of %s' % (sid, st, ', '.join(STATES)))
            for m in cell.setdefault('media', []):
                p = os.path.join(root, m['path'])
                if not os.path.isfile(p):
                    die('%s: no such file %s' % (sid, m['path']))
                ext = os.path.splitext(p)[1].lower()
                if ext not in VIDEO + IMAGE:
                    die('%s: not an image or video: %s' % (sid, m['path']))
                m['video'] = ext in VIDEO
                m['src'] = url(p)
                m['made'] = made(m, p, '%s: %s' % (sid, m['path']))
                m['compare'] = bool(m.get('compare', st == '_extra' or COMPARE_FILE.search(os.path.basename(p))
                                          or COMPARE_LABEL.search(m.get('label', ''))))
                if os.path.realpath(p) in in_film:
                    m['film'] = True
                jobs.append((m, p))
                listed.add(os.path.realpath(p))
                newest = max(newest, os.path.getmtime(p))
        sc.setdefault('updated', time.strftime('%Y-%m-%d %H:%M', time.localtime(newest)) if newest else '')
        # a list like this goes stale quietly: name finished files newer than anything listed
        fresh = [p for g in sc.get('watch', []) for p in glob.glob(os.path.join(root, g), recursive=True)
                 if p.lower().endswith(VIDEO + IMAGE) and os.path.realpath(p) not in listed and os.path.getmtime(p) > newest + 60]
        sc['unlisted'] = sorted({os.path.relpath(p, root) for p in fresh})
        if fresh:
            print('  %s: %d newer file(s) not on the shelf, e.g. %s' % (sid, len(sc['unlisted']), sc['unlisted'][-1]))
        sc.pop('watch', None)
    def work(job):
        m, p = job
        info = probe(p)
        m.update(w=info['w'], h=info['h'])
        if m['video']:
            m.update(dur=info['dur'], audio=info['audio'])
        m['thumb'] = thumb(p, out, m.get('poster', info['dur'] * .4) if m['video'] else 0)
        return os.path.basename(m['thumb'])
    with ThreadPoolExecutor(4) as pool:
        used = set(pool.map(work, jobs))
    if cfg.get('song'):
        p = os.path.join(root, cfg['song']['path'])
        if not os.path.isfile(p):
            die('no such song ' + p)
        cfg['song']['src'] = url(p)
    for f in os.listdir(os.path.join(out, 'thumbs')):
        if f.endswith('.jpg') and f not in used:
            os.unlink(os.path.join(out, 'thumbs', f))
    cfg['built'] = time.strftime('%Y-%m-%d %H:%M')
    cfg.pop('root', None)
    blob = json.dumps(cfg, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
    html = open(os.path.join(HERE, 'template.html'), encoding='utf-8').read().replace('/*__DATA__*/null', blob)
    dst = os.path.join(out, 'index.html')
    with open(dst + '.tmp', 'w', encoding='utf-8') as f:
        f.write(html)
    os.replace(dst + '.tmp', dst)
    print('wrote %s: %d scenes, %d pictures and clips' % (dst, len(cfg['scenes']), len(used)))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('config')
    ap.add_argument('--out')
    a = ap.parse_args()
    build(os.path.abspath(a.config), os.path.abspath(a.out or os.path.dirname(os.path.abspath(a.config))))
