# 5-Minute Viral Decision Engine (channel «آخر ثانية»)

Finds a real, currently-moving story that fits the channel (disaster / survival / mystery / real events),
verifies it against independent sources, and prints a production brief. Free sources only, no API keys.

## Run
    python3 scan.py     # ranked opportunities -> latest.json
    python3 brief.py "<query>" "<working title>"   # verified brief -> brief.json

`scan.py` takes ~3-6 seconds on the free feeds.

## Sources
| Source | Status | Note |
|---|---|---|
| Google News RSS search (ar/EG + en/US), 27 seeded queries | live | primary velocity signal |
| Google Trends RSS (EG, US) | live endpoint, often stale | staleness is written into `confidence_penalties`, never hidden |
| Wikimedia pageviews top (ar + en) | daily, 1-2 day lag | used for cross-platform + growth |
| Reddit | blocked (HTTP 403) | recorded as unavailable |

## Scoring
velocity 25 · channel-relative outlier 25 · acceleration 20 · cross-platform 15 · fit 15.
Hard rejects: living person's health or death rumour, suicide, open investigation, politics, sport.

## Schedule
`.github/workflows/scan.yml` runs the scan every 2 hours and commits `latest.json`,
so a brief is always ready before it is asked for.
