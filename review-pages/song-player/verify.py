#!/usr/bin/env python3
"""Self-contained check of the scene shelf, song player and arranger: makes a small song and clips, builds both pages in a
temporary folder, and drives them in a throwaway browser with a stand-in for the agent. Takes under a minute.

    uv run --with numpy --with playwright python verify.py        (needs ffmpeg; `playwright install chromium` once)
"""
import json, os, shutil, socket, subprocess, sys, tempfile, time, urllib.error, urllib.request, wave
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); SHELF_BUILD = os.path.join(HERE, '..', 'scene-shelf', 'build.py')
sys.path.insert(0, HERE)
bad = []


def ok(cond, what):
    print(('ok    ' if cond else 'WRONG ') + what)
    if not cond: bad.append(what)


def fixture(d):
    os.makedirs(os.path.join(d, 'media'))
    r = np.random.default_rng(1); n = 40 * 8000; x = np.repeat(r.uniform(.1, 1, n // 800), 800) * r.uniform(-.5, .5, n)     # noise that never repeats
    with wave.open(os.path.join(d, 'song.wav'), 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000); w.writeframes((x * 32767).astype('<i2').tobytes())
    def clip(name, at, dur):
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=s=320x180:r=24:d=%s' % dur, '-ss', str(at), '-t', str(dur), '-i', os.path.join(d, 'song.wav'), '-map', '0:v', '-map', '1:a',
                        '-c:v', 'libx264', '-g', '12', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest', '-y', os.path.join(d, 'media', name + '.mp4')], check=True)
        return dict(path='media/%s.mp4' % name, label=name)
    subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=gray:s=320x180', '-frames:v', '1', os.path.join(d, 'media', 'card.png')], check=True)
    S = lambda i, media, **k: dict(id=i, title=i.title() + ' scene', line='', waiting='nobody', now='', next='', flaws=[], stages={'draft': {'state': 'done', 'media': []}, 'still': {'state': 'todo'}, 'moving': {'state': 'done', 'approved': True, 'media': media}}, **k)
    scenes = [S('opening', [clip('opening', 0, 10)], span=[0, 10], pin=True),
              S('montage', [clip('montage_short', 13, 3), clip('montage_long', 10, 6)], span=[13, 16], pin=True),       # the chosen take starts before the old film slot
              S('bridge', [clip('bridge', 16, 4)], span=[16, 20], pin=True),
              S('ride', [clip('ride_short', 20, 5), clip('ride_long', 18, 12)], span=[20, 25], pin=True),                 # ... and here it runs on after it
              S('room', [clip('room', 25, 5)], span=[25, 30]),
              S('finale', [clip('finale', 30, 5)]),
              S('spare', [dict(path='media/card.png', label='still')])]
    json.dump(dict(title='Test film', key='verify', root='.', stages=[dict(id=k, label=k) for k in ('draft', 'still', 'moving')], viewer=dict(label='Play with the song', href='player.html'),
                   song=dict(path='song.wav', sections=[dict(id=i, label=i.upper(), t=t, words='') for i, t in (('a', 0), ('b', 10), ('c', 20), ('d', 30))],
                             lines=[dict(text='first line', t=11, end=14), dict(text='second line', t=31, end=34)]), scenes=scenes), open(os.path.join(d, 'scenes.json'), 'w'))


def shots(short):
    q = lambda i, path, t, end, f=0: dict(id=i, path='media/%s.mp4' % path, t=t, end=end, speed=1, why='test', **{'from': f})
    return dict(summary='test', questions=[], not_placed=[], shots=[q('opening', 'opening', 0, 10), q('montage', 'montage_long', 13 if short else 10, 16, 3 if short else 0), q('bridge', 'bridge', 16, 20),
                                                                    q('ride', 'ride_long', 20, 25 if short else 30, 2), q('finale', 'finale', 30, 35)])


# their wall: longer takes chosen, "room" taken off because the long ride already holds it
CALLS = dict(montage=dict(take='media/montage_long.mp4'), ride=dict(take='media/ride_long.mp4'), room=dict(move=''), finale=dict(place='d', order={'in': 'd', 'n': 0}))
AGENT = """import json, sys; t = sys.stdin.read()
if '"ride"' not in t: sys.exit('the wall did not arrive')
print(json.dumps(json.load(open(%r))['good' if 'It failed these checks' in t else 'short']))"""


def free_port():
    with socket.socket() as s: s.bind(('127.0.0.1', 0)); return s.getsockname()[1]


def main():
    from playwright.sync_api import sync_playwright
    d = tempfile.mkdtemp(prefix='song_player_'); helper = None; port = free_port(); os.environ['ARRANGE_PORT'] = str(port)
    try:
        fixture(d); subprocess.run([sys.executable, SHELF_BUILD, os.path.join(d, 'scenes.json')], check=True)
        import arrange as A, build as B
        D = B.build(d); W = {s['id']: s for s in D['wall']['scenes']}
        ok(abs(W['finale']['time']['t'] - 30) < .03 and W['finale']['time']['how'] == 'music', 'a clip with no film time is placed by its own music')
        ok('time' not in W['spare'], 'a scene with no time is not given one')

        # a chosen take longer than its old film slot is not cut
        sl = A.slots(D, CALLS)
        ok(abs(sl['montage'][0] - 10) < .05 and sl['montage'][1] == 16, 'a fixed slot grows back to the start of the chosen take: %s' % (sl['montage'],))
        ok(sl['ride'][0] == 20 and abs(sl['ride'][1] - 30) < .1, 'and forward to its end, but not over its neighbour: %s' % (sl['ride'],))
        ok(A.slots(D, {k: v for k, v in CALLS.items() if k != 'room'})['ride'] == (20, 25), 'it does not grow over a scene that is on the wall')
        ok(A.slots(D, dict(CALLS, spare=dict(place='c')))['ride'][1] == 25, 'nor into a section where an untimed scene needs room')
        # a moment that must land on the music: seen, with its run-up, whatever stood there before
        H = json.loads(json.dumps(D)); next(s for s in H['wall']['scenes'] if s['id'] == 'ride')['hits'] = [dict(song=20, lead=.5, what='the door slams')]; hs = A.slots(H, CALLS)
        ok(hs['ride'][0] == 19.5 and hs['bridge'][1] == 19.5, 'the run-up to a hit is taken from the scene before it')
        run = os.path.join(d, 'arrange', 'unit'); os.makedirs(run)
        for late in (True, False):
            z = shots(False); br, ri = z['shots'][2:4]
            if not late: br['end'] = ri['t'] = 19.5; ri['from'] = 1.5
            json.dump(z, open(os.path.join(run, 'arrangement.json'), 'w')); e, _ = A.check(run, H, dict(calls=CALLS)); ok(bool(e) == late and all('must land' in x for x in e), 'check %s' % ('catches a hit with its run-up cut' if late else 'accepts a hit that lands'))
        for short in (True, False):
            json.dump(shots(short), open(os.path.join(run, 'arrangement.json'), 'w')); e, _ = A.check(run, D, dict(calls=CALLS))
            ok(sum('cut short' in x for x in e) == (2 if short else 0) and len(e) == (2 if short else 0), 'check %s' % ('catches both cuts' if short else 'accepts the whole takes') + (': %s' % e if e else ''))

        ag, an = os.path.join(d, 'agent.py'), os.path.join(d, 'answers.json')
        json.dump(dict(short=shots(True), good=shots(False)), open(an, 'w')); open(ag, 'w').write(AGENT % an)
        with sync_playwright() as p:
            b = p.chromium.launch(args=['--autoplay-policy=no-user-gesture-required']); ctx = b.new_context(viewport={'width': 1440, 'height': 1000})
            page = ctx.new_page(); page.on('pageerror', lambda e: bad.append('page error: %s' % e)); U = 'file://' + os.path.join(d, 'player.html')
            page.goto(U); page.wait_for_function('au.readyState >= 1')

            def seams(what):
                e = page.evaluate('E.map(e => [e.t, e.end])'); ok(e[0][0] < .05 and abs(e[-1][1] - 40) < .1 and all(abs(x[1] - y[0]) < .12 for x, y in zip(e, e[1:])), 'no hole in the picture list: ' + what)

            def frames(what):
                w = []
                for t, end, c0, i in page.evaluate("E.filter(e => e.kind === 'video').map(e => [e.t, e.end, e.segs[0][2], e.id])"):
                    m = (t + end) / 2; page.evaluate('seek(%f)' % m)
                    page.wait_for_function('curVid && curVid.readyState >= 2 && !curVid.seeking'); page.wait_for_timeout(120); v = page.evaluate('kfstate().vid[0]')
                    if abs(v - (c0 + m - t)) > .1: w.append((i, m, v))
                ok(not w, 'every clip shows the right frame: %s %s' % (what, w or ''))
            ok(page.input_value('#track') == 'shelf', 'opens on the song lines when there is no arrangement')
            for k in ('shelf', 'wall', 'plan'): page.select_option('#track', k); seams(k); frames(k)
            page.click('#arrgo'); ok('No song wall' in page.inner_text('#arrmsg'), 'says when there is no wall yet')

            shelf = ctx.new_page(); shelf.on('pageerror', lambda e: bad.append('shelf error: %s' % e)); shelf.goto('file://' + os.path.join(d, 'index.html'))
            ok(shelf.get_attribute('#viewer', 'href') == 'player.html', 'the shelf links to the player')
            page.select_option('#track', 'wall'); shelf.evaluate('c => { for (const [id, v] of Object.entries(c)) save(id, v); draw(); }', CALLS); page.wait_for_timeout(300)
            ok(page.evaluate("wallstate.loose.some(s => s.id === 'room')"), 'the wall track follows the shelf live'); seams('live wall')
            txt = shelf.evaluate('callsText()'); got = A.parse_text(txt, D)
            ok(got.get('ride', {}).get('take') == CALLS['ride']['take'] and got.get('room', {}).get('move') == '', 'pasted calls say the same as the live ones')

            page.click('#arrgo'); page.wait_for_function("/not running/.test($('arrmsg').textContent)"); ok('helper.py' in page.inner_text('#arrhelp'), 'says how to start the helper')
            helper = subprocess.Popen([sys.executable, os.path.join(HERE, 'helper.py'), d], env=dict(os.environ, ARRANGE_AGENT='"%s" "%s"' % (sys.executable, ag)), stdout=subprocess.DEVNULL)
            tok = open(os.path.join(d, 'arrange', 'token.txt')).read()

            def code(**h):
                try: return urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:%d/status' % port, headers={k.replace('_', '-'): v for k, v in h.items()}), timeout=5).status
                except urllib.error.HTTPError as e: return e.code
                except OSError: return 0
            for _ in range(50):
                if code(): break
                time.sleep(.1)
            ok([code(X_Arrange_Token=tok, Origin='null'), code(X_Arrange_Token=tok, Origin='http://localhost:8770'), code(), code(X_Arrange_Token='x'), code(X_Arrange_Token=tok, Origin='https://example.com'),
                code(X_Arrange_Token=tok, Origin='http://localhost.example.com'), code(X_Arrange_Token=tok, Host='evil.test')] == [200, 200, 403, 403, 403, 403, 403], 'the helper only answers this page')
            page.click('#arrgo'); page.wait_for_function("/ready|did not work/.test($('arrmsg').textContent)", timeout=40000)
            ok('ready' in page.inner_text('#arrmsg'), 'the button makes an arrangement: ' + page.inner_text('#arrmsg'))
            r = os.path.join(d, 'arrange', 'runs', sorted(os.listdir(os.path.join(d, 'arrange', 'runs')))[-1])
            ok(os.path.isfile(os.path.join(r, 'problems_1.txt')), 'a cut-short first answer was sent back for correction')
            page.click('#arrmsg button'); page.wait_for_function("typeof trackNow !== 'undefined' && trackNow === 'arr' && au.readyState >= 1"); seams('arrangement'); frames('arrangement')
            ok(page.evaluate("arrstate.blocks.filter(b => b.s && ['montage', 'ride'].includes(b.s.id)).map(b => [b.t, b.end])") == [[10, 16], [20, 30]], 'both longer takes play whole')
            ok('Up to date' in page.inner_text('#arrmsg'), 'knows it is up to date')
            page.set_viewport_size({'width': 390, 'height': 844}); page.wait_for_timeout(200); ok(not page.evaluate('document.documentElement.scrollWidth > innerWidth + 1'), 'fits a phone')
            if os.environ.get('SHOTS'): page.set_viewport_size({'width': 1440, 'height': 1500}); page.wait_for_timeout(300); page.screenshot(path=os.path.join(os.environ['SHOTS'], 'song_player.png'))
            # the optional parts: a listed film track, a quote card, a lip-sync scene, two scenes with one film time
            c = json.load(open(os.path.join(d, 'scenes.json'))); q = {s['id']: s for s in c['scenes']}; q['finale']['at'] = 31; q['spare']['span'] = [21, 24]; json.dump(c, open(os.path.join(d, 'scenes.json'), 'w'))
            json.dump(dict(duration=42, shots=[dict(t=0, end=12, path='media/card.png', id='title')], clips=[dict(id='quote', title='A quote', path='media/bridge.mp4', thumb='media/card.png', card=True, home=[36, 39])]), open(os.path.join(d, 'film.json'), 'w'))
            subprocess.run([sys.executable, SHELF_BUILD, os.path.join(d, 'scenes.json')], check=True, stdout=subprocess.DEVNULL)
            msg = subprocess.run([sys.executable, os.path.join(HERE, 'build.py'), d], check=True, capture_output=True, text=True).stdout
            ok('spare shares its film time with "Ride scene"' in msg, 'names a scene that shares a film time')
            page = b.new_context(viewport={'width': 1440, 'height': 1000}).new_page(); page.on('pageerror', lambda e: bad.append('page error: %s' % e)); page.goto(U + '#lines'); page.wait_for_function('au.readyState >= 1')
            ok(page.evaluate("shelfstate.blocks.some(b => b.fill && b.o.id === 'quote' && b.t === 36)"), 'an extra clip fills an empty stretch')
            page.select_option('[data-put=quote] >> nth=0', '31'); ok(page.evaluate("shelfstate.blocks.some(b => b.o && b.o.id === 'quote' && b.t === 31 && !b.fill)"), 'and can be placed on a line')
            page.evaluate('c => { localStorage.setItem(W.key, JSON.stringify(c)); }', CALLS); page.select_option('#track', 'wall')
            ok(page.evaluate("wallstate.blocks.some(b => b.s && b.s.id === 'finale' && b.t === 31)"), 'a lip-sync clip starts at its exact time'); frames('wall with lip-sync')
            ok(page.evaluate("wallstate.loose.some(s => s.id === 'spare')") and page.evaluate("E.every((e, i) => !i || Math.abs(e.t - E[i - 1].end) < .12)"), 'a scene under a pinned one is listed, not played over it')
            page.select_option('#track', 'plan'); page.evaluate('seek(5)'); ok(page.evaluate('kfstate().cur') == 'title' and page.evaluate('E[E.length - 1].end') == 42, 'film.json sets the film track and its length')
            b.close()
    finally:
        if helper: helper.terminate(); helper.wait()
        shutil.rmtree(d)
    print('PROBLEMS:' if bad else 'ALL OK', *bad, sep='\n  '); sys.exit(1 if bad else 0)


if __name__ == '__main__': main()
