#!/usr/bin/env python3
"""Touch of Hope, January 2027: photo posts and reels built from the store's own website photos.

Usage:
  python3 render_jan.py PHOTO_DIR OUT_DIR [--only j01,j02] [--preview]
PHOTO_DIR holds the store photos (Lewis Marketing Drive > Touch of Hope, Jan 2026) plus star-sky.jpg from make_star_sky.py.
OUT_DIR gets  graphics/<key>.png (1080x1350), gbp/<n>.png (1200x900),
              videos/<key>.mp4 (1080x1920, 30 fps, AAC music), videos/posters/<key>.jpg
--preview renders a still of each video scene instead of the video.
Brand: forest #2c4a3e, sage #8fae95, gold #c79a45, cream #fbf6ee; Playfair Display, Lora italic, Nunito Sans.
"""
import json, os, sys, subprocess, tempfile, math, wave, struct, shutil, html
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.join(HERE, "..", "daily-social", "engine")
FONTS = "file://" + os.path.abspath(os.path.join(ENGINE, "fonts"))
LOGO = "file://" + os.path.abspath(os.path.join(ENGINE, "logo.png"))
FPS = 30

CSS = f"""
@font-face{{font-family:Playfair;src:url({FONTS}/PlayfairDisplay_700Bold.ttf);font-weight:700}}
@font-face{{font-family:Playfair;src:url({FONTS}/PlayfairDisplay_700Bold_Italic.ttf);font-weight:700;font-style:italic}}
@font-face{{font-family:Lora;src:url({FONTS}/Lora_500Medium_Italic.ttf);font-style:italic;font-weight:500}}
@font-face{{font-family:Nunito;src:url({FONTS}/NunitoSans_600SemiBold.ttf);font-weight:600}}
@font-face{{font-family:Nunito;src:url({FONTS}/NunitoSans_700Bold.ttf);font-weight:700}}
@font-face{{font-family:Nunito;src:url({FONTS}/NunitoSans_800ExtraBold.ttf);font-weight:800}}
@font-face{{font-family:Script;src:url({FONTS}/DancingScript_700Bold.ttf)}}
*{{box-sizing:border-box;margin:0;padding:0}}
:root{{--f:#2c4a3e;--fd:#1f362d;--s:#8fae95;--sl:#e4ece4;--g:#c79a45;--gl:#f0dcae;--c:#fbf6ee;--ink:#25302b;--mut:#5f6b64}}
body{{background:#000}}
.c{{position:relative;overflow:hidden;background:var(--c);color:var(--ink);font-family:Nunito,sans-serif}}
.eyebrow{{font:800 22px/1.2 Nunito;letter-spacing:.24em;text-transform:uppercase;color:var(--g);display:flex;align-items:center;gap:16px}}
.eyebrow::after{{content:"";height:2px;width:70px;flex:none;background:var(--g);opacity:.7}}
h1{{font-family:Playfair;font-weight:700;color:var(--f);letter-spacing:-.01em;line-height:1.05}}
h1 em{{font-style:italic;color:var(--g)}}
.verse q{{quotes:none;font:italic 500 30px/1.42 Lora;color:var(--f)}}
.ref{{display:block;margin-top:12px;font:800 17px/1 Nunito;letter-spacing:.2em;text-transform:uppercase;color:var(--g)}}
.foot{{position:absolute;left:0;right:0;bottom:0;display:flex;align-items:center;justify-content:space-between;background:var(--f);color:#fff}}
.mark{{display:flex;align-items:center;gap:16px}}
.logo{{width:auto;display:block;filter:drop-shadow(0 2px 6px #0004)}}
.word{{font-family:Script;color:#fff;line-height:1}}
.word small{{display:block;font:700 14px/1 Nunito;letter-spacing:.22em;text-transform:uppercase;color:var(--gl);margin-top:8px}}
.addr{{font:600 19px/1.4 Nunito;text-align:right;color:#e9efe9}}
.addr b{{color:#fff}}
.photo{{position:absolute;overflow:hidden;background:#ddd}}
.photo img{{width:100%;height:100%;object-fit:cover;display:block}}
.pill{{position:absolute;background:var(--g);color:#fff;font:800 22px/1 Nunito;letter-spacing:.04em;padding:14px 22px;border-radius:999px;white-space:nowrap;box-shadow:0 6px 18px #0003}}
"""

