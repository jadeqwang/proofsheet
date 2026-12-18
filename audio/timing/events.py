"""Non-vocal events -> work/audio/events.json.

Every event time is MEASURED; only the search windows come from inspection (listed below, in seconds).
  attack(t)        steepest rise of a band envelope (5 ms frames, 10 ms RMS window) of the named stem within the window
  sample_onset(t)  sample-level onset on the raw 48 kHz song: first sample whose 1 ms peak exceeds the noise floor of the
                   preceding 100 ms by 20 dB, searched backward from the attack (used for the hard edges: silence end,
                   final hit)
  strength         0-1 = mix spectral-flux onset peak within +-30 ms / 99.5th percentile over the song (clipped at 1): how
                   hard the event hits in the full mix. Drum hits and ticks use the drums-stem onset instead (see their
                   notes). rise_db = band level 150 ms after the attack minus 100 ms before; peak_dbfs = band peak in 300 ms
Detected lists (no hand input except the section window): drum hits (drums-stem onset peaks, prominence-ranked), break
ticks, harp notes (mix onset peaks), vocal held notes (pyin on the RoFormer vocal stem).

    .venv/bin/python tools/audio/events.py
"""
import json, os
import numpy as np, soundfile as sf, scipy.signal as ss, librosa

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); W = os.path.join(ROOT, 'work')
SR = 48000; HOP = 240
E = np.load(os.path.join(W, 'audio/env.npz')); T = E['T']
G = json.load(open(os.path.join(W, 'audio/grid.json')))['beats']
GT = np.array([b['t'] for b in G])


def load(name):
    y, sr = sf.read(os.path.join(W, name), dtype='float64'); return y.mean(1)


STEM = {k: load(p) for k, p in dict(mix='audio/song.wav', drums='stems/drums.wav', bass='stems/bass.wav', other='stems/other.wav',
                                     inst='stems/instrumental.wav', vocals='stems/vocals.wav').items()}
RAW = sf.read(os.path.join(W, 'audio/song.wav'), dtype='float64')[0]
_cache = {}


def band_env(stem, lo, hi):
    k = (stem, lo, hi)
    if k not in _cache:
        x = STEM[stem]
        if lo or hi < 24000:
            sos = ss.butter(4, [max(lo, 10), min(hi, 23000)], btype='band', fs=SR, output='sos'); x = ss.sosfilt(sos, x)
        wl = 960 if hi <= 200 else 480                     # 20 ms window below 200 Hz (a 10 ms window ripples at 30-60 Hz)
        _cache[k] = 20 * np.log10(np.sqrt(np.convolve(x ** 2, np.ones(wl) / wl, 'same'))[::HOP] + 1e-10)
    return _cache[k]


def attack(t0, w0, w1, stem='mix', lo=0, hi=24000):
    e = band_env(stem, lo, hi); tt = np.arange(len(e)) * HOP / SR
    es = np.convolve(e, np.ones(3) / 3, 'same'); d = np.r_[0, np.diff(es)]
    m = (tt >= t0 + w0) & (tt <= t0 + w1); j = np.where(m)[0][np.argmax(d[m])]
    t = float(tt[j]); pre = np.median(e[(tt >= t - 0.1) & (tt < t - 0.01)]); post = float(e[min(j + 30, len(e) - 1)])
    pk = float(e[(tt >= t) & (tt <= t + 0.3)].max())
    return t, dict(rise_db=round(post - pre, 1), peak_dbfs=round(pk, 1), strength=mix_strength(t))


ONM = E['onset_mix']; ONM_REF = np.percentile(ONM, 99.5)
def mix_strength(t):
    m = (T >= t - 0.03) & (T <= t + 0.03)
    return round(float(min(1.0, ONM[m].max() / ONM_REF)), 2) if m.any() else None


