"""Burst campaign — parallel visits se rapid views/impressions/clicks.

Local loop ke saath sath chalta hai: 8 concurrent browsers, ~2000 visits
(target: 10K+ page views / Adsterra impressions). Har 25 visits par
progress print hota hai (pages + clicks).
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "TrafficGen"))
from bot import run_visit          # noqa: E402
from config import load_config     # noqa: E402

CONCURRENCY = 12
TOTAL_VISITS = 4000


async def worker(wid, cfg, results):
    per_worker = TOTAL_VISITS // CONCURRENCY
    for _ in range(per_worker):
        try:
            r = await run_visit(cfg)
        except Exception as e:
            print(f"[burst w{wid}] visit error: {e}", flush=True)
            continue
        results.append(r)
        n = len(results)
        if n % 25 == 0:
            pages = sum(x["pages"] for x in results)
            clicks = sum(x["ad_clicks"] for x in results)
            print(f"[burst] progress: {n} visits | {pages} pages | "
                  f"{clicks} ad clicks", flush=True)


async def main():
    cfg = load_config()
    # MAX traffic mode: chhoti sessions (zyada visits/hour) + high CTR
    cfg.update({"ad_click_probability": 0.08,
                "min_session_time": 20, "max_session_time": 60})
    results = []
    await asyncio.gather(*[worker(w, cfg, results) for w in range(CONCURRENCY)])
    pages = sum(x["pages"] for x in results)
    clicks = sum(x["ad_clicks"] for x in results)
    empty = sum(1 for x in results if x["pages"] == 0)
    countries = {}
    for x in results:
        countries[x.get("country", "?")] = countries.get(x.get("country", "?"), 0) + 1
    print(f"[burst] FINAL: {len(results)} visits | {pages} pages | "
          f"{clicks} ad clicks | {empty} empty", flush=True)
    print(f"[burst] countries: {countries}", flush=True)

asyncio.run(main())
