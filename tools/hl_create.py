#!/usr/bin/env python3
"""Create HighLevel Social Planner posts from queue files (Lewis Marketing sub-account only).

Each tools/queue/<name>.json is {"name": str, "requests": [{"key": str, "ch": str, "body": {...create-post body...}}]}.
A request with "op": "edit" and "postId" updates that existing scheduled post instead (PUT, full body; optional overrides:
media, thumbnail, summary, followUpComment, youtubeTitle, gmbUrl, instagramPostDetails (merged, e.g. {"type":"reel","trialReel":{"enabled":true,"graduationStrategy":"SS_PERFORMANCE"}}); "ch" should be the channel name, e.g. "instagram-b"); the post must still be
scheduled in Lewis Marketing and every account must be on the allow-list (Michael, Nov 15, 2026: video refresh).
Posts that already exist (same accounts, same time, same caption start) are not created twice.
Results go to tools/queue/results/<name>.json and the queue file moves to tools/queue/done/.
"""
import json, os, sys, time, glob, pathlib, datetime, shutil
import requests

LOC = "Auzaxxusb4MezZd78QIC"
API = "https://services.leadconnectorhq.com"
tok = os.environ.get("HL_TOKEN") or sys.exit("HL_TOKEN missing")
H = {"Authorization": f"Bearer {tok}", "Version": "2021-07-28", "Accept": "application/json"}
ALLOWED = {  # every account id must belong to Lewis Marketing
    "6675b1152123b76d2cb7ec8d_Auzaxxusb4MezZd78QIC_124357354103962_page",
    "6675b1322123b7346cb7ecc4_Auzaxxusb4MezZd78QIC_17841464797997853", "6974f71315e87de6131f1713_Auzaxxusb4MezZd78QIC_17841400063513065",
    "68d68df020e681b7200fb3ae_Auzaxxusb4MezZd78QIC_24504201975874302_profile", "68d684430fc868ea55121fdf_Auzaxxusb4MezZd78QIC_24650188417974800_profile",
    "6675e2e22123b7a466b82e33_Auzaxxusb4MezZd78QIC_98983841_page", "6675e2e22123b7a466b82e33_Auzaxxusb4MezZd78QIC_hn49b7zgrI_profile",
    "68dc3e3bdc1b7a12e2779aab_Auzaxxusb4MezZd78QIC_did:plc:i3zzvh6smkiehpyclum7joqx_profile",
    "667a3352ceefda726b068695_Auzaxxusb4MezZd78QIC_16686709381460546882",
    "67a286f2eaec938fc59d4a1f_Auzaxxusb4MezZd78QIC_000AlqRhqEhuK7uXTtFJEtx0AUKzfrGtGc_business", "6aec9b753618c2977d914b21_Auzaxxusb4MezZd78QIC_000T0vo8yqq166O6aGY1qWWS5wHosmUap_business",
    "684183bc498afab8fb028089_Auzaxxusb4MezZd78QIC_UCCm2FqNIL0bCzJkjBhVFOYg_profile", "6aec7ace67bad83a8dce3af3_Auzaxxusb4MezZd78QIC_UC5HHW7Um6dk_6M4sfDzdEFw_profile",
}


EDIT_KEEP = ("accountIds", "summary", "media", "status", "scheduleDate", "type", "followUpComment", "createdBy", "tags", "categoryId",
             "facebookPostDetails", "instagramPostDetails", "linkedinPostDetails", "youtubePostDetails", "gmbPostDetails", "tiktokPostDetails")


def call(method, path, **kw):
    for a in range(5):
        r = requests.request(method, API + path, headers=H, timeout=120, **kw)
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(4 * (a + 1)); continue
        if r.status_code >= 400:
            raise RuntimeError(f"{r.status_code}: {r.text[:300]}")
        return r.json() if r.text else {}
    raise RuntimeError(f"kept failing {r.status_code}")


def existing(frm, to):
    out, skip = [], 0
    while True:
        d = call("POST", f"/social-media-posting/{LOC}/posts/list", json={"type": "scheduled", "skip": str(skip), "limit": "100", "fromDate": frm, "toDate": to})
        ps = (d.get("results") or {}).get("posts") or []
        out += ps
        if len(ps) < 100: break
        skip += 100
    return out


def sig(b):
    return (tuple(sorted(b.get("accountIds") or [])), b.get("scheduleDate", "")[:16], (b.get("summary") or "")[:80])


