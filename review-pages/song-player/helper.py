#!/usr/bin/env python3
"""Small local helper behind the "Arrange from my song wall" button on the song player.

    python3 helper.py SHELF_DIR        start it again after a restart of the computer; stop with Ctrl+C

Listens on 127.0.0.1 only (port 8791, or ARRANGE_PORT). GET /status; POST /arrange starts arrange.py, one run at a time.
Each request must carry the secret in SHELF_DIR/arrange/token.txt, which build.py writes into the page.
"""
import hmac, json, os, re, subprocess, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
if len(sys.argv) != 2: sys.exit(__doc__)
HERE = os.path.dirname(os.path.abspath(__file__)); SHELF = os.path.abspath(sys.argv[1]); RUNS = os.path.join(SHELF, 'arrange', 'runs'); os.makedirs(RUNS, exist_ok=True); PORT = int(os.environ.get('ARRANGE_PORT', 8791)); LOCK = Lock()
TOKEN = open(os.path.join(SHELF, 'arrange', 'token.txt')).read().strip()


def last():
    for r in sorted(os.listdir(RUNS), reverse=True):
        f = os.path.join(RUNS, r, 'state.json')
        if os.path.isfile(f):
            s = json.load(open(f))
            if s['state'] == 'working' and time.time() - s['started'] > 5400: s.update(state='failed', step='it stopped without finishing')
            return s
    return dict(state='idle')


# a page opened from disk sends Origin: null; one served on this computer sends its own address
LOCAL = re.compile(r'null|file://|http://(127\.0\.0\.1|localhost)(:\d+)?')


class H(BaseHTTPRequestHandler):
    def origin(self): return self.headers.get('Origin') or 'null'

    def send(self, code, obj=None):
        b = json.dumps(obj or {}).encode(); self.send_response(code)
        for k, v in (('Access-Control-Allow-Origin', self.origin() if LOCAL.fullmatch(self.origin()) else 'null'), ('Vary', 'Origin'), ('Access-Control-Allow-Headers', 'X-Arrange-Token, Content-Type'), ('Access-Control-Allow-Private-Network', 'true'),
                     ('Cache-Control', 'no-store'), ('Content-Type', 'application/json'), ('Content-Length', str(len(b)))): self.send_header(k, v)
        self.end_headers(); self.wfile.write(b)

    def ok(self):
        if self.headers.get('Host') != '127.0.0.1:%d' % PORT or not LOCAL.fullmatch(self.origin()) or not hmac.compare_digest(self.headers.get('X-Arrange-Token', '').encode(), TOKEN.encode()):
            self.send(403, dict(error='not allowed')); return False
        return True

    def do_OPTIONS(self): self.send(204)

    def do_GET(self):
        if self.ok(): self.send(200, last()) if self.path == '/status' else self.send(404)

    def do_POST(self):
        if not self.ok(): return
        n = int(self.headers.get('Content-Length') or 0)
        if self.path != '/arrange' or not 0 < n < 2_000_000: return self.send(400, dict(error='bad request'))
        try:
            c = json.loads(self.rfile.read(n)); assert isinstance(c['calls'], dict) and isinstance(c.get('placed') or {}, dict)
        except (ValueError, KeyError, TypeError, AssertionError): return self.send(400, dict(error='bad request'))
        with LOCK:
            if last()['state'] == 'working': return self.send(409, last())
            run = os.path.join(RUNS, time.strftime('%Y-%m-%d_%H%M%S')); os.makedirs(run)
            json.dump(c, open(os.path.join(run, 'calls.json'), 'w'), ensure_ascii=False, indent=1)
            json.dump(dict(id=os.path.basename(run), state='working', step='Starting', started=time.time()), open(os.path.join(run, 'state.json'), 'w'))
            with open(os.path.join(run, 'log.txt'), 'w') as log:      # its own session, so a run survives the helper being stopped
                subprocess.Popen([sys.executable, os.path.join(HERE, 'arrange.py'), 'run', SHELF, run], stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
        self.send(200, last())

    def log_message(self, *a): pass


print('Listening on 127.0.0.1:%d. Go back to the page and click the button.' % PORT, flush=True)
try: ThreadingHTTPServer(('127.0.0.1', PORT), H).serve_forever()
except KeyboardInterrupt: pass
