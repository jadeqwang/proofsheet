"""Assemble the master timing map -> analysis/timing.json (format modelled on holdfire render/data/timing.json, extended).

Inputs: work/audio/grid.json (beatgrid.py), work/audio/words.json (fuse.py), work/audio/events.json (events.py),
work/audio/loudness.npz + env.npz (features.py), work/audio/verification.json (verify.py, optional: summary copied in).
Conventions: times in seconds from the first sample of inputs/Halys (trailer version, -2 st).wav (48 kHz); frame24 =
ceil(t * 24) = the first 24 fps frame that starts at or after the event (frame k starts at k/24 s).

    .venv/bin/python tools/audio/build_timing.py
"""
import hashlib, json, os
import numpy as np, soundfile as sf

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); W = os.path.join(ROOT, 'work')
SRC = os.path.join(ROOT, 'inputs', 'Halys (trailer version, -2 st).wav')
def jl(p): return json.load(open(os.path.join(W, p)))
GR = jl('audio/grid.json'); WD = jl('audio/words.json'); EVJ = jl('audio/events.json')
LD = np.load(os.path.join(W, 'audio/loudness.npz')); EN = np.load(os.path.join(W, 'audio/env.npz'))
VER = jl('audio/verification.json') if os.path.exists(os.path.join(W, 'audio/verification.json')) else None
info = sf.info(SRC)
DUR = info.frames / info.samplerate
def f24(t): return int(np.ceil(t * 24 - 1e-6))
def r(x, n=3): return None if x is None else round(float(x), n)
EV = {}
for e in EVJ['events']: EV.setdefault(e['kind'], []).append(e)
def ev(kind, i=0): return EV[kind][i]['t']

# ---------------------------------------------------------------- grid
beats = GR['beats']
bt = np.array([b['t'] for b in beats])
tempo_curve = []
for i, b in enumerate(beats):
    if b['beat'] != 1: continue
    nb = next((x for x in beats[i + 1:] if x['beat'] == 1), None)
    if nb and nb['segment'] == b['segment']:
        tempo_curve.append(dict(bar=b['bar'], t=b['t'], bpm=round(240 / (nb['t'] - b['t']), 2), zone=b['zone']))
grid_notes = [
    dict(start=0.0, end=6.9, kind='soft', note='solo harp: the harp notes lie on a steady ~70 BPM pulse (beat_this tracker); usable, but a free intro'),
    dict(start=6.9, end=14.95, kind='not_meaningful', note='drone, no audible pulse: the beats are a constant-tempo continuation, do not cut to them'),
    dict(start=53.8, end=69.8, kind='note', note='break: the ticking pulse (0.135 s, ~6 per beat) free-runs and drifts up to ~0.17 beat against the grid; cut to the ticks themselves (events kind=tick), not to grid subdivisions'),
    dict(start=88.4, end=89.98, kind='no_grid', note='near-silence: no pulse; bar 28 (nominal 88.9-90.6) is skipped in the numbering'),
    dict(start=89.98, end=90.57, kind='note', note='the music re-enters 0.59 s BEFORE the bar 29 downbeat (a pickup), not on it'),
    dict(start=115.85, end=DUR, kind='no_grid', note='after the final hit: one chord ringing to the cut; no pulse'),
]

