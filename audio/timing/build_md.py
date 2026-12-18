"""Write docs/AUDIO_MAP.md from analysis/timing.json + analysis/verification.json (tables generated; prose here).
    .venv/bin/python tools/audio/build_md.py"""
import json, os
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
T = json.load(open(os.path.join(ROOT, 'analysis/timing.json'))); V = json.load(open(os.path.join(ROOT, 'analysis/verification.json')))
def mmss(t): return f"{int(t // 60)}:{t % 60:05.2f}"
def f24(t): return int(-(-round(t * 24, 6) // 1))
EV = {}
for e in T['events']: EV.setdefault(e['kind'], []).append(e)
o = []; w = o.append
w('# HALYS trailer: audio map\n')
w('The timing reference for the edit. All times are seconds from the first sample of '
  '`inputs/Halys (trailer version, -2 st).wav` (48 kHz stereo, 121.840 s, 5 848 320 samples). Frame = ceil(t x 24), the first '
  '24 fps frame that starts at or after the event (frame k starts at k/24 s). Machine-readable: [`analysis/timing.json`](../analysis/timing.json); '
  'overview plot: [`analysis/audio_overview.png`](../analysis/audio_overview.png); checks: [`analysis/verification.json`](../analysis/verification.json); '
  'stems: `work/stems/` (vocals, instrumental, drums, bass, other); click tracks: `work/audio_check/`. Rebuild: [`tools/audio/README.md`](../tools/audio/README.md).\n')
w('## The numbers to cut on\n')
w('| Sync point | Time | s | Frame | Bar.beat |\n|---|---|---|---|---|')
for k in T['key_sync_points']:
    b = min(T['beats'], key=lambda x: abs(x['t'] - k['t']))
    w(f"| {k['name']} | {mmss(k['t'])} | {k['t']:.3f} | {k['frame24']} | {b['bar']}.{b['beat']} ({(k['t'] - b['t']) * 1000:+.0f} ms) |")
ts = T['tick_summary']
w(f"\nBreak ticks: {ts['n_ticks']} ticks, first {ts['first_tick']:.3f}, last {ts['last_tick']:.3f}, interval {ts['tick_interval_median_s']:.3f} s "
  f"(IQR {ts['tick_interval_iqr_s'][0]:.3f}-{ts['tick_interval_iqr_s'][1]:.3f}), i.e. about 6 per beat; continuous 53.79-63.3, sparse under the sung line to 69.55.\n")
w('## What differs from the Suno prompt\n')
w('''1. **No key change.** The track is in **A minor** throughout (the -2 st render transposes the B-minor song down a whole tone). The final
   chorus's chroma matches chorus 1 at 0 semitones (r = 0.99, next best 0.90). There is no key-change downbeat; the nearest equivalent is the
   first final-chorus downbeat (bar 29, 90.571), and the audible slam-back is 0.59 s earlier (89.982, a pickup).
2. **No three stop-time hits, no silence after them, no minor chord.** After the second chant the low end drops out (114.57) under a
   descending harp run in sextuplets (114.26-115.73, over a held F chord), a 0.25 s noise swell (from 115.60) leads into **one** big hit at
   **115.847** (the bar 37 downbeat), and that chord rings and decays to the end. The chord is an **open fifth A-E** (no third), not
   audibly minor.
3. **The ending is a hard cut, not a fade:** the file stops at 121.840 with the chord still sounding at about -53 dBFS RMS (last samples
   ~550 LSB, nowhere near zero).
4. **The "full silence" is not silence, and "a sudden spark" is inside it.** The band fades out from ~87.6 and is 20 dB down at 88.655
   ("behold" is held to ~88.7); the instrumental bottoms out at -64 dBFS at 89.47, but the mix never reaches digital silence (longest run of
   zero samples anywhere in the file: 0.5 ms). "a sudden spark" is **whispered inside the gap** (a 88.70, sudden 88.80, spark 89.32, with
   sharp plosive clicks at 89.131 "d" and 89.584 "p"), and the band slams back at 89.982. The prompt put the silence before "a sudden spark".
5. **No single held string note in the break.** The break (bar 17, 53.85) has a wordless held **vocal** note: A4 54.09-57.29, then C5
   57.73-58.83, B4 58.84-59.54, E5 60.66-63.48, over the ticking. The ticking is a free-running 0.135 s pulse (6 per beat), not locked to the
   grid.
6. **The riser is mid-build, not before the silence.** Bar 23-24: drums drop out (74.21), a sub drone swells and the high band climbs
   ~22 dB from 73.91 to the bar 24 downbeat (76.37), where drums return and "Thaylees" follows (77.38). The build then ends by fading into
   the near-silence, with no riser.
7. **The pre-chorus has no discrete sub booms.** Its "booms" are soft-attack bass notes entering on the bar lines (34.565, 37.74, 39.465).
   The real low **booms** are in the **verse** (21.38, 28.07, 31.34, on bars 7, 9, 10). The chorus "braam" is not a separate brass blast
   either: the chorus entry is a drum/orchestra hit at 40.98 (bar 13), after a cymbal swell from 40.13.
8. **The climax chant is two full "THROW DOWN / YOUR BLADE" shouts** (choir, 103.97 and 110.23), each split into two halves with a short
   gap, separated by a held soprano descant (106.18-110.2). Whisper hears the second as "throw down your blazer"; the vocal stem shows
   "blade".
9. **Lyrics as sung:** "Haylees" and "Thaylees" as expected; the lyric sheet's "River Hayls" is sung "Haylees". "warriors awed" sounds like
   "warriors odd/art" (the Suno prompt's own spelling is "odd"). "Sun burning on the bronze exchanging / turns and strikes" runs on
   without a break ("exchanging" into "turns"); Whisper hears "Your sun burned on the bronze exchange / In turns", so the line start
   (26.94) is soft. "eye of gods above" is sung, though Whisper hears "Eye of God to both". Everything else is sung as written, once each.
10. **Section lengths differ from PLAN.md section 8:** the intro is 14.9 s (not 8), the chorus starts at 41.0 (not 37), the break is
    53.8-69.8, the "silence" is 88.66-89.98, and the climax chant runs 103.2-113.1, followed by a 2.7 s harp-run outro and the 6 s final chord.
''')
w('## Sections\n')
w('| # | Section | Start | End | Start s | End s | Frames | Bars | What happens |\n|---|---|---|---|---|---|---|---|---|')
for i, s in enumerate(T['sections'], 1):
    bars = f"{s['bars'][0]}-{s['bars'][1]}" if s['bars'] else '-'
    w(f"| {i} | **{s['name']}** | {mmss(s['start'])} | {mmss(s['end'])} | {s['start']:.3f} | {s['end']:.3f} | {f24(s['start'])}-{f24(s['end'])} | {bars} | {s['description']} |")
w('\n## Tempo\n')
w('''There is a usable grid from the verse onward, but **no fixed BPM**: Suno drifts, so always cut to `beats[]` / `downbeats[]` in
timing.json, never to a constant tempo. Felt as a slow 4/4 at roughly 72-76 BPM (quarter notes; the prompt's "72 BPM half-time"):
about **72 BPM in the verse**, easing up to **~75 in chorus 1 and the break**, **73-74** around the riser, a push to **~76-79** in the second
half of the build, and **~76** through the final chorus and climax. A constant 74.4 BPM grid laid from bar 7 would be ~0.3 s off by the
silence. The grid is pinned by hand at 12 bar-line hits (bar numbers can't slip) and follows the onsets between them (median 10 ms to
the nearest onset peak on anchored beats).

Where the grid is **not meaningful**: 6.9-14.95 (drone, no pulse; beats there are a constant-tempo continuation); 0-6.9 is soft (a
harp pulse at ~70 BPM, from a beat tracker); 88.4-89.98 (near-silence, no grid; bar 28 is skipped in the numbering); after the final hit
(115.85-end, one chord ringing). In the break the ticks run free against the grid (drift up to ~0.17 beat), so cut to the ticks, not to
subdivisions. The music re-enters at 89.98, half a bar ahead of the bar 29 downbeat (90.571).
''')
w('| Bar | Downbeat s | BPM (this bar) | | Bar | Downbeat s | BPM |\n|---|---|---|---|---|---|---|')
tc = T['tempo']['per_bar']; half = (len(tc) + 1) // 2
for i in range(half):
    a = tc[i]; b = tc[i + half] if i + half < len(tc) else None
    w(f"| {a['bar']} | {a['t']:.3f} | {a['bpm']:.1f} | | " + (f"{b['bar']} | {b['t']:.3f} | {b['bpm']:.1f} |" if b else ' | | |'))
w('\n## Lyrics: line by line\n')
w('Word time = onset (for words starting with s/sh the start of the hiss; the voiced vowel attack is in timing.json as `vowel_onset`). '
  'Confidence: no mark = solid (about +-25 ms), `~` = medium (about +-50 ms), `?` = soft (+-100 ms or more; legato, no onset in the vocal '
  'stem). Syllable onsets of multi-syllable words are in brackets.\n')
w('| # | Section | Start | End | Frame | Line, words with onsets |\n|---|---|---|---|---|---|')
for l in T['lyrics']:
    parts = []
    for x in l['words']:
        mk = '' if x['confidence'] == 'solid' else ('~' if x['confidence'] == 'medium' else '?')
        sy = (' [' + ' '.join(f"{s['s']} {s['t']:.2f}" for s in x['syllables'][1:]) + ']') if x.get('syllables') else ''
        parts.append(f"{x['w'].upper() if l['kind'] == 'chant' else x['w']}{mk} {x['start']:.2f}{sy}")
    w(f"| {l['line']} | {l['section']}{' (choir chant)' if l['kind'] == 'chant' else ''} | {l['start']:.2f} | {l['end']:.2f} | {f24(l['start'])} | {' · '.join(parts)} |")
w('\n## Hits and events\n')
w('Strength 0-1 = how hard the event hits in the full mix (spectral-flux peak / 99.5th percentile over the song; drum hits use the drums '
  'stem). Offsets are from the nearest grid beat.\n')
w('| Event | s | Frame | Bar.beat | Strength | Notes |\n|---|---|---|---|---|---|')
for e in T['events']:
    if e['kind'] in ('drum_hit', 'tick', 'harp_note', 'harp_run_note'): continue
    st = '' if e.get('strength') is None else f"{e['strength']:.2f}"
    extra = f" (to {e['end']:.2f})" if e.get('end') else ''
    w(f"| {e['kind'].replace('_', ' ')} | {e['t']:.3f}{extra} | {e['frame24']} | {e['bar']}.{e['beat']} ({e['off_beat_ms']:+d} ms) | {st} | {e.get('note', '')} |")
for kind, title in (('drum_hit', 'Big drum hits (drums stem; strength in brackets)'), ('tick', 'Break ticks'), ('harp_note', 'Intro harp notes'),
                    ('harp_run_note', 'Outro harp run')):
    xs = EV.get(kind, [])
    w(f"\n**{title}** ({len(xs)}): " + ', '.join(f"{x['t']:.3f}" + (f" ({x['strength']:.2f})" if kind == 'drum_hit' else '') for x in xs))
cc = V['summary']['click_check']; wc = V['b_words']
from collections import Counter
CF = Counter(x['confidence'] for l in T['lyrics'] for x in l['words']); NW = sum(CF.values())
NOV = len(json.load(open(os.path.join(ROOT, 'tools/audio/overrides.json')))['words'])
w('\n## Verification\n')
w(f'''- **Click track** (`work/audio_check/click_check.wav`: 1.6 kHz downbeats, 1 kHz beats, a 3.2 kHz noisy click on every event; and
  `click_words.wav`, a 700 Hz tick on every word). Offset to the nearest onset-envelope peak within 70 ms:
  sharp events (n = {cc['events_sharp']['n']}): median {cc['events_sharp']['median_abs_ms']} ms, p90 {cc['events_sharp']['p90_abs_ms']} ms,
  worst {cc['events_sharp']['worst_abs_ms']} ms, all within one frame. The +15 ms median is systematic: event times are attacks (steepest
  rise), which come before the flux peak. Anchored beats (n = {cc['beats_anchored']['n']}): median {cc['beats_anchored']['median_abs_ms']} ms,
  p90 {cc['beats_anchored']['p90_abs_ms']} ms, worst {cc['beats_anchored']['worst_abs_ms']} ms (bar 34.2, an off-beat-heavy climax bar);
  {cc['beats_anchored']['within_1_frame'] * 100:.0f}% within one frame. Downbeats: median {cc['downbeats']['median_abs_ms']} ms, worst
  {cc['downbeats']['worst_abs_ms']} ms. Word onsets vs the vocal-stem onset envelope: median {cc['words']['median_abs_ms']} ms (the envelope
  peaks just after the consonant start), {cc['words']['no_peak_within_70ms']} of {cc['words']['n']} words have no peak within 70 ms (legato).
- **Two independent word aligners** (NeMo conformer-CTC and MMS wav2vec2 forced alignment, both on the RoFormer vocal stem; plus both on the
  Demucs stem; plus Whisper large-v3 word times). NeMo vs MMS: median |diff| {wc['nemo_vs_mms']['median_abs_ms']} ms (NeMo later by
  {wc['nemo_vs_mms']['median_signed_ms']} ms typically; 40 ms frames and peaky spikes), {wc['nemo_vs_mms']['n_over_60ms']} words differ by
  > 60 ms, {wc['nemo_vs_mms']['n_over_150ms']} by > 150 ms. Whisper's word starts run {abs(wc['fused_vs_whisper']['median_signed_ms']):.0f} ms early
  in the median (they are usually the previous word's end), so it was used as a sanity check, not a timing source. Every word with a
  > 60 ms disagreement is listed in `analysis/verification.json` (`b_words.disagreements`, {len(wc['disagreements'])} rows) with all
  estimates, which ones the final time agrees with, the distance to the nearest vocal-stem onset and how it was resolved. The 19 > 150 ms
  cases were checked on the per-line plots (`work/audio_check/lines/`, `tools/audio/plot_lines.py`): NeMo jumped to the wrong syllable in
  lines 6, 9 and 17 (MMS on both stems agreed with the onset), and {NOV} word fields were set by hand after inspection (`tools/audio/overrides.json`, each with its reason).
- **Sample level** (raw WAV): the re-entry is a step from -37 to -26/-20 dBFS (1 ms peaks) between samples at 89.980 and 89.981, so
  89.982 ±1 ms. The final hit's broadband transient starts at 115.841-115.847 (a jump of ~6 dB over the swell; ±5 ms); its 30-150 Hz boom
  builds from ~115.80 to 115.87. Band-out (88.655) is a fade, so it is defined by a threshold (instrumental 20 dB down) and is good to
  about ±50 ms. The file ends at sample 5 848 320 mid-waveform. There is no digital silence anywhere (longest zero run 0.5 ms, at the start).
''')
w('## Confidence\n')
w(f'''**Solid (within a frame):** every downbeat from bar 7 to bar 37 that carries a hit (the 12 bar anchors were measured from onsets and
the grid fits them within 11 ms); the verse booms, chorus entry, break hit, drums-in, riser end, build hit, final-chorus downbeat; the
re-entry after the silence (89.982, sample-level); the "spark" plosive clicks (89.131, 89.584); the final hit (115.847); the end of the
file; every drum hit, tick and harp note (detected transients, worst 40 ms to the envelope peak); and {CF['solid']} of {NW} words (aligners agree and
the time sits on a vocal onset).

**Soft, and why:**
- *Beats between hits* in sustained passages (pre-chorus, parts of the break and build) are interpolated, not heard: 37 of 47
  interpolated beats have no onset within 70 ms. They are musically right (bar count is fixed) but may be ±40 ms off what a listener
  would tap.
- *The intro grid*: 0-6.9 comes from a beat tracker on the harp (±30 ms); 6.9-14.95 has no pulse at all.
- *Section edges that are fades*: drone-in (7.13), silence start (88.655), low end out (114.57), bass decay (119.45) and riser start (73.91,
  the minimum of a slow climb, ±0.2 s) are threshold crossings, not attacks.
- *The pre-chorus "sub booms"* are soft-attack bass notes (±60 ms); the "braam" is a drum/orchestra hit chosen as the chorus entry because no
  separate brass attack exists.
- *Held-note boundaries* (pyin pitch changes on the vocal stem): ±50 ms; the descant end (~110.2) is masked by the chant.
- *Words, medium ({CF['medium']}) and soft ({CF['soft']})*: legato words with no consonant onset ("eye of a god": "of" 39.31 is a guess between the two
  aligners; "ones you love" in both choruses; "to" 93.34; "would" 81.68; "warriors" 35.93; "River", "year", "of" in line 1; "above" 46.73),
  the whispered "a" (88.70) inside the silence, and fricative starts, where the hiss onset is detected from the high band (the vowel time is
  given too). The run-on "exchanging / turns" and the line start "Sun" (26.94) are soft, as is the start of "Thaylees" (77.38; MMS on the
  Demucs stem disagreed by 240 ms).
- *Syllable onsets* inside words come from MMS character spans snapped to a vocal onset; in legato melismas (e.g. "lo-ove", "a-bove")
  treat them as ±80 ms.
- *The chant* is a choir; its word onsets are sharp (solid), but which voices sing which word is not separable.
''')
w('## Method (short)\n')
w('''Stems: BS-RoFormer ep_317 vocals (instrumental = song - vocals, null-exact) and htdemucs_ft 4 stems, on the GPU. Envelopes: 5 ms
spectral-flux onsets and RMS per stem, band flux, BS.1770 loudness at 10 Hz. Grid: bar anchors set by inspection at audible bar-line hits,
then an onset-anchored smoothing spline (an onset-only tracker slipped by an 8th note in the break and under the riser; tried and
rejected). Words: NeMo conformer-CTC and MMS-FA forced alignment, global then per line, on two vocal stems; median, snapped to vocal-stem
onsets; split estimates resolved on the onset envelope; sibilant onsets from the high band; a few manual overrides. Whisper large-v3
(local) for the transcript and as a check. Events: attacks (steepest rise of the right band and stem), sample-level onsets on the raw WAV
for the hard edges. No cloud ASR was needed.
''')
open(os.path.join(ROOT, 'docs/AUDIO_MAP.md'), 'w').write('\n'.join(o) + '\n')
print('wrote docs/AUDIO_MAP.md')
