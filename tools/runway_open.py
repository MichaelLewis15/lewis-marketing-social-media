#!/usr/bin/env python3
"""Put a Runway Howie clip in front of a finished engine video as a cold open, with the post's hook on top.

usage: python3 tools/runway_open.py CLIP.mp4 VIDEO_DIR "Hook line one|line two" [--sizes 916,169] [--box916 x,y,maxw]
Writes VIDEO_DIR/v916-ro.mp4 and v169-ro.mp4 (+ cover916-ro.jpg, cover169-ro.jpg). Originals are kept.
- 9:16: the clip fills the frame; hook text sits in the 9:16 safe zone (y 300+, x < 940).
- 16:9: the clip sits centered over a blurred, enlarged copy of itself; hook text on the left.
- Clip audio (ambience) is lowered and crossfades into the engine video's own audio. -14 LUFS like the engine.
"""
import os, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "daily-social", "engine"))
from PIL import Image, ImageDraw, ImageFilter
from graphics2 import OUTF

XF = 0.35  # crossfade seconds


def dur(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p],
                                capture_output=True, text=True).stdout)


def text_png(lines, W, H, box, size, out):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); x0, y0, maxw = box
    f = OUTF(size)
    while max(f.getlength(l) for l in lines) > maxw and size > 40:
        size -= 4; f = OUTF(size)
    asc, desc = f.getmetrics(); lh = int((asc + desc) * 1.05); hgt = lh * len(lines)
    pad = int(lh * .35); w = int(max(f.getlength(l) for l in lines))
    plate = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(plate)
    d.rounded_rectangle((x0 - pad, y0 - pad * .7, x0 + w + pad, y0 + hgt + pad * .5), radius=pad, fill=(11, 31, 51, 200))
    im.alpha_composite(plate.filter(ImageFilter.GaussianBlur(1)))
    d = ImageDraw.Draw(im)
    for i, l in enumerate(lines):
        d.text((x0, y0 + i * lh), l, font=f, fill=(255, 255, 255, 255) if i == 0 else (244, 197, 66, 255))
    im.save(out)


def build(clip, vdir, lines, size, box916=(70, 330, 470)):
    src = os.path.join(vdir, f"v{size}.mp4"); out = os.path.join(vdir, f"v{size}-ro.mp4")
    W, H = (1080, 1920) if size == "916" else (1920, 1080)
    tmp = tempfile.mkdtemp(); png = f"{tmp}/t.png"
    if size == "916":
        text_png(lines, W, H, box916, 92, png)  # default stays left of the door sign; --box916 x,y,w to move it
        vclip = f"[0:v]scale={W}:{H}:flags=lanczos,fps=30,setsar=1,format=yuv420p[c0]"
    else:
        text_png(lines, W, H, (110, 400, 560), 84, png)
        vclip = (f"[0:v]split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:2,eq=brightness=-0.12[bg];"
                 f"[b]scale=-2:{H}:flags=lanczos[fg];[bg][fg]overlay=x={W}-w-170:y=0,fps=30,setsar=1,format=yuv420p[c0]")
    cd, vd = dur(clip), dur(src)
    fc = (f"{vclip};[c0][2:v]overlay=0:0:enable='gte(t,0.25)'[c1];"
          f"[1:v]fps=30,setsar=1,format=yuv420p[v1];[c1][v1]xfade=transition=fade:duration={XF}:offset={cd - XF:.3f}[v];"
          f"[0:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.6[a0];[1:a]aresample=44100,aformat=channel_layouts=stereo[a1];"
          f"[a0][a1]acrossfade=d={XF}[am];[am]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=44100[a]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", clip, "-i", src, "-loop", "1", "-t", f"{cd:.3f}", "-i", png,
                    "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out], check=True)
    cov = os.path.join(vdir, f"cover{size}-ro.jpg")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{cd - 0.6:.2f}", "-i", out, "-frames:v", "1", "-q:v", "3", cov], check=True)
    print(out, f"{dur(out):.2f}s (engine {vd:.2f}s + clip {cd:.2f}s)")


if __name__ == "__main__":
    clip, vdir, hook = sys.argv[1], sys.argv[2], sys.argv[3]
    sizes = sys.argv[sys.argv.index("--sizes") + 1].split(",") if "--sizes" in sys.argv else ["916", "169"]
    box = tuple(int(v) for v in sys.argv[sys.argv.index("--box916") + 1].split(",")) if "--box916" in sys.argv else (70, 330, 470)
    for s in sizes:
        build(clip, vdir, hook.split("|"), s, box)
