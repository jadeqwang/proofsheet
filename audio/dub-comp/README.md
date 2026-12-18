# audio/dub-comp : compare human-dub vocal takes line by line, pick the best, comp them

Written 2026-12-15 for Proof (first run: `/home/jade/Documents/proof/work/dub/`). **Status: ready** (song-agnostic; everything
per-song is in one config JSON). Not copied from an older project.

Use it when a song sung by a Suno voice is being re-sung ("human-dubbed") and there are several takes, each better in some
places. It answers: which take covers which line, how accurate is each attempt (lyrics, pitch, timing, breaks, held notes),
which take to use per line, which lines need a retake; and it renders audition clips and a comped vocal.

**What it does not do:** judge expressiveness, tone or feel. The numbers are accuracy against the reference lead. A listening
pass (model or human) decides the rest; the clips and `clips/index.json` are made for that.

## Needs
- Toolkit venv (`/home/jade/Documents/video-toolkit/.venv/bin/python`): torch + CUDA, torchaudio (MMS_FA), faster-whisper
  (large-v3 from the HF cache), librosa, soundfile, pyloudnorm, scipy, matplotlib, **torchcrepe** (added 2026-12-15 with
  `uv pip install --python .venv/bin/python torchcrepe`; without it `f0` falls back to pYIN, which makes sub-harmonic errors on
  processed stems).
- `ffmpeg` on PATH (with libmp3lame).
- GPU use is light (whisper large-v3, MMS_FA, crepe; a few GB for about a minute each).
- Reference lead stem and instrumental from **Suno** stems. No local stem separation.

## Config (one JSON per song; paths are relative to the config file)
```json
{
 "song": "Proof",
 "work": ".",                              // analysis/, takes/, clips/, comp/, report.* go here
 "duration": 268.4,
 "reference_lead": "../../inputs/karaoke/Proof_lead_v6.wav",       // lead-vocal-only stem = the reference voice
 "instrumental": "../../inputs/karaoke/Proof_instrumental_full.wav", // optional: audition mixes, comp mix, bleed test
 "lyrics": ".../lyrics_v6_timed.json",     // {"lines":[{"section","text","start","end","words":[{"w","s","e"}],"whisper"?}]} on the song timeline
 "takes": [ {"id": "T10", "src": "takes_src/011cb602-Track10_VoiceAudio.m4a", "label": "..."} ],
 "line_overrides": [
  {"match": "Paper boats along the gutter", "source": "suno", "note": "has effects"},   // whole line stays the reference voice
  {"match": "Racing down to meet", "split": [                                              // sub-line units by word range [from, to)
     {"words": [0, 3], "source": "suno"},
     {"words": [3, 8], "source": "dub", "opts": {"allow_longer_sustain": true, "must_end_before": 95.97, "focus": "held 'rain'"}}]},
  {"match": "Every drop", "split": [{"words": [0, 6]}, {"words": [6, 8], "flag": "possibly keep Suno - ask"}]}
 ],
 "extra_units": [                          // non-lyric units (vocalises, ad-libs): no words, pitch-based scoring only
  {"id": "V1a", "section": "Post-Chorus", "text": "oh (vocalise)", "start": 115.0, "end": 118.9, "opts": {"fallback": "reference"}}
 ],
 "thresholds": {},                         // optional overrides of score.TH
 "comp": {"crossfade_ms": 20, "crossfade_overlap_ms": 60, "gap_trim_s": 2.0, "pre_roll_s": 0.45, "post_roll_s": 0.35, "max_ring_s": 1.2,
          "joins": {"L11a>L11b": {"mode": "overlap"}}},   // join settings copied into decisions_provisional.json
 "report_comp": "comp_v2",                 // which comp's join table the report shows (default comp_provisional)
 "f0_range": [70, 900], "f0_periodicity": 0.3
}
```
- **Units.** Every timed lyric line is one scoring unit `Lnn`; a `split` makes sub-line units `Lnna`, `Lnnb`, ... each with its
  own source/flag/opts. `"line": 11` can be used instead of `"match"`.
- **`source: "suno"` (= `"reference"`)**: the unit keeps the reference voice. It is never picked from takes, never on the
  retake list, and `comp` copies the reference lead stem for it. Takes that happen to sing it are still listed.
- **`flag`**: free text shown in the report ("ask Jade"); the unit is scored and picked normally.
- **`opts.focus`** puts the unit in the report's "Focus units" table (first-word onset, held final word: length, end time,
  pitch spread/drift/jitter, with the reference row). `allow_longer_sustain` stops "held long" notes; `must_end_before`
  (song s) flags a final word that runs past it.
