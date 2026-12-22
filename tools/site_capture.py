#!/usr/bin/env python3
"""Full-page screenshots of public web pages for Lewis Marketing posts (desktop 1440 wide and phone 390 wide @3x).

Each tools/capture/<name>.json is {"jobs": [{"url": "https://...", "out": "daily/x/<id>/src"}]}; "out" must be under daily/x/.
Writes <out>/desktop-full.png and <out>/mobile-full.png, then moves the job file to tools/capture/done/.
The page is scrolled to the bottom first so lazy-loaded images appear. Nothing is clicked or submitted.
"""
import json, glob, os, shutil, time
from playwright.sync_api import sync_playwright

def shoot(p, url, out, w, h, scale, mobile, name):
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": w, "height": h}, device_scale_factor=scale, is_mobile=mobile, has_touch=mobile,
                        user_agent=None if not mobile else "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")
    pg = ctx.new_page(); pg.goto(url, wait_until="networkidle", timeout=90000)
    H = pg.evaluate("document.body.scrollHeight")
    for y in range(0, H, 600): pg.evaluate(f"window.scrollTo(0,{y})"); time.sleep(0.25)
    pg.evaluate("window.scrollTo(0,0)"); time.sleep(2)
    pg.screenshot(path=os.path.join(out, name), full_page=True); b.close()

with sync_playwright() as p:
    for f in sorted(glob.glob("tools/capture/*.json")):
        for j in json.load(open(f))["jobs"]:
            out = os.path.normpath(j["out"]); assert out.startswith("daily/x/"), out
            os.makedirs(out, exist_ok=True)
            shoot(p, j["url"], out, 1440, 900, 1, False, "desktop-full.png")
            shoot(p, j["url"], out, 390, 844, 3, True, "mobile-full.png")
        os.makedirs("tools/capture/done", exist_ok=True); shutil.move(f, "tools/capture/done/" + os.path.basename(f))