# ---------------------------------------------------------------- sections (boundaries measured: events / grid / words)
L = {l['id']: l for l in WD['lines']}
def bar_t(bar, beat=1): return next(b['t'] for b in beats if b['bar'] == bar and b['beat'] == beat)
S = [
    ('Intro: solo harp', 0.0, ev('drone_in'), 'solo harp (arpeggiated, ~70 BPM), no low end', None),
    ('Intro: drone', ev('drone_in'), bar_t(5), 'low drone/pad swells in; no pulse; a swell into the verse', None),
    ('Verse', bar_t(5), bar_t(11), 'hushed lead vocal; booms on bars 7, 9, 10 (21.38, 28.07, 31.34)', [1, 2, 3, 4]),
    ('Pre-Chorus', bar_t(11), bar_t(13), 'bass notes enter on the bar lines (no discrete sub booms); cymbal swell from 40.13 into the chorus', [5, 6]),
    ('Chorus 1', bar_t(13), bar_t(17), 'full band + choir; entry hit on bar 13 (the braam position)', [7, 8, 9, 10]),
    ('Break: held note + ticking', bar_t(17), bar_t(20), 'band drops on the bar 17 hit; wordless held vocal (A4 54.09-57.29, then C5, B4, E5 to 63.48) over a free-running 0.135 s tick', None),
    ('Break: sung line', bar_t(20), bar_t(22), '"What was it like when reality suddenly broke" over sparse ticks', [11]),
    ('Build: ostinato', bar_t(22), ev('riser_start'), 'drums + 8th-note ostinato enter on bar 22', None),
    ('Build: riser', ev('riser_start'), ev('riser_end'), 'drums drop out (74.21), sub drone swells, high band climbs ~22 dB to the bar 24 downbeat', None),
    ('Build: vocal', ev('riser_end'), ev('silence_start'), '"Thaylees foretold ... Warriors behold" (behold held to ~88.7); hit on bar 27 (85.83)', [12, 13]),
    ('Near-silence: "a sudden spark"', ev('silence_start'), ev('silence_end'), 'band out (instrumental -20 dB by 88.66, floor -64 dBFS at 89.47); whispered "a sudden spark" 88.70-89.98 inside it; not digital silence', [14]),
    ('Final Chorus', ev('silence_end'), bar_t(33), 'band slams back at 89.98 (pickup), first downbeat bar 29 = 90.57; same key as chorus 1 (no key change)', [15, 16, 17, 18]),
    ('Climax: chant', bar_t(33), L[20]['end'], 'two choir chants "THROW DOWN / YOUR BLADE" (103.97, 110.23) around a held soprano descant (106.18-110.2); driving drums', [19, 20]),
    ('Outro: harp run', L[20]['end'], ev('final_hit'), 'low end out (114.57), descending harp run in sextuplets over a held F chord, 0.25 s swell into the hit', None),
    ('Outro: final chord', ev('final_hit'), DUR, 'ONE big hit + open-fifth A-E chord, rings and decays; hard cut at the end of the file (no fade)', None),
]
sections = []
for name, a, b, desc, lines in S:
    bars = sorted({x['bar'] for x in beats if a - 1e-3 <= x['t'] < b - 1e-3})
    sections.append(dict(name=name, start=r(a, 4), end=r(b, 4), start_frame24=f24(a), dur=r(b - a), bars=[bars[0], bars[-1]] if bars else None,
                         lyric_lines=lines, description=desc))

# ---------------------------------------------------------------- lyrics
def conf(w):
    if w.get('soft') or (w.get('override') and w.get('soft')): return 'soft', 120
    agree = sum(1 for k in ('nemo_rf', 'mms_rf', 'nemo_dm', 'mms_dm') if w['est'][k] is not None and abs(w['est'][k] - w['ctc_median']) <= 0.06)
    if w.get('override'): return 'medium', 40
    if w['snapped'] and agree >= 3 and (w['spread_ms'] or 0) <= 120: return 'solid', 25
    if w['snapped']: return 'medium', 50
    return 'soft', 100
lyrics = []
for l in WD['lines']:
    ws = []
    for w in l['words']:
        c, u = conf(w)
        d = dict(w=w['w'], start=w['start'], end=w['end'], frame24=f24(w['start']), confidence=c, uncert_ms=u)
        if w.get('vowel'): d['vowel_onset'] = w['vowel']; d['note'] = 'start = sibilant onset; vowel_onset = the voiced attack'
        if w.get('syllables') and len(w['syllables']) > 1: d['syllables'] = [dict(s=s['s'], t=s['start']) for s in w['syllables']]
        if w.get('override'): d['manual'] = w.get('note', True)
        d['estimates'] = dict({k: v for k, v in w['est'].items()}, whisper=w['whisper']['start'] if w['whisper'] else None)
        ws.append(d)
    lyrics.append(dict(line=l['id'], section=l['section'], kind=l['kind'], text=l['text'], start=l['start'], end=l['end'],
                       start_frame24=f24(l['start']), words=ws))
chant = [dict(t=w['start'], word=w['w'].upper(), line=l['line'], part=('THROW DOWN' if w['w'] in ('Throw', 'down') else 'YOUR BLADE'))
         for l in lyrics if l['kind'] == 'chant' for w in l['words']]

# ---------------------------------------------------------------- loudness (10 Hz)
t10 = LD['t']; T = EN['T']
rms10 = [r(np.mean(EN['rms_mix'][(T >= t - 0.05) & (T < t + 0.05)]), 1) for t in t10]
loud = dict(rate_hz=10, t0=0.0, integrated_lufs=r(LD['integrated'], 1),
            momentary_lufs=[r(x, 1) for x in LD['momentary']], short_term_lufs=[r(x, 1) for x in LD['short_term']], rms_dbfs=rms10,
            note='momentary = BS.1770 K-weighted 400 ms window, short-term = 3 s window, both centred on t = i/10 s; rms_dbfs = mix RMS (10 ms windows averaged over 100 ms)')

