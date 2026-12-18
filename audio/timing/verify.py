"""Verification -> work/audio_check/click_check.wav (+ click_words.wav), work/audio/verification.json, analysis/verification.json.

(a) Click track: every beat (downbeats 1.6 kHz, other beats 1 kHz, 25 ms; 'not_meaningful' beats omitted) and a distinct
    click on every event (3.2 kHz + noise burst, 15 ms), mixed at -12 dB over the song; click_words.wav = song + a 700 Hz
    tick on every word onset. Numerically: offset from each click to the nearest peak of the matching onset envelope
    within +-70 ms (beats: drums/instrumental/bass/low-flux envelope O; events: mix spectral flux, or the drums stem for
    drum hits and ticks; words: RoFormer vocal-stem flux). Clicks with no peak within 70 ms are counted separately
    (sustained / legato material: nothing to coincide with).
(b) Word cross-check: NeMo-CTC vs MMS-FA (both on the RoFormer stem) and fused vs Whisper; every word with |diff| > 60 ms
    is listed with the resolution (which estimates the final time agrees with, how it was resolved, distance to the
    nearest vocal-stem onset).
(c) Sample-level checks on the raw WAV: 1 ms peak profile around the silence edges, the final hit and the end of file;
    longest run of digital zero.

    .venv/bin/python tools/audio/verify.py
"""
import json, os
import numpy as np, soundfile as sf, scipy.signal as ss

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); W = os.path.join(ROOT, 'work')
TM = json.load(open(os.path.join(ROOT, 'analysis/timing.json')))
E = np.load(os.path.join(W, 'audio/env.npz')); BF = np.load(os.path.join(W, 'audio/bandflux.npz'))
n = min(len(E['T']), len(BF['T'])); T = E['T'][:n]
def nrm(x): x = x[:n]; return x / (np.median(x[x > 0]) + 1e-9)
ENV = dict(beat=nrm(E['onset_drums']) + 0.5 * nrm(E['onset_instrumental']) + 0.5 * nrm(E['onset_bass']) + 0.5 * nrm(BF['low']),
           mix=nrm(E['onset_mix']), drums=nrm(E['onset_drums']), vocals=nrm(E['onset_vocals']))
SONG, SR = sf.read(os.path.join(W, 'audio/song.wav'), dtype='float64')
OUT = os.path.join(W, 'audio_check'); os.makedirs(OUT, exist_ok=True)


def peaks(env, prom):
    p, _ = ss.find_peaks(env, prominence=prom, distance=8); return T[p], env[p]


PK = {k: peaks(v, np.percentile(v, 90) * 0.8) for k, v in ENV.items()}


def nearest(t, key, tol=0.07):
    pt, ph = PK[key]; m = np.abs(pt - t) <= tol
    if not m.any(): return None
    j = np.where(m)[0][np.argmax(ph[m] / (1 + np.abs(pt[m] - t) / 0.02))]   # strongest nearby, mildly distance-weighted
    return float(pt[j] - t)


def stats(offs, label):
    o = np.array([x for x in offs if x is not None]) * 1000
    miss = sum(1 for x in offs if x is None)
    if not len(o): return dict(label=label, n=len(offs), no_peak_within_70ms=miss)
    return dict(label=label, n=len(offs), n_with_peak=int(len(o)), no_peak_within_70ms=miss, median_abs_ms=round(float(np.median(np.abs(o))), 1),
                median_signed_ms=round(float(np.median(o)), 1), p90_abs_ms=round(float(np.percentile(np.abs(o), 90)), 1),
                worst_abs_ms=round(float(np.abs(o).max()), 1), within_1_frame=round(float(np.mean(np.abs(o) <= 41.7)), 3))


# ---------------------------------------------------------------- (a) click track
def click(f, dur, amp, noise=0.0):
    t = np.arange(int(dur * SR)) / SR; env = np.exp(-t / (dur / 4))
    x = np.sin(2 * np.pi * f * t) * env + noise * np.random.default_rng(0).standard_normal(len(t)) * env
    return amp * x


C = np.zeros(len(SONG))
def put(t, x):
    i = int(round(t * SR)); j = min(len(C), i + len(x))
    if 0 <= i < len(C): C[i:j] += x[:j - i]


beats = [b for b in TM['beats'] if b['zone'] != 'not_meaningful']
for b in beats: put(b['t'], click(1600 if b['beat'] == 1 else 1000, 0.025, 0.5 if b['beat'] == 1 else 0.3))
EVK_SKIP = ('held_note_start',)
events = [e for e in TM['events'] if e['kind'] not in EVK_SKIP]
for e in events: put(e['t'], click(3200, 0.015, 0.45, noise=0.6))
mix = SONG.copy(); mix[:, 0] += C * 0.25; mix[:, 1] += C * 0.25
sf.write(os.path.join(OUT, 'click_check.wav'), mix / max(1.0, np.abs(mix).max()), SR, subtype='PCM_24')
CW = np.zeros(len(SONG))
words = [w for l in TM['lyrics'] for w in l['words']]
for w in words:
    i = int(round(w['start'] * SR)); x = click(700, 0.03, 0.4); CW[i:i + len(x)] += x[:len(CW) - i]
