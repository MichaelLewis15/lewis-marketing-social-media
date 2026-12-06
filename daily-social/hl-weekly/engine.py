"""Lewis Marketing video engine (formats x styles x sizes, optional Howie, voiceover and captions).

Entry point: render_weekly.py (python3 render_weekly.py spec.json OUTDIR, or --preview spec.json OUTDIR).

FORMATS ("format" in the spec, default "list")
  list        recap of 3-5 points: items[{title, why, tag}]                       (HighLevel Weekly, launches, tips)
  myth        myth vs fact: items[{myth, fact}] (1-4)
  beforeafter before[{title, points[]}] and after{title, points[]}
  stat        stats[{value, label, source, url}] (1-4); every stat needs a credible source (shown on screen)
  results     monthly results recap: month, stats[{value, label}] combined across clients, never naming a client
  review      reviews[{text, name, stars, source}] (1-3); real reviews only, first name + last initial
  podcast     episode{show, number, title, guest, quote}; optional "audio": clip.wav/mp3 (used as the soundtrack, drives the waveform)
  countdown   event{name, date "YYYY-MM-DD", time, place}; "postDate" (YYYY-MM-DD, the day it posts) sets the day count
Shared keys: eyebrow, head1, head2, week (subtitle line), sub2, cta, cta2, button, gbpTitle, music 0-3.
"pace" (e.g. 0.7) shortens every scene for retention; "button": "" drops the end-card button (share test, Nov 18, 2026).
"tracker" (list format): incomplete-list tracker under each point, filled in as the video goes (default on for 3-7 items; false to turn off). Optional per-item "short" label for it.
"itemWord" (list format): the word in the bold look's "UPDATE 1 OF 5" label, e.g. "TIP", "STEP", "IDEA" (default UPDATE).

STYLES ("style"): navy | light | bold | cards (normal rotation) and seasonal holiday | shopsmall | yearend
SIZES ("sizes", default all): 916 (1080x1920), 169 (1920x1080), 45 (1080x1350 feed), 11 (1080x1080 square)
"howie": false leaves Howie out.  "voice": true adds a narrated voiceover (voice.py), "captions" (default = voice) burns in captions.
"voiceName": Kokoro voice (default lm_male, the expressive male voice; see voice.py).  Scene narration defaults to the on-screen words; override with "vo" on an item
or spec["vo"] = {"intro": "...", "outro": "..."}.
Outputs: v916.mp4 v169.mp4 v45.mp4 v11.mp4 (as requested), cover<size>.jpg, gbp.png, voice-check.json when voiced.
Hook tests: "variants": {"b": {"head1": "...", "head2": "...", "vo": {"intro": "..."}}} renders the same video again with a different
opening as v<size>-b.mp4 (and cover<size>-b.jpg, voice-check-b.json).
"""
import json, os, re, sys, subprocess, tempfile, math, datetime, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, "..", "howie-tools")
ENGINE = os.path.join(HERE, "..", "engine")
sys.path.insert(0, TOOLS)
import music, howie_reel  # noqa: E402

FPS = 30
NAVY = (10, 31, 68); NAVY2 = (5, 16, 38); SKY = (41, 162, 222); BLUE = (4, 107, 210)
YEL = (244, 197, 66); WHITE = (255, 255, 255); MIST = (200, 214, 230)
CREAM = (247, 244, 237); SLATE = (74, 90, 115); LINE = (222, 228, 236); NAVYM = (16, 52, 104)
RED = (196, 32, 50); GOLD = (226, 186, 88); NIGHT = (7, 14, 30)
_F = {}


def O(w, s):
    k = ("o", w, int(s))
    if k not in _F: _F[k] = ImageFont.truetype(os.path.join(TOOLS, f"outfit-latin-{w}-normal.woff"), int(s))
    return _F[k]


def S(w, s):
    k = ("s", w, int(s))
    if k not in _F: _F[k] = ImageFont.truetype(os.path.join(TOOLS, f"open-sans-latin-{w}-normal.woff"), int(s))
    return _F[k]


def ease(x):
    x = max(0.0, min(1.0, x)); return 1 - (1 - x) ** 3


def wrap(d, text, font, width):
    words, lines, cur = str(text).split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= width or not cur: cur = t
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines


