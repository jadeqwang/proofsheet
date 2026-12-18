"""Per-line review plots -> work/audio_check/lines/line_NN.png: RoFormer vocal-stem spectrogram (0-5 kHz) with pyin f0,
the four forced-alignment word starts (nemo/mms x rf/dm), Whisper's word starts, the fused onset (white) and syllable
onsets (dashed), plus the vocal RMS and onset envelope with the onset candidates used for snapping.
Used to resolve the >60 ms disagreements by eye (docs/AUDIO_MAP.md, confidence section).

    .venv/bin/python tools/audio/plot_lines.py [LINE_ID ...]
"""
import json, os, sys
import numpy as np, matplotlib, soundfile as sf, librosa
matplotlib.use('Agg'); import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); W = os.path.join(ROOT, 'work')
WD = json.load(open(os.path.join(W, 'audio/words.json')))['lines']
VO = np.load(os.path.join(W, 'audio/vocal_onsets.npz'))
E = np.load(os.path.join(W, 'audio/env.npz')); T = E['T']
OUT = os.path.join(W, 'audio_check/lines'); os.makedirs(OUT, exist_ok=True)
want = [int(x) for x in sys.argv[1:]] or [l['id'] for l in WD]
COL = dict(nemo_rf='lime', mms_rf='cyan', nemo_dm='yellowgreen', mms_dm='deepskyblue')
for l in WD:
    if l['id'] not in want: continue
    a = l['words'][0]['start'] - 0.6; b = l['words'][-1]['end'] + 0.4
    y, sr = sf.read(os.path.join(W, 'stems/vocals.wav'), start=int(a * 48000), stop=int(b * 48000))
    m = librosa.resample(y.mean(1), orig_sr=48000, target_sr=16000)
    S = librosa.amplitude_to_db(np.abs(librosa.stft(m, n_fft=1024, hop_length=80)), ref=1.0)
    f0, _, _ = librosa.pyin(m, fmin=100, fmax=1000, sr=16000, hop_length=160, frame_length=1024)
    fig, ax = plt.subplots(2, 1, figsize=(max(14, (b - a) * 3.2), 9), sharex=True, gridspec_kw=dict(height_ratios=[3, 1.3]))
    ax[0].imshow(S[:320], origin='lower', aspect='auto', extent=[a, b, 0, 5000], vmin=-50, vmax=25, cmap='magma')
    ax[0].plot(a + np.arange(len(f0)) * 0.01, f0, 'w.', ms=1.2)
    for wi, w in enumerate(l['words']):
        for j, (k, c) in enumerate(COL.items()):
            t = w['est'][k]
            if t is not None and a <= t <= b: ax[0].plot([t, t], [3600 + j * 250, 3850 + j * 250], color=c, lw=2.5)
        if w.get('whisper'): ax[0].plot([w['whisper']['start']] * 2, [3300, 3550], color='yellow', lw=2.5)
        ax[0].axvline(w['start'], color='w', lw=1.4); ax[0].text(w['start'] + 0.01, 3050, w['w'], color='w', fontsize=13, weight='bold')
        for s in w.get('syllables', [])[1:]:
            ax[0].axvline(s['start'], color='w', lw=1, ls='--'); ax[0].text(s['start'] + 0.01, 2800, s['s'], color='w', fontsize=10)
    mk = (T >= a) & (T <= b)
    ax[1].plot(T[mk], E['rms_vocals'][mk], 'r', lw=.8); ax2 = ax[1].twinx()
    ax2.plot(T[mk], E['onset_vocals'][mk], 'k', lw=.6)
    for t in VO['onset_bt']:
        if a <= t <= b: ax[1].axvline(t, color='b', lw=.7, alpha=.6)
    for t in VO['hf']:
        if a <= t <= b: ax[1].axvline(t, color='g', lw=.7, ls=':', alpha=.8)
    ax[1].set_ylim(-70, -5); ax[1].set_xticks(np.arange(np.ceil(a * 10) / 10, b, 0.1), minor=True)
    ax[1].set_xticks(np.arange(np.ceil(a * 2) / 2, b, 0.5)); ax[1].grid(alpha=.4, which='both', axis='x')
    ax[0].set_title(f"line {l['id']} ({l['section']}): {l['text']}   [bars: lime/cyan = nemo/mms rf, olive/blue = dm, yellow = whisper; "
                    f"white = fused; blue/green lines = spectral-flux / high-band onsets]", fontsize=10)
    plt.tight_layout(); plt.savefig(os.path.join(OUT, f"line_{l['id']:02d}.png"), dpi=65); plt.close()
    print('wrote', l['id'])
