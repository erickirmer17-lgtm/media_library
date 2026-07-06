# CineMotion Studio 🎬

A browser-based pose-tracking and movement-blocking tool. Upload an archival MP4 (or stream an iconic public-domain scene from the built-in library), extract 3D skeletal coordinates with **MediaPipe Pose**, watch the motion as a real-time **Three.js** stick-figure, and export the tracked movement path — ready to drive Seedance-style movement-blocking prompts or downstream retargeting.

Everything lives in a single file: **`index.html`**.

## Quick start

```bash
# Recommended: serve locally (avoids any file:// quirks)
python3 -m http.server 8080
# then open http://localhost:8080
```

Opening `index.html` directly from disk also works in current Chrome/Edge, since all libraries (Tailwind, Three.js, MediaPipe Tasks Vision) load from CDNs. An internet connection is required for the libraries, the pose model, and streaming from the Internet Archive.

## Workflow

1. **Load a video** — click **⬆ Upload MP4**, paste any `archive.org` URL, or hit **⧉ Load scene** on a library card (the app resolves the best MP4 derivative via archive.org's metadata API and seeks to the iconic moment; prints vary, so scrub to taste).
2. **▶ Start Tracking** — MediaPipe Pose analyzes each frame; the 2D overlay confirms detection on the video and the 3D viewport shows the stick figure (spheres = joints, cyan lines = bones). Orbit/zoom with the mouse.
3. **⏺ Record Take** — captures every tracked frame: 33 world landmarks (meters, hip-centered, y-up) plus a **stage-space root translation** so the figure actually travels across the floor like a blocking diagram. An amber floor trail draws the movement path.
4. **Replay / scrub** the take on the timeline, then export:
   - **JSON** — full take: landmark names, per-frame `t`, `root [x,y,z]`, and 33 × `[x,y,z,visibility]`, plus path statistics (duration, fps, path length, stage bounds).
   - **CSV** — one row per frame, one column set per joint; drops into spreadsheets, Blender, or notebooks.
   - **📋 Blocking summary** — a copy-paste text block (reference scene, director's blocking notes, path stats) to seed a Seedance movement-blocking prompt.

Model quality is switchable (Lite / Full / Heavy) in the header; Lite is real-time on most machines, Heavy is the most accurate.

## Iconic Scene Library

Curated scenes from all-time-great directors — every film is in the **US public domain** (pre-1930 publication or lapsed/defective copyright) and is streamed legally from the [Internet Archive](https://archive.org):

| Film | Year | Director | Scene | Why it's a blocking reference |
|---|---|---|---|---|
| A Trip to the Moon | 1902 | Georges Méliès | Moon landing | Theatrical ensemble tableau staging |
| The Great Train Robbery | 1903 | Edwin S. Porter | Fight on the tender | Early action blocking, direct-to-camera shot |
| The Cabinet of Dr. Caligari | 1920 | Robert Wiene | Cesare awakens | Expressionist, angular body language |
| Nosferatu | 1922 | F. W. Murnau | Staircase shadow | The most-copied silhouette walk in cinema |
| Sherlock Jr. | 1924 | Buster Keaton | Handlebar ride | Stillness against a moving frame |
| Battleship Potemkin | 1925 | Sergei Eisenstein | Odessa Steps | Crowd choreography as montage |
| The General | 1926 | Buster Keaton | Locomotive chase | Full-body stunt locomotion |
| Metropolis | 1927 | Fritz Lang | Workers' shift change | Machine-synchronized ensemble rhythm |
| His Girl Friday | 1940 | Howard Hawks | Newsroom walk-and-talk | Conversational staging in motion |
| Night of the Living Dead | 1968 | George A. Romero | Cemetery attack | Contrasting gaits: lurch vs. sprint |

**Adding a template:** append an entry to the `TEMPLATES` array at the top of the module script in `index.html` — `archiveId` is the slug from `archive.org/details/<archiveId>`, `start` is the scene's approximate second offset.

**A note on copyright:** scenes from modern films (Kubrick, Tarkovsky, Nolan, …) can't be bundled or downloaded here — they're under copyright. The library sticks to verified public-domain works, and you can always upload your own legally obtained clips.

**Offline copies:** `python3 tools/download_templates.py` downloads the template films into `media/templates/` (gitignored). Add `--clips` to trim each film to just its iconic scene with ffmpeg, `--only <slug>` to pick titles, `--list` to see slugs. Load the results via **Upload MP4** — local files track faster and never hit CORS issues.

## Troubleshooting

- **"This stream blocks pixel access (CORS)"** — a rare archive.org mirror config; download the MP4 from the linked item page and load it via Upload MP4.
- **No skeleton appears** — pose detection needs a reasonably clear, well-lit human figure; very wide crowd shots (e.g., Odessa Steps) track best when one figure dominates the frame. Try the Heavy model.
- **Scene starts at the wrong moment** — prints differ between archive.org transfers; timestamps are approximate. Scrub with the video controls.

## Export JSON schema (v1)

```jsonc
{
  "source": { "name": "...", "template": { "title": "...", "director": "...", "year": 1922, "scene": "..." } },
  "coordinateSpace": {
    "world": "meters, hip-centered, y-up (MediaPipe world landmarks, y/z flipped)",
    "root":  "stage translation from normalized hip midpoint; x right, z toward camera"
  },
  "landmarkNames": ["nose", "...", "right_foot_index"],   // 33 BlazePose joints
  "stats": { "durationSec": 12.4, "avgFps": 27.3, "pathLengthStageUnits": 3.1, "stageBounds": { "x": [-0.8, 0.9], "z": [-0.2, 1.1] } },
  "frames": [ { "t": 0.033, "root": [0.12, 0.92, 0.31], "world": [[x, y, z, visibility], "... × 33"] } ]
}
```
