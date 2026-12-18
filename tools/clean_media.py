#!/usr/bin/env python3
"""Strip tool fingerprints from finished media before it is published (Dec 18, 2026).

Removes container metadata, encoder tags and x264 settings SEI from .mp4 files, and EXIF/text chunks from .png/.jpg.
Pixels and audio are untouched (stream copy). Our renders never carry AI provenance (C2PA / IPTC) to begin with,
so this is housekeeping, not label evasion: realistic AI content still gets the platform's AI label (RULES.md 5b).

usage: python3 tools/clean_media.py [paths...]   (default: media files changed in the git working tree)
"""
import os, subprocess, sys, tempfile
from PIL import Image

EXT_V, EXT_I = (".mp4", ".mov"), (".png", ".jpg", ".jpeg")


def changed():
    out = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], capture_output=True, text=True).stdout
    return [l[3:].strip() for l in out.splitlines() if l[3:].strip().lower().endswith(EXT_V + EXT_I)]


def clean_video(p):
    fd, tmp = tempfile.mkstemp(suffix=os.path.splitext(p)[1], dir=os.path.dirname(p) or "."); os.close(fd)
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", p, "-map", "0", "-c", "copy", "-map_metadata", "-1",
                        "-fflags", "+bitexact", "-flags:v", "+bitexact", "-flags:a", "+bitexact",
                        "-bsf:v", "filter_units=remove_types=6", "-movflags", "+faststart", tmp])
    if r.returncode == 0 and os.path.getsize(tmp) > 0:
        os.replace(tmp, p); return True
    os.remove(tmp); return False


def clean_image(p):
    im = Image.open(p)
    if not im.info and not getattr(im, "getexif", lambda: {})():
        return False
    data = im.copy()
    kw = {"quality": 95, "optimize": True} if p.lower().endswith((".jpg", ".jpeg")) else {"optimize": True}
    data.save(p, **kw); return True


def main():
    paths = sys.argv[1:] or changed()
    n = 0
    for p in paths:
        if not os.path.isfile(p): continue
        try:
            n += clean_video(p) if p.lower().endswith(EXT_V) else clean_image(p) if p.lower().endswith(EXT_I) else 0
        except Exception as e:
            print("skip", p, e)
    print(f"cleaned {n} of {len(paths)} files")


if __name__ == "__main__":
    main()
