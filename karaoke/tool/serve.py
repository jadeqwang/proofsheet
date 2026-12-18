#!/usr/bin/env python3
"""Local server for the karaoke marking tool.  Python stdlib only.

    python3 tool/serve.py [--port 8765] [--host 127.0.0.1]

Routes
    GET  /                          the UI (index.html)
    GET  /api/songs                 [{id, title, duration, stems:{...}, has_video, ...}]
    GET  /api/marks/<song>          marks.json (empty marks if the file is missing)
    PUT  /api/marks/<song>          validate + atomically write marks.json
    POST /api/render/<song>         run render.py (?no_video=1 for WAV only) -> {ok, mp4, wav, log}
    GET  /files/<path>              any file under karaoke/ (Range supported): stems, song.json, out/...
    GET  /video/<song>              the song's preview video (Range supported)
"""
import argparse
import json
import mimetypes
import os
import re
import subprocess
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

TOOL = Path(__file__).resolve().parent
KARAOKE = TOOL.parent
SONG_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")
SKIP_DIRS = {"tool", "out", "models", "scripts"}
STEMS = ("lead", "backing", "instrumental")
EMPTY_MARKS = {"version": 1, "fade_ms": 30, "lead_keep": [], "backing_cut": []}
render_locks = {}
render_locks_guard = threading.Lock()


def song_dir(song):
    if not SONG_RE.match(song) or song in SKIP_DIRS:
        return None
    d = KARAOKE / song
    return d if (d / "song.json").is_file() else None


