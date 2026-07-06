# CineMotion Studio — Implementation Plan (Link Ingest + Camera Motion + Beginner UX)

> Execute the phases **in order**. Commit and push after each phase (instructions in Phase 4).
> Work on branch `claude/pose-tracking-3d-viz-tbnhal`.

## Context — what this project is

A single-file browser app (`index.html`) for movement blocking study: it loads a video,
extracts 3D skeletal pose per frame with MediaPipe Pose (Tasks Vision CDN), renders a live
Three.js stick figure with a stage-space movement trail, records "takes", and exports
JSON/CSV joint tracks plus a text blocking summary. A curated library of 10 public-domain
film scenes streams from archive.org (or from local copies in `media/templates/` fetched by
`tools/download_templates.py`). `SCENE_STUDY.md` lists 25 study scenes. `tools/serve.py`
serves the app and provides `/fetch?url=` server-side video downloading into `media/cache/`.

**Architecture rules (do not break):**
- `index.html` stays a single self-contained file: Tailwind Play CDN, Three.js via importmap
  (jsdelivr), MediaPipe Tasks Vision via CDN. No build step, no npm for the app itself.
- Tailwind `@apply` rules only work inside `<style type="text/tailwindcss">`.
- `media/` is gitignored — never commit video files.
- Never add downloading of copyrighted/streaming-platform content (YouTube, Vimeo, etc.).
  `tools/serve.py` deliberately blocklists those hosts; keep it that way.
- All JS is in the one `<script type="module">` block. Test its syntax after editing:
  extract the block to a temp `.mjs` file and run `node --check` on it.

---

## Phase 1 — Wire link ingestion into the app (server side already done)

`tools/serve.py` already exists: it serves the repo root and `GET /fetch?url=<video url>`
downloads direct video links (or resolves archive.org item pages to their best MP4) into
`media/cache/<sha>.mp4`, returning `{"ok":true,"path":"media/cache/x.mp4","bytes":N}` or
`{"ok":false,"error":"..."}`.

**App changes in `index.html`:**
1. Rename the URL input flow: placeholder → `…or paste a video link (direct file URL or archive.org)`.
2. On submit, call `smartLoadUrl(text)`:
   a. `fetch('/fetch?url=' + encodeURIComponent(text))` — if HTTP 200 and `ok`, load the
      returned local `path` into the `<video>` (same-origin: remove `crossorigin`), show
      "Downloaded N MB — analyzing from local cache".
   b. If `/fetch` itself is unreachable (app not run through `tools/serve.py`): fall back to
      the existing behaviors — archive.org links go through `loadArchiveItem()`, other URLs
      are tried directly with `crossorigin="anonymous"` and a clear error message on failure.
   c. If `/fetch` returns `ok:false`, display the server's `error` string verbatim (it
      explains the streaming-platform policy in plain language).
3. While downloading, disable the Stream button and show a spinner/status ("Downloading…").
   `/fetch` is synchronous — long downloads block the response; keep a generous fetch timeout.
4. Update README: the recommended way to run is now `python3 tools/serve.py` (mention that
   `python3 -m http.server` still works but disables link ingestion).

**Acceptance:** pasting a direct `.mp4` URL while running under `serve.py` downloads and
plays it; pasting a YouTube URL shows the policy message; running under plain
`http.server`, archive.org links still stream and direct links still try CORS.

---

## Phase 2 — Camera movement estimation (the headline feature)

Estimate per-frame global camera motion (pan / tilt / roll / zoom) from background pixels,
render it as an animated camera frustum in the 3D scene, record it with takes, export it.

### 2.1 Estimator (pure JS, no new dependencies)

Class `CameraMotionEstimator`:
- Each analyzed video frame: draw the video into an offscreen canvas at analysis size
  `W=192`, `H=round(192*videoH/videoW)`; convert to grayscale Float32Array
  (`0.299r+0.587g+0.114b`).
- Keep the previous frame's gray buffer. For each new frame compute a sparse motion field:
  - Patch grid: 16×16-pixel patches, stride 24, margin 8.
  - Skip patches whose center falls inside the actor's bounding box (compute from the
    current pose landmarks' normalized min/max x/y, expanded by 15% each side) — the
    camera must be estimated from the *background*, not the moving actor.
  - Skip low-texture patches (grayscale variance < ~60).
  - For each remaining patch, find the best match in the new frame within ±7 px via SAD
    (sum of absolute differences), coarse step 2 then ±1 refinement → motion vector.
- Fit a similarity transform (uniform scale s, rotation θ, translation tx,ty) to the vectors
  with the closed form: with centered point sets p (old centers) and q (matched centers),
  `a=Σ(px·qx+py·qy)`, `b=Σ(px·qy−py·qx)`, `d=Σ(px²+py²)`; then `s·cosθ=a/d`, `s·sinθ=b/d`,
  `t = q̄ − M·p̄`. Do one outlier-rejection pass: drop vectors with residual > 2× median,
  refit. If fewer than 6 usable vectors, emit identity (no motion) for that frame.
- Integrate into cumulative camera state (assume horizontal FOV 40°, expose as a constant):
  `pan  -= tx/W * FOV` (background moves left ⇒ camera pans right),
  `tilt += ty/W * FOV`, `roll -= θ` (degrees), `zoom *= s`.