def pill(d, x, y, text, font, fill, fg, outline=None):
    w = d.textlength(text, font=font); h = font.size + 22
    if outline: d.rounded_rectangle((x, y, x + w + 44, y + h), radius=h // 2, outline=outline, width=3)
    else: d.rounded_rectangle((x, y, x + w + 44, y + h), radius=h // 2, fill=fill)
    d.text((x + 22, y + h / 2), text, font=font, fill=fg, anchor="lm")
    return w + 44, h


def star(d, cx, cy, r, fill):
    pts = []
    for k in range(10):
        a = -math.pi / 2 + k * math.pi / 5; rr = r if k % 2 == 0 else r * 0.45
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d.polygon(pts, fill=fill)


def check(d, x, y, s, col, w=None):
    d.line([(x, y + s * 0.55), (x + s * 0.38, y + s * 0.9), (x + s, y + s * 0.1)], fill=col, width=w or max(4, int(s / 6)), joint="curve")


def cross(d, x, y, s, col):
    w = max(4, int(s / 6)); d.line([(x, y), (x + s, y + s)], fill=col, width=w); d.line([(x + s, y), (x, y + s)], fill=col, width=w)


def alpha(img, a):
    if a >= 1: return img
    img = img.copy(); img.putalpha(img.getchannel("A").point(lambda v: int(v * max(0, a)))); return img


def shift(img, dx=0, dy=0):
    if not dx and not dy: return img
    return img.transform(img.size, Image.AFFINE, (1, 0, -dx, 0, 1, -dy))


# ------------------------------------------------------------------ sizes
SIZES = {"916": (1080, 1920), "169": (1920, 1080), "45": (1080, 1350), "11": (1080, 1080)}
CFG = {
    # 9:16 safe zone (Michael's rule, Nov 25, 2026; Meta's Reels guidance: keep the top 14%, bottom 35% and 6% each side clear):
    # everything that matters (text, captions, Howie, logo) sits between y 285 and 1240 and left of x 940, where the
    # like/comment/share buttons start. The bottom third is the "graveyard" (caption and username cover it).
    "916": dict(x0=100, x1=900, top=400, bottom=1035, foot=300, fs=(124, 88, 48, 230, 36), hz=(18, 912, 0.55), disc=(128, 1150, 92), cap=(250, 1150, 920, 42), logo=46, site=26, prog=362),
    "169": dict(x0=470, x1=1810, top=120, bottom=900, foot=965, fs=(100, 72, 40, 180, 30), hz=(20, 430, 1.0), disc=(210, 850, 200), cap=(470, 845, 1810, 38), logo=54, site=28, prog=70),
    "45": dict(x0=80, x1=1000, top=110, bottom=1000, foot=1240, fs=(96, 70, 38, 170, 30), hz=(0, 798, 0.72), disc=(150, 1120, 150), cap=(270, 1105, 1000, 36), logo=56, site=28, prog=55),
    "11": dict(x0=70, x1=1010, top=80, bottom=770, foot=975, fs=(84, 60, 34, 140, 28), hz=(0, 600, 0.6), disc=(125, 870, 125), cap=(225, 790, 1010, 32), logo=50, site=26, prog=38),
}


class Layout:
    def __init__(self, key, howie=True, captions=False):
        self.key = key; self.W, self.H = SIZES[key]; self.wide = key == "169"; self.v = not self.wide
        c = CFG[key]; self.__dict__.update(c); self.howie = howie; self.captions = captions
        if captions and key == "169": self.bottom = 820
        cx0, cy, cx1, cf = c["cap"]
        self.cap = (cx0 if howie else self.x0, cy, cx1, cf)

    def fonts(self, s=1.0):
        h, t, w, n, sm = self.fs
        return type("F", (), dict(head=O(800, h * s), title=O(800, t * s), why=S(400, w * s), num=O(800, n * s), small=S(600, sm * s),
                                  pill=S(600, max(22, sm * 0.85 * s)), s=s, base=self.fs))


# ------------------------------------------------------------------ palettes
def P(**k):
    base = dict(ink=WHITE, ink2=MIST, accent=SKY, onacc=NAVY, hi=YEL, head2=YEL, cta2=YEL, eyebrow=("fill", SKY, WHITE), btn=(SKY, WHITE),
                tagnew=(YEL, NAVY), tagother=(SKY, NAVY), num=SKY, numstyle="big", rule=None, mark=False, tagline=None)
    base.update(k); return base


PAL = {
    "navy": P(),
    "light": P(ink=NAVY, ink2=SLATE, accent=BLUE, onacc=WHITE, head2=BLUE, cta2=BLUE, eyebrow=("outline", NAVY, NAVY), btn=(NAVY, WHITE),
               tagother=(NAVY, WHITE), num=BLUE, rule=YEL, mark=True),
    "cards": P(ink=NAVY, ink2=SLATE, accent=BLUE, onacc=WHITE, head2=BLUE, cta2=BLUE, btn=(NAVY, WHITE), tagother=(NAVY, WHITE), num=BLUE, numstyle="badge"),
    "bold_dark": P(ink2=(214, 228, 245), accent=YEL, onacc=NAVY, eyebrow=("text", YEL, YEL), btn=(YEL, NAVY), numstyle="label", tagline=WHITE),
    "bold_yel": P(ink=NAVY, ink2=NAVYM, accent=BLUE, onacc=WHITE, hi=NAVY, head2=BLUE, cta2=BLUE, eyebrow=("text", NAVY, NAVY), btn=(NAVY, WHITE),
                  numstyle="label", tagline=NAVY, num=BLUE),
    "holiday": P(ink2=(232, 222, 205), accent=GOLD, onacc=NAVY2, hi=RED, head2=GOLD, cta2=GOLD, eyebrow=("fill", RED, WHITE), btn=(GOLD, NAVY2),
                 tagnew=(GOLD, NAVY2), tagother=(RED, WHITE), num=GOLD),
    "shopsmall": P(ink=NAVY, ink2=SLATE, accent=RED, onacc=WHITE, hi=RED, head2=RED, cta2=RED, eyebrow=("fill", RED, WHITE), btn=(RED, WHITE),
                   tagnew=(YEL, NAVY), tagother=(NAVY, WHITE), num=RED, rule=RED),
    "yearend": P(ink2=(214, 206, 186), accent=GOLD, onacc=NAVY2, hi=GOLD, head2=GOLD, cta2=GOLD, eyebrow=("outline", GOLD, GOLD), btn=(GOLD, NAVY2),
                 tagnew=(GOLD, NAVY2), tagother=(GOLD, NAVY2), num=GOLD),
}


# ------------------------------------------------------------------ content drawers: f(d, x, y, w, F, P, lt, ctx) -> height
def _eyebrow(d, x, y, text, F, p):
    mode, c1, c2 = p["eyebrow"]
    if mode == "text":
        d.text((x, y), text, font=F.small, fill=c1); return F.small.size * 1.3
    _, h = pill(d, x, y, text, F.pill, c1, c2, outline=c1 if mode == "outline" else None); return h


def draw_intro(d, x, y, w, F, p, lt, c):
    y0 = y; sp = c["spec"]
    y += _eyebrow(d, x, y, sp.get("eyebrow", "HIGHLEVEL THIS WEEK"), F, p) + F.head.size * 0.45
    hf = F.head if not p.get("big") else O(800, F.head.size * 1.12)
    for ln in wrap(d, sp.get("head1", "What's new"), hf, w): d.text((x, y), ln, font=hf, fill=p["ink"]); y += hf.size * 1.06
    for ln in wrap(d, sp.get("head2", "in HighLevel"), hf, w):
        if p["mark"]:
            hw = d.textlength(ln, font=hf) * ease((lt - 0.5) / 0.7)
            if hw > 0: d.rectangle((x - 8, y + hf.size * 0.55, x + hw + 8, y + hf.size * 1.02), fill=YEL)
        d.text((x, y), ln, font=hf, fill=p["head2"]); y += hf.size * 1.06
    y += F.head.size * 0.25
    if p["numstyle"] in ("label", "badge"):
        d.rectangle((x, y, x + 150 * F.s * ease((lt - 0.3) / 0.5), y + 12 * F.s), fill=p["hi"] if p["numstyle"] == "label" else YEL); y += 46 * F.s
    if sp.get("week"):
        d.text((x, y), sp["week"], font=F.why, fill=p["ink2"]); y += F.why.size * 1.55
    for ln in wrap(d, sp.get("sub2", ""), F.why, w): d.text((x, y), ln, font=F.why, fill=p["ink"]); y += F.why.size * 1.4
    return y - y0


def draw_outro(d, x, y, w, F, p, lt, c):
    y0 = y; sp = c["spec"]
    for ln in wrap(d, sp.get("cta") or "Want this set up for your business?", F.head, w): d.text((x, y), ln, font=F.head, fill=p["ink"]); y += F.head.size * 1.08
    y += F.head.size * 0.25
    for ln in wrap(d, sp.get("cta2", "We'll handle the setup."), F.title, w): d.text((x, y), ln, font=F.title, fill=p["cta2"]); y += F.title.size * 1.12
    y += F.title.size * 0.45
    if sp.get("button", None) == "": return y - y0  # share-test videos: no button on the end card (Michael, Nov 18, 2026)
    _, h = pill(d, x, y, sp.get("button", "Book a call: lewismarketingoc.com"), S(600, F.small.size * 1.1), *p["btn"])
    return y + h - y0


def _head(d, x, y, w, F, p, c, label=None):
    """number / tag row for a body scene; returns height"""
    i, n, tag = c["i"], c["n"], c.get("tag")
    if p["numstyle"] == "big":
        num = f"{i + 1:02d}"; d.text((x, y), num, font=F.num, fill=p["num"])
        nx = x + d.textlength(num, font=F.num) + 30 * F.s
        if tag:
            t = tag.upper(); pill(d, nx, y + F.num.size * 0.38, t, F.pill, *(p["tagnew"] if t == "NEW" else p["tagother"]))
        d.text((x + w, y + F.num.size * 0.5), label or f"{i + 1} of {n}", font=F.small, fill=p["ink2"], anchor="rm")
        return F.num.size * 1.12
    if p["numstyle"] == "badge":
        r = 52 * F.s; d.ellipse((x, y, x + r * 2, y + r * 2), fill=SKY)
        d.text((x + r, y + r), str(i + 1), font=O(800, 60 * F.s), fill=WHITE, anchor="mm")
        if tag:
            t = tag.upper(); pill(d, x + r * 2 + 24 * F.s, y + r - F.pill.size / 2 - 11, t, F.pill, *(p["tagnew"] if t == "NEW" else p["tagother"]))
        d.text((x + w, y + r), label or f"{i + 1} of {n}", font=F.small, fill=p["ink2"], anchor="rm")
        return r * 2 + 44 * F.s
    head = (label or (f"{c.get('word') or 'UPDATE'}" if n == 1 else f"{c.get('word') or 'UPDATE'} {i + 1} OF {n}")).upper()
    d.text((x, y), head, font=F.small, fill=p["ink2"])
    if tag: pill(d, x + d.textlength(head, font=F.small) + 26, y - 10, tag.upper(), F.pill, None, p["tagline"] or p["ink"], outline=p["tagline"] or p["ink"])
    return F.small.size * 2.6


def _body(d, x, y, w, F, p, text, lines=5):
    y0 = y; ww = w - (40 * F.s if p["rule"] else 0); xx = x + (40 * F.s if p["rule"] else 0)
    for ln in wrap(d, text, F.why, ww)[:lines]: d.text((xx, y), ln, font=F.why, fill=p["ink2"]); y += F.why.size * 1.45
    if p["rule"] and y > y0: d.rectangle((x, y0 + 6, x + 8 * F.s, y - F.why.size * 0.45), fill=p["rule"])
    return y - y0


def _bar(d, x, y, F, p, lt):
    if p["rule"]: return 28 * F.s
    d.rectangle((x, y + 20 * F.s, x + 110 * F.s * ease((lt - 0.2) / 0.4), y + 30 * F.s), fill=p["hi"]); return 66 * F.s


def draw_item(d, x, y, w, F, p, lt, c):
    it = c["item"]; y0 = y; y += _head(d, x, y, w, F, p, c)
    tf = F.title if p["numstyle"] != "label" else O(800, F.title.size * 1.15)
    for ln in wrap(d, it["title"], tf, w)[:4]: d.text((x, y), ln, font=tf, fill=p["ink"]); y += tf.size * 1.1
    y += _bar(d, x, y, F, p, lt)
    y += _body(d, x, y, w, F, p, it.get("why", ""), 5 if c["L"].v else 3)
    if _tracker_on(c["spec"]): y += _tracker(d, x, y + 26 * F.s, w, F, p, c) + 26 * F.s
    return y - y0


def _tracker_on(spec):
    """Incomplete-list tracker (Michael's rule, Nov 30, 2026, from Logan Forsyth's "get more views with lists" reel):
    show the whole numbered list from the first item, with the items still to come left blank, so viewers stay
    to see it filled in. On by default for list videos with 3-7 items; set "tracker": false to turn it off."""
    t = spec.get("tracker")
    return bool(t) if t is not None else spec.get("format", "list") == "list" and 3 <= len(spec.get("items") or []) <= 7


def _tracker(d, x, y, w, F, p, c):
    items = c["spec"].get("items") or []; i = c["i"]; f = O(700, max(22, F.why.size * 0.82)); rh = f.size * 1.5; y0 = y
    for k, it in enumerate(items):
        lab = it.get("short") or it["title"]
        if k > i: lab = "? ? ?"
        num = f"{k + 1}."
        col = p["ink"] if k == i else (p["ink2"] if k < i else p["ink2"])
        d.text((x, y), num, font=f, fill=p["hi"] if k == i else col)
        tx = x + d.textlength("00.", font=f) + 8
        while d.textlength(lab, font=f) > w - (tx - x) and len(lab) > 6: lab = lab[:-2].rstrip() + "…" if not lab.endswith("…") else lab[:-2].rstrip() + "…"
        d.text((tx, y), lab, font=f, fill=col)
        if k > i: d.line((tx, y + f.size * 1.05, x + w * 0.62, y + f.size * 1.05), fill=p["ink2"], width=max(2, int(2 * F.s)))
        y += rh
    return y - y0


def draw_myth(d, x, y, w, F, p, lt, c):
    it = c["item"]; y0 = y; rv = c.get("reveal", 2.0)
    _, h = pill(d, x, y, "MYTH", F.pill, None, p["ink2"], outline=p["ink2"]); y += h + 24 * F.s
    mf = O(700, F.title.size * 0.82); k = ease((lt - (rv - 0.7)) / 0.5)
    for ln in wrap(d, it["myth"], mf, w)[:4]:
        d.text((x, y), ln, font=mf, fill=p["ink2"])
        if k > 0: d.line((x - 6, y + mf.size * 0.62, x - 6 + (d.textlength(ln, font=mf) + 12) * k, y + mf.size * 0.62), fill=p["accent"], width=max(5, int(7 * F.s)))
        y += mf.size * 1.12
    y += 40 * F.s; a = ease((lt - rv) / 0.45)
    if a > 0:
        _, h = pill(d, x, y, "FACT", F.pill, p["accent"], p["onacc"])
        y += h + 24 * F.s
        for ln in wrap(d, it["fact"], F.title, w)[:5]: d.text((x, y), ln, font=F.title, fill=p["ink"] + (int(255 * a),)); y += F.title.size * 1.1
    else:
        y += F.pill.size + 46 + 24 * F.s + len(wrap(d, it["fact"], F.title, w)[:5]) * F.title.size * 1.1
    return y - y0


def draw_ba(d, x, y, w, F, p, lt, c):
    it = c["item"]; after = c["after"]; y0 = y
    lab = "AFTER" if after else "BEFORE"
    _, h = pill(d, x, y, lab, F.pill, p["accent"], p["onacc"]) if after else pill(d, x, y, lab, F.pill, None, p["ink2"], outline=p["ink2"])
    y += h + 30 * F.s
    for ln in wrap(d, it["title"], F.title, w)[:3]: d.text((x, y), ln, font=F.title, fill=p["ink"]); y += F.title.size * 1.1
    y += 30 * F.s; s = F.why.size * 0.8
    for k, pt in enumerate(it.get("points", [])[:5]):
        a = ease((lt - 0.5 - 0.35 * k) / 0.35)
        lines = wrap(d, pt, F.why, w - s * 2.2)[:2]
        if a > 0:
            (check if after else cross)(d, x, y + F.why.size * 0.35, s, p["accent"] if after else p["ink2"])
            for j, ln in enumerate(lines): d.text((x + s * 2.2, y + j * F.why.size * 1.35), ln, font=F.why, fill=p["ink"] + (int(255 * a),))
        y += len(lines) * F.why.size * 1.35 + F.why.size * 0.6
    return y - y0


def _countup(value, k):
    m = re.match(r"^([^\d]*)([\d,]*\.?\d+)(.*)$", str(value))
    if not m: return str(value)
    pre, num, post = m.groups(); dec = len(num.split(".")[1]) if "." in num else 0
    v = float(num.replace(",", "")) * k
    s = f"{v:,.{dec}f}" if "," in num else f"{v:.{dec}f}"
    return pre + s + post


def draw_stat(d, x, y, w, F, p, lt, c):
    it = c["item"]; y0 = y
    y += _head(d, x, y, w, F, dict(p, numstyle="label" if p["numstyle"] == "big" else p["numstyle"]), dict(c, tag=None, word=c.get("word", "STAT")))
    big = O(800, F.num.size * 1.05)
    while d.textlength(str(it["value"]), font=big) > w and big.size > 60: big = O(800, big.size * 0.9)
    d.text((x, y), _countup(it["value"], ease(lt / 1.2)), font=big, fill=p["accent"]); y += big.size * 1.12
    for ln in wrap(d, it["label"], F.title, w)[:4]: d.text((x, y), ln, font=F.title, fill=p["ink"]); y += F.title.size * 1.1
    y += 26 * F.s
    src = it.get("source") or c.get("footnote")
    if src:
        for ln in wrap(d, ("Source: " + src) if it.get("source") else src, F.small, w)[:3]: d.text((x, y), ln, font=F.small, fill=p["ink2"]); y += F.small.size * 1.4
    return y - y0


def draw_review(d, x, y, w, F, p, lt, c):
    it = c["item"]; y0 = y; r = 26 * F.s
    for k in range(int(it.get("stars", 5))):
        if lt > 0.2 + k * 0.12: star(d, x + r + k * r * 2.4, y + r, r, YEL if p["hi"] != NAVY else NAVY)
    y += r * 2 + 30 * F.s
    d.text((x - 6, y - 20 * F.s), "“", font=O(800, F.num.size * 0.7), fill=p["accent"]); y += F.num.size * 0.32
    qf = O(700, F.title.size * 0.66)
    for ln in wrap(d, it["text"], qf, w)[:8]: d.text((x, y), ln, font=qf, fill=p["ink"]); y += qf.size * 1.3
    y += 24 * F.s
    d.text((x, y), "- " + it.get("name", ""), font=O(700, F.why.size), fill=p["ink"]); y += F.why.size * 1.4
    d.text((x, y), it.get("source", "Google review"), font=F.small, fill=p["ink2"]); y += F.small.size * 1.4
    return y - y0


def draw_quote(d, x, y, w, F, p, lt, c):
    """podcast quote scene with waveform"""
    ep = c["spec"].get("episode", {}); y0 = y
    d.text((x, y), (ep.get("show") or "The Marketing Lens").upper(), font=F.small, fill=p["ink2"]); y += F.small.size * 2
    env = c.get("env"); bars = 28; bw = w / bars; bh = 90 * F.s
    for k in range(bars):
        if env is not None and len(env):
            v = env[min(len(env) - 1, max(0, int(c["t"] * FPS) - k % 5))]
            amp = 0.15 + 0.85 * v * (0.6 + 0.4 * math.sin(k * 1.7))
        else:
            amp = 0.25 + 0.75 * abs(math.sin(lt * 5 + k * 0.7) * math.sin(lt * 2.3 + k * 0.31))
        hh = max(6, bh * amp); cx = x + k * bw + bw / 2
        d.rounded_rectangle((cx - bw * 0.3, y + bh / 2 - hh / 2, cx + bw * 0.3, y + bh / 2 + hh / 2), radius=int(bw * 0.3), fill=p["accent"])
    y += bh + 40 * F.s
    qf = O(700, F.title.size * 0.8)
    for ln in wrap(d, "“" + ep.get("quote", "") + "”", qf, w)[:6]: d.text((x, y), ln, font=qf, fill=p["ink"]); y += qf.size * 1.2
    y += 20 * F.s
    if ep.get("guest"): d.text((x, y), "- " + ep["guest"], font=O(700, F.why.size), fill=p["ink2"]); y += F.why.size * 1.4
    return y - y0


def draw_countdown(d, x, y, w, F, p, lt, c):
    ev = c["spec"].get("event", {}); days = c["days"]; y0 = y
    k = ease(lt / 1.3); shown = round(days + 7 * (1 - k))
    big = O(800, F.num.size * 1.35); d.text((x, y), str(shown), font=big, fill=p["accent"]); y += big.size * 1.05
    d.text((x, y), "DAY TO GO" if days == 1 else "DAYS TO GO", font=O(800, F.title.size * 0.8), fill=p["ink"]); y += F.title.size * 1.2
    y += _bar(d, x, y, F, p, lt)
    for ln in wrap(d, ev.get("name", ""), F.title, w)[:3]: d.text((x, y), ln, font=F.title, fill=p["ink"]); y += F.title.size * 1.1
    return y - y0


def draw_details(d, x, y, w, F, p, lt, c):
    ev = c["spec"].get("event", {}); y0 = y
    _, h = pill(d, x, y, "SAVE THE DATE", F.pill, p["accent"], p["onacc"]); y += h + 30 * F.s
    for ln in wrap(d, ev.get("name", ""), F.title, w)[:3]: d.text((x, y), ln, font=F.title, fill=p["ink"]); y += F.title.size * 1.1
    y += 30 * F.s
    rows = [r for r in (_nice_date(ev.get("date")), ev.get("time"), ev.get("place")) if r]
    for k, r in enumerate(rows):
        a = ease((lt - 0.3 - 0.3 * k) / 0.35)
        d.rectangle((x, y + F.why.size * 0.25, x + 10 * F.s, y + F.why.size * 1.05), fill=p["hi"])
        for j, ln in enumerate(wrap(d, r, O(700, F.why.size * 1.1), w - 34 * F.s)[:2]):
            d.text((x + 34 * F.s, y), ln, font=O(700, F.why.size * 1.1), fill=p["ink"] + (int(255 * a),)); y += F.why.size * 1.45
        y += F.why.size * 0.4
    return y - y0


# ------------------------------------------------------------------ open loop ("open danger loop" hook, Michael's request Dec 6, 2026)
# Start an unfinished action in the first seconds, cut away right before it lands, deliver the message, pay it off at the end.
# Use now and then (about 1 in 6 Lewis Marketing videos, never two in a row), not on every video.
# spec "loop": {"type": "toss" | "domino", "tease": "Wait for it...", "payoff": "Nothing but net."}
LOOP_TYPES = ("toss", "domino", "phone", "burst")


def _loop_spec(spec):
    lp = spec.get("loop")
    if not lp: return None
    lp = dict(lp) if isinstance(lp, dict) else {"type": str(lp)}
    lp.setdefault("type", "toss"); assert lp["type"] in LOOP_TYPES, f"loop type must be one of {LOOP_TYPES}"
    lp.setdefault("tease", "Wait for it...")
    lp.setdefault("payoff", {"toss": "Nothing but net.", "domino": "Every last one.", "phone": "Call them back. Today.", "burst": None}[lp["type"]])
    return lp


def _bez(p0, p1, p2, u):
    return ((1 - u) ** 2 * p0[0] + 2 * (1 - u) * u * p1[0] + u * u * p2[0], (1 - u) ** 2 * p0[1] + 2 * (1 - u) * u * p1[1] + u * u * p2[1])


def _ball(d, cx, cy, r, ang, col, seam):
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col)
    for a in (ang, ang + math.pi / 2):
        dx, dy = math.cos(a) * r, math.sin(a) * r; d.line((cx - dx, cy - dy, cx + dx, cy + dy), fill=seam, width=max(2, int(r * 0.09)))
    d.arc((cx - r * 1.6, cy - r * 0.55, cx - r * 0.1, cy + r * 0.55), -60, 60, fill=seam, width=max(2, int(r * 0.08)))


def _toss(d, x, y, w, H0, p, u, drop, swish):
    """u: 0..1 along the arc to the rim; drop: 0..1 through the net after the rim"""
    rx, ry, rw = x + w * 0.74, y + H0 * 0.34, w * 0.105
    bb = (rx + rw + 18, y + H0 * 0.02, rx + rw + 30, y + H0 * 0.52)  # backboard post, stays left of the 9:16 button column
    d.rounded_rectangle((rx - rw * 0.2, y, rx + rw * 1.55, y + H0 * 0.30), radius=10, outline=p["ink"], width=6)
    d.rectangle((rx + rw * 0.35, y + H0 * 0.12, rx + rw * 1.0, y + H0 * 0.27), outline=p["ink"], width=4)
    r = H0 * 0.085; p0 = (x + w * 0.10, y + H0 * 0.92); p1 = (x + w * 0.42, y - H0 * 0.55); p2 = (rx, ry - r * 0.6)
    # net (shakes on the swish)
    sh = math.sin(swish * 30) * (1 - swish) * 10 if 0 < swish < 1 else 0
    for k in range(5):
        a = -rw + k * rw / 2; d.line((rx + a, ry, rx + a * 0.6 + sh, ry + H0 * 0.22), fill=p["ink2"], width=3)
    for k in range(1, 3):
        yy = ry + H0 * 0.22 * k / 3; d.line((rx - rw * (1 - 0.13 * k) + sh, yy, rx + rw * (1 - 0.13 * k) + sh, yy), fill=p["ink2"], width=3)
    if u < 1 or drop < 0.5:  # ball behind the front of the rim once it drops in
        cx, cy = _bez(p0, p1, p2, min(u, 1)); cy += drop * H0 * 0.32
        if 0.05 < u < 1:  # dashed path still to come
            for k in range(1, 9):
                uu = u + (1 - u) * k / 9
                if uu < 0.97: px, py = _bez(p0, p1, p2, uu); d.ellipse((px - 4, py - 4, px + 4, py + 4), fill=p["ink2"])
        _ball(d, cx, cy, r, u * 9, p["hi"], p["onacc"] if p["hi"] != p["onacc"] else NAVY)
    d.ellipse((rx - rw, ry - rw * 0.22, rx + rw, ry + rw * 0.22), outline=p["accent"], width=8)
    if drop >= 0.5:
        cx, cy = _bez(p0, p1, p2, 1); cy += drop * H0 * 0.32; _ball(d, cx, cy, r, 9, p["hi"], p["onacc"] if p["hi"] != p["onacc"] else NAVY)


def _domino(d, x, y, w, H0, p, tt):
    """tt: seconds since the first domino was tipped"""
    n = 7; base = y + H0 * 0.96; dw = w * 0.045; span = w * 0.94 - H0 * 0.62 - dw * 1.5  # the last one lands flat inside the box
    gap = min((span - (n - 1) * dw) / (n - 1), H0 * 0.44 * 0.62 - dw)  # close enough that each one leans on the next
    for k in range(n):
        last = k == n - 1; hh = H0 * (0.62 if last else 0.44); ww = dw * (1.5 if last else 1); x0 = x + w * 0.03 + k * (dw + gap)
        t0 = k * 0.2; f = ease((tt - t0) / 0.26) if tt > t0 else 0
        amax = math.pi / 2 if last else math.asin(min(1, (gap + dw) / hh)) * 0.98
        a = f * amax; px, py = x0 + ww, base  # pivot: bottom-right corner
        pts = [(x0, base), (x0 + ww, base), (x0 + ww, base - hh), (x0, base - hh)]
        rot = [(px + (qx - px) * math.cos(a) + (py - qy) * math.sin(a) * 1, py - (py - qy) * math.cos(a) + (qx - px) * math.sin(a)) for qx, qy in pts]
        d.polygon(rot, fill=(p["hi"] if p["hi"] != p["accent"] else p["ink"]) if last else p["accent"], outline=p["ink"], width=3)
        cx, cy = sum(q[0] for q in rot) / 4, sum(q[1] for q in rot) / 4; d.ellipse((cx - 6, cy - 6, cx + 6, cy + 6), fill=p["ink"])
    d.line((x, base + 4, x + w, base + 4), fill=p["ink2"], width=4)


def _phone(d, x, y, w, H0, p, lt, cold, lp):
    """phone ringing (cold open) / the same call, now missed (payoff)"""
    pw, ph = H0 * 0.52, H0; px = x + w * 0.5 - pw / 2 + (math.sin(lt * 70) * 7 if cold else 0); py = y
    d.rounded_rectangle((px, py, px + pw, py + ph), radius=int(pw * 0.14), fill=(18, 22, 30), outline=(120, 132, 150), width=4)
    sx0, sy0, sx1, sy1 = px + pw * 0.06, py + pw * 0.06, px + pw * 0.94, py + ph - pw * 0.06
    d.rounded_rectangle((sx0, sy0, sx1, sy1), radius=int(pw * 0.1), fill=(16, 38, 78) if cold else (34, 38, 48))
    d.rounded_rectangle((px + pw * 0.38, sy0 + 8, px + pw * 0.62, sy0 + 22), radius=7, fill=(18, 22, 30))
    cx = (sx0 + sx1) / 2; f1 = O(800, pw * 0.085); f2 = S(600, pw * 0.06)
    if cold:
        d.text((cx, sy0 + ph * 0.16), lp.get("caller", "New customer"), font=f1, fill=WHITE, anchor="mm")
        d.text((cx, sy0 + ph * 0.24), "incoming call...", font=f2, fill=MIST, anchor="mm")
        r = pw * 0.14 * (1 + 0.12 * math.sin(lt * 12))
        for k, (col, xx) in enumerate((((232, 64, 64), sx0 + (sx1 - sx0) * 0.27), ((40, 200, 64), sx0 + (sx1 - sx0) * 0.73))):
            rr = r if k == 1 else pw * 0.14
            d.ellipse((xx - rr, sy1 - ph * 0.2 - rr, xx + rr, sy1 - ph * 0.2 + rr), fill=col)
        for k in range(3):  # buzz lines
            a = (lt * 3 + k / 3) % 1; off = pw * (0.62 + a * 0.35)
            col = p["hi"] + (int(255 * (1 - a)),) if len(p["hi"]) == 3 else p["hi"]
            for sgn in (-1, 1): d.arc((cx - off, py + ph * 0.3 - off * 0.6, cx + off, py + ph * 0.3 + off * 0.6), 160 if sgn < 0 else -20, 200 if sgn < 0 else 20, fill=col, width=5)
    else:
        d.text((cx, sy0 + ph * 0.1), "9:41", font=O(800, pw * 0.16), fill=WHITE, anchor="mm")
        cy = sy0 + ph * 0.3; a = ease(lt / 0.4)
        d.rounded_rectangle((sx0 + 10, cy, sx1 - 10, cy + ph * 0.16), radius=16, fill=(250, 250, 252, int(240 * a)))
        ok = bool(lp.get("callback")); col = (40, 170, 70) if ok else (232, 64, 64)  # callback: the happy ending
        d.ellipse((sx0 + 22, cy + ph * 0.04, sx0 + 22 + ph * 0.08, cy + ph * 0.12), fill=col)
        d.text((sx0 + 34 + ph * 0.08, cy + ph * 0.055), "Called back" if ok else "Missed call", font=O(800, pw * 0.07), fill=col, anchor="lm")
        d.text((sx0 + 34 + ph * 0.08, cy + ph * 0.11), lp.get("missed", "New customer \u00b7 yesterday"), font=S(600, pw * 0.05), fill=SLATE, anchor="lm")


BURST = dict(x0=330, x1=750, y0=870, y1=1275, hx=949, hy=1650, hs=2.4)  # 9:16 only: doorway in video px; Howie feet in overlay-page px


def _burst(d, p, lt, lp):
    """trend 'wrapping paper reveal': gift paper taped across a doorway, something pushes, Howie bursts through (Howie is the overlay)"""
    B = BURST; x0, x1, y0, y1 = B["x0"], B["x1"], B["y0"], B["y1"]; tf = _loop_timing("burst"); cx, cy = (x0 + x1) / 2, (y0 + y1) / 2 + 20
    d.rectangle((x0 - 26, y0 - 26, x1 + 26, y1), fill=(120, 84, 52)); d.rectangle((x0, y0, x1, y1), fill=(16, 24, 44))
    d.ellipse((cx - 160, y1 - 60, cx + 160, y1 + 10), fill=(40, 60, 96))  # light spilling in the hallway
    red, gold = (196, 30, 46), (244, 197, 66)
    hole = 0 if lt < tf else min(1.0, (lt - tf) / 0.22)
    sh = (math.sin(lt * 55) * 6 * min(1, lt / 0.6)) if lt < tf else 0
    paper = Image.new("RGBA", (int(x1 - x0), int(y1 - y0)), red + (255,)); pd = ImageDraw.Draw(paper)
    for k in range(-8, 14):  # diagonal gold stripes and dots
        pd.line((k * 60, 0, k * 60 + 420, int(y1 - y0)), fill=gold + (255,), width=10)
    for i in range(6):
        for j in range(8): pd.ellipse((i * 72 + 30, j * 52 + 18, i * 72 + 40, j * 52 + 28), fill=(255, 255, 255, 200))
    if lt < tf:  # bulge: something behind is pushing
        k = min(1, lt / tf); bx, by = paper.width / 2 + sh, paper.height * 0.62
        g = Image.new("RGBA", paper.size, (0, 0, 0, 0)); gd = ImageDraw.Draw(g); r = 60 + 90 * k
        gd.ellipse((bx - r, by - r * 1.2, bx + r, by + r * 1.2), fill=(255, 255, 255, int(70 * k))); g = g.filter(ImageFilter.GaussianBlur(30)); paper.alpha_composite(g)
    else:  # torn hole with jagged edge
        m = Image.new("L", paper.size, 255); md = ImageDraw.Draw(m); R = 30 + 165 * ease(hole); pts = []
        for a in range(0, 360, 12):
            rr = R * (0.7 + 0.35 * ((a * 37) % 11) / 11); ar = math.radians(a)
            pts.append((paper.width / 2 + math.cos(ar) * rr * 0.95, paper.height * 0.6 + math.sin(ar) * rr * 1.15))
        md.polygon(pts, fill=0); paper.putalpha(ImageChops.multiply(paper.split()[-1], m))
    d._image.alpha_composite(paper, (int(x0 + sh), int(y0))) if hasattr(d, "_image") else None
    if lt >= tf:  # flying shards
        q = lt - tf
        for k in range(10):
            ang = math.radians(k * 36 + 10); dist = 80 + 520 * q; sx, sy = cx + math.cos(ang) * dist, cy + math.sin(ang) * dist + 300 * q * q
            if q < 1.0:
                tri = [(sx, sy), (sx + 34 * math.cos(ang + 1), sy + 34 * math.sin(ang + 1)), (sx + 28 * math.cos(ang - 1.3), sy + 28 * math.sin(ang - 1.3))]
                d.polygon(tri, fill=(red if k % 2 else gold) + (int(255 * (1 - q)),))


def _loop_timing(kind):
    # (seconds of setup shown, freeze point) for the cold open; the payoff resumes from the freeze
    return {"toss": 1.35, "domino": 0.2 + 4 * 0.2 + 0.13, "phone": 1.9, "burst": 1.1}[kind]


def draw_loop(d, x, y, w, F, p, lt, c):
    lp = c["loop"]; kind = lp["type"]; H0 = (470 if kind == "phone" else 360) * F.s; cold = c["phase"] == "cold"; tf = _loop_timing(kind)
    if lt > 50:  # fit probe
        return H0 + F.title.size * 1.6
    ty = y + H0 + F.title.size * 0.5
    if kind == "toss":
        if cold: u = 0.5 * ease(min(lt, tf) / tf); drop = 0; sw = 0
        else:
            u = 0.5 + 0.5 * ease(lt / 0.55); drop = ease((lt - 0.55) / 0.35); sw = (lt - 0.6) / 0.8
        _toss(d, x, y, w, H0, p, u, drop, sw)
    elif kind == "phone":
        _phone(d, x, y, w, H0, p, lt, cold, lp)
    elif kind == "burst":
        _burst(d, p, lt, lp)
        if lp.get("tease"): pill(d, BURST["x0"] - 26, BURST["y0"] - 120, lp["tease"], O(800, 44), p["hi"], p["onacc"] if p["hi"] != p["onacc"] else NAVY)
        return H0
    else:
        _domino(d, x, y, w, H0, p, min(lt, tf) if cold else tf + lt * 1.0)
    if cold and (lt > tf - 0.15 or kind == "phone"):
        pill(d, x, ty, lp["tease"], O(800, F.small.size * 1.3), p["hi"], p["onacc"] if p["hi"] != p["onacc"] else NAVY)
    if not cold and lt > {"toss": 0.85, "domino": 0.95, "phone": 0.6}[kind]:
        for ln in wrap(d, lp["payoff"], F.title, w)[:2]: d.text((x, ty), ln, font=F.title, fill=p["head2"]); ty += F.title.size * 1.1
    return H0 + F.title.size * 1.6


# ------------------------------------------------------------------ spot the mistake (Howie engagement series, Dec 6, 2026)
# spec "mock": {"brand", "url", "headline", "sub", "button", "nav": [...], "phone": "" (empty = missing)}; items[{title, why, box}]
# box: "headline" | "button" | "phone" | "hero" | "nav". The business is always made up and labelled "Fictional business".
RED = (232, 64, 64)


def _mock(d, x, y, mw, mh, p, sp, hl=None, k=0, a=1.0):
    m = sp.get("mock", {}); u = mh / 100.0
    d.rounded_rectangle((x, y, x + mw, y + mh), radius=int(3 * u), fill=WHITE, outline=(200, 210, 222), width=max(2, int(.4 * u)))
    d.rounded_rectangle((x, y, x + mw, y + 9 * u), radius=int(3 * u), fill=(226, 232, 240)); d.rectangle((x, y + 5 * u, x + mw, y + 9 * u), fill=(226, 232, 240))
    for j, col in enumerate(((255, 95, 87), (254, 188, 46), (40, 200, 64))): d.ellipse((x + (3 + j * 3.2) * u, y + 3.2 * u, x + (5.4 + j * 3.2) * u, y + 5.6 * u), fill=col)
    d.rounded_rectangle((x + 14 * u, y + 2.2 * u, x + mw - 6 * u, y + 6.8 * u), radius=int(2 * u), fill=WHITE)
    d.text((x + 16 * u, y + 4.5 * u), m.get("url", "example.com"), font=S(400, 3.2 * u), fill=SLATE, anchor="lm")
    ny = y + 15 * u; R = {}
    d.text((x + 4 * u, ny), m.get("brand", "Sunny Side Bakery"), font=O(800, 5 * u), fill=NAVY, anchor="lm")
    nx = x + mw * 0.42
    for t in m.get("nav", ["Home", "About", "Menu"]): d.text((nx, ny), t, font=S(600, 3.4 * u), fill=SLATE, anchor="lm"); nx += d.textlength(t, font=S(600, 3.4 * u)) + 3.5 * u
    R["nav"] = (x + mw * 0.40, ny - 4 * u, nx, ny + 4 * u)
    px0 = x + mw - 26 * u
    if m.get("phone"): d.text((x + mw - 4 * u, ny), m["phone"], font=O(800, 3.6 * u), fill=BLUE, anchor="rm")
    R["phone"] = (px0, ny - 4.5 * u, x + mw - 2.5 * u, ny + 4.5 * u)
    hx0, hy0, hx1, hy1 = x + mw * 0.56, y + 24 * u, x + mw - 4 * u, y + mh - 6 * u  # hero photo placeholder
    d.rounded_rectangle((hx0, hy0, hx1, hy1), radius=int(2 * u), fill=(205, 196, 180))
    for j in range(5): d.ellipse((hx0 + (6 + j * 9) * u, hy0 + (20 + (j % 2) * 9) * u, hx0 + (16 + j * 9) * u, hy0 + (30 + (j % 2) * 9) * u), fill=(226, 208, 170))
    if m.get("blurry"): d.text(((hx0 + hx1) / 2, (hy0 + hy1) / 2), "blurry photo", font=S(600, 3 * u), fill=(150, 140, 120), anchor="mm")
    R["hero"] = (hx0 - 1.5 * u, hy0 - 1.5 * u, hx1 + 1.5 * u, hy1 + 1.5 * u)
    ty = y + 27 * u; tw = mw * 0.46
    hf = O(800, 6.2 * u); lines = wrap(d, m.get("headline", "Welcome to our website!"), hf, tw)[:3]
    for ln in lines: d.text((x + 4 * u, ty), ln, font=hf, fill=NAVY); ty += 7 * u
    R["headline"] = (x + 2.5 * u, y + 25.5 * u, x + 4 * u + tw, ty + 1 * u)
    ty += 2 * u
    for ln in wrap(d, m.get("sub", ""), S(400, 3.3 * u), tw)[:3]: d.text((x + 4 * u, ty), ln, font=S(400, 3.3 * u), fill=SLATE); ty += 4.6 * u
    ty += 3 * u; bf = O(800, 3.8 * u); bw = d.textlength(m.get("button", "Click here"), font=bf) + 8 * u
    d.rounded_rectangle((x + 4 * u, ty, x + 4 * u + bw, ty + 9 * u), radius=int(4.5 * u), fill=(170, 178, 190) if m.get("greybutton") else BLUE)
    d.text((x + 4 * u + bw / 2, ty + 4.5 * u), m.get("button", "Click here"), font=bf, fill=WHITE, anchor="mm")
    R["button"] = (x + 2 * u, ty - 2 * u, x + 6 * u + bw, ty + 11 * u)
    if hl and a > 0:
        bx = R[hl]; pad = 1.5 * u; col = RED
        d.rounded_rectangle((bx[0] - pad, bx[1] - pad, bx[2] + pad, bx[3] + pad), radius=int(2 * u), outline=col + (int(255 * a),), width=max(4, int(1.1 * u)))
        cx, cy, r = bx[2] + pad, bx[1] - pad, 4 * u
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col); d.text((cx, cy), str(k), font=O(800, 4.6 * u), fill=WHITE, anchor="mm")
    return R


