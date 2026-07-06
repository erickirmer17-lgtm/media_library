#!/usr/bin/env python3
"""CineMotion Studio local server with link ingestion.

Serves the app AND downloads videos server-side so any direct video link
works without CORS restrictions:

    python3 tools/serve.py            # http://localhost:8080
    python3 tools/serve.py 9000       # custom port

The app's URL box calls /fetch?url=<video url>; the file is downloaded to
media/cache/ and the app loads it same-origin. Supported: direct video file
URLs (.mp4/.webm/.mov/...) and archive.org item pages. Streaming platforms
(YouTube, Vimeo, ...) are not supported — use direct file links or your own
legally obtained media.
"""
import hashlib
import json
import re
import sys
import urllib.parse
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "media" / "cache"
VIDEO_EXT = (".mp4", ".webm", ".mov", ".m4v", ".mkv", ".avi", ".ogv")
BLOCKED_HOSTS = re.compile(
    r"(youtube\.com|youtu\.be|vimeo\.com|netflix\.com|tiktok\.com|"
    r"instagram\.com|facebook\.com|twitch\.tv|dailymotion\.com)", re.I)


def pick_archive_mp4(item_id):
    with urllib.request.urlopen(f"https://archive.org/metadata/{item_id}", timeout=60) as r:
        meta = json.load(r)
    mp4s = [f for f in meta.get("files", []) if f.get("name", "").lower().endswith(".mp4")]
    if not mp4s:
        return None

    def score(f):
        fmt = f.get("format", "").lower()
        return 3 if "512kb" in fmt else 2 if ("h.264" in fmt or "mpeg4" in fmt) else 1

    mp4s.sort(key=lambda f: (-score(f), int(f.get("size", 0) or 0)))
    return f"https://archive.org/download/{item_id}/{urllib.parse.quote(mp4s[0]['name'])}"


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(ROOT), **kw)

    def send_json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != "/fetch":
            return super().do_GET()

        url = urllib.parse.parse_qs(parsed.query).get("url", [""])[0].strip()
        if not url.startswith(("http://", "https://")):
            return self.send_json(400, {"ok": False, "error": "Not a valid http(s) URL."})
        if BLOCKED_HOSTS.search(url):
            return self.send_json(400, {"ok": False, "error":
                "Streaming platforms aren't supported (copyright/ToS). "
                "Use a direct video file URL, an archive.org page, or upload a local file."})

        # archive.org item page -> resolve to its best MP4
        m = re.search(r"archive\.org/(?:details|metadata)/([^/?#]+)", url)
        if m:
            try:
                url = pick_archive_mp4(m.group(1))
            except Exception as e:
                return self.send_json(502, {"ok": False, "error": f"archive.org lookup failed: {e}"})
            if not url:
                return self.send_json(404, {"ok": False, "error": "No MP4 found in that archive.org item."})

        try:
            CACHE.mkdir(parents=True, exist_ok=True)
            req = urllib.request.Request(url, headers={"User-Agent": "CineMotionStudio/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                ctype = r.headers.get("Content-Type", "")
                path_part = urllib.parse.urlparse(url).path.lower()
                ext = next((e for e in VIDEO_EXT if path_part.endswith(e)), None)
                if not ext and ctype.startswith("video/"):
                    ext = "." + (ctype.split("/", 1)[1].split(";")[0] or "mp4")
                if not ext:
                    return self.send_json(400, {"ok": False, "error":
                        f"URL doesn't look like a video file (Content-Type: {ctype or 'unknown'})."})
                name = hashlib.sha1(url.encode()).hexdigest()[:12] + ext
                dest = CACHE / name
                if not dest.exists():  # cached from a previous fetch
                    tmp = dest.with_suffix(dest.suffix + ".part")
                    with open(tmp, "wb") as f:
                        while chunk := r.read(1 << 20):
                            f.write(chunk)
                    tmp.rename(dest)
            self.send_json(200, {"ok": True, "path": f"media/cache/{name}",
                                 "bytes": dest.stat().st_size})
        except Exception as e:
            self.send_json(502, {"ok": False, "error": f"Download failed: {e}"})

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    print(f"CineMotion Studio -> http://localhost:{port}  (Ctrl-C to stop)")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
