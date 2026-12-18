"""Spectrogram (0-8 kHz) of the vocal stem for seconds A-B with its envelope, voicing, a 24 fps frame grid, the
forced-aligned word onsets (analysis/songmap/audio.json) and, if the window is in lipsheet.json, the sheet's spans.
(From the remix's pipeline/audit/specview.py.)   python -I pipeline/sync/specview.py A B OUT.png"""
import sys, os, json, numpy as np, librosa, cv2
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import vocal
T, DB, VP, F0 = vocal.load()
LINES = json.load(open(os.path.join(HERE, '..', '..', 'analysis', 'songmap', 'audio.json')))['lines']
try: SHEET = json.load(open(os.path.join(HERE, 'lipsheet.json')))['windows']
except Exception: SHEET = {}
def view(a, b, out, W=1900):
    y, sr = librosa.load(vocal.STEM, sr=16000, mono=True, offset=a, duration=b - a)
    S = librosa.amplitude_to_db(np.abs(librosa.stft(y, n_fft=512, hop_length=40)), ref=np.max)
    img = np.clip((S + 70) / 70, 0, 1)
    img = cv2.applyColorMap((img * 255).astype(np.uint8), cv2.COLORMAP_MAGMA)[::-1]
    H = 340
    img = cv2.resize(img, (W, H), interpolation=cv2.INTER_LINEAR)
    canvas = np.zeros((H + 210, W, 3), np.uint8); canvas[:H] = img
    im = Image.fromarray(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)); d = ImageDraw.Draw(im)
    X = lambda t: (t - a) / (b - a) * W
    m = (T >= a) & (T < b); mm = (T >= a - 1) & (T < b + 1)
    lo, hi = np.percentile(DB[mm], 5), np.percentile(DB[mm], 99.5)
    d.line([(X(t), H + 95 - np.clip((v - lo) / (hi - lo), 0, 1) * 90) for t, v in zip(T[m], DB[m])], fill=(255, 255, 255), width=2)
    for t, v in zip(T[m], VP[m]): d.point((X(t), H + 100 - v * 10), fill=(90, 220, 90))
    t = np.ceil(a * 24) / 24
    while t < b:
        x = X(t); k = int(round(t * 24))
        d.line([x, H, x, H + 8 + (6 if k % 2 == 0 else 0)], fill=(120, 120, 120))
        if k % 3 == 0: d.text((x + 1, H + 102), f'{t:.2f}', fill=(170, 170, 170))
        t += 1 / 24
    for l in LINES:
        for w in l['words']:
            if w['end'] < a or w['t'] > b: continue
            d.line([X(w['t']), 0, X(w['t']), H + 135], fill=(255, 210, 60), width=1)
            d.text((X(w['t']) + 2, H + 120), w['w'], fill=(255, 210, 60))
    for name, spans in SHEET.items():
        for s in spans:
            if s[1] < a or s[0] > b: continue
            yb = H + 200 - 50 * s[2]
            d.rectangle([X(s[0]), yb, X(s[1]), H + 200], outline=(120, 200, 255), fill=(30, 60, 90) if len(s) < 5 else (90, 40, 40))
            d.text((X(s[0]) + 2, H + 140), s[3], fill=(120, 200, 255))
    im.save(out)
if __name__ == '__main__':
    view(float(sys.argv[1]), float(sys.argv[2]), sys.argv[3])
