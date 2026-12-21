#!/usr/bin/env python3
"""Build a production brief for one verified topic from live Google News data.

Usage: python3 brief.py "<query>" "<working title>" [--out brief.md]
Prints the brief and writes it to brief.md next to this file.
"""
import sys, os, json, datetime
import scan

OUT = os.path.dirname(os.path.abspath(__file__))


def collect(q, hours=72):
    items = scan.news_search(q, "ar", "EG", "EG:ar")
    rows = []
    for i in items:
        if not i["ts"]:
            continue
        age = (scan.NOW - i["ts"]).total_seconds() / 3600
        if age <= hours:
            rows.append({"title": i["title"], "source": i["source"], "age_h": round(age, 1)})
    rows.sort(key=lambda r: r["age_h"])
    return rows


def main():
    q = sys.argv[1]
    title = sys.argv[2]
    rows = collect(q)
    srcs = sorted({r["source"] for r in rows})
    brief = {
        "query": q,
        "title": title,
        "generated_at": scan.NOW.isoformat(),
        "sources_n": len(srcs),
        "sources": srcs[:10],
        "articles": rows[:10],
        "confidence": "medium" if len(srcs) >= 4 else "low",
        "penalties": ["Google Trends RSS stale at scan time", "Wikipedia pageviews 1-2 day lag", "Reddit blocked"],
    }
    with open(os.path.join(OUT, "brief.json"), "w") as f:
        json.dump(brief, f, ensure_ascii=False, indent=2)
    print(json.dumps(brief, ensure_ascii=False, indent=2)[:4000])


if __name__ == "__main__":
    main()