def esc(s):
    t = html.escape(s or "")
    for tag in ["br", "em", "/em", "b", "/b"]:
        t = t.replace("&lt;" + tag + "&gt;", "<" + tag + ">")
    return t

def img(photo_dir, name):
    return "file://" + os.path.abspath(os.path.join(photo_dir, name))

# ---------------------------------------------------------------- photo posts
PHOTO_POSTS = {
    "j01": {"n": 1, "file": "j01-twenty-years", "photo": "store-0503.jpg", "pos": "50% 62%",
            "eyebrow": "Serving Sheldon since 2007", "headline": "20 years of <em>hope</em> in Sheldon",
            "verse": ("Hitherto hath the LORD helped us.", "1 Samuel 7:12 · KJV"), "pill": "Thank you, Sheldon"},
    "j03": {"n": 3, "file": "j03-lift-your-eyes", "photo": "devotions-0483.jpg", "pos": "45% 40%",
            "eyebrow": "A Sunday word", "headline": "Gray winter morning? <em>Lift your eyes.</em>",
            "verse": ("I lift up my eyes to the hills. From where does my help come? My help comes from the LORD, who made heaven and earth.", "Psalm 121:1–2 · ESV"),
            "footRight": "Open Mon–Sat · <b>Sheldon, Iowa</b><br>touchofhopesheldon.com"},
    "j05": {"n": 5, "file": "j05-winter-gift", "photo": "store-0497.jpg", "pos": "50% 45%",
            "eyebrow": "Gift idea", "headline": "A small gift for a <em>long winter week</em>",
            "verse": ("For we walk by faith, not by sight.", "2 Corinthians 5:7 · NKJV"), "pill": "Free gift wrapping"},
    "j07": {"n": 7, "file": "j07-cards", "photo": "cards-0490.jpg", "pos": "50% 50%",
            "eyebrow": "In the store", "headline": "Who could use <em>a card</em> this week?",
            "verse": ("And let us consider how we may spur one another on toward love and good deeds,", "Hebrews 10:24 · NIV"), "pill": "Boxed and single cards"},
}

def foot_html(right, land=False, h=150):
    right = right or "915 3rd Ave · <b>Sheldon, Iowa</b><br>touchofhopesheldon.com"
    lh, ws = (78, 44) if land else (92, 50)
    pad = 64 if land else 72
    return (f'<div class="foot" style="height:{h}px;padding:0 {pad}px"><div class="mark"><img class="logo" style="height:{lh}px" src="{LOGO}" alt="">'
            f'<div class="word" style="font-size:{ws}px">Touch of Hope<small>Christian Books &amp; Gifts</small></div></div>'
            f'<div class="addr">{esc(right)}</div></div>')

def photo_post_html(spec, photo_dir, land):
    W, H = (1200, 900) if land else (1080, 1350)
    src = img(photo_dir, spec["photo"])
    vt, vr = spec["verse"]
    pill = f'<div class="pill" style="{"left:600px;top:52px" if land else "right:56px;top:56px"}">{esc(spec["pill"])}</div>' if spec.get("pill") else ""
    if land:
        body = f"""
<div class="photo" style="left:0;top:0;width:560px;height:{H-118}px;border-radius:0 0 220px 0"><img src="{src}" style="object-position:{spec['pos']}"></div>
<div style="position:absolute;left:620px;top:30px;width:520px;height:{H-118-60}px;display:flex;flex-direction:column;justify-content:center">
  <div class="eyebrow" style="font-size:18px">{esc(spec['eyebrow'])}</div>
  <h1 id="hl" style="font-size:64px;margin-top:20px">{esc(spec['headline'])}</h1>
  <div class="verse" id="vs" style="margin-top:28px;border-left:5px solid var(--g);padding-left:22px"><q style="font-size:27px">“{esc(vt)}”</q><span class="ref" style="font-size:15px">{esc(vr)}</span></div>
</div>{foot_html(spec.get('footRight'), True, 118)}"""
    else:
        ph = 640
        body = f"""
<div class="photo" style="left:56px;top:56px;width:{W-112}px;height:{ph}px;border-radius:28px 28px 220px 28px;box-shadow:0 18px 50px #2c4a3e2e"><img src="{src}" style="object-position:{spec['pos']}"></div>
{pill}
<div style="position:absolute;left:80px;top:{56+ph+10}px;width:{W-160}px;height:{H-150-56-ph-10-34}px;display:flex;flex-direction:column;justify-content:center">
  <div class="eyebrow">{esc(spec['eyebrow'])}</div>
  <h1 id="hl" style="font-size:76px;margin-top:16px">{esc(spec['headline'])}</h1>
  <div class="verse" id="vs" style="margin-top:24px;border-left:5px solid var(--g);padding-left:24px"><q style="font-size:31px">“{esc(vt)}”</q><span class="ref">{esc(vr)}</span></div>
</div>{foot_html(spec.get('footRight'), False, 150)}"""
    return f'<!doctype html><html><head><style>{CSS}</style></head><body><div class="c" id="cv" style="width:{W}px;height:{H}px">{body}</div></body></html>'

