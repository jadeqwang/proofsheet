#!/usr/bin/env python3
"""Local server for the review pages: static files (with HTTP Range, for video/audio seeking) plus a tiny
JSON store under /_db/ that claude-db-shim.js talks to, so pages written for the Claude artifact runtime's
`window.claude.use('db')` save to disk when opened locally.

    python3 serve.py [ROOT] [--port 8770] [--data DIR]

ROOT defaults to the current directory, DATA to ROOT/.review-data/. Binds 127.0.0.1 only. Stdlib only.

Store layout: DATA/<namespace>/<collection>.json = {"<docId>": {...}, ...}   (one file per collection,
written atomically). The shim uses the page's folder--file name as the namespace.

API (JSON in, JSON out):
    GET    /_db/                              -> {"claudeDbShimServer": 1, "namespaces": [...]}
    GET    /_db/<ns>/                         -> {"collections": [...]}
    GET    /_db/<ns>/<col>                    -> {"docs": {id: data, ...}}
    GET    /_db/<ns>/<col>/<id>               -> {"id": id, "data": {...}}         404 if missing
    PUT    /_db/<ns>/<col>/<id>   body {...}  -> set (replace)                     {"ok": true}
    PATCH  /_db/<ns>/<col>/<id>   body {...}  -> shallow merge, 404 if missing     {"ok": true}
    DELETE /_db/<ns>/<col>/<id>               -> {"ok": true}
    POST   /_db/<ns>/<col>        body {...}  -> add with a new id                 {"ok": true, "id": id}
"""
import argparse
import email.utils
import http.server
import json
import mimetypes
import os
import re
import secrets
import shutil
import sys
import tempfile
import threading
import urllib.parse

NAME_RE = re.compile(r'^[A-Za-z0-9_][A-Za-z0-9_.-]{0,119}$')   # namespaces and collections -> file names
MAX_BODY = 8 * 1024 * 1024
LOCK = threading.Lock()

mimetypes.add_type('text/javascript', '.mjs')
mimetypes.add_type('video/mp4', '.m4v')
mimetypes.add_type('audio/mp4', '.m4a')
mimetypes.add_type('application/vnd.apple.mpegurl', '.m3u8')
mimetypes.add_type('video/mp2t', '.ts')
mimetypes.add_type('audio/wav', '.wav')
mimetypes.add_type('image/webp', '.webp')


class ApiError(Exception):
    def __init__(self, status, code, msg):
        super().__init__(msg)
        self.status, self.code, self.msg = status, code, msg


def safe_name(s, what):
    if not NAME_RE.match(s or '') or '..' in s:
        raise ApiError(400, 'invalid-argument', f'bad {what} name: {s!r}')
    return s