def _mock_size(w, F):
    mh = min(w * 0.6, 520.0 if w > 1000 else 430.0); return mh / 0.6, mh  # same size in every scene, so the page never jumps


def draw_spot_look(d, x, y, w, F, p, lt, c):
    sp = c["spec"]; mw, mh = _mock_size(w, F); y0 = y
    _mock(d, x, y, mw, mh, p, sp); y += mh + 22 * F.s
    d.text((x, y), sp.get("mock", {}).get("label", "Fictional business"), font=F.pill, fill=p["ink2"]); y += F.pill.size * 1.6
    secs = max(1, 3 - int(max(0, lt - 0.6)))
    msg = f"Find 3 mistakes  ·  {secs}" if lt < 3.6 else "Time's up."
    _, h = pill(d, x, y, msg, O(800, F.small.size * 1.3), p["hi"], p["onacc"] if p["hi"] != p["onacc"] else NAVY)
    return y + h - y0


def draw_spot(d, x, y, w, F, p, lt, c):
    sp = c["spec"]; it = c["item"]; mw, mh = _mock_size(w, F); y0 = y
    _mock(d, x, y, mw, mh, p, sp, hl=it.get("box"), k=c["i"] + 1, a=ease((lt - 0.3) / 0.35)); y += mh + 24 * F.s
    for ln in wrap(d, f"{c['i'] + 1}. {it['title']}", F.title, w)[:2]: d.text((x, y), ln, font=F.title, fill=p["ink"]); y += F.title.size * 1.1
    y += 8 * F.s
    for ln in wrap(d, it.get("why", ""), F.why, w)[:2]: d.text((x, y), ln, font=F.why, fill=p["ink2"]); y += F.why.size * 1.35
    return y - y0