FIT_JS = """(o)=>{const hl=document.getElementById('hl'),vs=document.getElementById('vs'),ft=document.querySelector('.foot');
  const lim=()=>ft.getBoundingClientRect().top-o.gap;let fs=parseFloat(getComputedStyle(hl).fontSize),q=vs.querySelector('q'),qs=parseFloat(getComputedStyle(q).fontSize);
  let n=0;while(vs.getBoundingClientRect().bottom>lim()&&n<40){n++;if(fs>o.minH){fs-=2;hl.style.fontSize=fs+'px'}else if(qs>o.minQ){qs-=1;q.style.fontSize=qs+'px'}else break}
  return {ok:vs.getBoundingClientRect().bottom<=lim(),h:fs,q:qs}}"""

# ---------------------------------------------------------------- reels
def vid_page(scenes_html, bg="#1f362d"):
    return f'<!doctype html><html><head><style>{CSS}{VCSS}</style></head><body><div class="c v" id="cv" style="width:1080px;height:1920px;background:{bg}">{scenes_html}</div></body></html>'

VCSS = """
.v .full{position:absolute;inset:0}
.v .kb{position:absolute;inset:-6%;background-size:cover;background-position:center}
.v .shade{position:absolute;inset:0;background:linear-gradient(180deg,#0f1f19cc 0%,#0f1f1955 34%,#0f1f1900 52%,#0f1f1999 78%,#0f1f19ee 100%)}
.v .txt{position:absolute;left:90px;right:90px}
.v .eb{font:800 30px/1.2 Nunito;letter-spacing:.24em;text-transform:uppercase;color:var(--gl)}
.v h1{color:#fff;font-size:112px;line-height:1.04;margin-top:22px;text-shadow:0 4px 30px #0007}
.v h1 em{color:var(--gl)}
.v .card{background:var(--c);border-radius:30px;padding:44px 50px;box-shadow:0 24px 70px #0006;border-left:8px solid var(--g)}
.v .card q{quotes:none;font:italic 500 46px/1.4 Lora;color:var(--f)}
.v .card .ref{font-size:22px;margin-top:20px}
.v .end{position:absolute;inset:0;background:var(--f);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:34px;text-align:center}
.v .end .logo{height:230px}
.v .end .word{font-size:98px}
.v .end .word small{font-size:24px;margin-top:16px}
.v .end p{font:700 38px/1.35 Nunito;color:#fff;max-width:820px}
.v .end p.s{font:600 30px/1.4 Nunito;color:var(--gl)}
.v .bul{display:flex;flex-direction:column;gap:22px;margin-top:44px}
.v .bul div{display:flex;gap:24px;align-items:center;background:#fbf6eef0;color:var(--f);border-radius:22px;padding:24px 30px;font:800 42px/1.2 Nunito;box-shadow:0 10px 30px #0004}
.v .bul i{flex:none;width:20px;height:20px;border-radius:50%;background:var(--g)}
.v .trk{display:flex;flex-direction:column;gap:20px;margin-top:40px}
.v .trk .r{display:flex;gap:26px;align-items:center;border-radius:22px;padding:22px 26px;background:#ffffff14;border:2px solid #ffffff22}
.v .trk .r .n{flex:none;width:72px;height:72px;border-radius:50%;background:#ffffff22;color:#fff;display:grid;place-items:center;font:800 34px Nunito}
.v .trk .r .t{font:800 40px/1.2 Nunito;color:#ffffff66;letter-spacing:.04em}
.v .trk .r.on{background:var(--c);border-color:var(--g)}
.v .trk .r.on .n{background:var(--g)}
.v .trk .r.on .t{color:var(--f);letter-spacing:0}
"""

