"""Website launch graphic: laptop + phone mockups of a real site screenshot, 3 feature cards, realistic Howie.
First used Dec 16, 2026 (Stokes Realty relaunch).

usage: python3 render_launch.py spec.json [repo_root]  ->  daily/x/<id>/feed.png (1080x1350) and gbp.png (1200x900)
spec = {"id", "eyebrow", "head": [[text, "ink"|"blue"], ...], "points": [[title, body], ...] (3),
        "url", "desktop": path, "mobile": path, "mobileCrop": [top, bottom], "pose": "pointL"}
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from PIL import Image, ImageDraw, ImageFilter
from graphics2 import P, INK, TEXT, WHITE, HEAD, BODY, wrap, card
from layouts import radial, fit_head, draw_head, pill, NAVY, SUN, SKY
from render_alert import _howie


def _shadow(im, box, r, blur=24, alpha=110, off=14):
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0)); ImageDraw.Draw(sh).rounded_rectangle(
        (box[0], box[1] + P(off), box[2], box[3] + P(off)), radius=r, fill=(0, 0, 0, alpha))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(P(blur))))


def _rounded(img, r):
    m = Image.new("L", img.size, 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, img.width - 1, img.height - 1), radius=r, fill=255)
    img = img.convert("RGBA"); img.putalpha(m); return img


def laptop(im, s, x, y, sw):
    """screen width sw (unscaled px); returns bottom y"""
    src = Image.open(s["desktop"]).convert("RGB"); t, btm = s.get("desktopCrop", [0, src.height]); src = src.crop((0, t, src.width, btm)); sh = int(sw * src.height / src.width); b = 14
    box = (P(x - b), P(y - b), P(x + sw + b), P(y + sh + b))
    _shadow(im, box, P(18)); d = ImageDraw.Draw(im)
    d.rounded_rectangle(box, radius=P(18), fill=(18, 22, 30), outline=(92, 104, 124), width=P(2))
    im.alpha_composite(_rounded(src.resize((P(sw), P(sh)), Image.LANCZOS), P(4)), (P(x), P(y)))
    by = y + sh + b; d = ImageDraw.Draw(im)
    d.polygon([(P(x - b - 46), P(by + 18)), (P(x + sw + b + 46), P(by + 18)), (P(x + sw + b), P(by)), (P(x - b), P(by))], fill=(176, 186, 200))
    d.rounded_rectangle((P(x - b - 46), P(by + 14), P(x + sw + b + 46), P(by + 26)), radius=P(6), fill=(140, 150, 166))
    d.rounded_rectangle((P(x + sw / 2 - 50), P(by), P(x + sw / 2 + 50), P(by + 8)), radius=P(4), fill=(120, 130, 146))
    return by + 26


def phone(im, s, x, y, pw):
    src = Image.open(s["mobile"]).convert("RGB"); t, btm = s.get("mobileCrop", [0, src.height]); src = src.crop((0, t, src.width, btm))
    ph = int(pw * src.height / src.width); b = 9
    box = (P(x - b), P(y - b), P(x + pw + b), P(y + ph + b))
    _shadow(im, box, P(34), blur=20, alpha=140); d = ImageDraw.Draw(im)
    d.rounded_rectangle(box, radius=P(34), fill=(14, 16, 22), outline=(110, 120, 140), width=P(2))
    im.alpha_composite(_rounded(src.resize((P(pw), P(ph)), Image.LANCZOS), P(26)), (P(x), P(y)))
    d = ImageDraw.Draw(im); d.rounded_rectangle((P(x + pw / 2 - 30), P(y + 6), P(x + pw / 2 + 30), P(y + 20)), radius=P(7), fill=(14, 16, 22))
    return y + ph + b


def cards(im, s, x, y, cw, tsize=27, bsize=21, gap=12):
    for i, (t, b) in enumerate(s["points"][:3]):
        lines = wrap(b, BODY(bsize), P(cw - 104))[:2]; h = 24 + tsize + 10 + len(lines) * (bsize + 7) + 14
        card(im, (x, y, x + cw, y + h), radius=20); d = ImageDraw.Draw(im)
        d.ellipse((P(x + 20), P(y + 20), P(x + 66), P(y + 66)), fill=SKY); d.text((P(x + 43), P(y + 43)), str(i + 1), font=HEAD(26), fill=WHITE, anchor="mm")
        d.text((P(x + 86), P(y + 18)), t, font=HEAD(tsize), fill=INK); yy = y + 24 + tsize + 6
        for ln in lines: d.text((P(x + 86), P(yy)), ln, font=BODY(bsize), fill=TEXT); yy += bsize + 7
        y += h + gap
    return y


def bg(GW, GH):
    im = Image.new("RGBA", (P(GW), P(GH)), NAVY + (255,)); radial(im, GW * .25, GH * .2, GW * .55, SKY, 60); radial(im, GW * .9, GH * .85, GW * .4, SKY, 35); return im


def logo(im, GW, w=210, y=48):
    lg = Image.open(os.path.join(HERE, "logo_white.png")).convert("RGBA"); lw = P(w)
    lg = lg.resize((lw, int(lw * lg.height / lg.width)), Image.LANCZOS); im.alpha_composite(lg, (P(GW - 56) - lg.width, P(y)))


def render_feed(s, out, GW=1080, GH=1350):
    im = bg(GW, GH); d = ImageDraw.Draw(im); L = 56
    y = pill(d, L, 52, s["eyebrow"], SUN, NAVY, 20) + 20; logo(im, GW)
    size = fit_head(s["head"], GW - 2 * L, 200, 84)
    y = draw_head(d, s["head"], L, y, size, {"ink": WHITE, "blue": SUN, "dark": SKY}) + 40
    ly = laptop(im, s, L + 30, y, 680)
    phone(im, s, GW - L - 230, y + 40, 210)
    y = max(ly, y) + 30
    cards(im, s, L, y, GW - 2 * L - 280)
    hi = _howie(350, s.get("pose", "pointL")); im.alpha_composite(hi, (P(GW - 150) - hi.width // 2, P(GH - 70) - hi.height))
    d = ImageDraw.Draw(im); d.text((P(L), P(GH - 54)), s["url"], font=HEAD(28), fill=SUN)
    im.convert("RGB").resize((GW, GH), Image.LANCZOS).save(out, optimize=True); return out


def render_gbp(s, out, GW=1200, GH=900):
    im = bg(GW, GH); d = ImageDraw.Draw(im); L = 52
    y = pill(d, L, 44, s["eyebrow"], SUN, NAVY, 19) + 16; logo(im, GW, 190, 40)
    size = fit_head(s["head"], 640, 150, 64)
    y = draw_head(d, s["head"], L, y, size, {"ink": WHITE, "blue": SUN, "dark": SKY}) + 22
    cards(im, s, L, y, 600, tsize=24, bsize=19, gap=10)
    ly = laptop(im, s, 700, 200, 440)
    phone(im, s, 1030, 330, 130)
    hi = _howie(300, s.get("pose", "pointL")); im.alpha_composite(hi, (P(900) - hi.width // 2, P(GH - 40) - hi.height))
    d = ImageDraw.Draw(im); d.text((P(L), P(GH - 56)), s["url"], font=HEAD(26), fill=SUN)
    im.convert("RGB").resize((GW, GH), Image.LANCZOS).save(out, optimize=True); return out


if __name__ == "__main__":
    spec = json.load(open(sys.argv[1])); root = sys.argv[2] if len(sys.argv) > 2 else os.path.abspath(os.path.join(HERE, "..", ".."))
    od = os.path.join(root, "daily", "x", spec["id"]); os.makedirs(od, exist_ok=True)
    for k in ("desktop", "mobile"): spec[k] = os.path.join(root, spec[k])
    print(render_feed(spec, os.path.join(od, "feed.png")), render_gbp(spec, os.path.join(od, "gbp.png")))
