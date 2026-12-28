"""Scoreboard for the Howie engagement series (Michael's request, Dec 6, 2026).

usage: python3 tools/howie_tracker.py published.json [published2.json ...]
  published*.json: saved responses of HighLevel get-posts {"type": "published"} (the raw execute_operation output,
  or just the posts list). Writes daily-social/reports/howie-series.json and .md and prints the markdown.

How it works
- Each Howie video was queued from tools/queue/howie-series-2026-12*.json; the results files map every channel copy
  to its scheduled post id. When HighLevel publishes, the published post carries that id as parentPostId.
- HighLevel gives per-post likes, comments and shares (no per-post views). Our own first comment counts as a
  comment, so it is subtracted when the copy had one.
- Score = likes + 2 x comments + 3 x shares (comments and shares are what spread a post).
- Baseline: every other published video post (any media .mp4) in the same window, averaged per post.
"""
import json, glob, os, sys, statistics, datetime as dt

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
IDEAS = {
    "2026-12-08-hv-spot": "Spot the Mistake", "2026-12-12-hv-pick": "Pick One", "2026-12-15-hv-send": "Send This To",
    "2026-12-19-hv-prompt": "Steal Howie's Prompt", "2026-12-21-hv-slow-week": "Slow Week To-Do List",
    "2026-12-23-hv-reviews": "Howie's 1-Star Reviews", "2026-12-26-hv-finish": "Finish the Sentence",
    "2026-12-29-hv-glowup": "Google Listing Glow-Up", "2027-01-02-hv-rate-ad": "Rate This Ad",
    "2027-01-05-hv-guess": "Guess the Business", "2027-01-07-hv-seo": "SEO for Grandpa", "2027-01-09-hv-algorithm": "Howie vs. the Algorithm",
}


def load_posts(paths):
    out = []
    for p in paths:
        d = json.load(open(p))
        if isinstance(d, dict):
            d = d.get("data", d); d = d.get("results", d); d = d.get("posts", d)
        out += d
    seen = {}
    for x in out: seen[x["_id"]] = x
    return list(seen.values())


def mapping():
    m = {}
    for f in glob.glob(os.path.join(ROOT, "tools/queue/results/howie-series-2026-12*.json")):
        for r in json.load(open(f)).get("results", []):
            if r.get("postId"): m[r["postId"]] = (KEY_ALIASES.get(r["key"], r["key"]), r["ch"])
    return m


# The Dec 21 slot was scheduled as "hv-horoscope" and swapped to the Slow Week video on Dec 19
# (tools/queue/results/dec21-slow-week-swap.json edited the same post ids).
KEY_ALIASES = {"2026-12-21-hv-horoscope": "2026-12-21-hv-slow-week"}


def score(ins, own_comment):
    c = max(0, (ins.get("comment") or 0) - (1 if own_comment else 0))
    l = ins.get("like") or 0; s = ins.get("share") or 0
    return l, c, s, l + 2 * c + 3 * s


def main(paths):
    posts = load_posts(paths); m = mapping()
    ideas = {k: dict(idea=v, date=k[:10], posts=0, likes=0, comments=0, shares=0, score=0, channels={}, links=[]) for k, v in IDEAS.items()}
    base = []
    for p in posts:
        ins = p.get("insights") or {}; own = bool(p.get("followUpComment"))
        l, c, s, sc = score(ins, own)
        hit = m.get(p.get("parentPostId"))
        if hit and hit[0] in ideas:
            I = ideas[hit[0]]; I["posts"] += 1; I["likes"] += l; I["comments"] += c; I["shares"] += s; I["score"] += sc
            ch = hit[1].replace("-b", ""); I["channels"][ch] = I["channels"].get(ch, 0) + sc
            if p.get("previewLink"): I["links"].append(p["previewLink"])
        elif any(".mp4" in (x.get("url") or "") for x in p.get("media") or []):
            base.append(sc)
    bavg = statistics.mean(base) if base else 0
    rows = sorted([v for v in ideas.values() if v["posts"]], key=lambda v: -v["score"] / max(1, v["posts"]))
    for v in rows:
        v["perPost"] = round(v["score"] / v["posts"], 2); v["vsBaseline"] = round(v["perPost"] / bavg, 2) if bavg else None
        v["bestChannel"] = max(v["channels"], key=v["channels"].get) if v["channels"] and max(v["channels"].values()) > 0 else ""
    pending = [v["idea"] + " (" + v["date"] + ")" for v in ideas.values() if not v["posts"]]
    rep = dict(updated=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), baselinePerPost=round(bavg, 2), baselinePosts=len(base), ranking=rows, notYetPosted=pending,
               method="score = likes + 2 x comments + 3 x shares, own first comment removed; per-post average across channel copies")
    os.makedirs(os.path.join(ROOT, "daily-social/reports"), exist_ok=True)
    json.dump(rep, open(os.path.join(ROOT, "daily-social/reports/howie-series.json"), "w"), indent=1)
    md = [f"# Howie engagement series scoreboard", f"Updated {rep['updated'][:16]} UTC. Other videos in the same window average {rep['baselinePerPost']} per post ({len(base)} posts).", "",
          "| Rank | Idea | Posted | Likes | Comments | Shares | Score per post | vs other videos | Best channel |", "|---|---|---|---|---|---|---|---|---|"]
    for i, v in enumerate(rows, 1):
        md.append(f"| {i} | {v['idea']} | {v['date']} | {v['likes']} | {v['comments']} | {v['shares']} | {v['perPost']} | {v['vsBaseline'] if v['vsBaseline'] is not None else '-'}x | {v['bestChannel'] or '-'} |")
    if pending: md += ["", "Not posted yet: " + ", ".join(pending)]
    md += ["", rep["method"] + ". HighLevel does not report views per post, so reach is not part of the score."]
    open(os.path.join(ROOT, "daily-social/reports/howie-series.md"), "w").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main(sys.argv[1:])