- **`opts.pick: "<take id>"`** fixes the provisional pick for a unit (a ruling); it is still scored and listed.
- **`opts.fallback: "reference"`**: if no take reaches verdict `good` (not merely usable), the provisional pick is the
  reference stem and the unit is not put on the retake list; the report says which way it went and why.
- **Non-lyric units (`extra_units`)** have no words: `locate` gives a take an attempt wherever its pass has voice in the
  unit's span, there is no lyric check and no forced alignment (timing is only the coarse envelope lag), pitch is compared at
  the constant offset. Their ids are used as given; they sort into the unit list by start time. Opts on a split line can
  also be set once on the override (`"opts"` next to `"split"`) and are inherited by its parts.
- The timed lyrics are reused as they are; check them against the reference stem first (the `align` step prints how far the
  aligner's onsets on the reference are from the lyric file's).

## Run
```
PY=/home/jade/Documents/video-toolkit/.venv/bin/python
DC=/home/jade/Documents/video-toolkit/audio/dub-comp/dubcomp.py
$PY $DC <config.json> all            # everything, in order; safe to rerun (converted takes, ASR and f0 are cached per take)
$PY $DC <config.json> <step>         # one step
```
| step | does | writes (under `work`) |
|---|---|---|
| `prep` | each take -> 48 kHz mono 24-bit wav; level (LUFS, peak), clipped runs, noise floor, L/R check. Skips takes already converted. | `takes/<id>.wav`, `analysis/prep.json` |
| `asr` | faster-whisper large-v3 word timestamps for every take and the reference, **no lyric prompt** (independent of the sheet). Cached per take. | `analysis/asr/<id>.json` |
| `locate` | ASR words -> lyric words with a continuity chain DP (repeated choruses are told apart by neighbours; a jump back = restart = new attempt). One song-time offset per continuous pass (`song = take + offset`), refined by onset-envelope cross-correlation with the reference lead. Bleed test: silent gaps of the take vs the instrumental (if >= 3 gaps agree within 4 ms the bleed lag sets the offset). Lists voiced stretches no lyric line claims. | `analysis/locate.json` |
| `f0` | torchcrepe (full, Viterbi) f0 at 10 ms + level envelopes, gated by periodicity and level. Cached per take. | `analysis/f0/<id>.npz` |
| `align` | MMS_FA forced alignment of each unit's words on the reference and on every attempt (same aligner both sides, so its biases cancel). | `analysis/align.json` |
| `score` | per (unit, take, attempt): lyrics, timing, pitch, breaks, sustain, quality (raw sub-metrics) + composite + verdict; reference-vs-itself baseline; reference-effect heuristics per unit. | `analysis/scores.json` |
| `report` | coverage matrix, per-unit tables, provisional pick per unit, retake list in recording chunks, second-tier list, focus units, kept-as-reference and flagged units, join table (when a provisional comp exists), reliability notes. | `report.md`, `report.json`, `decisions_provisional.json` |
| `clips` | (rewrites only clips whose audio changed; never deletes) per (unit, take, attempt) and per (section, take): solo voice and voice over the instrumental, on the song timeline, level-matched to the reference; plus reference clips. wav + mp3. | `clips/units/<unit>/...`, `clips/sections/<section>/...`, `clips/mp3/...`, `clips/index.json` |
| `comp [--decisions f.json] [--out name]` | comped vocal + mix from a decisions file (default: the provisional picks). | `comp/<name>_vocal.wav`, `_mix.wav`, `.mp3`, `_joins.json` |
| `plots [--lines 11,12]` | f0 overlays (reference vs each attempt) for eyeballing the pitch/timing numbers. | `plots/<unit>.png` |

`all` = prep, asr, locate, f0, align, score, report, clips, comp, report (the second report adds the join table).

