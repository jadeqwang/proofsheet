#!/usr/bin/env python3
"""Check finished Shorts using the bundled ffmpeg; safe to run during renders."""
import concurrent.futures
import datetime as dt
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
try:
    import imageio_ffmpeg
    FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
except Exception:
    FFMPEG = 'ffmpeg'
NUMBER = r'[-+]?(?:\d+(?:\.\d*)?|\.\d+|inf)'


def load_spec(identifier):
    path = ROOT / 'specs' / (identifier + '.json')
    try:
        return json.loads(path.read_text()), None
    except (OSError, ValueError) as exc:
        return {}, f'{path}: {exc}'


def hook_text(spec):
    try:
        return ' '.join(str(line.get('text', '')) for line in spec['overlays'][0]['blocks'][0]['lines'])
    except (KeyError, IndexError, TypeError):
        return ''


def run_ffmpeg(arguments):
    result = subprocess.run([str(FFMPEG), '-hide_banner', '-nostdin', '-nostats', *arguments],
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, timeout=600)
    return result.returncode, result.stderr


def intervals(log, name, duration):
    """Pair filter events, including an open interval at EOF."""
    found = []
    start = None
    for match in re.finditer(rf'{name}_(start|end):\s*({NUMBER})', log):
        event, value = match.group(1), float(match.group(2))
        if event == 'start':
            start = value
        else:
            found.append({'start': start if start is not None else 0.0, 'end': value})
            start = None
    if start is not None and duration is not None:
        found.append({'start': start, 'end': duration})
    return found


def check(path):
    result = {'id': path.stem, 'file': str(path), 'status': 'PASS', 'issues': []}

    def issue(level, message):
        result['issues'].append({'level': level, 'message': message})

    try:
        spec, error = load_spec(path.stem)
        result.update(spec_exists=(ROOT / 'specs' / (path.stem + '.json')).is_file(),
                      hook=hook_text(spec), hold_present='hold' in spec, hold=spec.get('hold'))
        if error:
            issue('WARN', f'Spec unavailable or invalid: {error}')
        if 'hold' in spec:
            issue('HOLD', str(spec['hold']))
        before = path.stat()
        result['file_size'] = before.st_size
        result['file_mtime_ns'] = before.st_mtime_ns
        if time.time() - before.st_mtime < 20:
            issue('SKIP', 'File modified less than 20 seconds ago; may still be rendering. Re-run later.')
            result['status'] = 'SKIP'
            return result

        _, metadata = run_ffmpeg(['-i', str(path)])
        duration_match = re.search(r'Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)', metadata)
        duration = (int(duration_match[1]) * 3600 + int(duration_match[2]) * 60 + float(duration_match[3])) if duration_match else None
        video = next((line for line in metadata.splitlines() if 'Stream #' in line and 'Video:' in line), '')
        audio = next((line for line in metadata.splitlines() if 'Stream #' in line and 'Audio:' in line), '')
        size = re.search(r'\b(\d{2,})x(\d{2,})\b', video)
        fps = re.search(r'([\d.]+) fps', video)
        codec = re.search(r'Video:\s*(\w+)', video)
        audio_codec = re.search(r'Audio:\s*(\w+)', audio)
        rate = re.search(r'(\d+) Hz', audio)
        width, height = (int(size[1]), int(size[2])) if size else (None, None)
        result.update(duration=duration, width=width, height=height,
                      fps=float(fps[1]) if fps else None, video_codec=codec[1] if codec else None,
                      audio_present=bool(audio), audio_codec=audio_codec[1] if audio_codec else None,
                      sample_rate=int(rate[1]) if rate else None,
                      channels='stereo' if re.search(r'\bstereo\b', audio) else None)
        if (width, height) != (1080, 1920):
            issue('FAIL', f'Expected 1080x1920; got {width}x{height}.')
        if result['fps'] is None or abs(result['fps'] - 24) > 0.001:
            issue('FAIL', f"Expected 24 fps; got {result['fps']}.")
        if duration is None:
            issue('FAIL', 'Could not read duration; file may be incomplete.')
        elif duration > 59:
            issue('FAIL', f'Duration {duration:.2f}s exceeds 59s.')
        elif duration < 12 or duration > 40:
            issue('WARN', f'Duration {duration:.2f}s is outside 12–40s.')
        if result['video_codec'] != 'h264':
            issue('FAIL', f"Expected h264; got {result['video_codec']}.")
        if not audio:
            issue('FAIL', 'No audio stream.')
        elif (result['audio_codec'], result['sample_rate'], result['channels']) != ('aac', 48000, 'stereo'):
            issue('FAIL', 'Expected AAC audio at 48000 Hz in stereo.')

        if video and duration is not None:
            args = ['-threads', '1', '-i', str(path), '-map', '0:v:0',
                    '-vf', 'blackdetect=d=0.1:pix_th=0.10', '-filter_threads', '1']
            if audio:
                args += ['-map', '0:a:0', '-af', 'ebur128=peak=true,silencedetect=noise=-50dB:d=0.3']
            code, log = run_ffmpeg(args + ['-f', 'null', '-'])
            if code:
                issue('FAIL', 'ffmpeg analysis/decode failed: ' + log[-1200:].strip())
            black = []
            for match in re.finditer(rf'black_start:({NUMBER})\s+black_end:({NUMBER})', log):
                black.append({'start': float(match[1]), 'end': float(match[2])})
            silence = intervals(log, 'silence', duration)
            leading = max((s['end'] for s in silence if s['start'] <= 0.025), default=0.0)
            trailing = max((duration - s['start'] for s in silence if s['end'] >= duration - 0.06), default=0.0)
            result.update(silence_intervals=silence, leading_silence=leading, trailing_silence=trailing,
                          black_intervals=black,
                          start_black=next((b for b in black if b['start'] <= 0.001), None),
                          end_black=next((b for b in reversed(black) if b['end'] >= duration - 0.1), None))
            if leading > 0.3:
                issue('WARN', f'Leading silence is {leading:.3f}s.')
            if any(b['start'] <= 0.001 and b['end'] >= 0.5 for b in black):
                issue('WARN', 'The first 0.5 seconds are black.')
            if audio:
                summary = log.rsplit('Summary:', 1)[-1]
                loudness = re.search(rf'Integrated loudness:\s*I:\s*({NUMBER})\s*LUFS', summary)
                peak = re.search(rf'True peak:\s*Peak:\s*({NUMBER})\s*dBFS', summary)
                for key, match in [('integrated_lufs', loudness), ('true_peak_dbtp', peak)]:
                    value = float(match[1]) if match else None
                    result[key] = value if value is None or math.isfinite(value) else str(value)
                if not loudness or not peak:
                    issue('FAIL', 'Could not read ebur128 integrated loudness/true peak summary.')
                elif float(peak[1]) > -1:
                    issue('WARN', f'True peak {float(peak[1]):.1f} dBTP exceeds -1.0 dBTP.')
        after = path.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            issue('SKIP', 'File changed during analysis; measurements are provisional. Re-run later.')
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        issue('FAIL', f'Could not analyze file: {exc}')
    levels = {item['level'] for item in result['issues']}
    result['status'] = next((level for level in ('SKIP', 'FAIL', 'HOLD', 'WARN') if level in levels), 'PASS')
    return result


