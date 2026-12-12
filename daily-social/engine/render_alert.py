"""SEO / Google update alert graphic for Lewis Marketing (first used Dec 12, 2026: "areas served" footers and the Dec 2026 spam update).

usage: python3 render_alert.py spec.json [repo_root]
Writes <repo_root>/daily/x/<id>/s1.png (1080x1350 feed) and gbp.png (1200x900).

spec = {
  "id": "2026-12-13-areas-served",
  "eyebrow": "GOOGLE SPAM UPDATE · DEC 8-9",
  "head": [["Is your “Areas Served”", "ink"], ["footer hurting you?", "blue"]],
  "sub": "...",
  "mock_label": "WEBSITE FOOTER", "mock_title": "Areas served:", "mock_list": "City · City · ...", "stamp": "KEYWORD STUFFING",
  "points": [["What Google says", "..."], ...],   # 2-3
  "cta": "Check your footer today", "footnote": "Source: ..."
}
Only say what the sources say. Realistic Howie (howie-real) pointing at the warning.
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from PIL import Image, ImageDraw
from graphics2 import P, W, H, INK, TEXT, WHITE, HEAD, BODY, SEMI, wrap, card
from layouts import canvas, radial, dots, logo, fit_head, draw_head, pill, finish, NAVY, SUN, SKY

RED = (226, 62, 62)


def _howie(size, pose="pointL"):
    hi = Image.open(os.path.join(HERE, "howie-real", f"howie-real-{pose}.png")).convert("RGBA")
    bb = hi.split()[-1].point(lambda v: 255 if v > 200 else 0).getbbox()
    hi = hi.crop((bb[0] - 40, bb[1], bb[2] + 40, min(hi.height, bb[3] + 30)))
    import numpy as np
    a = np.asarray(hi.split()[-1], np.float32); h_, w_ = a.shape; x = np.arange(w_); y = np.arange(h_)
    fx = np.clip(np.minimum(x, w_ - 1 - x) / 60, 0, 1)[None, :]; fy = np.clip((h_ - 1 - y) / 30, 0, 1)[:, None]
    a = np.where(a > 200, a, a * fx * fy); hi.putalpha(Image.fromarray(a.astype(np.uint8)))
    hh = P(size); return hi.resize((int(hi.width * hh / hi.height), hh), Image.LANCZOS)


def _mock(im, s, x0, y0, x1, y1, fs=1.0):
    """a website footer with an 'Areas served' keyword list, stamped"""
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((P(x0), P(y0), P(x1), P(y1)), radius=P(18), fill=(22, 34, 58), outline=(70, 88, 118), width=P(2))
    for i, c in enumerate(((255, 95, 87), (254, 188, 46), (40, 200, 64))):
        d.ellipse((P(x0 + 22 + i * 26), P(y0 + 18), P(x0 + 38 + i * 26), P(y0 + 34)), fill=c)
    ty = y0 + 56
    d.text((P(x0 + 26), P(ty)), s.get("mock_label", "WEBSITE FOOTER"), font=SEMI(int(17 * fs)), fill=(150, 166, 190)); ty += 32 * fs
    d.text((P(x0 + 26), P(ty)), s.get("mock_title", "Areas served:"), font=HEAD(int(26 * fs)), fill=SUN); ty += 38 * fs
    for ln in wrap(s["mock_list"], BODY(int(22 * fs)), P(x1 - x0 - 52))[:5]:
        d.text((P(x0 + 26), P(ty)), ln, font=BODY(int(22 * fs)), fill=(214, 222, 234)); ty += 31 * fs
    # rotated stamp
    st = s.get("stamp", "KEYWORD STUFFING"); f = HEAD(int(40 * fs)); tw = d.textlength(st, font=f) + P(48); th = P(int(70 * fs))
    lay = Image.new("RGBA", (int(tw), int(th)), (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
    ld.rounded_rectangle((P(3), P(3), tw - P(3), th - P(3)), radius=P(10), outline=RED + (235,), width=P(5))
    ld.text((tw / 2, th / 2), st, font=f, fill=RED + (235,), anchor="mm")
    lay = lay.rotate(9, expand=True, resample=Image.BICUBIC)
    im.alpha_composite(lay, (int(P((x0 + x1) / 2) - lay.width / 2), int(P(y1 - 20 * fs) - lay.height)))


def render(s, out):
    im = canvas(NAVY); radial(im, 240, 260, 560, SKY, 60); radial(im, 960, 1250, 420, RED, 30); dots(im, (255, 255, 255), 18)
    d = ImageDraw.Draw(im); L = 64
    y = pill(d, L, 64, s["eyebrow"], RED, WHITE, 22) + 22
    size = fit_head(s["head"], 950, 220, 92)
    y = draw_head(d, s["head"], L, y, size, {"ink": WHITE, "blue": SUN, "dark": SKY}) + 6
    for ln in wrap(s.get("sub", ""), BODY(29), P(950))[:3]:
        d.text((P(L), P(y)), ln, font=BODY(29), fill=(214, 222, 234)); y += 40
    y += 18
    _mock(im, s, L, y, W - L, y + 300); y += 320
    d = ImageDraw.Draw(im)
    for head, body in s["points"][:3]:
        lines = wrap(body, BODY(24), P(W - 2 * L - 300 - 56))[:3]; h = 30 + 34 + len(lines) * 32 + 18
        card(im, (L, y, W - L - 300, y + h), radius=20); d = ImageDraw.Draw(im)
        d.text((P(L + 28), P(y + 22)), head.upper(), font=HEAD(26), fill=INK)
        yy = y + 62
        for ln in lines: d.text((P(L + 28), P(yy)), ln, font=BODY(24), fill=TEXT); yy += 32
        y += h + 14
    fy = H - 150
    for ln in wrap(s.get("footnote", ""), BODY(17), P(640))[:3]: d.text((P(L), P(fy)), ln, font=BODY(17), fill=(170, 184, 204)); fy += 23
    logo(im, True, L, H - 68, 220)
    hi = _howie(330, "pointL"); im.alpha_composite(hi, (P(W - 160) - hi.width // 2, P(H - 24) - hi.height))
    return finish(im, out)


def render_gbp(s, out, GW=1200, GH=900):
    im = Image.new("RGBA", (P(GW), P(GH)), NAVY + (255,)); radial(im, 240, 240, 520, SKY, 60)
    d = ImageDraw.Draw(im); L = 56
    y = pill(d, L, 48, s["eyebrow"], RED, WHITE, 20) + 18
    size = fit_head(s["head"], 760, 150, 70)
    y = draw_head(d, s["head"], L, y, size, {"ink": WHITE, "blue": SUN, "dark": SKY}) + 14
    _mock(im, s, L, y, GW - 330, y + 280, 0.95); y += 300
    d = ImageDraw.Draw(im)
    for ln in wrap(s.get("cta", ""), HEAD(34), P(GW - 400))[:2]: d.text((P(L), P(y)), ln, font=HEAD(34), fill=SUN); y += 42
    y += 8
    for head, body in s["points"][1:3]:
        d.text((P(L), P(y)), head.upper(), font=HEAD(22), fill=WHITE); y += 30
        for ln in wrap(body, BODY(21), P(GW - 420))[:2]: d.text((P(L), P(y)), ln, font=BODY(21), fill=(214, 222, 234)); y += 28
        y += 10
    for i, ln in enumerate(wrap(s.get("footnote", ""), BODY(15), P(800))[:2]): d.text((P(L), P(GH - 56 + i * 20)), ln, font=BODY(15), fill=(170, 184, 204))
    lg = Image.open(os.path.join(HERE, "logo_white.png")).convert("RGBA"); lw = P(200)
    lg = lg.resize((lw, int(lw * lg.height / lg.width)), Image.LANCZOS); im.alpha_composite(lg, (P(GW - 56) - lg.width, P(44)))
    hi = _howie(330, "pointL"); im.alpha_composite(hi, (P(GW - 150) - hi.width // 2, P(GH - 70) - hi.height))
    im.convert("RGB").resize((GW, GH), Image.LANCZOS).save(out, optimize=True); return out


if __name__ == "__main__":
    spec = json.load(open(sys.argv[1])); root = sys.argv[2] if len(sys.argv) > 2 else os.path.abspath(os.path.join(HERE, "..", ".."))
    od = os.path.join(root, "daily", "x", spec["id"]); os.makedirs(od, exist_ok=True)
    print(render(spec, os.path.join(od, "s1.png"))); print(render_gbp(spec, os.path.join(od, "gbp.png")))
