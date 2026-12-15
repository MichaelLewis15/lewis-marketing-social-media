"""Google Business Profile explainer graphic (1200x900) with realistic Howie. First used Dec 16, 2026 (ChatGPT Skydive).

usage: python3 render_gbp_explainer.py spec.json [repo_root]  ->  daily/x/<id>/gbp.png
spec = {"id", "eyebrow", "head": [[text, "ink"|"blue"], ...], "points": [[title, body], ...] (3), "cta", "footnote", "pose": "present"}
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from PIL import Image, ImageDraw
from graphics2 import P, INK, TEXT, WHITE, HEAD, BODY, SEMI, wrap, card
from layouts import radial, fit_head, draw_head, pill, NAVY, SUN, SKY
from render_alert import _howie


def render_gbp(s, out, GW=1200, GH=900):
    im = Image.new("RGBA", (P(GW), P(GH)), NAVY + (255,)); radial(im, 240, 220, 540, SKY, 65); radial(im, 1050, 820, 420, SKY, 35)
    d = ImageDraw.Draw(im); L = 56
    y = pill(d, L, 48, s["eyebrow"], SUN, NAVY, 20) + 18
    size = fit_head(s["head"], 820, 160, 76)
    y = draw_head(d, s["head"], L, y, size, {"ink": WHITE, "blue": SUN, "dark": SKY}) + 22
    cw = GW - L - 340
    for i, (t, b) in enumerate(s["points"][:3]):
        lines = wrap(b, BODY(23), P(cw - 110))[:2]; h = 26 + 32 + len(lines) * 30 + 16
        card(im, (L, y, L + cw, y + h), radius=20); d = ImageDraw.Draw(im)
        d.ellipse((P(L + 22), P(y + 22), P(L + 70), P(y + 70)), fill=SKY); d.text((P(L + 46), P(y + 46)), str(i + 1), font=HEAD(28), fill=WHITE, anchor="mm")
        d.text((P(L + 92), P(y + 20)), t, font=HEAD(28), fill=INK); yy = y + 56
        for ln in lines: d.text((P(L + 92), P(yy)), ln, font=BODY(23), fill=TEXT); yy += 30
        y += h + 12
    d = ImageDraw.Draw(im)
    if s.get("cta"): d.text((P(L), P(y + 8)), s["cta"], font=HEAD(30), fill=SUN)
    for i, ln in enumerate(wrap(s.get("footnote", ""), BODY(15), P(820))[:2]): d.text((P(L), P(GH - 52 + i * 20)), ln, font=BODY(15), fill=(170, 184, 204))
    lg = Image.open(os.path.join(HERE, "logo_white.png")).convert("RGBA"); lw = P(200)
    lg = lg.resize((lw, int(lw * lg.height / lg.width)), Image.LANCZOS); im.alpha_composite(lg, (P(GW - 56) - lg.width, P(44)))
    hi = _howie(400, s.get("pose", "present")); im.alpha_composite(hi, (P(GW - 165) - hi.width // 2, P(GH - 60) - hi.height))
    im.convert("RGB").resize((GW, GH), Image.LANCZOS).save(out, optimize=True); return out


if __name__ == "__main__":
    spec = json.load(open(sys.argv[1])); root = sys.argv[2] if len(sys.argv) > 2 else os.path.abspath(os.path.join(HERE, "..", ".."))
    od = os.path.join(root, "daily", "x", spec["id"]); os.makedirs(od, exist_ok=True)
    print(render_gbp(spec, os.path.join(od, "gbp.png")))