def kb_layer(url, t0, t1, zoom_from=1.0, zoom_to=1.12, pan=("0%,0%", "-2%,-2%"), pos="center"):
    return {"t0": t0, "t1": t1, "html": f'<div class="full" data-t0="{t0}" data-t1="{t1}" data-fade="0.6"><div class="kb" data-kb="{zoom_from},{zoom_to},{pan[0]},{pan[1]}" style="background-image:url({url});background-position:{pos}"></div><div class="shade"></div></div>'}

def layer(t0, t1, inner, fade=0.5, rise=40):
    return f'<div class="full" data-t0="{t0}" data-t1="{t1}" data-fade="{fade}" data-rise="{rise}">{inner}</div>'

def end_card(t0, t1, line, sub):
    return layer(t0, t1, f'<div class="end"><img class="logo" src="{LOGO}" alt=""><div class="word">Touch of Hope<small>Christian Books &amp; Gifts · Sheldon, Iowa</small></div><p>{esc(line)}</p><p class="s">{esc(sub)}</p></div>', 0.6, 0)

def reel_j02(P):
    L = [kb_layer(img(P, "star-sky.jpg"), 0, 15.0, 1.0, 1.10, ("0%,2%", "-1%,-2%"), "62% 30%")["html"]]
    L.append(layer(0.2, 4.2, '<div class="txt" style="top:1080px"><div class="eb">January 6 · Epiphany</div><h1>Is your nativity <em>still out?</em></h1></div>'))
    L.append(layer(4.4, 8.2, '<div class="txt" style="top:1080px"><div class="eb">Epiphany</div><h1>Today the <em>wise men</em> arrive.</h1></div>'))
    L.append(layer(8.4, 12.8, '<div class="txt" style="top:1120px"><div class="card"><q>“We saw his star when it rose and have come to worship him.”</q><span class="ref">Matthew 2:2 · NIV</span></div></div>'))
    L.append(end_card(12.6, 15.0, "Share your nativity in the comments.", "We love seeing them."))
    return 15.0, "".join(L)

def reel_j04(P):
    L = [kb_layer(img(P, "bibles-0484.jpg"), 0, 4.6, 1.02, 1.16, ("0%,0%", "-2%,-1%"))["html"],
         kb_layer(img(P, "devotions-0483.jpg"), 4.0, 8.8, 1.0, 1.12, ("1%,0%", "-1%,-1%"))["html"],
         kb_layer(img(P, "devotions-0481.jpg"), 8.2, 13.2, 1.02, 1.12, ("0%,1%", "-1%,-1%"))["html"]]
    L.append(layer(0.2, 3.6, '<div class="txt" style="top:240px"><div class="eb">2027 Bible reading</div><h1>Who is reading the Bible <em>with you</em> this year?</h1></div>'))
    L.append(layer(3.8, 8.4, '<div class="txt" style="top:240px"><div class="eb">Read it together</div><div class="bul">'
                   '<div data-in="4.2"><i></i>Pick the same plan</div><div data-in="5.4"><i></i>Text one verse a day</div><div data-in="6.6"><i></i>Pick each other back up</div></div></div>'))
    L.append(layer(8.6, 12.8, '<div class="txt" style="top:1060px"><div class="card"><q>“Two people are better off than one, for they can help each other succeed.”</q><span class="ref">Ecclesiastes 4:9 · NLT</span></div></div>'))
    L.append(end_card(12.6, 15.0, "Tag the person you would invite to read with you.", "Bibles and devotionals in Sheldon"))
    return 15.0, "".join(L)