def _nice_date(s):
    if not s: return None
    try: return datetime.date.fromisoformat(s).strftime("%A, %B %-d, %Y")
    except ValueError: return s


# ------------------------------------------------------------------ scenes per format
def build_scenes(spec):
    fmt = spec.get("format", "list"); sc = [dict(kind="intro", draw=draw_intro, dur=3.2, body=False)]
    vo = spec.get("vo", {}) if isinstance(spec.get("vo"), dict) else {}

    def add(draw, dur, item=None, **k):
        sc.append(dict(kind="body", draw=draw, dur=dur, body=True, item=item, **k))
    if fmt == "list":
        for it in spec["items"]: add(draw_item, 4.6, it, tag=it.get("tag"), vo=it.get("vo") or f"{it['title']}. {it.get('why', '')}", word=spec.get("itemWord"))
    elif fmt == "spot":
        sc.append(dict(kind="look", draw=draw_spot_look, dur=4.4, body=False, vo=spec.get("lookVo", "You've got three seconds. Find three mistakes.")))
        for it in spec["items"]: add(draw_spot, 4.8, it, vo=it.get("vo") or f"{it['title']}. {it.get('why', '')}")
    elif fmt == "myth":
        for it in spec["items"]: add(draw_myth, 6.0, it, vo=it.get("vo") or f"Myth: {it['myth']} Fact: {it['fact']}", word="MYTH")
    elif fmt == "beforeafter":
        b, a = spec["before"], spec["after"]
        add(draw_ba, 5.5, b, after=False, vo=b.get("vo") or "Before. " + b["title"] + ". " + ". ".join(b.get("points", [])) + ".")
        add(draw_ba, 5.5, a, after=True, vo=a.get("vo") or "After. " + a["title"] + ". " + ". ".join(a.get("points", [])) + ".")
    elif fmt in ("stat", "results"):
        foot = None
        if fmt == "results": foot = spec.get("footnote") or f"Combined results across Lewis Marketing clients, {spec.get('month', '')}".strip(", ")
        for it in spec["stats"]:
            if fmt == "stat": assert it.get("source"), "every stat needs a credible source"
            add(draw_stat, 5.0, it, footnote=foot, word="RESULT" if fmt == "results" else spec.get("itemWord", "STAT"),
                vo=it.get("vo") or f"{it['value']} {it['label']}." + (f" Source: {it['source']}." if it.get("source") else ""))
    elif fmt == "review":
        for it in spec["reviews"]:
            add(draw_review, max(6.0, 3.0 + len(it["text"]) / 22), it, vo=it.get("vo") or f"{it.get('stars', 5)} stars from {it.get('name', '')}. {it['text']}")
    elif fmt == "podcast":
        ep = spec.get("episode", {})
        add(draw_quote, max(7.0, 3.0 + len(ep.get("quote", "")) / 18), ep, vo=ep.get("vo") or (None if spec.get("audio") else f"{ep.get('quote', '')}"))
    elif fmt == "countdown":
        ev = spec["event"]; pd = datetime.date.fromisoformat(spec.get("postDate") or datetime.date.today().isoformat())
        days = (datetime.date.fromisoformat(ev["date"]) - pd).days; assert days >= 0, "event date is before postDate"
        add(draw_countdown, 4.6, ev, days=days, vo=f"{days} days until {ev['name']}.")
        add(draw_details, 5.0, ev, vo=", ".join(r for r in (_nice_date(ev.get("date")), ev.get("time"), ev.get("place")) if r) + ".")
    else:
        raise SystemExit(f"unknown format {fmt}")
    sc.append(dict(kind="outro", draw=draw_outro, dur=4.2, body=False))
    pace = float(spec.get("pace", 1.0))  # retention: <1 shortens every scene (voiceover still sets the minimum)
    if pace != 1.0:
        for s_ in sc: s_["dur"] = round(s_["dur"] * pace, 2)
    n = sum(1 for s in sc if s["body"]); i = 0
    for s in sc:
        if s["body"]: s["i"] = i; s["n"] = n; i += 1
    sc[0]["vo"] = vo.get("intro") or " ".join(t for t in (spec.get("head1", "What's new"), spec.get("head2", "in HighLevel")) if t).rstrip(".") + ". " + spec.get("sub2", "")
    btn = spec.get("button", "Book a call: lewismarketingoc.com").replace(":", " at")
    sc[-1]["vo"] = vo.get("outro") or (f"{spec.get('cta') or ''} {spec.get('cta2', '')} {btn}." if btn else f"{spec.get('cta') or ''} {spec.get('cta2', '')}".strip())
    lp = _loop_spec(spec)
    if lp:  # open loop: cold open before the intro, payoff right before the end card
        tf = _loop_timing(lp["type"])
        sc.insert(0, dict(kind="cold", draw=draw_loop, dur=round(tf + (1.9 if lp["type"] == "burst" else 0.75), 2), body=False, loop=lp, phase="cold", vo=lp.get("teaseVo")))
        if lp.get("payoff"): sc.insert(len(sc) - 1, dict(kind="payoff", draw=draw_loop, dur=2.4, body=False, loop=lp, phase="payoff", vo=lp.get("payoffVo", lp["payoff"])))
    return sc


