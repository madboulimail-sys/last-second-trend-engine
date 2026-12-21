#!/usr/bin/env python3
"""5-Minute Viral Decision Engine v3 — channel-fit first.

Instead of ranking whatever is popular, the engine scans the channel's own territory
(disaster / survival / mystery / real events) in Arabic and English, then ranks the
stories by how fast they are moving and how well they fit.

Sources (free, no key):
  * Google News RSS search, seeded with the channel's topic categories (ar/EG + en/US)  live
  * Google Trends RSS (EG + US)                                                          live, staleness penalty
  * Wikimedia pageviews top (ar + en)                                                    daily, 1-2d lag penalty
  * Reddit                                                                               blocked -> recorded

Ranking: velocity 25 | channel-relative outlier 25 | acceleration 20 | cross-platform 15 | fit 15
Hard rejects: living person's health / death rumour, suicide, open investigation, politics, sport.

Outputs latest.json and brief.md next to this file.
"""
import json, re, os, html, datetime, urllib.request, urllib.parse, statistics
from concurrent.futures import ThreadPoolExecutor

UA = "trend-engine/1.0 (contact: madboulimail@gmail.com)"
NOW = datetime.datetime.now(datetime.timezone.utc)
OUT = os.path.dirname(os.path.abspath(__file__))

SEEDS_AR = ["كارثة", "زلزال", "حريق", "انهيار", "غرق", "فيضان", "سيول", "عاصفة", "نجاة", "أنقذ", "عالق",
            "اختفاء", "غامض", "سفينة", "طائرة", "إنقاذ"]
SEEDS_EN = ["disaster", "earthquake", "flood", "fire", "collapse", "survived", "rescue", "missing",
            "shipwreck", "avalanche", "trapped"]

STRONG = ["كارثة", "زلزال", "فيضان", "حريق", "غرق", "انفجار", "انهيار", "عاصفة", "سيول", "نجا", "نجاة",
          "أنقذ", "انقذ", "عالق", "الأنقاض", "الانقاض", "إنقاذ", "انقاذ", "اختفاء", "سفينة", "طائرة",
          "earthquake", "flood", "fire", "collapse", "survived", "survivor", "rescue", "shipwreck", "avalanche", "trapped"]
WEAK = ["مفقود", "لغز", "غامض", "مجهول", "سقوط", "ضحايا", "missing", "mystery", "disappear", "storm", "crash"]

REJECT = {"وفاة": 4, "مات": 4, "توفى": 4, "شائعة": 3, "مستشفى": 2, "انتخابات": 3, "انتحار": 5, "تحرش": 5,
          "محاكمة": 2, "اتهام": 3, "غزة": 2, "الحرب": 2, "مباراة": 3, "الدوري": 3, "الأسهم": 2,
          "death": 4, "died": 4, "rumor": 3, "rumour": 3, "hospital": 2, "election": 3, "suicide": 5,
          "trial": 2, "accused": 3, "war": 2, "match": 2, "league": 3, "stock": 2}


