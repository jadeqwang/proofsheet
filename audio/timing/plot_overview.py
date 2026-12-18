"""Overview plot -> analysis/audio_overview.png: four ~31 s strips; each strip = spectrogram (mix, 0-8 kHz, log) with
momentary loudness (white), and below it the waveform with sections (coloured bands), beats (thin) and downbeats (thick, bar
numbers), word onsets (blue ticks + words; chant in red caps) and events (coloured markers + labels).

    .venv/bin/python tools/audio/plot_overview.py
"""
import json, os
import numpy as np, matplotlib, soundfile as sf, librosa
matplotlib.use('Agg'); import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TM = json.load(open(os.path.join(ROOT, 'analysis/timing.json')))
y, sr = sf.read(os.path.join(ROOT, 'work/audio/song.wav')); m = y.mean(1); DUR = len(m) / sr
y16 = librosa.resample(m, orig_sr=sr, target_sr=16000)
S = librosa.amplitude_to_db(np.abs(librosa.stft(y16, n_fft=1024, hop_length=160)), ref=np.max)
LD = TM['loudness']; lt = np.arange(len(LD['momentary_lufs'])) / 10
COL = dict(boom='#d62728', sub_boom='#ff7f0e', braam='#d62728', drum_hit='#8c564b', break_hit='#d62728', tick='#7f7f7f',
           held_note_start='#9467bd', drums_in='#2ca02c', drums_out='#2ca02c', riser_start='#17becf', riser_end='#17becf',
           build_hit='#d62728', silence_start='black', silence_floor='black', silence_end='black', vocal_click='#e377c2',
           final_chorus_downbeat='#d62728', descant_start='#9467bd', low_end_out='#2ca02c', harp_note='#bcbd22',
           harp_run_note='#bcbd22', swell_start='#17becf', final_hit='#d62728', bass_decay='#2ca02c', audio_end='black', drone_in='#2ca02c')
LABEL = {'drum_hit', 'tick', 'harp_note', 'harp_run_note'}       # not labelled individually (too many)
SEC_C = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', '#8c564b', '#e377c2', '#7f7f7f', '#bcbd22', '#17becf']
rows = [(0, 31), (31, 62), (62, 92), (92, DUR)]
fig, axes = plt.subplots(len(rows) * 2, 1, figsize=(30, 36), gridspec_kw=dict(height_ratios=[1.2, 1.6] * len(rows)))
for r, (a, b) in enumerate(rows):
    ax, aw = axes[2 * r], axes[2 * r + 1]
    i0, i1 = int(a * 100), int(b * 100)
    ax.imshow(S[:410, i0:i1], origin='lower', aspect='auto', extent=[a, b, 0, 410 * 16000 / 1024], vmin=-80, vmax=0, cmap='magma')
    ax2 = ax.twinx(); k = (lt >= a) & (lt <= b)
    ax2.plot(lt[k], np.array(LD['momentary_lufs'])[k], 'w', lw=1.2); ax2.set_ylim(-60, -5); ax2.set_ylabel('LUFS (momentary)')
    ax.set_xlim(a, b); ax.set_ylabel('Hz'); ax.set_xticks([])
    k = slice(int(a * sr), int(b * sr)); tt = np.arange(k.start, k.stop)[::48] / sr
    aw.fill_between(tt, -np.abs(m[k][::48]), np.abs(m[k][::48]), color='0.55', lw=0)
    for si, s in enumerate(TM['sections']):
        if s['end'] < a or s['start'] > b: continue
        aw.axvspan(max(a, s['start']), min(b, s['end']), color=SEC_C[si % 10], alpha=0.12)
        aw.text(max(a, s['start']) + 0.05, 0.93, s['name'], fontsize=10, weight='bold', color=SEC_C[si % 10], va='top')
    for bt in TM['beats']:
        if a <= bt['t'] <= b and bt['zone'] != 'not_meaningful':
            dn = bt['beat'] == 1
            aw.axvline(bt['t'], color='k', lw=1.4 if dn else 0.4, alpha=0.7 if dn else 0.35, ls='-' if bt['zone'] in ('anchored', 'interpolated') else ':')
            if dn: aw.text(bt['t'], 0.99, str(bt['bar']), fontsize=9, ha='center', va='bottom')
    for l in TM['lyrics']:
        for j, w in enumerate(l['words']):
            if a <= w['start'] <= b:
                ch = l['kind'] == 'chant'
                aw.plot([w['start']] * 2, [-0.62, -0.52], color='red' if ch else 'blue', lw=1.2)
                aw.text(w['start'], -0.66 - 0.07 * (j % 2), w['w'].upper() if ch else w['w'], fontsize=8.5, color='red' if ch else 'blue',
                        rotation=0, va='top')
    lv = 0
    for e in TM['events']:
        if not (a <= e['t'] <= b): continue
        c = COL.get(e['kind'], 'k')
        if e['kind'] in LABEL:
            aw.plot(e['t'], 0.5 if e['kind'] == 'drum_hit' else 0.42, marker='|', ms=14, color=c, mew=1.5)
        else:
            aw.axvline(e['t'], color=c, lw=1.6, ymin=0.25, ymax=0.85)
            aw.text(e['t'] + 0.04, 0.8 - 0.09 * (lv % 5), e['kind'].replace('_', ' '), fontsize=8.5, color=c, rotation=0)
            lv += 1
    aw.set_xlim(a, b); aw.set_ylim(-0.85, 1.0); aw.set_yticks([])
    aw.set_xticks(np.arange(np.ceil(a), b, 1)); aw.set_xticks(np.arange(np.ceil(a * 4) / 4, b, 0.25), minor=True)
    aw.tick_params(axis='x', labelsize=9)
axes[-1].set_xlabel('seconds (song time, first sample = 0)')
fig.suptitle('HALYS (trailer version, -2 st): sections, beats (thick = downbeat + bar no.), words (blue; chant red), events '
             '(| brown = drum hits, | grey = break ticks, | olive = harp notes). Top of each strip: spectrogram 0-6.4 kHz + momentary LUFS', fontsize=14)
plt.tight_layout(rect=[0, 0, 1, 0.985])
plt.savefig(os.path.join(ROOT, 'analysis/audio_overview.png'), dpi=60)
print('wrote analysis/audio_overview.png')