CH = {"facebook": "facebook", "instagram": "instagram", "instagram-b": "instagram_b", "threads": "threads", "threads-b": "threads_b",
      "linkedin": "linkedin", "linkedin-b": "linkedin_b", "bluesky": "bluesky", "gbp": "gbp", "tiktok": "tiktok", "tiktok-b": "tiktok_b",
      "youtube": "youtube", "youtube-b": "youtube_b"}


def social_post_records(name, reqs, res):
    """HighLevel is the source of truth for the calendar (Dec 16, 2026): mirror every queued post into the
    Social Posts custom object (tools/sp_sync.py runs right after this in the same workflow)."""
    from zoneinfo import ZoneInfo
    ok = {(x["key"], x["ch"]): x for x in res if x.get("postId") and not x.get("error")}
    recs = {}
    for r in reqs:
        x = ok.get((r.get("key"), r.get("ch")))
        if not x: continue
        b = r.get("body") or {}
        rec = recs.setdefault(r["key"], {"post_key": r["key"], "status": "scheduled", "made_by": "queue:" + name,
                                         "hl_post_ids": {}, "channels": [], "_create_only": ["title", "hook", "format"]})
        if r["ch"] not in CH and r.get("op") == "edit": continue  # edit queued by account id: channels already on the record
        ch = CH.get(r["ch"], r["ch"].replace("-", "_"))
        rec["hl_post_ids"][ch] = x["postId"]; rec["channels"].append(ch)
        when = x.get("when") or b.get("scheduleDate")
        if when:
            t = datetime.datetime.fromisoformat(when.replace("Z", "+00:00")).astimezone(ZoneInfo("America/Chicago"))
            if not rec.get("schedule_at") or when < rec["schedule_at"]:
                rec["schedule_at"] = when; rec["post_date"] = t.strftime("%Y-%m-%d")
                rec["post_time"] = t.strftime("%I:%M %p").lstrip("0")
        if r.get("op") == "edit" and not b.get("summary"): continue
        base = ch.split("_")[0]
        if b.get("summary") and base in ("facebook", "instagram", "threads", "linkedin", "bluesky", "gbp", "tiktok", "youtube"):
            rec.setdefault("copy_" + base, b["summary"])
            first = b["summary"].strip().split("\n")[0]
            rec.setdefault("hook", first); rec.setdefault("title", first[:90])
        if b.get("followUpComment") and base != "bluesky": rec.setdefault("first_comment", b["followUpComment"])
        for m in b.get("media") or []:
            u, typ = m.get("url", ""), str(m.get("type", ""))
            if m.get("altText"): rec.setdefault("alt_text", m["altText"])
            if base == "gbp" and typ.startswith("image"): rec["gbp_image"] = u
            elif typ.startswith("video") and base == "tiktok": rec["media_916"] = u
            elif u: rec.setdefault("media_url", u)
            rec.setdefault("format", "video" if typ.startswith("video") else "graphic")
        yt = (b.get("youtubePostDetails") or {}).get("title")
        if yt: rec.setdefault("youtube_title", yt)
        g = (b.get("gmbPostDetails") or {}).get("url")
        if g: rec.setdefault("cta_link", g)
    if not recs: return
    for rec in recs.values():
        rec["hl_post_ids"] = json.dumps(rec["hl_post_ids"]); rec["channels"] = sorted(set(rec["channels"]))
    os.makedirs("tools/sp", exist_ok=True)
    pathlib.Path(f"tools/sp/queue-{name}.json").write_text(json.dumps({"name": f"queue-{name}", "records": list(recs.values())}, indent=1))