def defaults(spec):
    fmt = spec.get("format", "list"); sp = dict(spec)
    d = {
        "myth": dict(eyebrow="MYTH VS FACT", head1="Marketing myths", head2="we hear every week"),
        "beforeafter": dict(eyebrow="BEFORE AND AFTER", head1="What changes", head2="when it's set up right"),
        "stat": dict(eyebrow="BY THE NUMBERS", head1="Numbers worth", head2="knowing"),
        "results": dict(eyebrow="RESULTS", head1="What our clients", head2=f"saw in {spec.get('month', 'a month')}", sub2="Combined across Lewis Marketing clients."),
        "review": dict(eyebrow="CLIENT LOVE", head1="Don't take", head2="our word for it"),
        "spot": dict(eyebrow="SPOT THE MISTAKE", head1="Spot 3 mistakes", head2="on this homepage"),
        "countdown": dict(eyebrow="COUNTDOWN", head1=spec.get("event", {}).get("name", ""), head2="is almost here"),
    }.get(fmt, {})
    if fmt == "podcast":
        ep = spec.get("episode", {})
        d = dict(eyebrow=(ep.get("show") or "The Marketing Lens").upper(), head1=f"Episode {ep['number']}" if ep.get("number") else "New episode",
                 head2=ep.get("title", ""), week=("With " + ep["guest"]) if ep.get("guest") else "", sub2="",
                 cta="Listen to the full episode", cta2="The Marketing Lens", button="Watch on YouTube: @lewismarketingoc")
    for k, v in d.items(): sp.setdefault(k, v)
    if fmt != "list": sp.setdefault("week", ""); sp.setdefault("sub2", "")
    return sp


# ------------------------------------------------------------------ styles
class Style:
    name = "navy"; page = "reel-generic.html"; png = "howie-pointL.png"; logo = "white"; site = MIST

    def __init__(self, L):
        self.L = L; self.base = self.bg(L.W, L.H); self.footer(self.base)

    def pal(self, i): return PAL[self.name]

    def bg(self, W, H):
        y, x = np.mgrid[0:H, 0:W]; cx, cy = W * 0.72, H * 0.22
        r = np.sqrt(((x - cx) / W) ** 2 + ((y - cy) / H) ** 2); g = np.clip(1 - r * 1.6, 0, 1)[..., None]
        im = Image.fromarray((np.array(NAVY2, float) * (1 - g) + np.array(NAVY, float) * g).astype(np.uint8)).convert("RGBA")
        glow = Image.new("RGBA", (W, H)); ImageDraw.Draw(glow).ellipse((W * 0.55, -H * 0.15, W * 1.1, H * 0.45), fill=SKY + (60,))
        im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(W // 8)))
        arcs = Image.new("RGBA", (W, H)); ad = ImageDraw.Draw(arcs); cx, cy = W * 1.02, -H * 0.04; b = min(W, H) * 0.22
        for k in range(5):
            rr = b + k * min(W, H) * 0.075; ad.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=SKY + (34 - k * 5,), width=2)
        im.alpha_composite(arcs); ImageDraw.Draw(im).rectangle((0, 0, 10 if W > H else 12, H), fill=SKY)
        vig = np.zeros((H, W, 4), np.uint8); vig[..., 3] = (np.clip((np.arange(H) - H * 0.7) / (H * 0.3), 0, 1) * 70)[:, None].astype(np.uint8); vig[..., :3] = NAVY2
        im.alpha_composite(Image.fromarray(vig, "RGBA")); return im

    def footer(self, im, logo=None, site=None):
        L = self.L; d = ImageDraw.Draw(im); logo = logo or self.logo; site = site or self.site
        if L.key == "916":  # logo at the top of the safe zone; nothing in the bottom graveyard (Nov 25, 2026)
            paste_logo(im, L.W / 2, L.foot - L.logo / 2, L.logo, logo, "c"); return
        paste_logo(im, L.W / 2 if L.v else L.x0, L.foot - (10 if L.v else 30), L.logo, logo, "c" if L.v else "l")
        if L.v: d.text((L.W / 2, L.foot + L.logo + 14), "lewismarketingoc.com", font=S(600, L.site), fill=site, anchor="mm")
        else: d.text((L.W - 110, L.foot - 3), "lewismarketingoc.com", font=S(600, L.site), fill=site, anchor="rm")

    def scene_bg(self, sc, si, lt): return self.base.copy()

    def decorate(self, im, sc, si, lt, t, total):
        L = self.L; d = ImageDraw.Draw(im)
        pts = [(k / 40 * L.W, L.H - 26 - (math.sin(k / 40 * 7) * 6 + k / 40 * 50)) for k in range(41) if k / 40 <= t / total * 1.05]
        if len(pts) > 1: d.line(pts, fill=SKY + (170,), width=5)
        self.dots(d, sc, si, YEL, (255, 255, 255, 60))

    def dots(self, d, sc, si, on, off):
        s = sc[si]
        if not s["body"] or s["n"] < 2: return
        L = self.L; n = s["n"]
        if not L.v and getattr(L, "tracker", False): return  # 16:9: the tracker already shows progress and the dots would sit on its last line
        for j in range(n):
            cx = (L.W / 2 - (n - 1) * 18 + j * 36) if L.v else (L.x0 + j * 30 + 8); cy = L.prog if L.v else L.foot - 120
            d.ellipse((cx - 7, cy - 7, cx + 7, cy + 7), fill=on if j == s["i"] else off)

    def box(self):
        L = self.L; return L.x0, L.top, L.x1 - L.x0, L.bottom - L.top

    def place(self, im, layer, sc, si, lt, last):
        dur = sc[si]["dur"]; a = ease(lt / 0.45) * (1 if last else 1 - ease((lt - dur + 0.35) / 0.35))
        im.alpha_composite(shift(alpha(layer, a), dy=int((1 - ease(lt / 0.45)) * 50)))

    def gbp_bg(self, W, H): return self.bg(W, H)


