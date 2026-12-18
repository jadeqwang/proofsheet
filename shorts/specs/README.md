# Spec fields

```jsonc
{
  "id": "orbital-airlock",            // output name: out/<id>.mp4
  "song": "Orbital Sunrise",
  "source": "../orbital-sunrise-video/...mp4",   // relative to shorts/, or absolute
  "source_size": [3840, 2160],        // default [1920, 1080]
  "fps": 24,
  "segments": [{"in": 46.323, "out": 71.170}],   // seconds in the source; several are joined in order
                                                  // per-segment "fade_in"/"fade_out" override the defaults
  "fade_in": 0.08, "fade_out": 0.25,  // audio fades at the very start / end (s); defaults 0.08 / 0.5
                                      // a segment may also take "gain_db"
  "audio_bed": {"in": 211.64, "at": 2.0, "dur": 11.0, "gain_db": -4,     // optional: music from the source (or
                "fade_in": 0.3, "fade_out": 0.8, "source": null},        // another "source") mixed under the cut
  "layout": {
    "mode": "stack",                  // "stack": picture band with text above/below; "fill": picture fills 1920 tall
    "fg_h": 680,                      // picture height in the 1920 frame (608 = whole 16:9 width; larger crops the sides)
    "y": 640,                         // picture top
    "pan": [[0, 0.5], [6.0, 0.62]],   // [short time s, centre of the crop as a fraction of source width]; eased
    "bg": "blur",                     // "blur" (dimmed blur of the picture) or a colour like "#0b0b0e"
    "bg_dim": 0.35
  },
  "overlays": [                       // caption layers, drawn with Pillow; "t0"/"t1" limit when one shows
    {"blocks": [
      {"y": 170, "align": "center", "lines": [
        {"text": "HIS SUIT BALLOONED", "font": "anton", "size": 96, "color": "#ffffff"},
        {"text": "To get back inside…", "font": "instrument-italic", "size": 64, "color": "#f2c14e",
         "space_before": 18, "tracking": 0, "weight": null, "leading": 1.0}
      ]}
    ],
     "scrims": [{"y0": 0, "y1": 700, "color": "#000000", "alpha0": 0.7, "alpha1": 0}],   // optional, for "fill"
     "rects":  [{"box": [x0, y0, x1, y1], "color": "#000000aa"}]}                      // optional
  ]
}
```

Font keys are in `FONTS` at the top of `tools/build_short.py`; each film's own typefaces are there.

## House rules for every Short

- **Safe zones.** YouTube's UI covers the bottom ~380 px (title, channel, audio) and a column of buttons
  on the right (x > 960, y ≈ 900–1700). Keep captions inside y 150–1480 and x 60–1020, and
  away from the right edge below y 900. Leave ≥ 30 px between caption text and the picture.
- **Hook from frame 0.** The top caption is visible from the first frame and says one true, surprising
  thing. Every factual claim comes from the film's own docs (README, FACTS, TREATMENT, audio maps); record the
  source in `status/`.
- **Cut on the music.** Start on a downbeat or a vocal entry, end on a section boundary, hard stop, or a
  point that loops back into the start. Use the beat/lyric timing files, not guesses.
- **Don't crop burned-in lyrics.** The films' own type is often near the frame edges; when `fg_h` > 608,
  pan so no lyric is cut, and check the frames in each shot.
- **Footer** under the picture: song title in the film's display face, one small mono line of context.
- 15–35 s, never over 59 s.