def sample_onset(t_attack, rise_db=12, win=0.05, lo=None, hi=None, persist=10):
    """Sample-level onset on the raw song (both channels; band-passed lo-hi Hz if given). Scan 1 ms frames from
    t_attack - win to t_attack + win; the onset frame is the first whose peak exceeds the median 1 ms peak of the 50 ms just
    before it by rise_db and stays >= rise_db - 3 dB above that floor (median) over the next `persist` ms (1 for clicks); the onset is the first
    sample inside that frame above the threshold."""
    a = int((t_attack - win - 0.06) * SR); b = int((t_attack + win + 0.02) * SR)
    seg = RAW[a - 4800:b]
    if lo:
        sos = ss.butter(4, [lo, hi], btype='band', fs=SR, output='sos'); seg = ss.sosfiltfilt(sos, seg, axis=0)
    x = np.abs(seg[4800:]).max(1)
    nf = len(x) // 48; pk = x[:nf * 48].reshape(nf, 48).max(1)
    for i in range(60, nf - 10):
        fl = np.median(pk[i - 50:i]); thr = fl * 10 ** (rise_db / 20)
        if pk[i] > thr and np.median(pk[i:i + persist]) > fl * 10 ** ((rise_db - 3) / 20):
            k = i * 48 + int(np.argmax(x[i * 48:(i + 1) * 48] > thr))
            return round((a + k) / SR, 4)
    return None


def bb(t):
    j = int(np.argmin(np.abs(GT - t))); b = G[j]
    return dict(bar=b['bar'], beat=b['beat'], beat_t=b['t'], off_beat_ms=int(round((t - b['t']) * 1000)), grid_zone=b['zone'])


EV = []
def add(kind, t, **kw):
    EV.append(dict(kind=kind, t=round(float(t), 4), frame24=int(np.ceil(t * 24 - 1e-6)), **bb(t), **kw))


# ---------------------------------------------------------------- intro
ON = E['onset_mix']; P99 = np.percentile(ON, 99)
pk, _ = ss.find_peaks(np.where(T < 6.9, ON, 0), height=0.15 * ON[T < 6.9].max() + 0.5 * np.median(ON[T < 6.9]), distance=40)
for p in pk:
    t, s = attack(T[p], -0.04, 0.01, 'mix', 150, 4000)
    add('harp_note', t, section='Intro', **s, note='intro harp note')
t, s = attack(6.9, -0.25, 0.25, 'bass', 20, 200); add('drone_in', t, section='Intro', **s, note='low drone / bass enters (sub band from -80 dB)')

# ---------------------------------------------------------------- verse / pre-chorus / chorus
for t0, nm in ((21.37, 'bar 7'), (28.03, 'bar 9'), (31.30, 'bar 10')):
    t, s = attack(t0, -0.08, 0.06, 'mix', 30, 150); add('boom', t, section='Verse', **s, note=f'low boom + broadband hit on the {nm} downbeat')
for t0, nm in ((34.57, 'bar 11.1'), (37.80, 'bar 12.1'), (39.40, 'bar 12.3')):
    t, s = attack(t0, -0.1, 0.1, 'bass', 20, 120)
    add('sub_boom', t, section='Pre-Chorus', **s, note=f'sub / bass-note entry on {nm}: a soft-attack sustained bass note, not a discrete boom hit')
t, s = attack(40.4, -0.4, 0.3, 'drums', 2000, 16000); add('swell_start', t, section='Pre-Chorus', **s, note='cymbal/noise swell into the chorus (drums stem 2-16 kHz)')
m = (T >= 40.9) & (T <= 41.1); t, s = attack(T[m][np.argmax(E['onset_drums'][m])], -0.03, 0.01, 'drums'); add('braam', t, section='Chorus', **s,
     note='chorus entry hit on the bar 13 downbeat (drums-stem attack; the low brass/orchestra swells in under it and the bass '
          'runs continuously across the bar line, so there is no separate braam attack to cut on; this is the hit)')