### Repeated sections (choruses) and file continuity (fixed 2026-12-15)
A recording file is one continuous timeline. `locate` therefore keeps one offset for all stretches of a file unless they
disagree by more than 0.5 s (a restart). A stretch whose words occur more than once in the song is placed, in this order,
by: a config hint (`takes[].section_hint: "Chorus 2"` or `takes[].offset_hint: 203.2`), agreement with the file's
unique-text stretches (within 0.5 s), backing bleed against the instrumental at each candidate offset (needs a clear win),
bleed plus timing match to the lead together ("probable, medium confidence"), else the first occurrence, flagged
**AMBIGUOUS**. The report lists every such stretch with its candidates and what decided it. (Before the fix a chorus-only
stretch could land on the other chorus even though the same file's bridge fixed the offset.)

### Adding a take later
Copy the file next to the others, add **one line** to `"takes"` in the config, run `all` again. Only the new take is
converted, transcribed and pitch-tracked; locate/align/score/report/clips/comp are recomputed for all takes (about a minute).
Changing `line_overrides` needs `locate align score report clips comp report` (or just `all`).

### Choosing takes and comping
`report` writes `decisions_provisional.json`. Copy it to `decisions.json`, edit, then
`$PY $DC config.json comp --decisions decisions.json --out comp_v1`:
```json
{"units": {"L02": {"take": "T11v1", "attempt": 1, "nudge_ms": 0, "gain_db": 0},
           "L09": {"source": "reference"},
           "L21b": {"source": "none"}}}
```
Optional per-join settings go next to `"units"`:
`"joins": {"L10>L11a": {"mode": "overlap" | "crossfade", "in_start": 90.90, "out_end": 91.08, "crossfade_ms": 40}}`
(key = `<from unit>><to unit>`; `in_start`/`out_end` in song seconds override the automatic overlap edges).

`nudge_ms` > 0 moves that unit later; `gain_db` is on top of the automatic per-take gain. Units missing from the file are
silent, except units the config marks `source: suno`, which default to the reference.

How the comp is built: each take sits at its located offset and gets one gain that matches its sung level to the reference
lead. Neighbouring units from the same source play through uncut. Where the source changes, the join goes to the point in
the gap where both voices are quietest (20 ms raised-cosine crossfade; 60 ms when a voice is still sounding). In
instrumental gaps longer than `gap_trim_s` the voice is faded out and back in, so breaths and unscored ad-libs in long gaps
are dropped. 
**Join mode `overlap`** (two voices instead of a handoff): the outgoing voice is not cut; it rings to the natural end of its
note (level 30 dB under its loud level for 60 ms, 80 ms fade, at most `max_ring_s` past the unit). The incoming voice starts
from its own onset: a take starts in the silence before its first word (breath included); a reference that runs legato from
its previous word starts at the word boundary (periodicity minimum near the aligner's first-word onset, 25 ms fade), so the
stem's own previous word is excluded. Doubling guards: an outgoing reference is cut just before the incoming unit (the stem
sings on there); an outgoing take that also sings the incoming unit is capped the same way. It is the default where a take
and the reference meet with both voices mid-note, and can be forced or disabled per join. `_joins.json` reports `in_start`,
`out_end` and `overlap_s` for each such join.

If the sum would clip, the whole vocal is scaled down (reported as `global_trim_db`). `_joins.json` lists every
join with levels at the join, silent-gap length, level jump, long-term tone difference of the two sources and a plain read
("clean", "ok", "audible overlap", "legato handoff").

## What the numbers mean and how far to trust them
(The same notes, with the song's actual baseline counts, are at the end of every `report.md`.)
- **Offsets/coverage: high.** Checked two ways (envelopes vs lead; bleed vs instrumental).
- **Lyrics: medium.** Whisper mishears sung words; words it also gets wrong on the reference are discounted, and a word
  "wrong" in every take is shown as a listen-note. Whisper also smooths over small slips.
- **Pitch: medium-high on sung lines.** crepe f0 both sides, word-anchored warp or constant offset (whichever fits better),
  ±30 ms slack, octave-displaced frames folded and reported. Good takes: 65-85 % of frames within 50 cents; ±5 points is
  noise. A constant transposition per take is detected and removed (reported in semitones). Units flagged `whisper` or with
  an almost unvoiced reference get pitch "n/a"; mostly unstable reference pitch gives "low" confidence.
- **Timing: medium.** Forced-aligner word onsets; under ~50 ms mean abs is noise; long held words can fool the aligner
  (cells marked `?` when the envelope disagrees by > 100 ms).
- **Breaks: low.** Blips (jump-and-return) and voicing dropouts are pointers for listening, not verdicts; the tracker's
  smoothing can hide short flips.
- **Sustain: medium for clean final words, low otherwise** (wet reference; consonant clusters).
- **Quality: high for level/clipping/noise; plosive count is an unverified heuristic.**
- **Composite/verdict:** sorting aid only (lyrics 25, pitch 35, timing 20, breaks 20). `weak` = a hard problem is listed.
- **Reference-effect flags** (`reference_fx` in scores.json): stereo width of the lead stem (doubling/widening), tail after
  the line, voicing (whisper). Heuristics to prompt a decision, not detections of a specific effect.

## Files
| file | what |
|---|---|
| `dubcomp.py` | CLI |
| `common.py` | config loader (units, overrides, sections), audio helpers |
| `prep.py` | `prep`, `asr` |
| `locate.py` | `locate` (chain DP, offsets, bleed test) |
| `pitch.py` | `f0` |
| `falign.py` | `align` (MMS_FA) |
| `score.py` | `score`, `plots`, thresholds (`TH`), reference-effect heuristics |
| `levels.py` | per-take gain vs the reference lead |
| `clips.py` | `clips` |
| `comp.py` | `comp` |
| `report.py` | `report` (picks, retake list) |

## Known limits / next steps
- Sung against a click-less backing with one constant offset per file is the tested case. Restarts inside a file are handled
  by the chain (a jump back opens a new stretch/attempt) but were not exercised by Proof's takes: none had a restart.
- Picks prefer staying on the previous unit's take when scores are near-tied (3 points; 6 when the lines join without a
  gap). There is no global optimisation of the number of joins.
- Joins between lines that are sung legato have no silent point; the report says so ("legato handoff").
- Takes are treated as mono.

## Listening pass (Astra via Codex) and final picks
The numbers above only sort takes; they do not hear diction, cracks, charm or flow. After `all`:
1. Copy `listen/prompt_template.txt` to `<work>/astra/prompt_listen1.txt`; replace `<WORK>`, the song's rules (Suno-kept units,
   lines the singer has ruled on) and the section priority order. One job per prompt.