class Light(Style):
    name = "light"; logo = "color"; site = SLATE

    def bg(self, W, H):
        im = Image.new("RGBA", (W, H), CREAM + (255,)); d = ImageDraw.Draw(im)
        if hasattr(self, "L") and self.L.howie and (W, H) == (self.L.W, self.L.H):
            cx, cy, r = self.L.disc
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(214, 233, 245)); d.ellipse((cx - r - 26, cy - r - 26, cx + r + 26, cy + r + 26), outline=(190, 220, 240), width=3)
        d.rectangle((0, 0, W, 14), fill=NAVY); d.rectangle((0, 0, W * 0.28, 14), fill=SKY); d.rectangle((W * 0.28, 0, W * 0.36, 14), fill=YEL)
        return im

    def decorate(self, im, sc, si, lt, t, total):
        s = sc[si]
        if not s["body"] or s["n"] < 2: return
        L = self.L; d = ImageDraw.Draw(im); n = s["n"]; gap = 14; seg = ((L.x1 - L.x0) - gap * (n - 1)) / n; py = L.prog
        for j in range(n):
            x = L.x0 + j * (seg + gap); d.rounded_rectangle((x, py, x + seg, py + 10), radius=5, fill=LINE)
            p = 1 if j < s["i"] else (min(1, lt / (s["dur"] - 0.3)) if j == s["i"] else 0)
            if p > 0: d.rounded_rectangle((x, py, x + max(10, seg * p), py + 10), radius=5, fill=SKY)


class Bold(Style):
    name = "bold"

    def __init__(self, L): self.L = L; self.base = None

    def fields(self, sc):
        cyc = [BLUE, YEL, NAVY]; f = [NAVY] + [cyc[i % 3] for i in range(len(sc) - 2)]
        f.append(BLUE if f[-1] == YEL else YEL); return f

    def pal(self, i):
        p = PAL["bold_yel"] if self._f[i] == YEL else PAL["bold_dark"]; return dict(p, big=True)

    def scene_bg(self, sc, si, lt):
        L = self.L; W, H = L.W, L.H; self._f = f = self.fields(sc); col = f[si]; prev = f[si - 1] if si else col
        im = Image.new("RGBA", (W, H), prev + (255,)); d = ImageDraw.Draw(im)
        p = 1 if si == 0 else ease(lt / 0.55); sl = H * 0.18; xl = W + sl - p * (W + sl * 2)
        d.polygon([(xl + sl, 0), (W + 10, 0), (W + 10, H), (xl, H)], fill=col)
        if p < 1:
            acc = YEL if col != YEL else WHITE
            d.polygon([(xl + sl - 22, 0), (xl + sl, 0), (xl, H), (xl - 22, H)], fill=acc)
        if p >= 0.98: self.footer(im, NAVY if col == YEL else (WHITE if col == BLUE else "white"), NAVYM if col == YEL else (214, 228, 245))  # all-white logo on blue
        return im

    def decorate(self, im, sc, si, lt, t, total):
        s = sc[si]
        if not s["body"] or self.L.key in ("45", "11"): return
        L = self.L; col = self._f[si]; g = Image.new("RGBA", (L.W, L.H)); gd = ImageDraw.Draw(g)
        gf = O(800, {"916": 660, "169": 520, "45": 430, "11": 330}[L.key])
        gx = L.W + 40 - (1 - ease((lt - 0.35) / 0.7)) * 120
        gd.text((gx, L.H - (60 if L.v else 40)), f"{s['i'] + 1:02d}", font=gf,
                fill=(NAVY + (34,)) if col == YEL else (WHITE + (30,)), anchor="rd")
        im.alpha_composite(g)

    def box(self):
        L = self.L; return L.x0, L.top, (L.x1 if L.v else 1250) - L.x0, L.bottom - L.top

    def place(self, im, layer, sc, si, lt, last):
        tl = lt - (0.35 if si else 0); dur = sc[si]["dur"]
        a = ease(tl / 0.3) * (1 if last else 1 - ease((lt - dur + 0.3) / 0.3))
        im.alpha_composite(shift(alpha(layer, a), dx=-int((1 - ease(tl / 0.5)) * 140)))

    def gbp_bg(self, W, H):
        im = Image.new("RGBA", (W, H), BLUE + (255,)); d = ImageDraw.Draw(im)
        d.polygon([(W * 0.72, 0), (W, 0), (W, H), (W * 0.6, H)], fill=NAVY)
        d.polygon([(W * 0.72 - 18, 0), (W * 0.72, 0), (W * 0.6, H), (W * 0.6 - 18, H)], fill=YEL); return im


