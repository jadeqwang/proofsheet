#!/usr/bin/env python3
"""Render the karaoke mix of a song and mux it under the original video.

    render.py <song> [--marks path] [--no-video] [--video path --suffix _name]

    mix = instrumental + backing * (1 - cut_mask) + lead * keep_mask

keep_mask / cut_mask are 0..1 envelopes built from marks.json ("lead_keep" and
"backing_cut", [[start, end], ...] in seconds).  Every region edge is a raised-cosine
fade `fade_ms` long, centred on the edge.  Lead is muted by default, backing is on by
default.  A missing marks.json means no regions.

No normalisation: the stems are summed at their original level.  The mix peak is
checked against the source's own peak; only if the mix would actually clip the output
file (and the source did not) is it turned down, by exactly the amount needed.

Optional: song.json "end_fade_s" fades the last N seconds of the mix to silence (linear, like ffmpeg's
afade=t=out), for a recording that stops dead.  --video muxes the same mix under another cut of the picture
(e.g. the live layout) and --suffix names that output (out/<song>_karaoke<suffix>.mp4).

Outputs: karaoke/out/<song>_karaoke.wav and karaoke/out/<song>_karaoke.mp4
(video stream copied, AAC 256k/48k, English SRT as a soft mov_text track, +faststart).
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _reexec_in_venv():
    """numpy + soundfile live in a venv; hop into it if this interpreter lacks them."""
    try:
        import numpy  # noqa: F401
        import soundfile  # noqa: F401
        return
    except ImportError:
        pass
    if os.environ.get("KARAOKE_RENDER_REEXEC"):
        sys.exit("render.py: numpy/soundfile not importable, even from the venv")
    for py in (Path("/home/jade/Documents/video-toolkit/.venv/bin/python"), HERE / ".venv/bin/python", HERE / "tool/.venv/bin/python"):
        if py.exists():
            ok = subprocess.run([str(py), "-c", "import numpy, soundfile"],
                                capture_output=True).returncode == 0
            if ok:
                os.environ["KARAOKE_RENDER_REEXEC"] = "1"
                os.execv(str(py), [str(py), str(Path(__file__).resolve())] + sys.argv[1:])
    sys.exit("render.py: needs numpy + soundfile. Create a venv:\n"
             "  use the toolkit env (/home/jade/Documents/video-toolkit/.venv) or: cd %s/tool && uv venv .venv && uv pip install --python .venv/bin/python numpy soundfile" % HERE)


_reexec_in_venv()

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402

STEMS = ("instrumental", "lead", "backing")


def log(*a):
    print(*a, flush=True)


def load_marks(path):
    marks = {"version": 1, "fade_ms": 30, "lead_keep": [], "backing_cut": []}
    if path and Path(path).exists():
        data = json.loads(Path(path).read_text())
        if not isinstance(data, dict):
            raise SystemExit(f"{path}: not a JSON object")
        marks.update(data)
    for key in ("lead_keep", "backing_cut"):
        out = []
        for r in marks.get(key) or []:
            s, e = float(r[0]), float(r[1])
            if e < s:
                s, e = e, s
            if e > s:
                out.append([s, e])
        marks[key] = sorted(out)
    marks["fade_ms"] = float(marks.get("fade_ms", 30))
    if not 0 <= marks["fade_ms"] <= 2000:
        raise SystemExit("fade_ms out of range (0..2000)")
    return marks


def build_mask(regions, n, sr, fade_ms):
    """0..1 envelope, 1 inside regions.  Each edge is a raised-cosine ramp fade_ms long
    centred on the edge.  Overlapping regions combine by max."""
    mask = np.zeros(n, dtype=np.float32)
    f = max(fade_ms / 1000.0, 0.0)
    for s, e in regions:
        a = max(0, int(np.floor((s - f / 2) * sr)))
        b = min(n, int(np.ceil((e + f / 2) * sr)) + 1)
        if b <= a:
            continue
        t = np.arange(a, b, dtype=np.float64) / sr
        if f > 0:
            up = np.clip((t - (s - f / 2)) / f, 0, 1)
            down = np.clip(((e + f / 2) - t) / f, 0, 1)
            w = np.minimum(0.5 - 0.5 * np.cos(np.pi * up), 0.5 - 0.5 * np.cos(np.pi * down))
        else:
            w = ((t >= s) & (t < e)).astype(np.float64)
        np.maximum(mask[a:b], w.astype(np.float32), out=mask[a:b])
    return mask


def probe(path, entries, stream=None):
    cmd = ["ffprobe", "-v", "error"]
    if stream:
        cmd += ["-select_streams", stream]
    cmd += ["-show_entries", entries, "-of", "json", str(path)]
    return json.loads(subprocess.check_output(cmd, text=True))


def db(x):
    return "-inf dBFS" if x <= 0 else f"{20 * np.log10(x):+.2f} dBFS"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("song")
    ap.add_argument("--marks", help="marks.json to use (default: karaoke/<song>/marks.json)")
    ap.add_argument("--no-video", action="store_true", help="write the WAV only")
    ap.add_argument("--video", help="picture to mux under the mix instead of song.json's video")
    ap.add_argument("--suffix", default="", help="appended to the mp4 name, e.g. _live (use with --video)")
    args = ap.parse_args()

    song_dir = HERE / args.song
    if not song_dir.is_dir():
        raise SystemExit(f"no such song: {song_dir}")
    out_dir = HERE / "out"
    out_dir.mkdir(exist_ok=True)

    marks_path = Path(args.marks) if args.marks else song_dir / "marks.json"
    marks = load_marks(marks_path)
    log(f"song: {args.song}")
    log(f"marks: {marks_path}{'' if marks_path.exists() else ' (missing -> no regions)'}: "
        f"{len(marks['lead_keep'])} lead keep, {len(marks['backing_cut'])} backing cut, "
        f"fade {marks['fade_ms']:g} ms")

    # ---- stems
    data, info = {}, {}
    for name in STEMS:
        p = song_dir / "stems" / f"{name}.wav"
        if not p.exists():
            raise SystemExit(f"missing stem: {p}")
        info[name] = sf.info(str(p))
        data[name], _ = sf.read(str(p), dtype="float32", always_2d=True)
    ref = info["instrumental"]
    sr, n, ch = ref.samplerate, ref.frames, ref.channels
    for name in STEMS:
        i = info[name]
        if (i.samplerate, i.frames, i.channels) != (sr, n, ch):
            raise SystemExit(f"stem mismatch: {name} is {i.samplerate} Hz/{i.frames} frames/{i.channels} ch, "
                             f"instrumental is {sr}/{n}/{ch}")
    if sr != 48000:
        raise SystemExit(f"stems are {sr} Hz, expected 48000")
    dur = n / sr
    log(f"stems: {sr} Hz, {ch} ch, {n} frames = {dur:.3f} s")

    for key in ("lead_keep", "backing_cut"):
        for s, e in marks[key]:
            if s > dur or e < 0:
                log(f"WARNING: {key} region [{s:.3f}, {e:.3f}] lies outside the song (0..{dur:.3f}) - ignored")

    # ---- mix
    keep = build_mask(marks["lead_keep"], n, sr, marks["fade_ms"])
    cut = build_mask(marks["backing_cut"], n, sr, marks["fade_ms"])
    mix = data["instrumental"].copy()
    mix += data["backing"] * (1.0 - cut)[:, None]
    mix += data["lead"] * keep[:, None]
    log(f"lead kept for {float(keep.sum()) / sr:.2f} s, backing cut for {float(cut.sum()) / sr:.2f} s")
    song_json = song_dir / "song.json"
    end_fade = float(json.loads(song_json.read_text()).get("end_fade_s") or 0) if song_json.exists() else 0.0
    if end_fade > 0:
        k = min(n, int(round(end_fade * sr)))
        mix[n - k:] *= np.linspace(1.0, 0.0, k, endpoint=False, dtype=np.float32)[:, None]
        log(f"end fade: last {k / sr:.3f} s, linear to silence (song.json end_fade_s)")

    # ---- level check (never louder than the original; no normalisation)
    full = data["instrumental"] + data["backing"] + data["lead"]
    src_path = song_dir / "source.wav"
    subtype = "PCM_24"
    if src_path.exists():
        si = sf.info(str(src_path))
        subtype = si.subtype if si.subtype in ("PCM_16", "PCM_24", "PCM_32", "FLOAT") else "PCM_24"
        src, _ = sf.read(str(src_path), dtype="float32", always_2d=True)
        src_peak = float(np.abs(src).max())
        if si.frames == n and si.channels == ch:
            resid = float(np.abs(src - full).max())
            log(f"stems sum vs source.wav: max residual {db(resid)}")
        else:
            log(f"WARNING: source.wav is {si.frames} frames/{si.channels} ch, stems are {n}/{ch}")
        del src
    else:
        src_peak = float(np.abs(full).max())
        log("source.wav missing: using the sum of the stems as the reference peak")
    del full
    mix_peak = float(np.abs(mix).max())
    log(f"peak: source {db(src_peak)}, karaoke mix {db(mix_peak)}")
    gain = 1.0
    ceiling = max(src_peak, 1e-9) if subtype == "FLOAT" else min(max(src_peak, 1e-9), 1.0)
    if mix_peak > src_peak + 1e-6:
        if subtype != "FLOAT" and mix_peak > 1.0:
            gain = ceiling / mix_peak
            log(f"WARNING: mix would clip the {subtype} file where the source did not; "
                f"turning the whole mix down by {20 * np.log10(gain):.2f} dB to the source peak")
            mix *= gain
        else:
            log(f"note: mix peak is {20 * np.log10(mix_peak / max(src_peak, 1e-9)):.2f} dB above the "
                f"source peak but below full scale - no clipping, level left unchanged")
    else:
        log("level: unchanged (mix peak does not exceed the source peak)")
    if subtype != "FLOAT":
        over = int((np.abs(mix) > 1.0).sum())
        if over:
            log(f"note: {over} samples exceed full scale exactly as in the source; they clip as they did there")
            np.clip(mix, -1.0, 1.0, out=mix)

    wav_out = out_dir / f"{args.song}_karaoke.wav"
    tmp_wav = out_dir / f".{args.song}_karaoke.tmp.wav"
    sf.write(str(tmp_wav), mix, sr, subtype=subtype)
    os.replace(tmp_wav, wav_out)
    log(f"wrote {wav_out} ({subtype})")
    result = {"song": args.song, "wav": str(wav_out), "mp4": None, "gain_db": round(20 * np.log10(gain), 3),
              "lead_keep": len(marks["lead_keep"]), "backing_cut": len(marks["backing_cut"])}

    # ---- video
    if not args.no_video:
        song_json = song_dir / "song.json"
        if not song_json.exists():
            raise SystemExit(f"missing {song_json} (needed for the video and SRT paths)")
        meta = json.loads(song_json.read_text())
        video, srt = Path(args.video or meta["video"]), Path(meta.get("karaoke_srt") or meta["srt"])
        sub_title = "Lyrics as sung" if meta.get("karaoke_srt") else "English"
        sub_lang = "und" if meta.get("karaoke_srt") else "eng"
        for p in (video, srt):
            if not p.exists():
                raise SystemExit(f"missing: {p}")
        mp4_out = out_dir / f"{args.song}_karaoke{args.suffix}.mp4"
        tmp_mp4 = out_dir / f".{args.song}_karaoke{args.suffix}.tmp.mp4"
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "warning", "-y",
               "-i", str(video), "-i", str(wav_out), "-i", str(srt),
               "-map", "0:v:0", "-map", "1:a:0", "-map", "2:s:0",
               "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-ar", "48000",
               "-c:s", "mov_text",
               "-metadata:s:a:0", "language=eng", "-metadata:s:a:0", "title=Karaoke mix",
               "-metadata:s:s:0", f"language={sub_lang}", "-metadata:s:s:0", f"title={sub_title}",
               "-movflags", "+faststart", "-f", "mp4", str(tmp_mp4)]
        log("ffmpeg: " + " ".join(cmd[4:]))
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.stderr.strip():
            log(r.stderr.strip())
        if r.returncode != 0:
            tmp_mp4.unlink(missing_ok=True)
            raise SystemExit(f"ffmpeg failed ({r.returncode})")

        def durs(p):
            fmt = float(probe(p, "format=duration")["format"]["duration"])
            v = probe(p, "stream=duration,codec_name,nb_frames", "v:0")["streams"][0]
            return fmt, float(v.get("duration", fmt)), v
        src_fmt, src_v, sv = durs(video)
        out_fmt, out_v, ov = durs(tmp_mp4)
        streams = [s["codec_type"] + ":" + s["codec_name"]
                   for s in probe(tmp_mp4, "stream=codec_type,codec_name")["streams"]]
        log(f"duration: source video {src_fmt:.3f} s (video stream {src_v:.3f}), "
            f"output {out_fmt:.3f} s (video stream {out_v:.3f}); streams: {', '.join(streams)}")
        tol = 0.05
        if abs(out_v - src_v) > tol or abs(out_fmt - src_fmt) > tol \
                or sv.get("nb_frames") != ov.get("nb_frames"):
            bad = out_dir / f"{args.song}_karaoke{args.suffix}.FAILED.mp4"
            os.replace(tmp_mp4, bad)
            raise SystemExit(f"DURATION MISMATCH: output does not match the source video; left at {bad}")
        if sorted(streams) != sorted(["video:" + sv["codec_name"], "audio:aac", "subtitle:mov_text"]):
            raise SystemExit(f"unexpected streams in output: {streams}")
        os.replace(tmp_mp4, mp4_out)
        log(f"wrote {mp4_out}")
        result["mp4"] = str(mp4_out)
        result["duration"] = out_fmt

    log("RESULT " + json.dumps(result))


if __name__ == "__main__":
    main()