def drum_hits(a, b, section, top=None, min_strength=0.25):
    o = E['onset_drums']; m = (T >= a) & (T < b)
    ref = np.percentile(o[(T >= 41) & (T < 113)], 99.5)
    pk, pr = ss.find_peaks(np.where(m, o, 0), height=0.35 * ref, distance=30, prominence=0.25 * ref)
    out = []
    for p in pk:
        t, s = attack(T[p], -0.03, 0.01, 'drums')
        st = round(float(min(1, o[p] / ref)), 2)
        if st >= min_strength: out.append((t, st, s))
    return out


for a, b, sec in ((41.0, 53.8, 'Chorus'), (90.0, 103.2, 'Final Chorus'), (103.2, 113.4, 'Climax')):
    for t, st, s in drum_hits(a, b, sec):
        add('drum_hit', t, section=sec, strength=st, rise_db=s['rise_db'], peak_dbfs=s['peak_dbfs'],
            note='drums-stem onset; strength = onset peak / 99.5th pct of drum onsets in the choruses')

# ---------------------------------------------------------------- break
t, s = attack(53.83, -0.06, 0.04, 'mix', 20, 150); add('break_hit', t, section='Break', **s, note='bar 17 downbeat: band drops to the break; low hit')
o = E['onset_drums']; m = (T >= 53.75) & (T < 69.80)
loc = np.array([np.median(o[(T >= x - 1) & (T < x + 1)]) for x in T[m]])
pk, _ = ss.find_peaks(np.where(m, o, 0), distance=24)
ticks = [p for p in pk if o[p] > 2.0 * np.median(o[(T >= T[p] - 1.0) & (T < T[p] + 1.0)]) and o[p] > 0.6]
tick_t = []
for p in ticks:
    t, s = attack(T[p], -0.03, 0.005, 'drums', 3000, 16000); tick_t.append(t)
    add('tick', t, section='Break' if t < 63.39 else 'Break (sung)', strength=round(float(min(1, o[p] / np.percentile(o[m], 99))), 2),
        note='ticking pulse (drums stem, 3-16 kHz attack)')
tick_t = np.array(tick_t)
# held vocal notes in the break (wordless vocalise)
y16 = librosa.resample(STEM['vocals'][int(53 * SR):int(64 * SR)], orig_sr=SR, target_sr=16000)
f0, vf, _ = librosa.pyin(y16, fmin=200, fmax=1200, sr=16000, hop_length=160, frame_length=2048)
midi = librosa.hz_to_midi(f0); tt = 53 + np.arange(len(midi)) * 0.01
notes, cur = [], None
for t, mm in zip(tt, midi):
    nn = int(round(mm)) if np.isfinite(mm) else None
    if cur and nn is not None and abs(nn - cur['n']) <= 0: cur['end'] = t
    elif cur and nn is None and t - cur['end'] < 0.12: pass
    else:
        if cur and cur['end'] - cur['start'] >= 0.6: notes.append(cur)
        cur = dict(n=nn, start=t, end=t) if nn is not None else None
if cur and cur['end'] - cur['start'] >= 0.6: notes.append(cur)
for k, nt in enumerate(notes):
    add('held_note_start', nt['start'], section='Break', note=f"wordless held vocal note {librosa.midi_to_note(nt['n'])} (pyin, RoFormer vocal stem); ends {nt['end']:.2f}",
        end=round(float(nt['end']), 3), pitch=librosa.midi_to_note(nt['n']), strength=None)

