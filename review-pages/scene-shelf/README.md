# scene-shelf: every scene and how far along it is, before anything is pinned to the song

One row per scene, one column per production stage, and the real picture or clip in each cell. For the middle of a
project, when there are many rendered scenes and the edit isn't decided. The keyframe player answers "what is on screen
at 1:23"; this answers "what have we got, what needs me, and what could go where".

It keeps three things apart that a timeline forces together:

- **Stage**: how finished it is (`done`, `doing`, `todo`, `skip` per stage). Set by whoever does the work.
- **Your call**: use it, maybe, rest it. Resting dims a scene; nothing is deleted. Set on the page.
- **Roughly where**: anywhere yet, or a section of the song. Never a timecode. Set on the page.

Clicking a picture opens it large with every take. There you can prefer a take, leave a note, and play a clip against any
lyric line to see how it sits, which does not place it. **Song wall** shows the same scenes as cards under song sections, with a
tray for the ones that could go anywhere: drag to move (or use the "Roughly where" menu on the list).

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
| `scenes[].waiting` | `you` (needs a decision), `active` (being worked on now), `work` (more to do, nobody on it), `nobody` (nothing pending) |
| `scenes[]` text | `id`, `title`, `line` (what is seen), `now`, `next`, `flaws[]` |
| `scenes[].stages` | `{stageId: {state, approved, note, media: [{path, label, poster}]}}`, best take first; `poster` = thumbnail second |
| `scenes[].extra` | Comparisons and contact sheets: `[{path, label}]`, shown only in the large view |
| `scenes[].span` | `[start, end]` seconds if already in the film; leave out if not |
| `scenes[].suggest` | Section id somebody proposed. Shown as "(suggested)", never applied |
| `scenes[].watch` | Globs of output folders. The builder names files newer than anything listed, so the shelf can't go stale quietly |

Status: ready. First built for a film with about twenty 3D sets.