def read_json(path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def clean_marks(data):
    """Validate a marks object; returns the normalised dict or raises ValueError."""
    if not isinstance(data, dict):
        raise ValueError("marks must be a JSON object")
    out = {"version": 1}
    fade = data.get("fade_ms", 30)
    if not isinstance(fade, (int, float)) or isinstance(fade, bool) or not 0 <= fade <= 2000:
        raise ValueError("fade_ms must be a number between 0 and 2000")
    out["fade_ms"] = fade
    for key in ("lead_keep", "backing_cut"):
        regions = data.get(key, [])
        if not isinstance(regions, list):
            raise ValueError(f"{key} must be a list")
        clean = []
        for r in regions:
            if (not isinstance(r, list) or len(r) != 2
                    or any(isinstance(x, bool) or not isinstance(x, (int, float)) for x in r)
                    or not (r[0] == r[0] and r[1] == r[1])):
                raise ValueError(f"{key}: each region must be [start, end] in seconds")
            s, e = sorted((float(r[0]), float(r[1])))
            if s < 0 or e > 36000:
                raise ValueError(f"{key}: region out of range")
            if e > s:
                clean.append([round(s, 4), round(e, 4)])
        out[key] = sorted(clean)
    return out


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "KaraokeTool/1"

    def log_message(self, fmt, *args):
        if self.server.verbose:
            sys.stderr.write("%s %s\n" % (self.log_date_time_string(), fmt % args))

    # ---- helpers
    def send_json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def error(self, status, msg):
        self.send_json({"ok": False, "error": msg}, status)

    def send_file(self, path, cache=False):
        try:
            st = path.stat()
            f = open(path, "rb")
        except OSError:
            return self.error(404, "not found")
        with f:
            size = st.st_size
            start, end, status = 0, size - 1, 200
            rng = self.headers.get("Range")
            if rng:
                m = re.match(r"bytes=(\d*)-(\d*)$", rng.strip())
                if not m or (not m.group(1) and not m.group(2)):
                    return self.error(400, "bad Range")
                if m.group(1):
                    start = int(m.group(1))
                    if m.group(2):
                        end = min(int(m.group(2)), size - 1)
                else:  # suffix range: last N bytes
                    start = max(0, size - int(m.group(2)))
                if start >= size or start > end:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                status = 206
            length = end - start + 1
            ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype == "application/json":
                ctype += "; charset=utf-8"
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(length))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Last-Modified", self.date_time_string(st.st_mtime))
            self.send_header("Cache-Control", "no-cache" if cache else "no-store")
            if status == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            if self.command == "HEAD":
                return
            f.seek(start)
            left = length
            try:
                while left > 0:
                    chunk = f.read(min(1 << 18, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True

    def local_only(self):
        """Refuse cross-site requests (a web page elsewhere poking at localhost)."""
        host = (self.headers.get("Host") or "").split(":")[0].strip("[]")
        if host not in ("127.0.0.1", "localhost", "::1", self.server.server_address[0]):
            self.error(403, "bad Host")
            return False
        origin = self.headers.get("Origin")
        if origin and urllib.parse.urlparse(origin).netloc != self.headers.get("Host"):
            self.error(403, "cross-origin request refused")
            return False
        return True

    # ---- routes
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if not self.local_only():
            return
        url = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(url.path)
        if path in ("/", "/index.html"):
            return self.send_file(TOOL / "index.html")
        if path == "/api/songs":
            return self.send_json(self.list_songs())
        m = re.match(r"^/api/marks/([^/]+)$", path)
        if m:
            d = song_dir(m.group(1))
            if not d:
                return self.error(404, "unknown song")
            marks = read_json(d / "marks.json")
            if marks is None:
                if (d / "marks.json").exists():
                    return self.error(500, "marks.json exists but is not valid JSON - fix or remove it")
                marks = dict(EMPTY_MARKS)
            return self.send_json(marks)
        m = re.match(r"^/video/([^/]+)$", path)
        if m:
            d = song_dir(m.group(1))
            meta = read_json(d / "song.json", {}) if d else {}
            v = meta.get("preview_video") or meta.get("video")
            if not v or not Path(v).is_file():
                return self.error(404, "no video")
            return self.send_file(Path(v), cache=True)
        if path.startswith("/files/"):
            rel = path[len("/files/"):]
            target = (KARAOKE / rel).resolve()
            parts = Path(rel).parts
            if (KARAOKE.resolve() not in target.parents or not target.is_file()
                    or any(p.startswith(".") for p in parts)):
                return self.error(404, "not found")
            return self.send_file(target, cache=target.suffix == ".wav")
        self.error(404, "not found")

    def read_body(self, limit=4 << 20):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n < 0 or n > limit:
            self.close_connection = True
            self.error(413, "bad or too large body")
            return None
        return self.rfile.read(n)

    def do_PUT(self):
        if not self.local_only():
            return
        body = self.read_body()
        if body is None:
            return
        m = re.match(r"^/api/marks/([^/?]+)$", urllib.parse.urlparse(self.path).path)
        d = song_dir(urllib.parse.unquote(m.group(1))) if m else None
        if not d:
            return self.error(404, "unknown song")
        try:
            marks = clean_marks(json.loads(body.decode("utf-8")))
        except (ValueError, UnicodeDecodeError) as e:
            return self.error(400, f"invalid marks: {e}")
        target = d / "marks.json"
        text = json.dumps(marks, indent=1) + "\n"
        try:
            if target.exists() and target.read_text(encoding="utf-8") != text:
                os.replace(target, d / "marks.json.bak")  # one generation of backup
            tmp = d / ".marks.json.tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, target)
        except OSError as e:
            return self.error(500, f"could not write marks.json: {e}")
        self.send_json({"ok": True, "path": str(target), "marks": marks})

    def do_POST(self):
        if not self.local_only():
            return
        if self.read_body() is None:
            return
        url = urllib.parse.urlparse(self.path)
        m = re.match(r"^/api/render/([^/]+)$", url.path)
        song = urllib.parse.unquote(m.group(1)) if m else None
        if not song or not song_dir(song):
            return self.error(404, "unknown song")
        q = urllib.parse.parse_qs(url.query)
        cmd = [sys.executable, str(KARAOKE / "render.py"), song]
        if q.get("no_video", ["0"])[0] not in ("0", "", "false"):
            cmd.append("--no-video")
        with render_locks_guard:
            lock = render_locks.setdefault(song, threading.Lock())
        if not lock.acquire(blocking=False):
            return self.error(409, "a render of this song is already running")
        try:
            env = dict(os.environ)
            env.pop("KARAOKE_RENDER_REEXEC", None)
            r = subprocess.run(cmd, capture_output=True, text=True, cwd=str(KARAOKE), env=env, timeout=1800)
            out = (r.stdout or "") + (("\n" + r.stderr) if r.stderr.strip() else "")
            code = r.returncode
        except subprocess.TimeoutExpired:
            out, code = "render timed out", -1
        finally:
            lock.release()
        result = {}
        for line in out.splitlines():
            if line.startswith("RESULT "):
                result = read_json_str(line[7:])
        log = "\n".join(l for l in out.splitlines() if not l.startswith("RESULT "))
        self.send_json({"ok": code == 0, "returncode": code, "mp4": result.get("mp4"),
                        "wav": result.get("wav"), "output": result.get("mp4") or result.get("wav"),
                        "log": log}, 200 if code == 0 else 500)

    def list_songs(self):
        songs = []
        for d in sorted(KARAOKE.iterdir()):
            if not d.is_dir() or d.name.startswith(".") or d.name in SKIP_DIRS:
                continue
            meta = read_json(d / "song.json")
            if not isinstance(meta, dict):
                continue
            video = meta.get("preview_video") or meta.get("video")
            songs.append({
                "id": d.name,
                "title": meta.get("title", d.name),
                "duration": meta.get("duration"),
                "stems": {s: (d / "stems" / f"{s}.wav").is_file() for s in STEMS},
                "has_video": bool(video and Path(video).is_file()),
                "has_lyrics": (d / "lyrics.json").is_file(),
                "has_marks": (d / "marks.json").is_file(),
            })
        return songs


def read_json_str(s):
    try:
        v = json.loads(s)
        return v if isinstance(v, dict) else {}
    except ValueError:
        return {}


def main():
    ap = argparse.ArgumentParser(description="Karaoke marking tool server")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--quiet", action="store_true", help="do not log requests")
    args = ap.parse_args()
    mimetypes.add_type("audio/wav", ".wav")
    mimetypes.add_type("video/mp4", ".mp4")
    ThreadingHTTPServer.daemon_threads = True
    ThreadingHTTPServer.allow_reuse_address = True
    try:
        httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    except OSError as e:
        sys.exit(f"cannot listen on {args.host}:{args.port}: {e.strerror or e} "
                 f"(is the tool already running? try --port {args.port + 1})")
    httpd.verbose = not args.quiet
    print(f"Karaoke tool: http://{args.host}:{args.port}/   (Ctrl+C to stop)", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