2. `tmux new-session -d -s dub-astra "listen/run_listen.sh <work>; bash"`. Astra reads the mp3 clips itself (no attach flag
   needed) and saves `astra/listen.json` + `listen.md` after every section (usage windows can be short). Finished when
   `astra/astra.log` shows `ASTRA_LISTEN_EXIT1`. Follow-ups (e.g. "listen to comp_v3") resume the same session: `run_listen.sh <work> 2`.
   Do not rewrite clips while it runs.
3. `listen/apply_listen.py decisions.json astra/listen.json decisions_vN.json --keep <units the singer fixed>`, render with `comp`,
   then remove take-to-take legato handoffs from the join list by giving both units to one take.
4. Anything the listener reports as a dropout/gap: check the raw take's envelope before blaming the tool or the recorder.

Lessons from the first song (Proof, 2026-12-15):
- Numeric "usable" was too pessimistic and missed the real problems: Astra graded most lines keeper and found the 3 real retakes by
  diction ("Hug durations" garbled in every take) and a held vowel cut short ("feel"). Whisper mis-hearing the same word in every
  take was the one numeric signal that pointed at a true diction problem: surface those first.
- Similarity to the Suno voice is a proxy only: the singer's octave-up chorus pickup and longer held notes were judged better.
- Ask the singer early which lines stay Suno (whispers, effected asides, lines with no room to breathe) and whether mid-note
  Suno<->singer joins should overlap as two voices (join mode `overlap`) rather than crossfade.
- Send the singer the retake list while they are still at the mic; a rough numeric list in ~20 min, the by-ear list right after.
- A resumed Codex session does not inherit `-s workspace-write`: run_listen.sh passes `-c sandbox_mode=workspace-write` on resume. If the listener still cannot write, its full answer is in `astra/lastN.md`.

## Level automation (decisions `"automation"`)

By-ear level rides live in the decisions file next to `units` and `joins`, on the song timeline. `comp` applies them
to the comped vocal; `dubcomp.py <config> auto --decisions <file>` resolves and prints the table without rendering.

```json
"automation": [
  {"t0": 92.0, "t1": 92.2, "db": -6},
  {"unit": "L41", "words": "Keep", "db": 4},
  {"unit": "L16", "words": "Resting", "part": [0, 0.5], "db": 3},
  {"unit": "V1b", "db": 2},
  {"breath": {"after": ["L11a", "culture,"], "before": ["L11b", "that's"]}, "db": -6}
]
```

- **Explicit range**: `t0`, `t1`, `db`.
- **Unit + words**: timed from the forced alignment (`analysis/align.json`) of the take actually picked for that unit,
  plus its offset and nudge (reference alignment for Suno units). So a row keeps pointing at the same word when the
  pick changes. `part: [a, b]` takes a fraction of the word span (a syllable). No `words` = the whole unit.
