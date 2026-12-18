# Karaoke versions

Makes karaoke cuts of the Moongazing and Orbital Sunrise videos: the lead vocal is removed, the
backing vocals stay, and hand-marked stretches of the lead (hums, chopped-vocal drops, tails of
lines one singer cannot cover) stay in the track.

```
karaoke/
  <song>/source.wav, stems/{instrumental,lead,backing}.wav   48 kHz stereo, same length, sum = source
  <song>/song.json, lyrics.json     written by tool/make_song_data.py (video/SRT paths, beats, sections, lines)
  <song>/marks.json                 what you mark in the tool (marks.json.bak = previous save)
  tool/serve.py, tool/index.html    the marking tool
  render.py                         mix + mux
  out/<song>_karaoke.wav / .mp4     results
```

`<song>` is `moongazing` or `orbital-sunrise`.

## Mark

```
python3 tool/serve.py          # then open http://127.0.0.1:8765/   (--port N to change)
```

The lead lane is grey where the lead is muted (the default) and green where it is kept. The
backing lane is blue where it plays (the default) and red-hatched where it is cut.

| Do | How |
| --- | --- |
| Keep a stretch of lead | drag on the lead lane, or hold `K` while it plays |
| Cut a stretch of backing | drag on the backing lane, or hold `C` while it plays |
| Keep / mute a whole lyric line | click its block above the lead lane, or its pill in the list (muted → kept → muted; a partly kept line becomes fully kept) |
| Adjust a region | drag an edge to resize, drag the body to move; `Alt` bypasses snapping |
| Delete a region | click it, then `Del` or `Backspace` |
| Undo / redo | `Ctrl+Z` / `Ctrl+Shift+Z` (or `Ctrl+Y`) |
| Play / pause | `Space` |
| Seek | click the ruler, a lane, or a line in the list; `←` `→` 1 s (`Shift` 5 s, `Ctrl` 0.1 s); `Home` |
| What you hear | `1` Karaoke (the marked mix) · `2` Original · `3` Lead solo · `4` Backing solo |
| Loop the selected region | `L` (plays from 1 s before it to 0.6 s after) |
| Snap edges to beats | `S` |
| Follow the playhead | `F` |
| Zoom | mouse wheel, `+` `−`, `0` = whole song; `Shift`+wheel or the overview strip scrolls |

Purple dashed blocks under the lyrics are hums and vocalises found by earlier analysis
(Moongazing): likely places to keep the lead. Click one to keep it.

Marks save themselves half a second after every change; the pill at the top right says
`Saved ✓` with the time, or turns red if the save failed. Hold-to-mark records when the key
goes down and up, so regions start a reaction time late: drag the left edge back afterwards.

## marks.json

```json
{"version": 1, "fade_ms": 30,
 "lead_keep":   [[16.69, 22.9], [120.48, 121.65]],
 "backing_cut": [[33.0, 36.0]]}
```

Times are seconds from the start of the audio. The mix is

    instrumental + backing × (1 − cut) + lead × keep

where `keep` and `cut` are 1 inside their regions and 0 outside, and each region edge is a
raised-cosine fade `fade_ms` long centred on the edge. A missing file means no regions.

## Render

Press **Render video** in the tool, or:

```
python3 render.py moongazing                  # out/moongazing_karaoke.wav + .mp4
python3 render.py orbital-sunrise --no-video  # WAV only
python3 render.py moongazing --marks other_marks.json
```

`render.py` finds its own Python (`.venv`, else `tool/.venv`, with numpy + soundfile). It keeps
the original level (no normalising), reports the mix peak against the source peak, copies the
video stream, encodes AAC 256 kb/s 48 kHz, adds the English SRT as a soft subtitle track,
writes `+faststart`, and fails if the output's duration or frame count differs from the source
video's.

## Song data

`python3 tool/make_song_data.py` rebuilds `song.json` and `lyrics.json` from the subtitle files
and the timing data in the song projects. It does not touch `marks.json`.

## Rare Earth

`rare-earth/` is the alt-pop recording two semitones down (`rare-earth-alt-pop/inputs/Rare Earth (-2 sm).wav`,
169.96 s) under the film cut to it. Same layout and same mix rule as the other two; what differs:

- **Two pictures.** `out/rare-earth_karaoke.mp4` is the YouTube layout, `out/rare-earth_karaoke_live.mp4`
  the live-show layout (same audio and subtitle track; the backing video when the lead is sung live).
- **End fade.** The recording stops dead at −34 dB, so `song.json` has `"end_fade_s": 0.6` and `render.py`
  fades the last 0.6 s of the mix linearly to silence, as the film does on its own track.
- **Subtitles.** `sung.srt` is the 26 sung lines only, timed on the lead stem; the film's facts and labels
  are not in it (they are still in the picture, as in Orbital Sunrise).
- **Marks** (`rare-earth/marks.json`, set from measurements, not by ear — check them in the tool):
  - `lead_keep [90.9, 94.9]`, fade 150 ms: after "…looking for a friend" (second time) the voice runs up
    wordlessly into the solo. Kept; `"lead_keep": []` mutes it.
  - 143.5–150 has no mark: after the last "alone" the voice holds a note that becomes the wordless line of
    the final section. The separation puts that line in the backing stem and fades the lead out, so the
    held note swells in over about 3 s. Add `[143.45, 150.3]` to `lead_keep` to bring it in at full level,
    or `"backing_cut": [[143.4, 158.7]]` to remove the wordless line.
- **Scripts** (the other two songs' scripts key on their subtitle files, so this song has siblings):

```
.venv/bin/python scripts/separate.py rare-earth --s1 model_bs_roformer_ep_317_sdr_12.9755.ckpt \
    --s2 mel_band_roformer_karaoke_becruily.ckpt          # more --s2 models = more candidates
.venv/bin/python scripts/finalize_generic.py rare-earth   # lead/backing per candidate, null checks
cp rare-earth/stems/alt_bsrof317__kar_becruily/{instrumental,lead,backing}.wav rare-earth/stems/
PY=/home/jade/Documents/video-toolkit/.venv/bin/python      # has faster_whisper + torchaudio
$PY scripts/whisper_stems.py rare-earth/work/whisper lead_becruily=rare-earth/stems/lead.wav
$PY scripts/align_lyrics.py rare-earth rare-earth/work/lines.json rare-earth/work/whisper/lead_becruily.json
python3 tool/make_rare_earth_data.py                      # song.json, lyrics.json, sung.srt
python3 render.py rare-earth                              # WAV + YouTube-layout mp4
python3 render.py rare-earth --suffix _live \
    --video /home/jade/Documents/rare-earth-alt-pop/out/rare_earth_alt_pop_live.mp4
```

Measurements and the reasons for each choice: `rare-earth/analysis.md`.