def reel_j06(P):
    items = ["A devotional to share", "A Christian novel", "A book on prayer", "A true story of faith", "One to pass along"]
    bg = kb_layer(img(P, "devotions-0481.jpg"), 0, 20.0, 1.0, 1.1, ("0%,0%", "-1%,-2%"))["html"]
    L = [bg, layer(0.0, 20.0, '<div class="full" style="background:#14261fcc"></div>', 0.01, 0)]
    L.append(layer(0.2, 15.6, '<div class="txt" style="top:170px"><div class="eb">2027 faith reading challenge</div><h1 style="font-size:84px">5 books, <em>1 year</em></h1></div>', 0.5, 20))
    rows = ""
    for i, it in enumerate(items):
        on = 2.4 + i * 2.4
        rows += f'<div class="r" data-on="{on}"><span class="n">{i+1}</span><span class="t" data-on-text="{esc(it)}">? ? ?</span></div>'
    L.append(layer(0.6, 15.6, f'<div class="txt" style="top:520px"><div class="trk">{rows}</div></div>', 0.5, 20))
    L.append(layer(15.8, 18.0, '<div class="txt" style="top:640px"><div class="card"><q>“An intelligent heart acquires knowledge, and the ear of the wise seeks knowledge.”</q><span class="ref">Proverbs 18:15 · ESV</span></div></div>'))
    L.append(end_card(17.8, 20.0, "Save this list for your next visit.", "We will help you find one for each."))
    return 20.0, "".join(L)

def reel_j08(P):
    L = [kb_layer(img(P, "store-0496.jpg"), 0, 5.0, 1.02, 1.14, ("0%,0%", "-1%,-2%"))["html"],
         kb_layer(img(P, "cards-0490.jpg"), 4.4, 9.2, 1.0, 1.12, ("1%,0%", "-1%,-1%"))["html"],
         kb_layer(img(P, "memorial-0506.jpg"), 8.6, 13.0, 1.02, 1.14, ("0%,1%", "-1%,-1%"))["html"]]
    L.append(layer(0.2, 4.4, '<div class="txt" style="top:220px"><div class="eb">Valentine\'s Day · Feb 14</div><h1>Gifts that <em>say more</em></h1></div>'))
    L.append(layer(4.6, 9.0, '<div class="txt" style="top:220px"><div class="eb">Ideas for someone you love</div><div class="bul">'
                   '<div data-in="4.9"><i></i>A card with a verse</div><div data-in="5.8"><i></i>A devotional for two</div><div data-in="6.7"><i></i>A meaningful keepsake</div><div data-in="7.6"><i></i>Verse decor for home</div></div></div>'))
    L.append(layer(9.2, 12.8, '<div class="txt" style="top:1180px"><div class="card"><q>“Love is patient and kind.”</q><span class="ref">1 Corinthians 13:4 · NLT</span></div></div>'))
    L.append(end_card(12.6, 15.0, "Free gift wrapping, always.", "Open Saturday until 5:00 PM"))
    return 15.0, "".join(L)

REELS = {"j02": ("j02-epiphany", reel_j02, 2, ("Epiphany", "Today the <em>wise men</em> arrive", "We saw his star when it rose and have come to worship him.", "Matthew 2:2 · NIV", "star-sky.jpg")),
         "j04": ("j04-read-together", reel_j04, 4, ("2027 Bible reading", "Who is reading the Bible <em>with you?</em>", "Two people are better off than one, for they can help each other succeed.", "Ecclesiastes 4:9 · NLT", "bibles-0484.jpg")),
         "j06": ("j06-reading-challenge", reel_j06, 6, ("2027 reading challenge", "5 books, <em>1 year</em>", "An intelligent heart acquires knowledge, and the ear of the wise seeks knowledge.", "Proverbs 18:15 · ESV", "devotions-0481.jpg")),
         "j08": ("j08-valentines", reel_j08, 8, ("Valentine's Day · Feb 14", "Gifts that <em>say more</em>", "Love is patient and kind.", "1 Corinthians 13:4 · NLT", "store-0496.jpg"))}

