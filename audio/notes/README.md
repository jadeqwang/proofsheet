# Song notes (whole song), from Suno's MIDI transcription of the stems 

- `song_notes.json`: 5,317 notes, each `t` (onset, seconds of the master `$SONG_MASTER_WAV`), `dur`, `name` (flats),
  `midi`, `vel`, `stem`, `track`, `program`, `audio_jump`, `confidence`.
- `song_notes.mid`: the same, one MIDI track per stem track (type 1, 960 ticks per beat, 120 BPM as Suno writes it, so
  seconds = ticks / 1920; it is NOT on the song's 99.4 BPM grid).
- `build_notes.py`: rebuilds both from the stem MIDIs in `stems/` (as downloaded from Suno); `verify_slots.py` + `.json` = the sixteenth-by-sixteenth audio check of the break.

## Source
Suno Studio's audio-to-MIDI on the stems already made with Get Stems from the master (the Suno clip in `$SUNO_CLIP_ID`); list the stems in
`stems/stems.json` as `[[label, midi file, stem clip id], ...]`. Free: a transcription of a Get Stems stem costs no credits. Stems transcribed: Keyboard (both takes), Synth
(take 1), Guitar (both takes). Not transcribed: bass, drums, strings, vocals, the other takes.

## Which stem holds what
- **Intro piano, 0:00-0:30: `keyboard_take1`**. The climb's melody is the notes with `vel >= 69` at F5 or
  above: C6 12.32, C6 12.78, (C6 13.23), Db6 13.54, F5 14.15, Bb5 14.45, F5 14.60, Bb5 14.91, F5 15.06, Bb5 15.82, F5 16.43.
  The low notes with long durations and vel <= 53 in the same track are the pad chord under it, not struck keys.
  `keyboard_take2` is a second, independent transcription of the same passage: use it to cross-check, not to add notes.
- **Piano break, 0:58.6-1:18.0: `synth_take1` track 0** (the Keyboard stems are empty there). Sixteenths, a three-note
  cycle per bar; verified note for note against the audio for bars 5-6 (`verify_slots.json`).
- Guitar stems: block chords and a repeated top note, mostly a re-hearing of the same harmony. Low value.

## Confidence
Suno quantises onsets to a 0.151 s grid (a sixteenth at 99.4 BPM); measured onsets in the audio are about 6 ms earlier on
average, within +-25 ms. `audio_jump` is the level jump of that pitch at the note's onset (log constant-Q, the larger of the
demucs `other` stem and the full mix); `confidence` is high at >= 1.0, medium at >= 0.5, low below. A low value on a long
soft note usually means a sustained pad, not a wrong pitch; a low value on a short loud note means distrust it (e.g. the
repeated C6 at 12.62). Intro melody 12.3-17.3: 9 of 12 high, 2 medium, 1 low. Break figure: 112 of 129 high.
Light keys only for notes with confidence high or medium, and prefer the melody filter above.