- **Breath**: the inhale between two words (`[unit, word]`; word `null` = the unit's last / first word): the longest
  unvoiced run that is 8 dB over the noise floor in that gap, in the incoming unit's source. Reports
  `breath_peak_db_re_loud` so a breath that is already quiet in a new take can be left alone. Skipped (and said so)
  when no such segment is found.
- Options: `target` `comp` (default, everything) | `take` | `reference` (only those layers; matters where two voices
  overlap, e.g. lifting a Suno word under her ringing note), `ramp_ms` (default 40, raised cosine centred on each
  edge), `snap: false`, `note`, `skip: true`.
- Word edges move up to 60 ms to the nearest level minimum of the source so ramps sit in quiet moments.
- Each resolved row gets `rel_db`: level of that range relative to the unit's sung level in the picked take. Use it to
  re-check by-ear rows after a pick changes (a row written for a quiet word is moot if the new take sings it at line level).
- Peaks: the global trim stays the one the comp needs without automation, so overall loudness does not move; anything
  the boosts push over is caught by a short look-ahead peak limiter (reported as `peak_limiter` in `_joins.json`,
  with the resolved rows under `automation`).
- Limits: word times come from forced alignment, which slips on long held words; check `t0`/`t1` of rows on those.
  Automation is plain gain: it does not change tone, and boosting a quiet word also boosts its room noise.

## Reusing a take at a repeated section, and splicing inside a unit

Unit decisions can do two more things (both also work together):

```json
"L37": {"take": "S2", "from_unit": "L12"}
"L37": {"parts": [{"take": "S2", "from_unit": "L12", "words": "Calling out the"},
                  {"take": "R5", "words": "street by name"}]}
```

- **`from_unit`**: use the take's attempt at another unit with the same text (a chorus sung once, used twice). The
  shift is the difference of the two units' line starts, refined by cross-correlating the take's level envelope with
  the reference lead at the target (10 ms grid, +-0.3 s). `comp` prints, and `_joins.json` `borrowed` records, the
  line-start difference, the envelope result and the per-word onset differences (reference alignment at the target
  minus the take's words); when they disagree by more than ~30 ms, listen and pin it with `"shift_s": 108.75`.
  The two occurrences of a "repeated" line are rarely sung with identical timing in the reference, so a later word
  can sit tens of ms off even when the first is exact.
- **`parts`**: several sources inside one unit, each with the `words` it sings (in order, together covering the
  unit). Part boundaries come from the reference alignment of the target unit; the join is found like any other join
  (envelope minimum between the two words) and is addressed as `"L37/1>L37/2"` in `joins`.
- `joins` entries accept `"t"` (join time, song seconds) and `"crossfade_ms"` for crossfade joins, next to the
  overlap options, for by-ear joins.
- Automation word lookups (`unit` + `words`, `breath`) resolve per word against the source that actually sings it,
  including borrowed attempts and parts.
- `"trim_db"` in the decisions file (or config `comp.trim_db`) fixes the overall vocal trim. Without it the trim is
  whatever the loudest peak needs, so swapping one loud take can shift the whole vocal against the backing between
  versions; pin it to keep versions comparable (remaining overs go to the peak limiter).

## Keeping a stretch of the reference stem (`extra_regions`)

Delay throws, echoes and ad libs that live in the reference lead stem but belong to no lyric unit:

```json
"extra_regions": [{"id": "E22", "t0": 144.94, "t1": 154.03, "fade_in_ms": 50, "fade_out_ms": 40, "gain_db": 0, "note": "..."}]
```

The stem is added on top of the comp for that range at its original time and level (the pinned `trim_db` applies).
It is never pitch-corrected; automation with target `comp` or `reference` applies to it. Start it after the
reference's own sung word so the word is not doubled. It lives in the decisions file, not the config, so no unit
indices change and nothing has to be re-scored. Check first whether the instrumental already carries the effect.

## Keepers table (`report --decisions <file>`)

`dubcomp.py <config> report --decisions decisions_v7.json` writes `keepers.md` / `keepers.json` (and leaves
`report.md` alone): one row per unit in song order with the picked source (take id and original file name, or Suno),
composite and sub-scores, the listener's grade and one-line note, and any higher-scoring unpicked take; then the same
rows weakest first. Borrowed and spliced units get one row per part; a part's scores are those of the whole attempt
it comes from (marked "sung as L12" when borrowed). Listener grades come from config `listener_json` (list, oldest
first; each `{"units": {uid: {"pick", "grade", "confidence", "ranking": [{"take", "note"}]}}}`); the newest round
that ranks the picked take wins, and a grade is only shown when that round picked this take.

## Light pitch correction (`tune`)

```json
"tune": {"strength": 0.5, "max_cents": 80, "units": "all", "skip": ["L06"], "per_unit": {"L12": {"strength": 0.3}, "L20": false}}
```

Applied in `comp` to the dry take audio of each region before fades, automation and mixing. Reference units and
`extra_regions` are never touched. Other knobs (defaults): `dead_cents` 15, `min_note_ms` 120, `transition_ms` 80,
`ref_window_cents` 150, `scale_window_cents` 60, `max_glide_cents` 150.

**Engine: Praat TD-PSOLA through `praat-parselmouth`** (Manipulation, replace pitch tier, overlap-add resynthesis).
Chosen because for a dry solo voice and shifts under a semitone it moves the pitch and leaves formants, level and
timing alone: on a test line a 40-cent shift came out at 37 cents with band levels within 0.3 dB above 250 Hz and
identical length. Alternatives looked at: WORLD (`pyworld`) reached the same shift but, being a full vocoder, changed
the spectrum by about 2 dB and the level by 25% even at zero shift; Rubber Band and auto-tune plugins via
`pedalboard` were not installed and were not pursued. We do not write a pitch shifter; `tune.py` only makes the
target curve:

- Notes are segmented from the take's own f0. Per note, the target is the reference lead's note at that song time
  (octave-folded: an intended octave is never "corrected") when hers is within 150 cents of it. If she is over
  60 cents from the reference note but much nearer a scale tone, she is on a different note or early/late, and the
  nearest tone of the song's scale (diatonic set and tuning offset estimated from the reference lead) is the target
  instead; the scale is also the fallback where the reference is unvoiced. No clear target within 60 cents: left alone.
- Shift = -strength x the note's median error, capped at `max_cents`; constant over the note and smoothed over
  `transition_ms`, so vibrato, scoops and drift inside a note stay. Left alone: notes within `dead_cents`, shorter
  than `min_note_ms`, or gliding more than `max_glide_cents` (half-spoken delivery). For wry spoken lines use `skip`.
- PSOLA re-places the glottal pulses, so its output is envelope-aligned but not phase-identical to the take. The
  resynthesis is therefore used for whole sung stretches that contain a shifted note and switched in and out only in
  the gaps between stretches; stretches with no shift keep the original samples. A stretch where Praat's pitch
  disagrees with the tracker by over 300 cents (octave error) is left untuned and counted.
- Verification is in `<name>_joins.json` under `tune`: per unit, median error and % within 50 cents before and after
  (frame by frame against the reference at the same song time, octave-folded, no time warp, so the absolute numbers
  are harsher than the `score` pitch numbers; read them as before/after), notes shifted, and artifact checks
  (same length, envelope lag, level change, band-level change 200 Hz-16 kHz, click ratio); per note, the intended
  and the achieved shift (re-tracked on the result).
- `dubcomp.py <config> ab --a comp_v7 --b comp_v7_tune60` writes A-then-B excerpts (vocal solo and mix) of the three
  most-corrected units to `comp/tune_ab/`.
- Limits: the numbers cannot hear a "tuned" sound; shifts over about 60 cents and notes where her timing differs from
  the reference are the ones to check by ear.

## Level envelope matched to the reference (`level_match`)

```json
"level_match": {"strength": 0.5, "max_db": 6, "smooth_ms": 150, "units": "all", "skip": [], "trim_automation": true}
```

A reference-guided gain ride on the take layers of the comp, so the vocal's loudness contour follows the reference
lead's. Order in `comp`: `tune` -> `level_match` -> `automation` rides. Reference units and `extra_regions` are not
touched. Other knobs: `line_weight` (1.0), `shape_strength` (0.5), `min_shape_ms` (500).

- **Word by word, like with like.** For each word the level is the 200 Hz-6 kHz band RMS (50 ms frames) over the
  voiced frames of that word: her aligned word in the picked source (parts and borrowed attempts resolve per word),
  and the reference's own aligned word. Her words need not be in time with the reference's.
- **Contour, not level.** Each word is taken relative to its line's mean, and each line relative to the mean of all
  matched lines, on both sides. Gain = strength x clip(word difference + line_weight x line difference, +-max_db).
  The energy-weighted mean gain is removed so overall loudness stays put; the stem's reverb and compression never
  enter as an absolute level.
- **Curve.** Interpolated between word centres, smoothed over `smooth_ms`. In held words longer than `min_shape_ms`
  the reference's swell/decay is followed after time-normalising the word, at `shape_strength`, with no net change
  of the word's level.
- **No noise boosts.** Boosts apply only inside her aligned words; breaths, gaps and the noise floor stay at unity.
  Cuts hold across gaps.
- **Rides.** With `trim_automation` (default) each word ride is compared with what level_match already did there:
  same direction and at least as large -> dropped; partly covered -> reduced to the remainder (0.5 dB steps);
  opposite direction -> kept and flagged. Breath rides and reference-layer rides are kept. The table is printed and
  stored in `<name>_joins.json` under `level_match.automation_trim` (the untrimmed list is kept alongside); the
  decisions file itself is not edited.
- **Report** (`level_match` in the joins JSON): per word her and the reference's relative level and the applied gain,
  words that hit the cap, and per unit the correlation and RMS difference of the two word contours before and after.
- **Limits.** It makes her dynamics more like the reference's, including where she chose otherwise (a hush, a
  deliberately soft ending): check the largest moves by ear and use `skip` or a lower strength. Word levels depend on
  the forced alignment; the non-lyric vocalises count as one word each.

## Whispered units, region starts, and switching extras off

- **Whispered units** (`whisper: true` in the timed lyrics, e.g. spoken intros): scored on lyrics, timing and level
  only (no pitch), never tuned, and left out of `level_match`. To record one that was kept from the reference, drop
  its `"source": "suno"` line override in the config, add the take, run `all`, and pick it in the decisions file;
  remove any `extra_regions` that carried the reference's tail for it.
- **Unit decision `pre_roll_s` / `fade_in_ms`**: where a region starts with a fade-in (after a gap), these replace
  the default 0.45 s pre-roll and 80 ms fade for that unit, e.g. `"L08": {"take": "W5", "pre_roll_s": 0.21,
  "fade_in_ms": 60}` to drop a rustle before the first consonant.
- **`extra_regions[].enabled`**: `false` switches a kept stretch off without deleting it. To let a reference unit's
  effect tail ring out, start the extra where the unit's own region begins its fade-out (region end minus 0.25 s)
  with `fade_in_ms: 250`: the two fades sum to unity, so the stem plays through unbroken.
- **Locator: one file = one timeline.** A stretch whose own cross-correlation offset differs from the file's main
  pass by 0.5-2 s while the lyric still runs forward across it is treated as an alignment error and snapped to the
  main pass (`snapped_from`, `snap_note` in `locate.json`). A real restart repeats or goes back in the lyric, or is
  further off, and stays a separate pass.

## Space: stereo returns on the dry lead (`space`)

```json
"space": {"default":  {"decay_s": 0.65, "predelay_ms": 31, "return_db": -20, "hp_hz": 220, "lp_hz": 6250},
          "per_unit": {"L12": {"decay_s": 1.25, "return_db": -17}, "L44": {"return_db": -28}, "L20": false,
                       "L01": {"enabled": false, "decay_s": 1.2, "return_db": -14, "hp_hz": 600, "lp_hz": 5000,
                               "delay": {"time_s": 0.30, "feedback": 0.55, "return_db": -7}}},
          "send_automation": [{"unit": "L28", "words": "street by name", "db": -6}],
          "cut_before": ["L36", "L41"], "loudness_match": true}
```

- The dry lead stays mono-centre and untouched; `space` adds stereo effect returns made from the take (dub) layers
  only. Reference units and `extra_regions` are never sent. Vocal and mix outputs are stereo.
- Engine: Spotify `pedalboard` (Reverb = Freeverb, Delay, HighpassFilter, LowpassFilter). `space.py` only does
  routing, calibration and send automation.
- One bus per distinct setting. A unit's audio goes to its own bus (60 ms ramps at unit boundaries); a tail rings
  over what follows unless the next unit is listed in `cut_before` (all returns fade out over 0.35 s just before it).
  `per_unit` overrides the default per unit (`false` = no send). `send_automation` takes the same entry forms as
  `automation` (unit + words, time range) and scales the send.
- `decay_s` is RT60. Freeverb has `room_size`, not seconds, so `room_size` is found by bisection on the measured
  RT60 (T30) of its impulse response at `damping` (default 0.3): 0.65 s -> room_size 0.148, 1.25 s -> 0.564
  (range about 0.55 s at 0 to 1.75 s at 0.7). The measured value is stored in `<name>_joins.json` under `space`.
- `return_db` is the return's level relative to the dry lead for steady in-band sound, calibrated from the bus
  impulse response (reverb + filters). It is a level, not a wet percentage. The level actually measured over the
  song is reported per bus. Per-unit differences of `return_db` on one bus act on the send.
- `loudness_match` (default on): the vocal with returns is scaled to the dry vocal's integrated loudness, so a dry
  and a "room" render compare at equal loudness. Mono fold-down loudness and the returns' L/R correlation are reported.
- More per-unit keys: `"mono": true` (bus summed to the centre), `"tail_s"` (return faded out that long after
  the unit ends), `"decay_s": null` (no reverb, delay only). A delay's `return_db` is the level of its first repeat
  relative to the direct sound; each next repeat is `feedback` times the last.
- A per-unit entry may add a `delay` (filtered feedback delay return, own `return_db`) in parallel with the reverb:
  that is the whisper effect prepared for the intro lines. Whispered units get no send unless they have their own
  entry without `"enabled": false`.

## level_match: per unit, and line-only mode

- `"per_unit": {"L03": {"strength": 0.25}, "L20": false}` sets the strength for a unit or bypasses it (same as
  `skip`). On a bypassed line the gain curve is pinned to 0 dB, so neighbours' gains do not leak in, and the hand
  rides for that line are applied untrimmed.
- `"mode": "line"`: only the line term is used. Each line's overall level follows the reference's line-to-line
  contour; her dynamics inside the line are left alone. Set `"trim_automation": false` with it to keep hand rides
  as within-line fixes (they then add to the line move).

## Pinning a take's offset (`takes[].offset`)

For takes where the automatic envelope match is unreliable (whispered or very short files), `"offset": 3.14` on the
take pins song = take + offset for every stretch of the file; the automatic estimate is kept in `offset_source` for
reference. Work it out from her onsets against the reference's (voice runs in the envelope), and note how in the config.

## Echoes made from the singer's own word (`echoes`)

A delay throw built from a word already in the comp, instead of keeping the reference's echoes with `extra_regions`:

```json
"echoes": [{"id": "E22own", "unit": "L22", "word": "match?", "times": [144.98, 145.752], "end_s": 154.0,
            "max_len_s": 0.55, "shorten": "cut_middle", "tail": {"db": -6, "max_s": 0.22}, "hp_hz": 350, "lp_hz": 3600,
            "levels": {"first_db": -6, "step_db": -3, "floor_db": -18},
            "reverb": {"decay_s": 1.3, "return_db": -13, "hp_hz": 350, "lp_hz": 3000}}]
```

- `times`: a list of onsets (measure the reference's echo pulses) or `{"t0", "every_s", "until"}`. A repeat that does not
  fit before `end_s` is dropped.
- `levels`: dB of each repeat relative to the sung word. `floor_db: null` gives a plain falling curve; a list sets each one.
- A word longer than `max_len_s` is never time-stretched: `cut_middle` keeps its start and its closing consonant,
  `fade` keeps the start only. `tail` makes the unvoiced end quieter and shorter.
- The sung word is untouched; the copy comes from the take layer as it sits in the comp (tuning included). Repeats are
  mono; `reverb` sends them to their own bus (same engine and calibration as `space`). Details per repeat are in
  `<name>_joins.json` under `echoes`. See `echo.py`.

## Vocal arrangement layers (`replies`, `reflections`, `doubles`) and `tone`

All optional decisions blocks, each switchable with `"enabled": false` (per entry for the lists). They are built from the
take layer as it sits in the comp (tuning, rides, level), so reference units are never sent, and they are added after the
lead, before the `space` returns. See `arrange.py` and `tone.py` for every key.

- `replies`: a delay answer fed only by the pitched end of a word. `{"unit", "words", "last_s", "time_s", "taps",
  "first_db", "step_db", "hp_hz", "lp_hz", "spread_ms", "spread_db"}`; the send closes at the word's last voiced frame,
  so the breath after it is not repeated. Give `t0`/`t1` instead of `words` where the word alignment is wrong.
  `spread_ms` above 0 makes held notes cancel in mono; prefer `spread_db` alone.
- `reflections`: `{"units": [...], "taps": [{"ms", "pan", "db"}], "hp_hz", "lp_hz", "max_mono_loss_db"}`. Filtered early
  reflections on the listed units; backs itself off if a word would lose more than the limit in mono.
- `doubles`: `{"unit", "words" | "t0","t1", "take", "attempt", "pan", "gain_db", "hp_hz", "lp_hz", "nudge_ms", "tune"}`.
  Another take of the same words under the lead: moved so the vowel onsets meet (level envelopes are used instead when
  the two disagree by more than 100 ms), voiced sound only, tuned with the lead unit's own tune settings, `gain_db`
  measured against the lead.
- `echoes` additions: `onset_fade`, `allow_partial_last`, `end_fade_ms`.
- `extra_regions` additions: `hp_hz` / `lp_hz` (zero-phase, stays in phase with a full-band region under it).
- `tone`: EQ and parallel compression on the sung take layer only; whispers and `bypass` units pass unchanged; the
  compressor threshold is found from the requested peak gain reduction; `loudness_neutral` keeps the level.
- `balance_db`: the whole vocal against the backing, applied last. `mix_gain`: fixed gain of backing + vocal in the mix
  file (without it each mix is peak-normalised, which changes the backing level between versions).

Reports for all of these are in `<name>_joins.json` under `arrange`, `tone`, `echoes`.