# drives every layer from one clock t (seconds): fades, rise-in, Ken Burns, list items and tracker rows
FRAME_JS = """(t)=>{const E=(x)=>x<0?0:x>1?1:x*x*(3-2*x);
 document.querySelectorAll('[data-t0]').forEach(l=>{const a=+l.dataset.t0,b=+l.dataset.t1,f=+(l.dataset.fade||.5),r=+(l.dataset.rise||0);
   let o=t<a||t>b?0:Math.min(E((t-a)/f),E((b-t)/f));if(a<=0.001&&t<f)o=1;l.style.opacity=o;l.style.transform=r?'translateY('+((1-Math.min(1,E((t-a)/(f*1.6))))*r)+'px)':'';
   l.style.visibility=o>0.001?'visible':'hidden';
   const kb=l.querySelector('[data-kb]');if(kb){const [z0,z1,p0,p1]=kb.dataset.kb.split(',').reduce((acc,v,i)=>{if(i<2)acc.push(+v);else acc.push(v);return acc},[]);
     const parts=kb.dataset.kb.split(',');const zf=+parts[0],zt=+parts[1],x0=parseFloat(parts[2]),y0=parseFloat(parts[3]),x1=parseFloat(parts[4]),y1=parseFloat(parts[5]);
     const k=Math.max(0,Math.min(1,(t-a)/Math.max(.01,b-a)));const z=zf+(zt-zf)*k;kb.style.transform='translate('+(x0+(x1-x0)*k)+'%,'+(y0+(y1-y0)*k)+'%) scale('+z+')'}});
 document.querySelectorAll('[data-in]').forEach(d=>{const k=E((t-(+d.dataset.in))/0.45);d.style.opacity=k;d.style.transform='translateX('+((1-k)*-60)+'px)'});
 document.querySelectorAll('[data-on]').forEach(r=>{const on=t>=+r.dataset.on;r.classList.toggle('on',on);const tx=r.querySelector('[data-on-text]');tx.textContent=on?tx.dataset.onText:'? ? ?';
   const k=E((t-(+r.dataset.on))/0.35);r.style.transform=on?'scale('+(1.04-0.04*k)+')':''});
 return true}"""