# ---------------------------------------------------------------- build
t, s = attack(69.84, -0.06, 0.06, 'drums'); add('drums_in', t, section='Build', **s, note='bar 22 downbeat: drums + 8th-note ostinato pulse enter')
# riser: start = minimum of the 6-16 kHz band (smoothed 200 ms) in 73.3-75.0 after the drums drop out; end = its maximum in 75.8-76.8
e = band_env('mix', 6000, 16000); te = np.arange(len(e)) * HOP / SR; es = np.convolve(e, np.ones(40) / 40, 'same')
m = (te >= 73.3) & (te <= 75.0); t_lo = float(te[m][np.argmin(es[m])])
m = (te >= 75.8) & (te <= 76.8); t_hi = float(te[m][np.argmax(es[m])])
d_out, _ = attack(73.8, -0.4, 0.2, 'drums')
dd = band_env('drums', 0, 24000); m = (te >= 73.3) & (te <= 74.3); d_out = float(te[m][np.argmax(np.r_[0, -np.diff(np.convolve(dd, np.ones(10) / 10, 'same'))][m])])
add('drums_out', d_out, section='Build', note='drums drop out; sub drone swells (start of the riser bar)', strength=None)
add('riser_start', t_lo, section='Build', note=f'riser: 6-16 kHz band at its minimum, then climbs {es[(te >= t_hi - 0.01) & (te <= t_hi + 0.01)].max() - es[m.nonzero()[0][0] if False else (np.abs(te - t_lo)).argmin()]:.0f} dB to the peak', strength=None)
t_peak, s = attack(76.39, -0.08, 0.05, 'mix', 2000, 16000)
add('riser_end', t_peak, section='Build', **s, note=f'riser peak / cut = drums back on the bar 24 downbeat (smoothed 6-16 kHz maximum at {t_hi:.2f})')
t, s = attack(85.795, -0.06, 0.04, 'mix', 20, 150); add('build_hit', t, section='Build', **s, note='bar 27 downbeat hit ("behold")')

# ---------------------------------------------------------------- the near-silence
inst = band_env('inst', 0, 24000); ti = np.arange(len(inst)) * HOP / SR; insm = np.convolve(inst, np.ones(10) / 10, 'same')
pre_lvl = float(np.median(insm[(ti >= 86.0) & (ti < 87.5)]))
m = (ti >= 87.5) & (ti < 89.9); k = np.where(m & (insm < pre_lvl - 20))[0][0]
add('silence_start', ti[k], section='Build', note=f'music out: instrumental (song - vocals) 50 ms RMS falls 20 dB below its level before ({pre_lvl:.1f} dBFS); '
    f'it is -40 dBFS by {ti[np.where(m & (insm < -40))[0][0]]:.2f}', strength=None, level_before_dbfs=round(pre_lvl, 1))
mm = (ti >= 88.6) & (ti < 89.95)
add('silence_floor', ti[mm][np.argmin(insm[mm])], section='Build', note=f'deepest point of the instrumental ({insm[mm].min():.1f} dBFS); mix is not digital silence', strength=None)
t_re, s = attack(89.98, -0.08, 0.06, 'mix')
so = sample_onset(t_re, rise_db=12, win=0.08)
s['strength'] = mix_strength(so)
add('silence_end', so, section='Final Chorus', **s, attack_t=round(t_re, 4),
    note='music re-enters (sample-level onset on the raw waveform; 5 ms-envelope attack in attack_t). A pickup ~0.6 s before the bar 29 downbeat')
for t0, nm in ((89.13, "'d' plosive of 'sudden'"), (89.585, "'p' burst of 'spark'")):
    so = sample_onset(t0, rise_db=10, win=0.015, persist=1)
    add('vocal_click', so, section='Build', note=f'{nm}: sharp broadband click inside the near-silence (separates into the drums stem)', strength=mix_strength(so))

# ---------------------------------------------------------------- final chorus / climax / end
db29 = [b for b in G if b['bar'] == 29 and b['beat'] == 1][0]['t']
add('final_chorus_downbeat', db29, section='Final Chorus', strength=mix_strength(db29),
    note='first downbeat after the gap (bar 29). The Suno prompt asks for a key change here: none was measured (chroma of the final chorus matches chorus 1 at 0 semitones, r=0.99; both A minor)')
y16 = librosa.resample(STEM['vocals'][int(106 * SR):int(110.6 * SR)], orig_sr=SR, target_sr=16000)
f0, vf, _ = librosa.pyin(y16, fmin=300, fmax=1400, sr=16000, hop_length=160, frame_length=2048)
v = np.where(np.isfinite(f0))[0]
add('descant_start', 106 + v[0] * 0.01, section='Climax', end=round(106 + v[-1] * 0.01, 3), pitch=librosa.hz_to_note(np.nanmedian(f0)), strength=None,
    note='held soprano descant (vibrato) between the two chants (pyin, RoFormer vocal stem)')