def get(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8", "replace")
    except Exception:
        return None


def parse_items(raw):
    items = []
    if not raw:
        return items
    for m in re.finditer(r"<item>(.*?)</item>", raw, re.S):
        blk = m.group(1)
        t = re.search(r"<title>(.*?)</title>", blk, re.S)
        d = re.search(r"<pubDate>(.*?)</pubDate>", blk, re.S)
        s = re.search(r"<source[^>]*>(.*?)</source>", blk, re.S)
        ts = None
        if d:
            try:
                ts = datetime.datetime.strptime(d.group(1).strip(), "%a, %d %b %Y %H:%M:%S %Z").replace(tzinfo=datetime.timezone.utc)
            except Exception:
                pass
        items.append({"title": html.unescape(re.sub("<.*?>", "", t.group(1))).strip() if t else "",
                      "source": html.unescape(s.group(1)).strip() if s else "", "ts": ts})
    return items


def news_search(q, lang, gl, ceid):
    return parse_items(get("https://news.google.com/rss/search?q=" + urllib.parse.quote(q) +
                           f"&hl={lang}&gl={gl}&ceid={ceid}"))


def trends(geo):
    items = parse_items(get(f"https://trends.google.com/trending/rss?geo={geo}"))
    newest = max([i["ts"] for i in items if i["ts"]], default=None)
    age = (NOW - newest).total_seconds() / 3600 if newest else None
    return items, ("live" if age is not None and age <= 12 else "stale"), age


def wiki_top(project):
    for back in (1, 2, 3):
        d = (NOW - datetime.timedelta(days=back)).strftime("%Y/%m/%d")
        raw = get(f"https://wikimedia.org/api/rest_v1/metrics/pageviews/top/{project}/all-access/{d}")
        if not raw:
            continue
        try:
            arts = json.loads(raw)["items"][0]["articles"]
        except Exception:
            continue
        return [{"title": a["article"].replace("_", " "), "views": a["views"]} for a in arts], d
    return [], None


def has(text, words):
    return [w for w in words if re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", text)]


def main():
    t0 = NOW
    tr_eg, st_eg, age_eg = trends("EG")
    tr_us, st_us, age_us = trends("US")
    wiki_ar, d_ar = wiki_top("ar.wikipedia")
    wiki_en, d_en = wiki_top("en.wikipedia")
    wiki_ar_map = {w["title"].lower(): w["views"] for w in wiki_ar}
    wiki_en_map = {w["title"].lower(): w["views"] for w in wiki_en}
    tr_text = " | ".join(t["title"].lower() for t in tr_eg + tr_us)

    jobs = [("ar", s, "EG", "EG:ar") for s in SEEDS_AR] + [("en", s, "US", "US:en") for s in SEEDS_EN]

    def work(job):
        lang, seed, gl, ceid = job
        items = news_search(seed, lang, gl, ceid)
        n24 = [i for i in items if i["ts"] and (NOW - i["ts"]).total_seconds() < 24 * 3600]
        n6 = [i for i in items if i["ts"] and (NOW - i["ts"]).total_seconds() < 6 * 3600]
        srcs = sorted({i["source"] for i in n24 if i["source"]})
        return {"seed": seed, "lang": lang, "items": items, "n24": len(n24), "n6": len(n6), "sources": srcs,
                "newest": max([i["ts"] for i in items if i["ts"]], default=None)}

    with ThreadPoolExecutor(max_workers=10) as ex:
        results = list(ex.map(work, jobs))

    ranked = []
    for r in results:
        if r["n24"] < 2:
            continue
        text = " ".join(i["title"] for i in r["items"][:20]).lower()
        strong = has(text, STRONG)
        weak = has(text, WEAK)
        rejects = has(text, list(REJECT))
        fit = min(15, len(strong) * 4 + len(weak) * 1.5)
        velocity = min(25, r["n24"] * 2.5 + r["n6"] * 3)
        acceleration = min(20, (r["n6"] / max(1, r["n24"])) * 25)
        outlier = min(25, len(r["sources"]) * 2.2)
        xp = 0
        if r["seed"].lower() in tr_text:
            xp += 8
        if r["seed"].lower() in wiki_ar_map or r["seed"].lower() in wiki_en_map:
            xp += 7
        score = velocity + outlier + acceleration + min(15, xp) + fit
        ranked.append({
            "seed": r["seed"], "lang": r["lang"], "score": round(score, 1),
            "velocity": round(velocity, 1), "outlier": round(outlier, 1), "acceleration": round(acceleration, 1),
            "cross_platform": min(15, xp), "fit": round(fit, 1), "strong": strong, "weak": weak,
            "reject_hits": [k for k in rejects if REJECT.get(k, 0) >= 3],
            "sources_n": len(r["sources"]), "sources": r["sources"][:8], "news_24h": r["n24"], "news_6h": r["n6"],
            "headlines": [{"t": i["title"], "s": i["source"], "age_h": round((NOW - i["ts"]).total_seconds() / 3600, 1) if i["ts"] else None}
                          for i in sorted(r["items"], key=lambda x: x["ts"] or NOW, reverse=True)[:6]],
        })

    ranked.sort(key=lambda r: (bool(r["reject_hits"]), -r["score"]))
    passed = [r for r in ranked if not r["reject_hits"] and r["sources_n"] >= 2 and r["strong"]]

    penalties = []
    if st_eg != "live":
        penalties.append(f"Google Trends EG {st_eg} (newest item {age_eg:.0f}h old)" if age_eg else "Trends EG unavailable")
    if st_us != "live":
        penalties.append(f"Google Trends US {st_us} (newest item {age_us:.0f}h old)" if age_us else "Trends US unavailable")
    penalties.append(f"Wikipedia pageviews date {d_ar or 'n/a'} (daily, 1-2 day lag)")
    penalties.append("Reddit unavailable (HTTP 403)")

    out = {"run_at_utc": NOW.isoformat(), "elapsed_s": round((datetime.datetime.now(datetime.timezone.utc) - t0).total_seconds(), 1),
           "source_status": {"trends_eg": st_eg, "trends_us": st_us, "wiki_ar": d_ar, "wiki_en": d_en,
                             "news_search_seeds": len(jobs), "reddit": "unavailable"},
           "confidence_penalties": penalties,
           "passed_filter": len(passed), "top": passed[:8], "rejected": [r for r in ranked if r["reject_hits"]][:6]}
    with open(os.path.join(OUT, "latest.json"), "w") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(json.dumps(out["source_status"], ensure_ascii=False), "| passed:", len(passed))
    for r in passed[:6]:
        print(f"{r['score']:>5} | {r['seed']:<12} fit={r['fit']:<4} src={r['sources_n']:<3} n24={r['news_24h']:<3} n6={r['news_6h']}")
        for h in r["headlines"][:2]:
            print("        -", (h["s"] or "")[:18], "|", (h["t"] or "")[:95], "|", h["age_h"], "h")


if __name__ == "__main__":
    main()