# ---------------------------------------------------------------- events, cleaned
events = []
for e in EVJ['events']:
    d = {k: v for k, v in e.items() if k not in ('beat_t', 'grid_zone')}
    events.append(d)
key_sync = [
    ('Track start (harp)', 0.0), ('Drone in', ev('drone_in')), ('First vocal "The"', L[1]['start']),
    ('Verse boom bar 7', ev('boom', 0)), ('Verse boom bar 9', ev('boom', 1)), ('Verse boom bar 10', ev('boom', 2)),
    ('Chorus 1 entry hit (braam position)', ev('braam')), ('"Daylight"', L[7]['words'][0]['start']),
    ('Break hit', ev('break_hit')), ('First tick', EVJ['tick_summary']['first_tick']), ('Last tick', EVJ['tick_summary']['last_tick']),
    ('Drums in (build)', ev('drums_in')), ('Riser start', ev('riser_start')), ('Riser end / drums back', ev('riser_end')),
    ('"Thaylees"', L[12]['start']), ('Build hit ("behold")', ev('build_hit')), ('Silence start (band out)', ev('silence_start')),
    ('"a" (whisper)', L[14]['words'][0]['start']), ('"sudden"', L[14]['words'][1]['start']), ('"spark" (s)', L[14]['words'][2]['start']),
    ('"spark" p-burst', EV['vocal_click'][1]['t']), ('Silence end: band slams back', ev('silence_end')),
    ('Final chorus downbeat (no key change)', ev('final_chorus_downbeat')), ('"Shadow" (sh)', L[15]['start']),
    ('Chant 1 "THROW"', L[19]['start']), ('Chant 2 "THROW"', L[20]['start']), ('Chant 2 "BLADE"', L[20]['words'][3]['start']),
    ('Low end out', ev('low_end_out')), ('Final hit + chord', ev('final_hit')), ('Audio end (hard cut)', DUR)]

out = dict(
    _doc=__doc__.strip().split('\n\n')[0],
    source=dict(file='inputs/Halys (trailer version, -2 st).wav', sha256=hashlib.sha256(open(SRC, 'rb').read()).hexdigest(),
                sample_rate=info.samplerate, channels=info.channels, samples=info.frames, duration=r(DUR, 5), frames24=int(np.ceil(DUR * 24)),
                note='the .mp3 in inputs/ is not used; all times refer to the WAV'),
    conventions=dict(time='seconds from the first sample of the WAV', frame24='ceil(t*24): first 24 fps frame starting at or after t',
                     bar_beat='4/4; bar numbers continue across segments; bar 28 skipped (near-silence)', strength='0-1, see events notes'),
    key=dict(key='A minor throughout', note='the -2 st render of a B-minor song; final chorus chroma matches chorus 1 at 0 semitones (r=0.99): no key change. '
                                            'Final chord: open fifth A-E (no third)'),
    tempo=dict(summary='quarter = 72 BPM (verse) rising to 75 (chorus/break), 74-79 (build), 76 (final chorus); intro harp ~70; '
                       'no fixed grid: always use beats[], never a constant BPM',
               per_bar=tempo_curve, segments=GR['segments'], grid_notes=grid_notes),
    beats=[dict(t=b['t'], bar=b['bar'], beat=b['beat'], zone=b['zone'], segment=b['segment']) for b in beats],
    downbeats=[dict(t=b['t'], bar=b['bar'], zone=b['zone']) for b in beats if b['beat'] == 1],
    sections=sections,
    lyrics=lyrics, chant=chant,
    events=events, tick_summary=EVJ['tick_summary'], absent=EVJ['absent'],
    key_sync_points=[dict(name=n, t=r(t, 4), frame24=f24(t)) for n, t in key_sync],
    loudness=loud,
    verification=VER['summary'] if VER else None)
os.makedirs(os.path.join(ROOT, 'analysis'), exist_ok=True)
json.dump(out, open(os.path.join(ROOT, 'analysis/timing.json'), 'w'), indent=1)
print('wrote analysis/timing.json:', len(beats), 'beats,', len(out['downbeats']), 'downbeats,', sum(len(l['words']) for l in lyrics), 'words,',
      len(events), 'events,', len(sections), 'sections')
for s in sections: print(f"  {s['start']:8.3f}-{s['end']:8.3f} {s['name']}")