class Cards(Style):
    name = "cards"

    def bg(self, W, H):
        y = np.linspace(0, 1, H)[:, None, None]
        img = np.array(NAVY, float) * (1 - y) + np.array(NAVY2, float) * y
        im = Image.fromarray(np.broadcast_to(img, (H, W, 3)).astype(np.uint8)).convert("RGBA")
        glow = Image.new("RGBA", (W, H)); ImageDraw.Draw(glow).ellipse((W * 0.25, -H * 0.2, W * 1.05, H * 0.35), fill=SKY + (55,))
        im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(W // 8))); return im

    def pad(self): return {"916": 64, "169": 56, "45": 52, "11": 44}[self.L.key]

    def box(self):
        L = self.L; p = self.pad(); return L.x0 - 30 + p, L.top + p, (L.x1 - L.x0 + 60) - 2 * p, L.bottom - L.top - 2 * p

    def card(self, layer, h):
        """wrap the content layer in a white card with shadow"""
        L = self.L; p = self.pad(); x0, x1 = L.x0 - 30, L.x1 + 30; top = L.top + max(0, (L.bottom - L.top - h - 2 * p) * 0.3)
        im = Image.new("RGBA", (L.W, L.H)); sh = Image.new("RGBA", (L.W, L.H))
        ImageDraw.Draw(sh).rounded_rectangle((x0, top + 18, x1, top + h + 2 * p + 18), radius=40, fill=(0, 0, 0, 120))
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(26)))
        ImageDraw.Draw(im).rounded_rectangle((x0, top, x1, top + h + 2 * p), radius=40, fill=WHITE)
        im.alpha_composite(shift(layer, dy=int(top + p - (L.top + p))))
        return im, top

    def decorate(self, im, sc, si, lt, t, total):
        s = sc[si]; L = self.L
        if not s["body"] or s["i"] == 0: return
        d = ImageDraw.Draw(im); top = getattr(self, "_top", L.top)
        for k in range(min(s["i"], 2), 0, -1):
            inset = 36 * k; yy = top - 34 * k
            d.rounded_rectangle((L.x0 - 30 + inset, yy, L.x1 + 30 - inset, yy + 200), radius=36, fill=(200, 212, 228) if k == 2 else (226, 233, 242))

    def place(self, im, layer, sc, si, lt, last):
        dur = sc[si]["dur"]; kin = ease(lt / 0.5); kout = 0 if last else ease((lt - dur + 0.4) / 0.4)
        a = kin * (1 - kout); sc_ = (0.94 + 0.06 * kin) * (1 - 0.05 * kout)
        c = layer
        if sc_ != 1:
            W, H = c.size; c2 = c.resize((int(W * sc_), int(H * sc_)), Image.BILINEAR); c = Image.new("RGBA", (W, H)); c.alpha_composite(c2, ((W - c2.width) // 2, (H - c2.height) // 2))
        im.alpha_composite(shift(alpha(c, a), dy=int((1 - kin) * 140 - kout * 80)))
        s = sc[si]
        if s["body"] and self.L.v and s["n"] > 1:
            d = ImageDraw.Draw(im); n = s["n"]; px = self.L.W / 2 - (n - 1) * 22; py = self.L.bottom + 45
            for j in range(n):
                cx = px + j * 44; wv = 22 if j == s["i"] else 9
                d.rounded_rectangle((cx - wv, py - 9, cx + wv, py + 9), radius=9, fill=YEL if j == s["i"] else (255, 255, 255, 70))


class Holiday(Style):
    name = "holiday"; page = "reel-santa.html"; png = "howie-santa-wave.png"; site = (232, 222, 205)

    def bg(self, W, H):
        y = np.linspace(0, 1, H)[:, None, None]
        img = np.array((12, 34, 72), float) * (1 - y) + np.array(NIGHT, float) * y
        im = Image.fromarray(np.broadcast_to(img, (H, W, 3)).astype(np.uint8)).convert("RGBA"); d = ImageDraw.Draw(im)
        b = min(W, H) * 0.06  # ribbon wrapping the top-right corner
        d.polygon([(W - b * 5.2, 0), (W - b * 3.6, 0), (W, b * 3.6), (W, b * 5.2)], fill=RED)
        d.polygon([(W - b * 4.6, 0), (W - b * 4.2, 0), (W, b * 4.2), (W, b * 4.6)], fill=GOLD)
        d.rectangle((0, 0, 12, H), fill=GOLD); return im

    def decorate(self, im, sc, si, lt, t, total): self.dots(ImageDraw.Draw(im), sc, si, GOLD, (255, 255, 255, 60))


class ShopSmall(Light):
    name = "shopsmall"

    def bg(self, W, H):
        im = Image.new("RGBA", (W, H), CREAM + (255,)); d = ImageDraw.Draw(im)
        if hasattr(self, "L") and self.L.howie and (W, H) == (self.L.W, self.L.H):
            cx, cy, r = self.L.disc; d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(246, 220, 222))
        sw = W / 12; ah = max(36, H * 0.03)  # storefront awning
        for k in range(12):
            d.rectangle((k * sw, 0, (k + 1) * sw, ah), fill=RED if k % 2 == 0 else WHITE)
            d.pieslice((k * sw, ah - sw / 2, (k + 1) * sw, ah + sw / 2), 0, 180, fill=RED if k % 2 == 0 else (236, 232, 224))
        return im

    def decorate(self, im, sc, si, lt, t, total):
        s = sc[si]
        if not s["body"] or s["n"] < 2: return
        self.dots(ImageDraw.Draw(im), sc, si, RED, LINE)


class YearEnd(Style):
    name = "yearend"; page = "reel-party.html"; png = "howie-party-cheer.png"; site = (214, 206, 186)

    def bg(self, W, H):
        im = Image.new("RGBA", (W, H), NIGHT + (255,)); d = ImageDraw.Draw(im)
        glow = Image.new("RGBA", (W, H)); ImageDraw.Draw(glow).ellipse((W * 0.5, -H * 0.2, W * 1.15, H * 0.35), fill=GOLD + (40,))
        im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(W // 7)))
        for k in range(6):  # thin gold rays from the bottom-right corner, clear of the copy
            a = math.radians(196 + k * 11); r = min(W, H) * 0.42
            d.line([(W, H), (W + r * math.cos(a), H + r * math.sin(a))], fill=GOLD + (80,), width=2)
        d.rectangle((0, 0, 12, H), fill=GOLD); return im

    def decorate(self, im, sc, si, lt, t, total): self.dots(ImageDraw.Draw(im), sc, si, GOLD, (255, 255, 255, 50))


STYLES = {"navy": Style, "light": Light, "bold": Bold, "cards": Cards, "holiday": Holiday, "shopsmall": ShopSmall, "yearend": YearEnd}
ROTATION = ["navy", "light", "bold", "cards"]
_LG = {}


def paste_logo(im, x, y, h, kind, anchor="l"):
    key = (kind if isinstance(kind, str) else tuple(kind), h)
    if key not in _LG:
        if kind == "color": src = Image.open(os.path.join(ENGINE, "logo.png")).convert("RGBA")
        else:
            src = Image.open(os.path.join(ENGINE, "logo_white.png")).convert("RGBA")
            if kind != "white": t = Image.new("RGBA", src.size, tuple(kind) + (255,)); t.putalpha(src.getchannel("A")); src = t
        _LG[key] = src.resize((int(src.width * h / src.height), h), Image.LANCZOS)
    lg = _LG[key]
    if anchor == "c": x -= lg.width // 2
    if anchor == "r": x -= lg.width
    im.alpha_composite(lg, (int(x), int(y)))


# ------------------------------------------------------------------ frame rendering
class Renderer:
    def __init__(self, spec, sc, key, howie, captions):
        self.spec = spec; self.sc = sc; self.L = Layout(key, howie, captions); self.L.tracker = _tracker_on(spec); self.st = STYLES[spec.get("style", "navy")](self.L)
        self.starts = np.cumsum([0] + [s["dur"] for s in sc])[:-1]; self.total = sum(s["dur"] for s in sc); self._fit = {}

    def ctx(self, si, t):
        s = self.sc[si]; return dict(spec=self.spec, L=self.L, i=s.get("i", 0), n=s.get("n", 0), item=s.get("item"), tag=s.get("tag"),
                                     after=s.get("after"), days=s.get("days"), reveal=s.get("reveal", 2.0), footnote=s.get("footnote"),
                                     word=s.get("word"), env=getattr(self, "env", None), t=t, loop=s.get("loop"), phase=s.get("phase"))

    def fit(self, si, p):
        if si in self._fit: return self._fit[si]
        if self.L.key == "916" and self.sc[si].get("body") and not getattr(self, "_bodyfit", False):
            # every point in a vertical video gets the same text size (the smallest that fits all of them)
            self._bodyfit = True; ks = [k for k, sc in enumerate(self.sc) if sc.get("body")]
            res = {k: self.fit(k, self.st.pal(k)) for k in ks}; smin = min(r[0].s for r in res.values())
            x, y, w, h = self.st.box(); probe = ImageDraw.Draw(Image.new("RGBA", (max(4, int(w) + 400), 4000)))
            for k in ks:
                F = self.L.fonts(smin); self._fit[k] = (F, self.sc[k]["draw"](probe, 0, 0, w, F, self.st.pal(k), 99, self.ctx(k, 0)))
            return self._fit[si]
        x, y, w, h = self.st.box(); probe = ImageDraw.Draw(Image.new("RGBA", (max(4, int(w) + 400), 4000)))
        # vertical videos: start bigger and shrink to fit, so short scenes fill the phone screen (Michael, Nov 15, 2026)
        s = float(self.spec.get("grow", 1.35)) if self.L.v and self.L.key == "916" else 1.0
        while True:
            F = self.L.fonts(s); hh = self.sc[si]["draw"](probe, 0, 0, w, F, p, 99, self.ctx(si, 0))
            if (hh <= h * (0.8 if s > 1 else 1.0)) or s < 0.6: break
            s *= 0.94
        self._fit[si] = (F, hh); return self._fit[si]

    def frame(self, t):
        si = int(np.searchsorted(self.starts, t, side="right") - 1); lt = t - self.starts[si]
        st = self.st; im = st.scene_bg(self.sc, si, lt); p = st.pal(si)
        F, hh = self.fit(si, p); x, y, w, h = st.box()
        y = y + max(0, (h - hh) * (0.4 if self.L.v else 0.4))
        layer = Image.new("RGBA", (self.L.W, self.L.H)); self.sc[si]["draw"](ImageDraw.Draw(layer), x, y, w, F, p, lt, self.ctx(si, t))
        if self.sc[si].get("loop"):  # open loop scenes: start mid-action on the first frame, hard cut away
            if isinstance(st, Cards):  # no white card here: redraw in light-on-navy colors
                layer = Image.new("RGBA", (self.L.W, self.L.H)); self.sc[si]["draw"](ImageDraw.Draw(layer), x, y, w, F, PAL["navy"], lt, self.ctx(si, t))
            st.decorate(im, self.sc, si, lt, t, self.total); im.alpha_composite(layer)
            if self.L.captions: self.caption(im, t)
            return im
        if isinstance(st, Cards):
            pad = st.pad(); layer = shift(layer, dy=-int(y - (self.L.top + pad)))
            layer, st._top = st.card(layer, hh)
        st.decorate(im, self.sc, si, lt, t, self.total)
        st.place(im, layer, self.sc, si, lt, si == len(self.sc) - 1)
        if self.L.captions: self.caption(im, t)
        return im

    def caption(self, im, t):
        words = getattr(self, "words", None)
        if not words: return
        cur = [k for k, w in enumerate(words) if w[1] - 0.05 <= t <= w[2] + 0.35]
        if not cur: return
        k = cur[-1]; chunk = next((c for c in self.chunks if c[0] <= k <= c[1]), None)
        if not chunk: return
        x0, y0, x1, fs = self.L.cap; f = O(700, fs); d = ImageDraw.Draw(im)
        toks = [words[j][0] for j in range(chunk[0], chunk[1] + 1)]; txt = " ".join(toks)
        tw = d.textlength(txt, font=f); bw = min(x1 - x0, tw + fs * 1.2); bx = x0 + ((x1 - x0) - bw) / 2 if not self.L.howie else x0
        ov = Image.new("RGBA", im.size); od = ImageDraw.Draw(ov)
        od.rounded_rectangle((bx, y0, bx + bw, y0 + fs * 1.9), radius=int(fs * 0.5), fill=NAVY2 + (225,))
        im.alpha_composite(ov); xx = bx + fs * 0.6
        for j, tok in enumerate(toks):
            col = YEL if chunk[0] + j == k else WHITE
            d.text((xx, y0 + fs * 0.95), tok, font=f, fill=col, anchor="lm"); xx += d.textlength(tok + " ", font=f)

    def set_words(self, words):
        """words: [(text, start, end)] in video time; group into caption chunks that fit the box"""
        self.words = words; self.chunks = []; f = O(700, self.L.cap[3]); d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        maxw = self.L.cap[2] - self.L.cap[0] - self.L.cap[3] * 1.2; a = 0
        while a < len(words):
            b = a
            while b + 1 < len(words) and words[b + 1][1] - words[b][2] < 0.6 and d.textlength(" ".join(w[0] for w in words[a:b + 2]), font=f) <= maxw \
                    and not re.search(r"[.!?]$", words[b][0]) and b - a < 5:
                b += 1
            self.chunks.append((a, b)); a = b + 1


def render_base(r, out):
    W, H = r.L.W, r.L.H
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    for f in range(int(round(r.total * FPS))): p.stdin.write(r.frame(f / FPS).convert("RGB").tobytes())
    p.stdin.close(); p.wait()


def howie_frames(sc, total, tmp, page):
    T = howie_reel.timeline(total); starts = np.cumsum([0] + [s["dur"] for s in sc])
    off = sc[0]["dur"] if sc[0].get("kind") == "cold" else 0.0
    PO = [dict(t=0, p="idle"), dict(t=off + 0.9, p="wave"), dict(t=off + 2.6, p="idle")]
    if off: PO = [dict(t=0, p="pointR", a=100), dict(t=off - 0.05, p="idle")] + PO[1:]
    MV = [dict(t=0, x=200, y=1590, s=1.25), dict(t=0.3, x=200, y=1590, s=1.25, d=0.5, h=60)]  # Howie on screen from the first frame
    lp0 = sc[0].get("loop") if off else None
    if lp0 and lp0["type"] == "burst":  # hidden behind the paper, bursts through toward the camera, then hops to his usual spot
        B = BURST; tf = _loop_timing("burst")
        MV = [dict(t=0, x=B["hx"], y=B["hy"] - 120, s=0.01), dict(t=tf - 0.02, x=B["hx"], y=B["hy"] - 120, s=0.01),
              dict(t=tf, x=B["hx"], y=B["hy"], s=B["hs"], d=0.35, h=90), dict(t=off - 0.1, x=200, y=1590, s=1.25, d=0.5, h=120)]
        PO = [dict(t=0, p="idle"), dict(t=tf + 0.05, p="wave"), dict(t=off - 0.1, p="idle")] + PO[3:]
    T["BU"] = [dict(b, t=b["t"] + off) for b in T["BU"]]
    for k, s in enumerate(sc):
        if not s["body"]: continue
        t0 = float(starts[k]); PO += [dict(t=t0 + 0.5, p="pointR", a=100), dict(t=t0 + 2.4, p="idle")]
        MV.append(dict(t=t0 + 2.8, x=225 if s["i"] % 2 else 200, y=1590, s=1.25, d=0.4, h=45))
    for k, s in enumerate(sc):
        if s.get("kind") == "payoff": t0 = float(starts[k]); PO += [dict(t=t0 + 0.1, p="pointR", a=100), dict(t=t0 + 0.9, p="cheer"), dict(t=t0 + s["dur"] - 0.1, p="idle")]
    PO.append(dict(t=total - sc[-1]["dur"] + 0.4, p="cheer")); PO.sort(key=lambda e: e["t"])
    T = dict(MV=MV, PO=PO, BU=T["BU"]); json.dump(T, open(f"{tmp}/tl.json", "w"))
    pg = os.path.join(TOOLS, "howie", page)
    if not os.path.exists(pg): pg = os.path.join(TOOLS, "howie", "reel-generic.html")
    npm = subprocess.check_output(["npm", "root", "-g"]).decode().strip()
    subprocess.run(["node", os.path.join(TOOLS, "howie", "render_any.js"), pg, f"{tmp}/tl.json", str(total), f"{tmp}/fr"], check=True, env=dict(os.environ, NODE_PATH=npm))
    return T


def compose(base, tmp, L, howie, audio, out):
    if not howie:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", base, "-i", audio, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                        "-shortest", "-movflags", "+faststart", out], check=True); return
    ox, oy, s = L.hz
    ov = f"[1:v]scale=iw*{s}:-1[h];[0:v][h]overlay={ox}:{oy}:eof_action=pass[v]"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", base, "-framerate", str(FPS), "-i", f"{tmp}/fr/h%04d.png", "-i", audio,
                    "-filter_complex", ov, "-map", "[v]", "-map", "2:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out], check=True)


def envelope(path, n):
    """per-frame loudness 0-1 of an audio file (for the podcast waveform)"""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", "12000", "-f", "s16le", "-"], capture_output=True, check=True).stdout
    a = np.frombuffer(raw, np.int16).astype(float) / 32768; per = 12000 // FPS
    e = np.array([np.sqrt(np.mean(a[k * per:(k + 1) * per] ** 2)) if k * per < len(a) else 0 for k in range(n)])
    return np.clip(e / (np.percentile(e, 95) + 1e-6), 0, 1)


# ------------------------------------------------------------------ GBP graphic (1200x900)
def summary_lines(spec, sc):
    fmt = spec.get("format", "list")
    if fmt in ("list", "spot"): return [it["title"] for it in spec["items"]]
    if fmt == "myth": return ["Myth: " + spec["items"][0]["myth"], "Fact: " + spec["items"][0]["fact"]]
    if fmt == "beforeafter": return spec["after"].get("points", [])[:4]
    if fmt in ("stat", "results"): return [f"{s['value']}  {s['label']}" for s in spec["stats"]]
    if fmt == "review": r = spec["reviews"][0]; return ["“" + r["text"] + "”", "- " + r.get("name", "")]
    if fmt == "podcast": ep = spec.get("episode", {}); return [x for x in (ep.get("title"), ("With " + ep["guest"]) if ep.get("guest") else None, "“" + ep.get("quote", "") + "”") if x]
    if fmt == "countdown":
        ev = spec["event"]; days = next(s["days"] for s in sc if s.get("days") is not None)
        return [f"{days} days to go", ev["name"]] + [r for r in (_nice_date(ev.get("date")), ev.get("time"), ev.get("place")) if r]
    return []


def gbp_graphic(spec, sc, out, howie):
    W, H = 1200, 900; key = spec.get("style", "navy"); cls = STYLES[key]
    L = Layout("169", False); st = cls.__new__(cls); st.L = L
    im = st.gbp_bg(W, H) if key != "light" and key != "shopsmall" else cls.bg(st, W, H)
    p = PAL["bold_dark"] if key == "bold" else PAL[key] if key in PAL else PAL["navy"]
    d = ImageDraw.Draw(im); x, wmax = 70, (620 if howie else 1000)
    if key == "cards":
        sh = Image.new("RGBA", (W, H)); ImageDraw.Draw(sh).rounded_rectangle((50, 68, 840, 778), radius=36, fill=(0, 0, 0, 120))
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(22))); d.rounded_rectangle((50, 50, 840, 760), radius=36, fill=WHITE); x, wmax = 100, 680
    if key == "shopsmall": y = 110
    else: y = 70
    mode, c1, c2 = p["eyebrow"]
    if mode == "text": d.text((x, y), spec.get("eyebrow", ""), font=S(600, 28), fill=c1); y += 50
    else: _, h = pill(d, x, y, spec.get("eyebrow", "HIGHLEVEL THIS WEEK"), S(600, 24), c1, c2, outline=c1 if mode == "outline" else None); y += h + 22
    title = spec.get("gbpTitle") or f"{spec.get('head1', '')} {spec.get('head2', '')}".strip()
    for ln in wrap(d, title, O(800, 56), wmax)[:3]: d.text((x, y), ln, font=O(800, 56), fill=p["ink"]); y += 62
    if spec.get("week"): d.text((x, y + 6), spec["week"], font=S(400, 28), fill=p["ink2"]); y += 50
    y += 24
    for k, ln in enumerate(summary_lines(spec, sc)[:5]):
        f = O(700, 30)
        lines = wrap(d, ln, f, wmax - 70)[:3]
        d.text((x, y - 4), f"{k + 1:02d}" if spec.get("format", "list") in ("list",) else "•", font=O(800, 36), fill=p["accent"] if key not in ("bold",) else YEL)
        for j, l in enumerate(lines): d.text((x + 70, y + j * 38), l, font=f, fill=p["ink"])
        y += 38 * len(lines) + 18
        if y > 700: break
    if howie:
        hp = Image.open(os.path.join(TOOLS, "howie", cls.png if os.path.exists(os.path.join(TOOLS, "howie", cls.png)) else "howie-pointL.png")).convert("RGBA")
        hp = hp.resize((int(hp.width * 290 / hp.height), 290), Image.LANCZOS); im.alpha_composite(hp, (W - hp.width - 50, H - hp.height - 130))
    light = key in ("light", "shopsmall")
    paste_logo(im, 70, H - 95, 54, "color" if light else (WHITE if key == "bold" else "white"))  # all-white logo on blue
    d.text((W - 60, H - 68), "lewismarketingoc.com", font=S(600, 26), fill=SLATE if light else MIST if key != "bold" else WHITE, anchor="rm")
    im.convert("RGB").save(out, quality=95)


