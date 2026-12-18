# Shared: how the review pages save state

Most pages here are written for the Claude artifact runtime and also opened from disk. They save picks/notes with
`window.claude.use('db')` (the artifact's shared store). Locally there is no runtime, so this folder provides one:

- `claude-db-shim.js`: a stand-in `window.claude` for local use.
- `serve.py`: a static server (with HTTP Range, so video/audio seek) plus a JSON store under `/_db/`.

## Run it

```
python3 _shared/serve.py [ROOT] [--port 8770] [--data DIR]
#   ROOT  folder to serve (default: current dir); review-pages/ or the toolkit root both work
#   DATA  where saved state goes (default: ROOT/.review-data/)
```

Open `http://127.0.0.1:8770/<folder>/<page>.html`. It binds 127.0.0.1 only. Python stdlib only, no install.
Ctrl-C stops it.

## Where data lives

`DATA/<namespace>/<collection>.json`, one JSON object per collection (`{"<docId>": {...}, ...}`), written atomically
(temp file + fsync + rename). The namespace is the page's folder and file name, e.g.
`timestamp-notes-player--hold_fire_review/notes.json`, so two pages that both use a `decisions` collection do not
collide. Set `window.CLAUDE_DB_NS = 'name'` before the shim loads to choose another namespace (e.g. to share one).
Claude (or a script) can read or edit these files directly; open pages pick up changes within ~2 s.

## What the shim supports

This is the whole surface the pages here (and the older moongazing/holdfire pages) call:

| Call | Returns |
|---|---|
| `await claude.use('db')` / `claude.use('user')` | db / user (Promises, so `.catch` works). Other names reject. |
| `db.collection(name)`, `db.doc('col/id')` | collection ref / doc ref |
| `col.doc(id)`, `col.add(data)`, `col.get()` | doc ref / Promise of new doc ref / Promise of snapshot |
| `col.onSnapshot(next, err)`, `ref.onSnapshot(next, err)` | unsubscribe function; `next` fires at once, then on any change (polled every 2 s while the tab is visible, and right after this page's own writes) |
| `ref.set(data)`, `ref.update(patch)`, `ref.delete()`, `ref.get()` | Promises. `set` replaces, `update` shallow-merges and fails with `code: 'not-found'` if the doc is missing |
| snapshot | `snap.docs[]` of `{id, exists, data()}`, `snap.size`, `snap.empty` |
| `user.id()`, `user.isOwner()` | `'local'`, `true` |

Errors carry `.code` (`not-found`, `invalid-argument`, `unavailable`), which the pages show to the reviewer.
Not supported (no page uses them): queries (`where`/`orderBy`), `set(..., {merge})`, transactions, server timestamps.

## REST API (serve.py)

```
GET    /_db/                     {"claudeDbShimServer": 1, "namespaces": [...]}   (the shim probes this)
GET    /_db/<ns>/                {"collections": [...]}
GET    /_db/<ns>/<col>           {"docs": {id: data}}
GET    /_db/<ns>/<col>/<id>      {"id", "data"} or 404
PUT    /_db/<ns>/<col>/<id>      set (body = JSON object)
PATCH  /_db/<ns>/<col>/<id>      shallow merge, 404 if missing
DELETE /_db/<ns>/<col>/<id>
POST   /_db/<ns>/<col>           add with a new id -> {"id"}
```

Namespace and collection names must match `[A-Za-z0-9_][A-Za-z0-9_.-]*` (no `..`, no slashes): they become file names.
Errors are `{"error", "code"}` with a 4xx status.

## Fallbacks and artifact behaviour

- **file://**, or any localhost server without `/_db/` (e.g. `python3 -m http.server`): the shim stores in this
  browser's `localStorage` (`claude-db-shim:<ns>:<collection>`). It works, but only in that browser profile.
- **Published as a Claude artifact**: nothing changes. Each page loads the shim through a guard placed before its own
  scripts:
  `<script data-claude-db-shim>if(!(window.claude&&window.claude.use)&&(location.protocol==="file:"||/^(localhost|...)$/.test(location.hostname)))document.write('<script src="../_shared/claude-db-shim.js"><\/script>')</script>`
  On an artifact host the condition is false, so the file is never requested, and the shim itself also returns early
  if the real runtime exists or the host is not local. The `data-claude-db-shim` attribute keeps the tag out of
  checkers that count bare `<script>` tags (moongazing `check_page_r5.mjs`).
- Pages that use only `localStorage` (decisions-page/*, markpoints, keyframe-player, ab-sync-player, notes_page.py
  output) are unchanged: they save in the browser whether served by serve.py or not.

## Pages wired to the shim

| Page | Collection(s) | Shim path in page |
|---|---|---|
| timestamp-notes-player/hold_fire_review.html | notes (+ user) | `../_shared/claude-db-shim.js` |
| lipsync-picker/hold_fire_lipsync.html | lagpicks (+ user) | `../_shared/claude-db-shim.js` |
| take-verdict-gallery/tablet_takes.html | verdicts (+ user) | `../_shared/claude-db-shim.js` |
| cut-review-page/cut_page_v8.html (template: fill `/*PARTS*/`, `{{END}}` with build_cut_page_v8.py first) | decisions | `../_shared/claude-db-shim.js` |
| decisions-page/moongazing-data-driven/page_r5_body.html (fragment; built page lands elsewhere) | decisions | `../../_shared/claude-db-shim.js` |

**Copying a page into a new project:** copy `_shared/claude-db-shim.js` and `_shared/serve.py` alongside, keeping the
page one folder below `_shared/` (`project/review/_shared/` + `project/review/<page-folder>/page.html`), or edit the
`src` in the guard tag. A wrong path only means a 404 and the page behaves as before (no local saving). For built
pages (moongazing r5, cut page) the path is relative to where the built HTML ends up.

Change the page's KEY / namespace for every new song or round, or old picks reappear.

## Older localStorage keys (unchanged)

| Page | localStorage KEY |
|---|---|
| timestamp-notes-player/hold_fire_review.html | holdfire-review-pos / holdfire-review-tab (player position, tab) |
| timestamp-notes-player/notes_page.py output | chaosmonkey___NAME___review |
| decisions-page/moongazing-data-driven/page_r5_body.html | mg-decisions-r3 (mirror of answers) |
| decisions-page/media/decisions.html, example/, template-single-file/, vibesong-builder | proof-decisions-v15 / decisions3d / vibesong-decisions-v1 |
| decisions-page/tools/pages/songfollow.js | songfollow-prefs |
| ab-sync-player/sing_page_v6.py output | sing_v6_picks |
| markpoints, keyframe-player template | see file |