- Reset cumulative state on new source and on seeks (`video.onseeked` when the jump is >0.5s).

**Testability hook:** expose `window.__cmTest = { fitSimilarity, estimatePair }` so a
headless test can feed two synthetic grayscale buffers (a noise pattern and the same
pattern shifted by a known (dx,dy) and scaled) and assert the recovered transform is
within tolerance.

### 2.2 3D + UI integration

- Add a camera gizmo to the Three.js scene: a small `THREE.PerspectiveCamera` (base
  fov 40/zoom) + `THREE.CameraHelper`, positioned at ~(0, 1.4, 3.2) looking toward the
  stage; apply the cumulative pan (yaw), tilt (pitch), roll as its rotation; update
  `fov = 40/zoom` + `updateProjectionMatrix()` + `helper.update()` per frame.
- New checkbox in the viewport toggle panel: `Camera motion` (default on).
- HUD line: `Cam pan +12.3° tilt −1.0° roll 0.4° zoom 1.15×`.
- Recording: store `f.cam = [pan, tilt, roll, zoom]` in each recorded frame.
- Export JSON: add a `"cameraSpace"` doc string and per-frame `cam` array; CSV adds
  `cam_pan,cam_tilt,cam_roll,cam_zoom` columns.
- Blocking summary: classify the take's camera track into segments (rates averaged per
  second): |pan rate| > 1°/s → "pan left/right", |tilt| similar, zoom rate > 2%/s →
  "push-in/pull-out", else "locked". Append e.g. `Camera: slow pan right (18°) with
  gentle push-in (1.3×)` to the summary text.

**Acceptance:** with a video where the camera visibly pans, the frustum visibly rotates
the same direction; a static-camera video keeps pan/tilt near zero; the synthetic-pair
test recovers a known (dx=3,dy=2) shift within ±0.7 px equivalent.

---

## Phase 3 — Beginner-friendly UX (assume the user has never seen the tool)

Keep the dark cinematic theme; make the *workflow* self-explanatory:

1. **Three-step guided header** under the app title: `① Pick a scene → ② Analyze → ③ Export`,
   with the current step highlighted based on app state (no video yet / video loaded but no
   take / take recorded). Each step is clickable and scrolls/points to the relevant control.
2. **First-visit onboarding modal** (localStorage flag `cm.onboarded`): 3 short slides in
   plain language — "Load any scene from the classics library or your own file", "Watch the
   actor's skeleton and the camera's movement appear in 3D", "Record a take and export the
   motion for your AI-video prompts". Buttons: "Show me" (runs Quick Start) / "I'll explore".
3. **Quick Start button** in the header: loads the His Girl Friday template (fast, dialogue
   scene), auto-starts tracking + recording for 15 seconds, then stops and points at the
   export buttons with a toast: "That's a take! Export it, or scrub the timeline."
4. **Plain-language relabeling + tooltips** (`title=` at minimum, styled tooltips preferred):
   "Start Tracking" → "▶ Analyze motion"; "Record Take" → "⏺ Record take"; "Stage
   translation" → "Move across floor"; every control gets a one-line tooltip.
5. **Empty states:** before any video, the 3D viewport shows a centered hint ("Load a scene
   from the library → the skeleton appears here"); export/replay buttons stay disabled with
   tooltip "Record a take first" until a take exists.
6. **Toasts** for key events (model ready, scene loaded, take saved, export downloaded)
   instead of only the small status line; auto-dismiss after ~4s.
7. **Help drawer** ("?" button): one screen explaining in plain words what pose tracking,
   camera motion, the trail, and each export format are for — including one example
   Seedance prompt showing where the blocking summary text goes.

**Acceptance:** a first-time visitor can go from opening the page to a downloaded JSON
using only on-screen guidance (test this yourself by following only visible cues).

---

## Phase 4 — Verify, commit, push (repeat after each phase)

1. **Syntax:** extract the `<script type="module">` body to `/tmp/app.mjs`, run
   `node --check`.
2. **Smoke test** (if Playwright + Chromium available): serve with `tools/serve.py`, load
   the page headless, assert: no `pageerror`, template cards render, model status reaches
   "ready" (or fails only on network), and — Phase 2 — `window.__cmTest` recovers the
   synthetic shift. Network-restricted environments: CDN failures are acceptable; test with
   locally-vendored copies of three/@mediapipe if needed.
3. **Manual pass:** run `python3 tools/serve.py`, click through the 3-step flow once.
4. **Commit** after each phase, on branch `claude/pose-tracking-3d-viz-tbnhal`:
   - `git add` only source files (never `media/`, `node_modules/`).
   - Imperative, descriptive message, e.g.:
     `Add camera motion estimation with 3D frustum and export integration`
     plus 2–4 body lines describing what and why.
   - `git push -u origin claude/pose-tracking-3d-viz-tbnhal`; on network failure retry up
     to 4 times with 2/4/8/16s backoff.
5. **Definition of done:** all three phases merged on the branch, README updated to match
   (run instructions, link-ingest, camera motion, quick start), everything pushed.