def music(path, dur, seed=0):
    """Original soft piano-pad bed (no samples, nothing to license): I-V-vi-IV in C, slow attack, gentle echo."""
    sr = 44100
    n = int(sr * dur)
    import numpy as np
    t = np.arange(n) / sr
    chords = [[261.63, 329.63, 392.00], [196.00, 246.94, 293.66], [220.00, 261.63, 329.63], [174.61, 220.00, 261.63]]
    if seed % 2:
        chords = chords[2:] + chords[:2]
    beat = dur / 4.0 if dur <= 16 else dur / 5.0
    out = np.zeros(n)
    for i in range(int(math.ceil(dur / beat))):
        ch = chords[i % 4]
        s0 = int(i * beat * sr)
        s1 = min(n, int((i + 1) * beat * sr + 1.2 * sr))
        tt = np.arange(s1 - s0) / sr
        env = np.minimum(1, tt / 0.9) * np.exp(-tt / (beat * 1.4))
        for j, f in enumerate(ch):
            for h, a in ((1, 1.0), (2, 0.28), (3, 0.08)):
                out[s0:s1] += 0.10 * a * env * np.sin(2 * np.pi * f * h * tt + j)
        bass = ch[0] / 2
        out[s0:s1] += 0.08 * env * np.sin(2 * np.pi * bass * tt)
        # a soft melody note on each chord
        mel = ch[(i + seed) % 3] * 2
        menv = np.minimum(1, tt / 0.05) * np.exp(-tt / 0.9)
        out[s0:s1] += 0.035 * menv * np.sin(2 * np.pi * mel * tt)
    d = int(0.33 * sr)
    for _ in range(3):
        out[d:] += 0.35 * out[:-d]
    fade = np.minimum(1, t / 0.8) * np.minimum(1, (dur - t) / 1.6)
    out *= fade
    out = out / (np.max(np.abs(out)) + 1e-9) * 0.5
    with wave.open(path, "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((out * 32767).astype("<i2").tobytes())

def gbp_for_reel(meta, P, n, out_dir, page):
    eb, hl, vt, vr, ph = meta
    spec = {"photo": ph, "pos": "50% 50%", "eyebrow": eb, "headline": hl, "verse": (vt, vr)}
    page.set_viewport_size({"width": 1200, "height": 900})
    load(page, photo_post_html(spec, P, True))
    r = page.evaluate(FIT_JS, {"gap": 24, "minH": 36, "minQ": 18})
    page.locator("#cv").screenshot(path=os.path.join(out_dir, "gbp", f"j{n:02d}.png"))
    return r

_TMPD = tempfile.mkdtemp(prefix="toh-pages-")
def load(page, html_text):
    p = os.path.join(_TMPD, "page.html")
    open(p, "w").write(html_text)
    page.goto("file://" + p)
    page.evaluate("document.fonts.ready")
    page.wait_for_function("Array.from(document.images).every(i=>i.complete)", timeout=15000)
    page.wait_for_timeout(150)

def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    P, OUT = a[0], a[1]
    only = None
    for x in sys.argv:
        if x.startswith("--only"):
            only = sys.argv[sys.argv.index(x) + 1].split(",")
    preview = "--preview" in sys.argv
    for d in ("graphics", "gbp", "videos", "videos/posters", "preview"):
        os.makedirs(os.path.join(OUT, d), exist_ok=True)
    report = {"ok": True, "files": [], "warnings": []}
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        page = b.new_page()
        for key, spec in PHOTO_POSTS.items():
            if only and key not in only:
                continue
            for land in (False, True):
                page.set_viewport_size({"width": 1200 if land else 1080, "height": 900 if land else 1350})
                load(page, photo_post_html(spec, P, land))
                r = page.evaluate(FIT_JS, {"gap": 24 if land else 30, "minH": 40 if land else 52, "minQ": 18 if land else 21})
                if not r["ok"]:
                    report["ok"] = False; report["warnings"].append(f"{key} {'gbp' if land else '4:5'}: text does not fit")
                f = os.path.join(OUT, "gbp", f"j{spec['n']:02d}.png") if land else os.path.join(OUT, "graphics", spec["file"] + ".png")
                page.locator("#cv").screenshot(path=f); report["files"].append(f)
        for key, (fname, fn, n, meta) in REELS.items():
            if only and key not in only:
                continue
            dur, scenes = fn(P)
            page.set_viewport_size({"width": 1080, "height": 1920})
            load(page, vid_page(scenes)); page.wait_for_timeout(600)
            if preview:
                for i, t in enumerate([1.5, 3.0, 6.0, 10.0, 13.0, dur - 0.5]):
                    page.evaluate(FRAME_JS, t)
                    page.screenshot(path=os.path.join(OUT, "preview", f"{fname}-{i}.jpg"), type="jpeg", quality=80)
                continue
            tmp = tempfile.mkdtemp(prefix="toh-reel-")
            frames = int(dur * FPS)
            for i in range(frames):
                page.evaluate(FRAME_JS, i / FPS)
                page.screenshot(path=os.path.join(tmp, f"f{i:05d}.jpg"), type="jpeg", quality=92)
            page.evaluate(FRAME_JS, 2.0)
            poster = os.path.join(OUT, "videos", "posters", fname + ".jpg")
            page.screenshot(path=poster, type="jpeg", quality=88)
            wav = os.path.join(tmp, "m.wav"); music(wav, dur, n)
            mp4 = os.path.join(OUT, "videos", fname + ".mp4")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", os.path.join(tmp, "f%05d.jpg"), "-i", wav,
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-shortest", mp4], check=True)
            shutil.rmtree(tmp)
            report["files"] += [mp4, poster]
            r = gbp_for_reel(meta, P, n, OUT, page)
            if not r["ok"]:
                report["ok"] = False; report["warnings"].append(f"{key} gbp: text does not fit")
            report["files"].append(os.path.join(OUT, "gbp", f"j{n:02d}.png"))
        b.close()
    print(json.dumps(report, indent=1))

if __name__ == "__main__":
    main()
