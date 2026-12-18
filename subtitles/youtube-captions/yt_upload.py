"""Upload caption tracks to a YouTube video with the YouTube Data API (standard library only).

    python3 tools/subs/yt_upload.py --client ~/Downloads/client_secret.json --video y5LVLYV0izo --dir <folder of *.srt> [--dry-run] [--only ja ko]

Needs an OAuth client of type "Desktop app" from a Google Cloud project with "YouTube Data API v3" enabled. The first run
opens a browser for consent (sign in as the channel's owner; scope youtube.force-ssl) and stores the refresh token in
~/.config/yt-captions/token.json (mode 600, outside the repo). Files are named <anything>.<lang>.srt; <lang> is the YouTube
language code (en, zh-Hans, pt-BR ...). A language that already has a track on the video is replaced, others are added.
Quota: about 400 units per track (list 50); 16 tracks fit in the default 10,000 units per day.
"""
import argparse
import http.server
import json
import os
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

SCOPE = 'https://www.googleapis.com/auth/youtube.force-ssl'
TOKEN = Path.home() / '.config/yt-captions/token.json'
API = 'https://www.googleapis.com/youtube/v3/captions'
UPLOAD = 'https://www.googleapis.com/upload/youtube/v3/captions'


def call(req):
    try:
        with urllib.request.urlopen(req) as r:
            body = r.read()
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as e:
        sys.exit(f'HTTP {e.code} from {req.full_url.split("?")[0]}:\n{e.read().decode(errors="replace")}')


def post_form(url, fields):
    return call(urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode()))


def access_token(client_path):
    c = json.loads(Path(client_path).expanduser().read_text())
    c = c.get('installed') or c.get('web') or c
    if TOKEN.exists():
        t = json.loads(TOKEN.read_text())
        r = post_form(c['token_uri'], dict(client_id=c['client_id'], client_secret=c['client_secret'],
                                           refresh_token=t['refresh_token'], grant_type='refresh_token'))
        return r['access_token']
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            got.update(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain; charset=utf-8')
            self.end_headers()
            self.wfile.write(b'Done. You can close this tab.')

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(('127.0.0.1', 0), H)
    redirect = f'http://127.0.0.1:{srv.server_port}'
    state = secrets.token_urlsafe(16)
    url = c['auth_uri'] + '?' + urllib.parse.urlencode(dict(
        client_id=c['client_id'], redirect_uri=redirect, response_type='code', scope=SCOPE, access_type='offline',
        prompt='consent', state=state))
    print('Open this URL and approve access as the channel owner:\n' + url, flush=True)
    webbrowser.open(url)
    while 'code' not in got and 'error' not in got:
        srv.handle_request()
    if got.get('state') != state or 'code' not in got:
        sys.exit(f'authorisation failed: {got}')
    r = post_form(c['token_uri'], dict(client_id=c['client_id'], client_secret=c['client_secret'], code=got['code'],
                                       redirect_uri=redirect, grant_type='authorization_code'))
    TOKEN.parent.mkdir(parents=True, exist_ok=True)
    TOKEN.write_text(json.dumps({'refresh_token': r['refresh_token']}))
    os.chmod(TOKEN, 0o600)
    return r['access_token']


def multipart(meta, data):
    b = 'cap' + secrets.token_hex(8)
    body = (f'--{b}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{json.dumps(meta)}\r\n'
            f'--{b}\r\nContent-Type: application/octet-stream\r\n\r\n').encode() + data + f'\r\n--{b}--\r\n'.encode()
    return body, f'multipart/related; boundary={b}'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--client', required=True)
    ap.add_argument('--video', required=True)
    ap.add_argument('--dir', required=True)
    ap.add_argument('--only', nargs='*')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    files = {p.name.split('.')[-2]: p for p in sorted(Path(a.dir).glob('*.srt'))}
    if a.only:
        files = {k: v for k, v in files.items() if k in a.only}
    tok = access_token(a.client)
    auth = {'Authorization': f'Bearer {tok}'}
    have = call(urllib.request.Request(f'{API}?part=snippet&videoId={a.video}', headers=auth))
    existing = {i['snippet']['language']: i for i in have.get('items', []) if i['snippet'].get('trackKind') != 'asr'}
    print('on the video now:', sorted(existing) or 'no uploaded tracks')
    for lang, path in files.items():
        old = existing.get(lang) or existing.get(lang.lower())
        print(('replace' if old else 'add    '), lang, path.name)
        if a.dry_run:
            continue
        if old:
            meta, method = {'id': old['id'], 'snippet': {'isDraft': False}}, 'PUT'
        else:
            meta, method = {'snippet': {'videoId': a.video, 'language': lang, 'name': '', 'isDraft': False}}, 'POST'
        body, ctype = multipart(meta, path.read_bytes())
        r = call(urllib.request.Request(f'{UPLOAD}?part=snippet&uploadType=multipart', data=body, method=method,
                                        headers={**auth, 'Content-Type': ctype}))
        print('   ok', r.get('id'), r.get('snippet', {}).get('language'))


if __name__ == '__main__':
    main()
