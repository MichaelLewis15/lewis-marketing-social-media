"""Howie's screen face as a texture, same drawing as howie.js drawFace (196x130 units), with real glow."""
import sys, math
from PIL import Image, ImageDraw, ImageFilter

def face(out, mouth="smile", K=8):
    W, H = 196 * K, 130 * K
    im = Image.new("RGB", (W, H)); px = im.load()
    for y in range(0, H, 2):  # radial gradient #173A6E -> #0A1D3F -> #030A1A centred at (68,32), r 166
        for x in range(0, W, 2):
            r = math.hypot(x / K - 68, y / K - 32) / 166
            c = [(0x17, 0x3A, 0x6E), (0x0A, 0x1D, 0x3F), (0x03, 0x0A, 0x1A)]
            if r < .55: t = r / .55; a, b = c[0], c[1]
            else: t = min(1, (r - .55) / .45); a, b = c[1], c[2]
            col = tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))
            for dy in (0, 1):
                for dx in (0, 1):
                    if x + dx < W and y + dy < H: px[x + dx, y + dy] = col
    glow = Image.new("RGB", (W, H)); g = ImageDraw.Draw(glow); top = Image.new("RGBA", (W, H)); d = ImageDraw.Draw(top)
    T = lambda x, y: ((x - 112) * K, (y - 68) * K)
    def arc_eye(dr, cx, col, w):
        if mouth == "serious":
            dr.line([T(cx - 19, 134), T(cx + 19, 134)], fill=col, width=int(w * K)); return
        pts = [T(cx - 19, 142), T(cx - 19, 128.7)] + [T(cx + 19 * math.cos(a), 128.7 - 19 * math.sin(a)) for a in [math.pi - k * math.pi / 40 for k in range(41)]] + [T(cx + 19, 142)]
        dr.line(pts, fill=col, width=int(w * K), joint="curve")
    if mouth != "serious":
        for cx in (144, 276):
            x, y = T(cx, 170); g.ellipse((x - 11 * K, y - 7 * K, x + 11 * K, y + 7 * K), fill=(255, 120, 150))
            d.ellipse((x - 9 * K, y - 5 * K, x + 9 * K, y + 5 * K), fill=(255, 157, 179, 210))
    for cx in (168, 252):
        arc_eye(g, cx, (92, 200, 245), 16); arc_eye(d, cx, (166, 233, 255, 255), 11)
        if mouth != "serious":
            x, y = T(cx, 128.7); r = 16 * K
            d.arc((x - r, y - r, x + r, y + r), 198, 261, fill=(255, 255, 255, 230), width=3 * K)
    def mouth_path(n=30):
        if mouth == "open":
            q = lambda p0, p1, p2: [(p0[0] * (1 - t) ** 2 + 2 * p1[0] * (1 - t) * t + p2[0] * t * t, p0[1] * (1 - t) ** 2 + 2 * p1[1] * (1 - t) * t + p2[1] * t * t) for t in [k / n for k in range(n + 1)]]
            return q((184, 158), (186, 186), (209, 186)) + q((209, 186), (230, 186), (236, 160))
        q = lambda p0, p1, p2: [(p0[0] * (1 - t) ** 2 + 2 * p1[0] * (1 - t) * t + p2[0] * t * t, p0[1] * (1 - t) ** 2 + 2 * p1[1] * (1 - t) * t + p2[1] * t * t) for t in [k / n for k in range(n + 1)]]
        return q((186, 160), (188, 178), (208, 178)) + q((208, 178), (222, 178), (232, 168))
    if mouth == "serious":
        g.line([T(190, 172), T(230, 172)], fill=(244, 197, 66), width=14 * K); d.line([T(192, 172), T(228, 172)], fill=(255, 215, 94, 255), width=8 * K)
    elif mouth == "open":
        pts = [T(*p) for p in mouth_path()]; g.polygon(pts, fill=(244, 197, 66)); d.polygon(pts, fill=(255, 215, 94, 255))
        tq = [T(196, 176), T(209, 181), T(222, 176), T(209, 172)]; d.polygon(tq, fill=(255, 143, 168, 255))
    else:
        pts = [T(*p) for p in mouth_path()]; g.line(pts, fill=(244, 197, 66), width=14 * K, joint="curve"); d.line(pts, fill=(255, 215, 94, 255), width=8 * K, joint="curve")
    glow = glow.filter(ImageFilter.GaussianBlur(12 * K / 4))
    im = Image.fromarray(__import__("numpy").clip(__import__("numpy").asarray(im, dtype="int16") + __import__("numpy").asarray(glow, dtype="int16") * 0.9, 0, 255).astype("uint8"))
    im = im.convert("RGBA"); im.alpha_composite(top)
    im.convert("RGB").save(out)

if __name__ == "__main__":
    face(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "smile")
