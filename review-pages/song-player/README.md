# song-player: the scene shelf, played with the song

Plays every scene on a [scene shelf](../scene-shelf/) against the song, on one page, before there is an edit. It reads the
shelf's `scenes.json` and the calls made on the shelf in the same browser. It never changes the shelf, the clips or the film.

Four tracks, chosen at the top:

- **Scenes on their song lines**: each scene at its own time, listed under the lyric line it goes with. The time is its `span` if it
  is in the film, else where its own soundtrack matches the song. A scene with neither is listed near its section and never given a time.
  When two scenes want the same moment, your pick plays first, then a pinned scene, then an approved finished clip, then the film; the
  others are listed as "Also made for this moment".
- **My song wall order**: the order set on the shelf's Song wall, followed live as cards are dragged. Empty stretches show as gaps.
- **My arrangement**: exact times worked out by a fresh agent from the wall (see below).
- **The film as it stands.**

## Run

    python3 ../scene-shelf/build.py SHELF/scenes.json                         # the shelf first
    uv run --with numpy python build.py SHELF                                 # writes SHELF/player.html
    uv run --with numpy --with playwright python verify.py                    # self-contained check, about 15 s

Rebuild the player after rebuilding the shelf. Without numpy, clips are not timed by their own music.
To link the shelf to it, put `"viewer": {"label": "Play with the song", "href": "player.html"}` in scenes.json. Open both from disk, or
both from the same local server: the wall order is shared through the browser's storage. Otherwise use **Copy my calls** and paste.

## Extra fields in scenes.json

| Field | Meaning |
|---|---|
| `scenes[].pin` | `true`: the director fixed this scene's place in the song. Needs a `span`. The wall and the arranger may not move it |
| `scenes[].at` | Song second where the clip must start, for lip-sync. It then plays at exactly that time, over whatever is there |
| `scenes[].hits` | `[{song, lead, what}]`: a moment that must land on the music, such as a door that slams on the drum. `song` = the second it lands, `lead` = seconds of run-up to show first. The arranger may not cover it; the shot before gives way. Shown as a white diamond on the time bar. Needs a take whose own music matches the song |
| `scenes[].play` | `{path, instead_of: [paths]}`: the take to play for this scene, and older takes to leave out here |
| `song.lines[].end` | When the line stops being sung. Default: the next line, at most 6 s |
| `song.beats`, `song.bar` | Beat times in seconds from the first downbeat, and beats per bar (default 4). The arranger cuts on them |

The last two `stages` count as finished work (a still, a moving clip); earlier stages are shown as drafts.

## film.json (optional, next to scenes.json)

Without it, the film track is each scene with a `span`, playing its lead take. If two scenes share a stretch, the pinned one plays and the builder names the other.

- `duration`: seconds. Default: the end of the song or of the last `span`, whichever is later.
- `shots`: `[{t, end, path, from, id, label, note}]`, the film track itself, in order and without overlaps.
- `clips`: `[{id, title, line, path, thumb, card, home: [start, end]}]`: quotes, cards and spare shots. Drag them onto a line. One with a
  `home` fills that stretch while it is empty, and it is still counted as empty.

## Arrange from my song wall

    python3 helper.py SHELF        # leave it running, then click the button on the page

The button sends the wall to `helper.py` (127.0.0.1 only), which runs `arrange.py`: it writes a brief, a fresh agent with no tools answers with
times as JSON, and code checks the answer (order, overlaps, clip lengths, lip-sync; whether a cut lands on a beat is left to the agent). Mistakes go back to the agent up to twice.
The result goes in `SHELF/arrange/current.json`; every run is kept in `SHELF/arrange/runs/`. If it fails, the last arrangement stays.
The default agent is Claude Code (`claude -p`); set `ARRANGE_AGENT` to use another command that takes the brief on stdin and prints JSON.

**Do not publish `player.html` or `arrange/token.txt`**: the page contains the secret that lets it start the helper.

## Learned the hard way

- **A fixed place is not a fixed length.** A pinned scene used to be held to its old film slot even after the director chose a longer take, so
  the take was silently cut and a gap left beside it. A slot now grows with the chosen take, as far as the wall leaves that stretch free, and
  `check()` refuses a pinned scene that is cut short next to an empty stretch (`slots()` in arrange.py).
- **A cut can hide a hit that is timed right.** A slam landed exactly on the music inside its clip, but the shot before was held past it. Nothing
  in the brief said the moment mattered. Mark it with `hits`, with its run-up: a strike seen without its swing reads as a jump.
- **Check an agent's timing with code, not by reading it.** The same wall gave a right answer on one run and a cut clip on the next.
- **Ask for the rule that was broken, with numbers.** Sending back "fixed to 20.00 to 30.00, and 25.00 to 30.00 is left empty" gets a fix.
- **Never invent a time.** A scene with no measured or given time is listed by section only.

Status: ready. First built for a film with about fifty scenes on its shelf.