def cell(value):
    return str(value if value is not None else '—').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('|', '&#124;').replace('\n', ' ')


def measurement(result, key, unit=''):
    value = result.get(key)
    return '—' if value is None else f'{value:.2f}{unit}' if isinstance(value, (float, int)) else f'{value}{unit}'


def write_reports(results):
    review = ROOT / 'review'
    review.mkdir(exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    data = {'generated_at': now, 'results': results}
    # Replace atomically so the gallery never reads a half-written report.
    target = review / 'qa.json'
    temp = review / '.qa.json.tmp'
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + '\n')
    temp.replace(target)
    lines = ['# Shorts QA', '', f'Generated {now}. Files modified within 20 seconds are skipped.', '',
             '| Short | Status | Size | FPS | Duration | Video | Audio | LUFS | dBTP | Silence start/end | Black start/end | Spec | Top caption |',
             '|---|---|---|---|---|---|---|---|---|---|---|---|---|']
    for r in results:
        black = lambda key: '—' if not r.get(key) else f"{r[key]['start']:.3f}–{r[key]['end']:.3f}s"
        audio = f"{r.get('audio_codec')} / {r.get('sample_rate')} Hz / {r.get('channels')}" if r.get('audio_present') else '—'
        row = [r['id'], r['status'], f"{r.get('width', '—')}×{r.get('height', '—')}", r.get('fps'),
               measurement(r, 'duration', 's'), r.get('video_codec'), audio,
               measurement(r, 'integrated_lufs'), measurement(r, 'true_peak_dbtp'),
               measurement(r, 'leading_silence', 's') + ' / ' + measurement(r, 'trailing_silence', 's'),
               black('start_black') + ' / ' + black('end_black'), 'yes' if r.get('spec_exists') else 'NO', r.get('hook', '')]
        lines.append('| ' + ' | '.join(cell(v) for v in row) + ' |')
    lines += ['', '## WARN / FAIL / HOLD / SKIP', '']
    for r in results:
        for item in r['issues']:
            lines.append(f"- **{item['level']} · {cell(r['id'])}**: {cell(item['message'])}")
    if not any(r['issues'] for r in results):
        lines.append('No issues detected.' if results else 'No matching MP4 files found.')
    (review / 'QA.md').write_text('\n'.join(lines) + '\n')


def main():
    paths = sorted({Path(arg).expanduser().resolve() for arg in sys.argv[1:]}) if sys.argv[1:] else sorted((ROOT / 'out').glob('*.mp4'))
    paths = [path for path in paths if not path.name.endswith('_preview.mp4')]
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(check, paths))
    write_reports(results)
    for r in results:
        print(f"{r['status']}: {r['id']}")
        for item in r['issues']:
            print(f"  {item['level']}: {item['message']}")
    print(f"Reports: {ROOT / 'review/QA.md'} and {ROOT / 'review/qa.json'}")
    return 1 if any(any(i['level'] == 'FAIL' for i in r['issues']) for r in results) else 0


if __name__ == '__main__':
    sys.exit(main())