# ------------------------------------------------------------------ main
def mix_audio(tmp, total, spec, sc, starts, T, voiced):
    src = spec.get("audio")
    if src:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-t", str(total + 0.5), "-ac", "2", "-ar", "44100", f"{tmp}/m.wav"], check=True)
    else:
        music.render(total + 0.5, f"{tmp}/m.wav", spec.get("music", 1))
    if T: howie_reel.sfx(f"{tmp}/m.wav", f"{tmp}/a.wav", T)
    else: subprocess.run(["cp", f"{tmp}/m.wav", f"{tmp}/a.wav"], check=True)
    if voiced:
        ins, filt = [], []
        for k, s in enumerate(sc):
            if s.get("wav"):
                ins += ["-i", s["wav"]]; j = len(ins) // 2
                filt.append(f"[{j}:a]aresample=44100,aformat=channel_layouts=stereo,adelay={int((starts[k] + s['lead']) * 1000)}|{int((starts[k] + s['lead']) * 1000)}[v{j}]")
        nv = len(ins) // 2
        if nv:
            mv = 0.16 if not src else 0.35
            fc = ";".join(filt) + f";[0:a]volume={mv}[bg];" + "".join(f"[v{j}]" for j in range(1, nv + 1)) + f"amix=inputs={nv}:normalize=0[vo];[vo]volume=1.6[vo2];[bg][vo2]amix=inputs=2:normalize=0[out]"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{tmp}/a.wav", *ins, "-filter_complex", fc, "-map", "[out]", f"{tmp}/a2.wav"], check=True)
            os.replace(f"{tmp}/a2.wav", f"{tmp}/a.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{tmp}/a.wav", "-af", f"afade=t=out:st={total - 1.5}:d=1.5,loudnorm=I=-14:TP=-1.5:LRA=11,alimiter=limit=0.79:level=false,aresample=44100", f"{tmp}/af.wav"], check=True)  # social loudness, checked by tools/qc.py


def prepare(spec, tmp, outdir, suffix=""):
    spec = defaults(spec); sc = build_scenes(spec); howie = spec.get("howie", True) is not False
    voiced = bool(spec.get("voice")); words = []
    if voiced:
        import voice
        res = voice.narrate([s.get("vo") for s in sc], tmp, spec.get("voiceName", voice.DEFAULT_VOICE), spec.get("voiceSpeed", 1.0),
                            spec.get("expressive", True))
        for s, r in zip(sc, res):
            if not r: continue
            tight = float(spec.get("pace", 1.0)) < 1.0  # retention cut: less air before and after each line
            s["wav"] = r["wav"]; s["lead"] = 0.3 if tight else 0.55; s["dur"] = max(s["dur"], s["lead"] + r["dur"] + (0.35 if tight else 0.75)); s["words"] = r["words"]
            if s["draw"] is draw_myth:  # reveal the fact as the narrator says "Fact"
                ft = next((w[1] for w in r["words"] if w[0].lower().strip(".:,") == "fact"), None)
                if ft is not None: s["reveal"] = s["lead"] + ft
        json.dump([r.get("check") if r else None for r in res], open(os.path.join(outdir, f"voice-check{suffix}.json"), "w"), indent=1)
    starts = np.cumsum([0] + [s["dur"] for s in sc])[:-1]; total = float(sum(s["dur"] for s in sc))
    for k, s in enumerate(sc):
        for w in s.get("words", []): words.append((w[0], starts[k] + s["lead"] + w[1], starts[k] + s["lead"] + w[2]))
    return spec, sc, howie, voiced, words, starts, total


def main(spec_path, outdir):
    raw = json.load(open(spec_path)); os.makedirs(outdir, exist_ok=True)
    render_one(raw, outdir, "")
    for name, over in (raw.get("variants") or {}).items():  # hook tests: same video, different opening
        v = json.loads(json.dumps(raw)); v.pop("variants", None)
        for k, val in over.items():
            if k == "vo" and isinstance(val, dict): v["vo"] = dict(v.get("vo") or {}, **val)
            else: v[k] = val
        render_one(v, outdir, "-" + name)


def render_one(raw, outdir, suffix):
    tmp = tempfile.mkdtemp(dir=os.environ.get("TMPDIR", "/tmp"))
    spec, sc, howie, voiced, words, starts, total = prepare(raw, tmp, outdir, suffix)
    captions = spec.get("captions", voiced) and bool(words)
    style = STYLES[spec.get("style", "navy")]
    T = howie_frames(sc, total, tmp, style.page) if howie else None
    mix_audio(tmp, total, spec, sc, starts, T, voiced)
    env = envelope(f"{tmp}/m.wav", int(total * FPS) + 2) if spec.get("audio") else None
    for key in spec.get("sizes", ["916", "169", "45", "11"]):
        r = Renderer(spec, sc, key, howie, captions); r.env = env
        if captions: r.set_words(words)
        render_base(r, f"{tmp}/b{key}.mp4")
        compose(f"{tmp}/b{key}.mp4", tmp, r.L, howie, f"{tmp}/af.wav", os.path.join(outdir, f"v{key}{suffix}.mp4"))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(starts[next(k for k, s_ in enumerate(sc) if s_["kind"] == "intro")] + sc[next(k for k, s_ in enumerate(sc) if s_["kind"] == "intro")]["dur"] - 0.6), "-i", os.path.join(outdir, f"v{key}{suffix}.mp4"), "-frames:v", "1", "-q:v", "3",
                        os.path.join(outdir, f"cover{key}{suffix}.jpg")], check=True)
    if not suffix: gbp_graphic(spec, sc, os.path.join(outdir, "gbp.png"), howie)
    subprocess.run(["rm", "-rf", tmp])
    print(json.dumps({"seconds": round(total, 1), "out": outdir, "variant": suffix.lstrip("-") or "a", "style": spec.get("style", "navy"), "format": spec.get("format", "list"), "voice": voiced}))


def preview(spec_path, outdir, sizes=None):
    """stills of every scene (no Howie, no audio) plus gbp.png; uses voice timing only if the spec is not voiced"""
    raw = json.load(open(spec_path)); os.makedirs(outdir, exist_ok=True)
    spec = defaults(raw); sc = build_scenes(spec); howie = spec.get("howie", True) is not False
    for key in sizes or spec.get("sizes", ["916", "169", "45", "11"]):
        r = Renderer(spec, sc, key, howie, False); starts = r.starts
        for k, s in enumerate(sc):
            t = starts[k] + (s["dur"] - 0.5 if s["body"] or k == len(sc) - 1 else s["dur"] - 0.4)
            r.frame(t).convert("RGB").save(f"{outdir}/{key}-{k}.jpg", quality=88)
    gbp_graphic(spec, sc, os.path.join(outdir, "gbp.png"), howie)