def read_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def write_json_atomic(path, obj):
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.tmp-', suffix='.json', dir=d)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, indent=1, sort_keys=True)
            f.write('\n')
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class Handler(http.server.SimpleHTTPRequestHandler):
    server_version = 'review-serve/1'
    protocol_version = 'HTTP/1.1'   # keep-alive: media seeking makes many Range requests
    data_dir = None   # set in main

    # ------------------------------------------------------------------ plumbing
    def end_headers(self):
        self.send_header('Cache-Control', 'no-cache')
        super().end_headers()

    def send_json(self, status, obj):
        body = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def is_api(self):
        return urllib.parse.urlsplit(self.path).path.startswith('/_db/') or self.path.split('?')[0] == '/_db'

    def api(self):
        try:
            # read any body up front so an early error can't leave bytes on a keep-alive connection
            n = int(self.headers.get('Content-Length') or 0)
            if n > MAX_BODY:
                self.close_connection = True
                raise ApiError(413, 'resource-exhausted', 'body too large')
            self._raw = self.rfile.read(n) if n > 0 else b''
            self.handle_api()
        except ApiError as e:
            self.send_json(e.status, {'error': e.msg, 'code': e.code})
        except Exception as e:   # noqa: BLE001 - report, keep serving
            self.log_error('api error: %r', e)
            self.send_json(500, {'error': str(e), 'code': 'internal'})

    def body_json(self):
        raw = self._raw or b'{}'
        try:
            obj = json.loads(raw.decode('utf-8') or '{}')
        except ValueError:
            raise ApiError(400, 'invalid-argument', 'body is not JSON')
        if not isinstance(obj, dict):
            raise ApiError(400, 'invalid-argument', 'body must be a JSON object')
        return obj

    def handle_api(self):
        parts = [urllib.parse.unquote(p) for p in urllib.parse.urlsplit(self.path).path.split('/')[2:] if p != '']
        m = self.command
        root = self.data_dir
        if not parts:
            if m not in ('GET', 'HEAD'):
                raise ApiError(405, 'invalid-argument', 'method not allowed')
            ns = sorted(n for n in os.listdir(root) if os.path.isdir(os.path.join(root, n))) if os.path.isdir(root) else []
            return self.send_json(200, {'claudeDbShimServer': 1, 'namespaces': ns})
        ns = safe_name(parts[0], 'namespace')
        nsdir = os.path.join(root, ns)
        if len(parts) == 1:
            if m not in ('GET', 'HEAD'):
                raise ApiError(405, 'invalid-argument', 'method not allowed')
            cols = sorted(f[:-5] for f in os.listdir(nsdir) if f.endswith('.json') and not f.startswith('.')) if os.path.isdir(nsdir) else []
            return self.send_json(200, {'collections': cols})
        col = safe_name(parts[1], 'collection')
        path = os.path.join(nsdir, col + '.json')
        if len(parts) > 3:
            raise ApiError(400, 'invalid-argument', 'path too deep')
        doc_id = parts[2] if len(parts) == 3 else None
        if doc_id is not None and (not doc_id or len(doc_id) > 500):
            raise ApiError(400, 'invalid-argument', 'bad document id')

        if m in ('GET', 'HEAD'):
            with LOCK:
                docs = read_json(path)
            if doc_id is None:
                return self.send_json(200, {'docs': docs})
            if doc_id not in docs:
                raise ApiError(404, 'not-found', f'no document {col}/{doc_id}')
            return self.send_json(200, {'id': doc_id, 'data': docs[doc_id]})

        if m == 'POST' and doc_id is None:
            body = self.body_json()
            with LOCK:
                docs = read_json(path)
                doc_id = secrets.token_urlsafe(15)
                docs[doc_id] = body
                write_json_atomic(path, docs)
            return self.send_json(200, {'ok': True, 'id': doc_id})

        if doc_id is None:
            raise ApiError(405, 'invalid-argument', f'{m} needs a document id')
        if m == 'PUT':
            body = self.body_json()
            with LOCK:
                docs = read_json(path)
                docs[doc_id] = body
                write_json_atomic(path, docs)
            return self.send_json(200, {'ok': True})
        if m == 'PATCH':
            body = self.body_json()
            with LOCK:
                docs = read_json(path)
                if not isinstance(docs.get(doc_id), dict):
                    raise ApiError(404, 'not-found', f'no document {col}/{doc_id}')
                docs[doc_id].update(body)
                write_json_atomic(path, docs)
            return self.send_json(200, {'ok': True})
        if m == 'DELETE':
            with LOCK:
                docs = read_json(path)
                if docs.pop(doc_id, None) is not None:
                    write_json_atomic(path, docs)
            return self.send_json(200, {'ok': True})
        raise ApiError(405, 'invalid-argument', 'method not allowed')

    # ------------------------------------------------------------------ verbs
    def do_GET(self):
        if self.is_api():
            return self.api()
        return self.serve_static(head=False)

    def do_HEAD(self):
        if self.is_api():
            return self.api()
        return self.serve_static(head=True)

    def do_PUT(self):
        if self.is_api():
            return self.api()
        self.close_connection = True
        return self.send_error(405)

    do_POST = do_PATCH = do_DELETE = do_PUT

    # ------------------------------------------------------------------ static with Range
    def serve_static(self, head):
        path = self.translate_path(self.path)   # stock handler: strips query, normalises, stays under ROOT
        if os.path.isdir(path):
            # directory: let the stock handler redirect / list / serve index.html
            f = self.send_head()
            if f:
                try:
                    if not head:
                        shutil.copyfileobj(f, self.wfile)
                finally:
                    f.close()
            return
        try:
            f = open(path, 'rb')
        except OSError:
            return self.send_error(404, 'File not found')
        with f:
            st = os.fstat(f.fileno())
            size = st.st_size
            ctype = self.guess_type(path)
            if (ctype.startswith('text/') or ctype in ('application/json', 'image/svg+xml')) and 'charset' not in ctype:
                ctype += '; charset=utf-8'   # artifact-style pages have no <meta charset>; the runtime serves UTF-8
            lastmod = email.utils.formatdate(st.st_mtime, usegmt=True)
            start, end = 0, size - 1
            status = 200
            rng = self.headers.get('Range')
            if rng and size > 0:
                mo = re.fullmatch(r'\s*bytes=(\d*)-(\d*)\s*', rng)   # single range only; multi-range -> full file
                if mo and (mo.group(1) or mo.group(2)):
                    a, b = mo.group(1), mo.group(2)
                    if a == '':
                        n = int(b)
                        start, end = max(0, size - n), size - 1
                    else:
                        start = int(a)
                        end = min(int(b), size - 1) if b else size - 1
                    if start >= size or start > end:
                        self.send_response(416)
                        self.send_header('Content-Range', f'bytes */{size}')
                        self.send_header('Content-Length', '0')
                        self.end_headers()
                        return
                    status = 206
            length = end - start + 1 if size else 0
            self.send_response(status)
            self.send_header('Content-Type', ctype)
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('Last-Modified', lastmod)
            self.send_header('Content-Length', str(length))
            if status == 206:
                self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
            self.end_headers()
            if head or not length:
                return
            f.seek(start)
            left = length
            try:
                while left > 0:
                    chunk = f.read(min(256 * 1024, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass   # browsers drop media connections when seeking


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('root', nargs='?', default='.', help='folder to serve (default: current directory)')
    ap.add_argument('--port', type=int, default=8770)
    ap.add_argument('--data', default=None, help='where the /_db/ JSON files live (default: ROOT/.review-data)')
    a = ap.parse_args()
    root = os.path.abspath(a.root)
    data = os.path.abspath(a.data or os.path.join(root, '.review-data'))
    os.makedirs(data, exist_ok=True)
    Handler.data_dir = data

    def handler(*args, **kw):
        return Handler(*args, directory=root, **kw)

    httpd = http.server.ThreadingHTTPServer(('127.0.0.1', a.port), handler)
    httpd.daemon_threads = True
    print(f'serving {root}\n  data  {data}\n  open  http://127.0.0.1:{a.port}/', flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == '__main__':
    sys.exit(main())