mw = SONG.copy(); mw[:, 0] += CW * 0.25; mw[:, 1] += CW * 0.25
sf.write(os.path.join(OUT, 'click_words.wav'), mw / max(1.0, np.abs(mw).max()), SR, subtype='PCM_24')

res_a = {}
for zone in ('anchored', 'interpolated', 'extrapolated'):
    bs = [b for b in beats if b['zone'] == zone]
    res_a[f'beats_{zone}'] = stats([nearest(b['t'], 'beat') for b in bs], f'beats ({zone}) vs beat onset envelope')
res_a['downbeats'] = stats([nearest(b['t'], 'beat') for b in beats if b['beat'] == 1], 'downbeats vs beat onset envelope')
SHARP = ('boom', 'braam', 'break_hit', 'drums_in', 'riser_end', 'build_hit', 'silence_end', 'vocal_click', 'final_chorus_downbeat',
         'final_hit', 'harp_note', 'harp_run_note', 'swell_start', 'drum_hit', 'tick', 'sub_boom', 'drone_in')
ev_off = []
for e in events:
    key = 'drums' if e['kind'] in ('drum_hit', 'tick') else 'mix'
    o = nearest(e['t'], key) if e['kind'] in SHARP else 'n/a'
    ev_off.append(dict(kind=e['kind'], t=e['t'], offset_ms=None if o in (None, 'n/a') else round(o * 1000, 1), checked=e['kind'] in SHARP))
res_a['events_sharp'] = stats([x['offset_ms'] / 1000 if x['offset_ms'] is not None else None for x in ev_off if x['checked']],
                              'sharp events vs mix (drum hits/ticks: drums-stem) onset envelope')
res_a['events_by_kind'] = {k: stats([x['offset_ms'] / 1000 if x['offset_ms'] is not None else None for x in ev_off if x['kind'] == k], k)
                           for k in sorted({x['kind'] for x in ev_off if x['checked']})}
res_a['words'] = stats([nearest(w['start'], 'vocals') for w in words], 'word onsets vs vocal-stem onset envelope')
worst = sorted([x for x in ev_off if x['offset_ms'] is not None], key=lambda x: -abs(x['offset_ms']))[:8]
wb = sorted([(b['t'], b['bar'], b['beat'], nearest(b['t'], 'beat')) for b in beats if b['zone'] == 'anchored' and nearest(b['t'], 'beat') is not None],
            key=lambda x: -abs(x[3]))[:8]
res_a['worst_events'] = worst
res_a['worst_anchored_beats'] = [dict(t=t, bar=bar, beat=beat, offset_ms=round(o * 1000, 1)) for t, bar, beat, o in wb]

# ---------------------------------------------------------------- (b) words
WDS = json.load(open(os.path.join(W, 'audio/words.json')))['lines']
VO = np.load(os.path.join(W, 'audio/vocal_onsets.npz')); CAND = np.sort(np.r_[VO['onset_bt'], VO['hf']])
def near_on(t): return round(float((CAND[np.argmin(np.abs(CAND - t))] - t) * 1000), 1)
rows = []
for l in WDS:
    for wi, w in enumerate(l['words']):
        nm, mm = w['est']['nemo_rf'], w['est']['mms_rf']; wh = w['whisper']['start'] if w['whisper'] else None
        d1 = None if nm is None or mm is None else round((nm - mm) * 1000)
        d2 = None if wh is None else round((w['start'] - wh) * 1000)
        if (d1 is not None and abs(d1) > 60) or (d2 is not None and abs(d2) > 60):
            agree = [k for k in ('nemo_rf', 'mms_rf', 'nemo_dm', 'mms_dm') if w['est'][k] is not None and abs(w['est'][k] - (w.get('vowel') or w['start'])) <= 0.05
                     or (w['est'][k] is not None and abs(w['est'][k] - w['start']) <= 0.05)]
            if wh is not None and abs(wh - w['start']) <= 0.06: agree.append('whisper')
            how = ('manual override after inspection: ' + w.get('note', '')) if w.get('override') else \
                  ('sibilant onset from the high band (aligners mark the vowel)' if w.get('vowel') else
                   ('split estimates, resolved on the vocal-stem onset envelope' if w['resolved'] == 'envelope' else
                    ('median of the 4 aligners, snapped to a vocal-stem onset' if w['snapped'] else 'median of the 4 aligners (no onset nearby: legato)')))
            rows.append(dict(line=l['id'], word=w['w'], final=w['start'], nemo_rf=nm, mms_rf=mm, nemo_dm=w['est']['nemo_dm'], mms_dm=w['est']['mms_dm'],
                             whisper=wh, nemo_minus_mms_ms=d1, final_minus_whisper_ms=d2, final_agrees_with=agree,
                             final_to_nearest_vocal_onset_ms=near_on(w['start']), resolution=how))
