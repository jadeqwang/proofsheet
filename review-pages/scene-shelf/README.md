# scene-shelf: every scene and how far along it is, before anything is pinned to the song

![Song wall view: scene cards grouped under song sections, with a tray of unplaced scenes above](screenshot-song-wall.jpg)

*Song wall view: scene cards under song sections, with unplaced scenes in the tray at the top.*

One row per scene, one column per production stage, and the real picture or clip in each cell. For the middle of a
project, when there are many rendered scenes and the edit isn't decided. The [song player](../song-player/) answers "what is on screen
at 1:23"; this answers "what have we got, what needs me, and what could go where".

It keeps three things apart that a timeline forces together:

- **Stage**: how finished it is (`done`, `doing`, `todo`, `skip` per stage). Set by whoever does the work.
- **Your call**: use it, maybe, rest it. Resting dims a scene; nothing is deleted. Set on the page.
- **Roughly where**: anywhere yet, or a section of the song. Never a timecode. Set on the page.

**Pin** keeps a single picture or clip you like before it has anywhere to go. Pin the take that is open in the large view, or a
scene's lead take from its row; **Pinned** lists them all, those without a place first, with an optional note each. A pin changes
nothing else. It is saved with the scene's calls (`pins[path]`), goes into **Copy my calls**, and stays listed by path if a later
build drops the file.

Clicking a picture opens it large with every take, **newest first** (see [Take order](#take-order)). There you can prefer a take, leave a note, and play a clip against any
lyric line to see how it sits, which does not place it. **Song wall** shows the same scenes as cards under song sections, with a
tray for the ones that could go anywhere: drag to move (or use the "Roughly where" menu on the list).
Dragging a scene that is already in the film saves a suggested move (`move`), shown on its card and in **Copy my calls**; the film is
not changed. Drop it back on its own section to undo.

Drag a card up or down within a section to order it; a gold line shows where it will land. The order is saved with the calls
(`order: {in, n}`) and goes into **Copy my calls**. **Clear my order** on a section puts it back to film time, then newest.

## Take order

The large view lists every take of a scene in one strip, all stages together, newest first, with the day and time under each.
Comparisons follow after a divider, so they never look like the newest take.

- **When a take was made** is the file's modified time. A copy, a promotion or a bulk restore gives a file a later time than its
  picture: put `made: "YYYY-MM-DD HH:MM"` on that entry, from evidence such as an older identical file or the log.
- **Made in the same minute** counts as one batch: the later stage comes first, then the order in scenes.json.
- **Sorting changes nothing else.** The first entry of a stage in scenes.json is still the *lead*: the picture on the shelf, and what
  pages reading the built shelf play. The strip marks it **Lead** (or the scene's `play` take), next to **Newest**, **In the film**
  and **Your pick**. A stage whose lead is not its newest take says "newer inside" on the shelf.
- **Comparisons** are everything in `extra`, plus files or labels that say compare, side by side, before and after, or `_vs_`.
  `compare: true` or `false` on an entry overrides that.
- **In the film** needs `film_page`, a built keyframe player. Rebuild the shelf after the film track changes.

## Run

    python3 build.py scenes.json                 # writes index.html + thumbs/ next to scenes.json

Then open `index.html` in a browser. No server is needed: pictures, clips and the song load by relative path, so keep the
page where it was built. Calls are remembered by that browser; **Copy my calls** gives text to paste to an agent.

`example/index.html` is already built: open it to see the page. Building needs `ffmpeg` and `ffprobe`; the builder uses
only the Python standard library.

Optional: if an agent should read calls from disk instead, serve a folder holding the page and its media with
`python3 ../_shared/serve.py ROOT`. Calls then save to `ROOT/.review-data/scene-shelf-<key>/calls.json`.

## scenes.json

| Field | Meaning |
|---|---|
| `title`, `key`, `foot` | Page title; storage name (change it for a new film); footer text |
| `root` | Folder that media paths are relative to, itself relative to scenes.json |
| `stages[]` | `{id, label}`, in order. Any number; four fits best |
| `song` | `null`, or `{path, sections: [{id, label, t, words}], lines: [{text, t}]}` (seconds). Null hides the wall and the try-out |
| `film_page` | Optional. A built keyframe player (path from `root`); takes on its film track are marked “In the film” |
| `viewer` | Optional `{label, href}`. A link beside **Copy my calls**, e.g. to the [song player](../song-player/), which reads the same calls; `href` is relative to the built page |
| `media[].made`, `media[].compare` | Optional overrides, see [Take order](#take-order) |
| `scenes[].play` | Optional. `{path, instead_of}`: the take other pages play for this scene, marked as its lead |
| `scenes[].waiting` | `you` (needs a decision), `active` (being worked on now), `work` (more to do, nobody on it), `nobody` (nothing pending) |
| `scenes[]` text | `id`, `title`, `line` (what is seen), `now`, `next`, `flaws[]` |
| `scenes[].stages` | `{stageId: {state, approved, note, media: [{path, label, poster}]}}`, best take first; `poster` = thumbnail second |
| `scenes[].extra` | Comparisons and contact sheets: `[{path, label}]`, shown only in the large view |
| `scenes[].span` | `[start, end]` seconds if already in the film; leave out if not |
| `scenes[].pin`, `scenes[].at` | Optional, for the [song player](../song-player/): fixed place in the song; lip-sync start time |
| `scenes[].suggest` | Section id somebody proposed. Shown as "(suggested)", never applied |
| `scenes[].section` | Section id the director asked for. The scene sits there until they move it on the page; their own choice always wins |
| `scenes[].watch` | Globs of output folders. The builder names files newer than anything listed, so the shelf can't go stale quietly |

Status: ready. First built for a film with about twenty 3D sets.