def main():
    files = sorted(glob.glob("tools/queue/*.json"))
    if not files:
        print("Nothing queued."); return
    bad = 0
    for f in files:
        q = json.load(open(f)); reqs = q["requests"]; name = q.get("name") or pathlib.Path(f).stem
        dates = sorted((r.get("body") or {}).get("scheduleDate") or r.get("when") for r in reqs)
        frm = (datetime.datetime.fromisoformat(dates[0].replace("Z", "")) - datetime.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        to = (datetime.datetime.fromisoformat(dates[-1].replace("Z", "")) + datetime.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        have = {sig(p): p["_id"] for p in existing(frm, to)}
        res = []
        for r in reqs:
            b = r.get("body") or {}
            if r.get("op") == "edit" and not b:
                try:
                    cur = call("GET", f"/social-media-posting/{LOC}/posts/{r['postId']}")
                    cp = ((cur.get("results") or {}).get("post")) or cur.get("post") or {}
                    b = {k: cp[k] for k in EDIT_KEEP if cp.get(k) not in (None, {}, [], "")}
                    for k in [k for k in b if k.endswith("PostDetails")]:
                        b[k] = {x: y for x, y in b[k].items() if y is not None and x != "shortenedLinks"} or None
                        if b[k] is None: del b[k]
                    if r.get("media"): b["media"] = r["media"]
                    b["status"] = "scheduled"
                    b["userId"] = cp.get("createdBy") or "0T5YzQFGjmXmN5py288b"; b.setdefault("createdBy", b["userId"])
                    if r.get("summary"): b["summary"] = r["summary"]
                    if r.get("followUpComment"): b["followUpComment"] = r["followUpComment"]
                    if r.get("youtubeTitle") and b.get("youtubePostDetails"): b["youtubePostDetails"]["title"] = r["youtubeTitle"]
                    if r.get("gmbUrl") and b.get("gmbPostDetails"): b["gmbPostDetails"]["url"] = r["gmbUrl"]
                    if r.get("instagramPostDetails"): b["instagramPostDetails"] = {**(b.get("instagramPostDetails") or {}), **r["instagramPostDetails"]}
                    if r.get("thumbnail") and b["media"] and str(b["media"][0].get("type", "")).startswith("video"):
                        b["media"][0]["thumbnail"] = r["thumbnail"]
                except Exception as e:
                    res.append({"key": r["key"], "ch": r["ch"], "postId": r["postId"], "error": "read: " + str(e)[:280]}); bad += 1; continue
            if not set(b.get("accountIds") or []) <= ALLOWED:
                res.append({**{k: r[k] for k in ("key", "ch")}, "error": "account not in Lewis Marketing allow-list"}); bad += 1; continue
            if b.get("scheduleDate", "") < datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S"):
                res.append({"key": r["key"], "ch": r["ch"], "error": "time passed"}); bad += 1; continue
            if r.get("op") == "edit":
                try:
                    cur = call("GET", f"/social-media-posting/{LOC}/posts/{r['postId']}")
                    cp = ((cur.get("results") or {}).get("post")) or cur.get("post") or {}
                    if cp.get("locationId") not in (None, LOC) or cp.get("status") not in (None, "scheduled"):
                        raise RuntimeError(f"post is {cp.get('status')} in {cp.get('locationId')}; only scheduled Lewis Marketing posts are edited")
                    call("PUT", f"/social-media-posting/{LOC}/posts/{r['postId']}", json=b)
                    res.append({"key": r["key"], "ch": r["ch"], "postId": r["postId"], "when": b.get("scheduleDate"), "edited": True})
                    print("edited", r["key"], r["ch"], r["postId"])
                except Exception as e:
                    res.append({"key": r["key"], "ch": r["ch"], "postId": r["postId"], "error": str(e)[:300]}); bad += 1
                    print("FAILED edit", r["key"], r["ch"], e, file=sys.stderr)
                time.sleep(0.4); continue
            s = sig(b)
            if s in have:
                res.append({"key": r["key"], "ch": r["ch"], "postId": have[s], "when": b["scheduleDate"], "existed": True}); continue
            try:
                d = call("POST", f"/social-media-posting/{LOC}/posts", json=b)
                pid = ((d.get("results") or {}).get("post") or {}).get("_id") or (d.get("post") or {}).get("_id")
                if not pid: raise RuntimeError("no post id in response: " + json.dumps(d)[:200])
                have[s] = pid
                res.append({"key": r["key"], "ch": r["ch"], "postId": pid, "when": b["scheduleDate"]})
                print("created", r["key"], r["ch"], pid)
            except Exception as e:
                res.append({"key": r["key"], "ch": r["ch"], "error": str(e)[:300]}); bad += 1
                print("FAILED", r["key"], r["ch"], e, file=sys.stderr)
            time.sleep(0.4)
        pathlib.Path(f"tools/queue/results/{name}.json").write_text(json.dumps({"name": name, "at": datetime.datetime.utcnow().isoformat() + "Z", "results": res}, indent=1))
        shutil.move(f, f"tools/queue/done/{pathlib.Path(f).name}")
        try:
            social_post_records(name, reqs, res)
        except Exception as e:
            print("::warning::Social Post records not queued:", e)
        print(name, "created/linked", sum(1 for x in res if x.get("postId")), "failed", sum(1 for x in res if x.get("error")))
    if bad: print(f"::warning::{bad} request(s) failed; see tools/queue/results")


if __name__ == "__main__":
    main()
