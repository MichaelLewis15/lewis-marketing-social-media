#!/usr/bin/env python3
"""Upsert Social Post records into the Lewis Marketing HighLevel custom object (custom_objects.social_posts).

Since Dec 16, 2026 HighLevel is the source of truth for Lewis Marketing's social calendar (Michael's decision).
Every task that plans or schedules a Lewis Marketing post writes its record here; the LM Social Calendar app in
AI Studio reads the same records.

Queue: push tools/sp/<name>.json = {"name": "...", "records": [{"post_key": "...", <field>: <value>, ...}]}.
Field keys are the object's field keys without the prefix (post_key, title, post_date "YYYY-MM-DD", post_time,
schedule_at, slot, status, format, channels [list], series, pillar, topic, goal, hook, double_hook, copy_<channel>,
youtube_title, first_comment, alt_text, media_url, media_916, gbp_image, cover_url, cta_link, hashtags, sources,
hl_post_ids (JSON string), likes, comments, shares, score, performance (JSON string), qc, notes, made_by, spec_path,
legacy_id). A record whose post_key already exists is updated (only the fields given; hl_post_ids and channels are merged, and
fields listed in "_create_only" are only written when the record is new; fields listed in "_replace" are written as given, not merged); otherwise it is created.
Results: tools/sp/results/<name>.json; the queue file moves to tools/sp/done/.
Lewis Marketing only: the location is fixed and checked.
"""
import glob, json, os, pathlib, shutil, sys, time
import requests

LOC = "Auzaxxusb4MezZd78QIC"
KEY = "custom_objects.social_posts"
API = "https://services.leadconnectorhq.com"
tok = os.environ.get("HL_TOKEN") or sys.exit("HL_TOKEN missing")
H = {"Authorization": f"Bearer {tok}", "Version": "2021-07-28", "Accept": "application/json", "Content-Type": "application/json"}
LIMITS = {"TEXT": 2000}
PROPS = {}


def call(method, path, **kw):
    for attempt in range(5):
        r = requests.request(method, API + path, headers=H, timeout=60, **kw)
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(2 + attempt * 3); continue
        if not r.ok:
            raise RuntimeError(f"{r.status_code} {r.text[:300]}")
        return r.json() if r.text else {}
    raise RuntimeError(f"{r.status_code} {r.text[:300]}")


def existing():
    out, page = {}, 1
    global PROPS
    while True:
        d = call("POST", f"/objects/{KEY}/records/search", json={"locationId": LOC, "page": page, "pageLimit": 100})
        recs = d.get("records") or []
        for r in recs:
            k = (r.get("properties") or {}).get("post_key")
            if k: out[k] = r["id"]; PROPS[k] = r.get("properties") or {}
        if len(recs) < 100: break
        page += 1
    return out


def clean(props):
    p = {}
    for k, v in props.items():
        if v is None or v == "" or v == [] or v is False: continue
        if v is True: v = "yes"
        if isinstance(v, (dict,)) and k in ("hl_post_ids", "performance"): v = json.dumps(v)
        p[k] = v
    return p


def main():
    # Lewis Marketing check: the Social Posts object only exists in the Lewis Marketing sub-account
    sch = call("GET", f"/objects/{KEY}?locationId={LOC}")
    if ((sch.get("object") or {}).get("locationId")) != LOC:
        sys.exit("location check failed")
    files = sorted(glob.glob("tools/sp/*.json"))
    if not files: print("nothing queued"); return
    have = existing(); bad = 0
    for f in files:
        q = json.load(open(f)); res = []
        for rec in q.get("records", []):
            k = rec.get("post_key")
            try:
                create_only = rec.pop("_create_only", [])
                replace = rec.pop("_replace", [])  # fields written as given instead of merged (repairs)
                props = clean(rec)
                if k in have:
                    props.pop("post_key", None)
                    for c in create_only: props.pop(c, None)
                    old = PROPS.get(k, {})
                    if "hl_post_ids" in props and "hl_post_ids" not in replace:  # merge channel -> postId maps
                        try: m = json.loads(old.get("hl_post_ids") or "{}")
                        except Exception: m = {}
                        m.update(json.loads(props["hl_post_ids"])); props["hl_post_ids"] = json.dumps(m)
                    if "channels" in props and "channels" not in replace:
                        props["channels"] = sorted(set(old.get("channels") or []) | set(props["channels"]))
                    if "channels" in props and set(props["channels"]) == set(old.get("channels") or []):
                        props.pop("channels")  # HighLevel 422s on a record update that resends the multi-select unchanged
                    call("PUT", f"/objects/{KEY}/records/{have[k]}?locationId={LOC}", json={"properties": props})
                    res.append({"post_key": k, "id": have[k], "action": "updated"})
                else:
                    d = call("POST", f"/objects/{KEY}/records", json={"locationId": LOC, "properties": props})
                    rid = (d.get("record") or {}).get("id"); have[k] = rid
                    res.append({"post_key": k, "id": rid, "action": "created"})
            except Exception as e:
                bad += 1; res.append({"post_key": k, "error": str(e)[:300]})
            time.sleep(0.15)
        n = q.get("name") or pathlib.Path(f).stem
        os.makedirs("tools/sp/results", exist_ok=True); os.makedirs("tools/sp/done", exist_ok=True)
        json.dump({"name": n, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "results": res},
                  open(f"tools/sp/results/{n}.json", "w"), indent=1)
        shutil.move(f, f"tools/sp/done/{pathlib.Path(f).name}")
        print(n, len(res), "records,", sum(1 for r in res if "error" in r), "errors")
    if bad: print(f"{bad} errors", file=sys.stderr)


if __name__ == "__main__":
    main()
