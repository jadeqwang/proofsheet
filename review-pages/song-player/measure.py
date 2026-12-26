"""Where in the song does each clip sit? Matches a clip's own soundtrack against the song. Used by build.py; needs numpy.
Cached by path, size and time in measured.json. Score 1.0 = the same recording."""
import json, os, subprocess
from concurrent.futures import ThreadPoolExecutor

SR = 4000
MIN_SCORE = 0.9


def pcm(path):
    import numpy as np
    r = subprocess.run(['ffmpeg', '-v', 'error', '-threads', '1', '-i', path, '-vn', '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'], capture_output=True)
    return np.frombuffer(r.stdout, np.float32).astype(np.float64)


def measure(song_path, clips, cache):
    """clips: {name: absolute path} -> {name: {t, score, ...}}; t is None when a clip has no usable sound."""
    import numpy as np
    old = json.load(open(cache)) if os.path.isfile(cache) else {}
    st = os.stat(song_path)
    song_key = [song_path, st.st_size, int(st.st_mtime)]
    if old.get('song') != song_key:
        old = {}
    old = old.get('clips', {})
    song = pcm(song_path)
    N = 2 ** int(np.ceil(np.log2(len(song) * 2)))
    F = np.fft.rfft(song, N)
    E = np.concatenate([[0], np.cumsum(song ** 2)])

    def one(item):
        name, path = item
        st = os.stat(path)
        key = [st.st_size, int(st.st_mtime)]
        if old.get(name, {}).get('key') == key:
            return name, old[name]
        x = pcm(path)
        nz = np.nonzero(np.abs(x) > 1e-4)[0]        # a clip may run past the song's end: match on what has sound
        if len(nz) < SR // 2:
            return name, dict(key=key, t=None, why='no sound')
        a = nz[0]
        x = x[a:nz[-1] + 1][:20 * SR]               # 20 s is plenty, and leaves out a tail that runs past the song
        if len(x) >= len(song):
            return name, dict(key=key, t=None, why='longer than the song')
        c = np.fft.irfft(F * np.conj(np.fft.rfft(x, N)), N)[:len(song) - len(x) + 1]
        n = c / np.sqrt(np.maximum(E[len(x):] - E[:len(E) - len(x)], 1e-9) * (x ** 2).sum())
        i = int(np.argmax(n))
        return name, dict(key=key, t=round((i - a) / SR, 3), score=round(float(n[i]), 3))

    with ThreadPoolExecutor(4) as ex:
        res = dict(ex.map(one, clips.items()))
    with open(cache + '.tmp', 'w') as f:
        json.dump(dict(song=song_key, clips=res), f, indent=1)
    os.replace(cache + '.tmp', cache)
    return res
