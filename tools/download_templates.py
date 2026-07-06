#!/usr/bin/env python3
"""Download the CineMotion Studio template films from the Internet Archive.

Every title fetched by this script is in the US public domain, so downloading
and keeping local copies is legal. Copyrighted films (and YouTube rips) are
deliberately NOT supported here.

Usage:
    python3 tools/download_templates.py                 # full films -> media/templates/
    python3 tools/download_templates.py --clips         # iconic scene only (needs ffmpeg)
    python3 tools/download_templates.py --only nosferatu metropolis
    python3 tools/download_templates.py --list

Downloads resume if interrupted. Files land in media/templates/ (gitignored —
keep large video files out of the repo).
"""
import argparse
import json
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

# slug -> (archive.org item id, scene start [s], clip length [s], title)
TEMPLATES = {
    "trip-to-the-moon":   ("1902-a-trip-to-the-moon", 250, 90, "A Trip to the Moon (1902, Melies)"),
    "great-train-robbery": ("TheGreatTrainRobbery1903", 300, 90, "The Great Train Robbery (1903, Porter)"),
    "caligari":           ("TheCabinetOfDr.Caligari1920SilentMovieHorror", 1200, 90, "The Cabinet of Dr. Caligari (1920, Wiene)"),
    "nosferatu":          ("nosferatu_1922", 4980, 90, "Nosferatu (1922, Murnau)"),
    "sherlock-jr":        ("sherlock-jr-buster-keaton-1924", 1800, 120, "Sherlock Jr. (1924, Keaton)"),
    "potemkin":           ("BattleshipPotemkin1925", 2760, 180, "Battleship Potemkin (1925, Eisenstein)"),
    "the-general":        ("the-general-keaton-and-bruckman-1926-high-quality-1080p-t-o-p-swu-fc", 1500, 120, "The General (1926, Keaton)"),
    "metropolis":         ("Metropolis1927EnglishVersion", 150, 120, "Metropolis (1927, Lang)"),
    "his-girl-friday":    ("HisGirlFriday1940", 120, 120, "His Girl Friday (1940, Hawks)"),
    "notld":              ("night-of-the-living-dead_1968", 360, 120, "Night of the Living Dead (1968, Romero)"),
}

OUT_DIR = Path(__file__).resolve().parent.parent / "media" / "templates"


def pick_mp4(files):
    """Same heuristic as the app: prefer the small 512Kb derivative."""
    mp4s = [f for f in files if f.get("name", "").lower().endswith(".mp4")]
    if not mp4s:
        return None

    def score(f):
        fmt = f.get("format", "").lower()
        if "512kb" in fmt:
            return 3
        if "h.264" in fmt or "mpeg4" in fmt:
            return 2
        return 1

    mp4s.sort(key=lambda f: (-score(f), int(f.get("size", 0) or 0)))
    return mp4s[0]


def fetch_meta(item_id):
    with urllib.request.urlopen(f"https://archive.org/metadata/{item_id}", timeout=60) as r:
        return json.load(r)


def download(url, dest: Path):
    """curl with resume when available, else urllib."""
    if shutil.which("curl"):
        subprocess.run(["curl", "-L", "-C", "-", "-o", str(dest), url], check=True)
    else:
        with urllib.request.urlopen(url, timeout=120) as r, open(dest, "wb") as f:
            shutil.copyfileobj(r, f)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--clips", action="store_true", help="trim to the iconic scene with ffmpeg instead of keeping the full film")
    ap.add_argument("--only", nargs="*", metavar="SLUG", help="limit to these template slugs")
    ap.add_argument("--list", action="store_true", help="list available templates and exit")
    args = ap.parse_args()

    if args.list:
        for slug, (_, start, dur, title) in TEMPLATES.items():
            print(f"{slug:20s} {title}  (scene @ {start}s, clip {dur}s)")
        return

    if args.clips and not shutil.which("ffmpeg"):
        sys.exit("--clips needs ffmpeg on PATH (https://ffmpeg.org). Run without --clips for full films.")

    wanted = args.only or list(TEMPLATES)
    unknown = [s for s in wanted if s not in TEMPLATES]
    if unknown:
        sys.exit(f"Unknown slug(s): {', '.join(unknown)} — use --list to see options.")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for slug in wanted:
        item_id, start, dur, title = TEMPLATES[slug]
        print(f"\n=== {title} ===")
        try:
            meta = fetch_meta(item_id)
            best = pick_mp4(meta.get("files", []))
            if not best:
                print(f"  no MP4 found — check https://archive.org/details/{item_id}")
                continue
            url = f"https://archive.org/download/{item_id}/{urllib.parse.quote(best['name'])}"
            full = OUT_DIR / f"{slug}.mp4"
            size_mb = int(best.get("size", 0) or 0) / 1048576
            print(f"  {best['name']} ({size_mb:.0f} MB)")
            download(url, full)
            if args.clips:
                clip = OUT_DIR / f"{slug}.scene.mp4"
                subprocess.run(
                    ["ffmpeg", "-y", "-ss", str(start), "-i", str(full), "-t", str(dur),
                     "-c:v", "libx264", "-preset", "fast", "-crf", "23", "-an", str(clip)],
                    check=True)
                full.unlink()
                print(f"  -> {clip.name} (scene @ {start}s, {dur}s)")
            else:
                print(f"  -> {full.name}")
        except Exception as e:  # keep going: one broken item shouldn't stop the batch
            print(f"  FAILED: {e}")

    print("\nDone. Load the files in CineMotion Studio via 'Upload MP4'.")


if __name__ == "__main__":
    main()
