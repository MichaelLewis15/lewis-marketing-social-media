#!/usr/bin/env python3
"""Draws the Epiphany night sky (deep green to midnight, small stars, one bright star) used by the Jan 6 reel."""
import sys, random, math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
W, H = 1300, 2300
out = sys.argv[1]
y = np.linspace(0, 1, H)[:, None]
top = np.array([11, 22, 30]); bot = np.array([31, 54, 45])
img = (top * (1 - y) + bot * y)[:, None, :].repeat(W, 1).reshape(H, W, 3)
im = Image.fromarray(img.astype("uint8"))
d = ImageDraw.Draw(im)
rnd = random.Random(6)
for _ in range(420):
    x, yy = rnd.randrange(W), rnd.randrange(int(H * .75)); r = rnd.choice([1, 1, 1, 2, 2, 3]); a = rnd.randint(120, 255)
    d.ellipse([x - r, yy - r, x + r, yy + r], fill=(a, a, int(a * .92)))
glow = Image.new("RGB", (W, H), (0, 0, 0)); g = ImageDraw.Draw(glow)
cx, cy = int(W * .62), int(H * .30)
for r, c in ((420, (60, 48, 20)), (260, (120, 96, 40)), (140, (199, 154, 69)), (60, (240, 220, 174))):
    g.ellipse([cx - r, cy - r, cx + r, cy + r], fill=c)
glow = glow.filter(ImageFilter.GaussianBlur(90))
im = Image.fromarray(np.clip(np.asarray(im).astype(int) + np.asarray(glow).astype(int), 0, 255).astype("uint8"))
d = ImageDraw.Draw(im)
def star(cx, cy, R, r, n=4, fill=(255, 246, 220)):
    pts = []
    for i in range(n * 2):
        ang = math.pi / n * i - math.pi / 2; rad = R if i % 2 == 0 else r
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    d.polygon(pts, fill=fill)
star(cx, cy, 150, 20); star(cx, cy, 70, 14, 4, (255, 255, 255))
# low hills along the bottom
d.polygon([(0, H), (0, int(H * .86)), (W * .3, int(H * .82)), (W * .55, int(H * .87)), (W * .8, int(H * .83)), (W, int(H * .86)), (W, H)], fill=(18, 33, 27))
im.save(out, quality=92)