t, s = attack(114.3, -0.4, 0.2, 'mix', 20, 150)
lo = band_env('mix', 20, 150); tl = np.arange(len(lo)) * HOP / SR; los = np.convolve(lo, np.ones(10) / 10, 'same')
k = np.where((tl >= 113.3) & (los < np.median(los[(tl > 112) & (tl < 113)]) - 20))[0][0]
add('low_end_out', tl[k], section='Outro', strength=None, note='bass/sub fall 20 dB (low end out under the harp run)')
m = (T >= 114.1) & (T < 115.8); pk, _ = ss.find_peaks(np.where(m, ON, 0), height=0.8, distance=16)
for p in pk:
    t, s = attack(T[p], -0.03, 0.01, 'mix', 300, 4000)
    add('harp_run_note', t, section='Outro', **s, note='descending harp run (sextuplets) over the held F chord')
t, s = attack(115.6, -0.08, 0.1, 'drums', 2000, 16000); add('swell_start', t, section='Outro', **s, note='short noise swell into the final hit')
t_fh, s = attack(115.86, -0.06, 0.04, 'mix', 30, 150)
so = sample_onset(115.845, rise_db=10, win=0.03, lo=2000, hi=12000, persist=5)
s['strength'] = mix_strength(so)
add('final_hit', so, section='Outro', **s, boom_attack_t=round(t_fh, 4),
    note='the one big final hit + chord (bar 37 downbeat): t = sample-level onset of the broadband transient (raw song, 2-12 kHz, '
         '10 dB over the swell); the 30-150 Hz boom ramps up from ~115.80 and peaks in steepness at boom_attack_t. '
         'Chord = open fifth A-E (A1 55 Hz fundamental, no third: neither minor nor major)')
k = np.where((tl >= 117) & (los < np.median(los[(tl > 116) & (tl < 117)]) - 20))[0][0]
add('bass_decay', tl[k], section='Outro', strength=None, note='low end of the final chord falls 20 dB; the upper chord rings on')
add('audio_end', len(RAW) / SR, section='Outro', strength=None,
    note='last sample. Hard cut mid-decay: the chord is still sounding at about -53 dBFS RMS (last 200 ms); no fade to digital silence')

EV.sort(key=lambda e: e['t'])
gaps = np.diff(tick_t)
summary = dict(n_ticks=int(len(tick_t)), first_tick=round(float(tick_t[0]), 4), last_tick=round(float(tick_t[-1]), 4),
               tick_interval_median_s=round(float(np.median(gaps)), 4), tick_interval_iqr_s=[round(float(np.percentile(gaps, 25)), 4), round(float(np.percentile(gaps, 75)), 4)])
json.dump(dict(events=EV, tick_summary=summary,
               absent=dict(stop_time_hits='The prompt asks for three stop-time hits, silence, then one minor chord. The render has none: after the '
                                          'climax the low end drops out under a descending harp run (114.3-115.75 s), a 0.25 s swell, and ONE big hit + '
                                          'open-fifth chord at 115.84 s that rings to the hard cut at 121.84 s.',
                           silence_after_hits='No silence after the final hit; the chord decays continuously to the end of the file.',
                           key_change='No key change: the whole track is in A minor (the -2 st render of B minor).')),
          open(os.path.join(W, 'audio/events.json'), 'w'), indent=1)
for e in EV:
    if e['kind'] not in ('tick', 'harp_run_note', 'harp_note', 'drum_hit'):
        print(f"{e['kind']:22s} {e['t']:9.4f} bar {e['bar']}.{e['beat']}{e['off_beat_ms']:+d}ms  {e.get('strength')}  {e.get('note', '')[:70]}")
print(summary)
print('drum hits:', ' '.join(f"{e['t']:.3f}({e['strength']})" for e in EV if e['kind'] == 'drum_hit'))
print('harp:', ' '.join(f"{e['t']:.3f}" for e in EV if e['kind'] in ('harp_note', 'harp_run_note')))