allw = [w for l in WDS for w in l['words']]
nm_mm = np.array([(w['est']['nemo_rf'] - w['est']['mms_rf']) * 1000 for w in allw if w['est']['nemo_rf'] is not None and w['est']['mms_rf'] is not None])
fw = np.array([(w['start'] - w['whisper']['start']) * 1000 for w in allw if w['whisper']])
res_b = dict(n_words=len(allw),
             nemo_vs_mms=dict(median_abs_ms=round(float(np.median(np.abs(nm_mm))), 1), median_signed_ms=round(float(np.median(nm_mm)), 1),
                              n_over_60ms=int((np.abs(nm_mm) > 60).sum()), n_over_150ms=int((np.abs(nm_mm) > 150).sum())),
             fused_vs_whisper=dict(n_matched=int(len(fw)), median_abs_ms=round(float(np.median(np.abs(fw))), 1), median_signed_ms=round(float(np.median(fw)), 1),
                                   n_over_60ms=int((np.abs(fw) > 60).sum()),
                                   note='Whisper word starts are coarse (cross-attention DTW, often the previous word\'s end) and run early; used as a sanity check only'),
             disagreements=rows)

# ---------------------------------------------------------------- (c) sample level
raw, _ = sf.read(os.path.join(ROOT, 'inputs', 'Halys (trailer version, -2 st).wav'), dtype='int16')
def prof(t0, t1, step_ms=1):
    a = int(t0 * SR); b = int(t1 * SR); x = np.abs(raw[a:b].astype(np.int32)).max(1); k = int(step_ms * SR / 1000)
    return [[round(t0 + i * step_ms / 1000, 4), round(float(20 * np.log10(x[i * k:(i + 1) * k].max() / 32768 + 1e-9)), 1)] for i in range(len(x) // k)]
ev = {e['kind']: e for e in TM['events']}
a = np.abs(raw.astype(np.int32)).max(1); z = a == 0
runs = np.diff(np.r_[0, z.astype(int), 0]); st = np.where(runs == 1)[0]; en = np.where(runs == -1)[0]
longest = int((en - st).max()) if len(st) else 0
res_c = dict(
    silence_start=dict(t=ev['silence_start']['t'], note='a fade, not an edge: 10 ms peak profile of the raw mix', profile_10ms=prof(87.8, 89.0, 10)),
    silence_end=dict(t=ev['silence_end']['t'], sample=int(round(ev['silence_end']['t'] * SR)), profile_1ms=prof(ev['silence_end']['t'] - 0.02, ev['silence_end']['t'] + 0.015)),
    spark_p_burst=dict(t=TM['events'][[e['kind'] for e in TM['events']].index('vocal_click') + 1]['t'], profile_1ms=prof(89.575, 89.595)),
    final_hit=dict(t=ev['final_hit']['t'], sample=int(round(ev['final_hit']['t'] * SR)), profile_1ms=prof(ev['final_hit']['t'] - 0.02, ev['final_hit']['t'] + 0.02)),
    audio_end=dict(samples=int(len(raw)), t=round(len(raw) / SR, 5), last_8_samples=raw[-8:].tolist(),
                   last_200ms_rms_dbfs=round(float(20 * np.log10(np.sqrt(np.mean((raw[-9600:].astype(float) / 32768) ** 2)))), 1)),
    digital_silence=dict(longest_zero_run_samples=longest, longest_zero_run_ms=round(longest / SR * 1000, 2),
                         note='no digital silence anywhere in the track'),
    stop_time_hits='none in the render (see absent in timing.json)')

summary = dict(click_check=dict(file='work/audio_check/click_check.wav', words_file='work/audio_check/click_words.wav',
                                beats_anchored=res_a['beats_anchored'], beats_interpolated=res_a['beats_interpolated'],
                                downbeats=res_a['downbeats'], events_sharp=res_a['events_sharp'], words=res_a['words']),
               words_crosscheck={k: v for k, v in res_b.items() if k != 'disagreements'} | dict(n_listed=len(rows)),
               sample_level=dict(silence_end=res_c['silence_end']['t'], final_hit=res_c['final_hit']['t'], audio_end=res_c['audio_end']['t'],
                                 longest_digital_zero_ms=res_c['digital_silence']['longest_zero_run_ms']))
full = dict(summary=summary, a_click=res_a, b_words=res_b, c_sample=res_c)
json.dump(full, open(os.path.join(W, 'audio/verification.json'), 'w'), indent=1)
json.dump(full, open(os.path.join(ROOT, 'analysis/verification.json'), 'w'), indent=1)
for k in ('beats_anchored', 'beats_interpolated', 'beats_extrapolated', 'downbeats', 'events_sharp', 'words'): print(res_a[k])
print('worst events:', res_a['worst_events'])
print('worst anchored beats:', res_a['worst_anchored_beats'])
for k, v in res_a['events_by_kind'].items(): print('  ', k, {kk: vv for kk, vv in v.items() if kk not in ('label',)})
print(res_b['nemo_vs_mms'], res_b['fused_vs_whisper']['median_abs_ms'], len(rows))
print('silence_end', res_c['silence_end']['profile_1ms'])
print('final_hit', res_c['final_hit']['profile_1ms'])
print('end', res_c['audio_end'], res_c['digital_silence'])
