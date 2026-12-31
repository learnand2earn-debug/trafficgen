"""GA4-style traffic simulation test.

Ek local test site + collector chalata hai jo wahi hits record karta hai
jo Google Analytics bhejta hai (page_view, referrer se source/medium,
engagement time, device/screen). Phir real TrafficGen visits chala kar
verify karta hai ki traffic organic lagta hai aur GA-style count hota hai.

Usage:  TrafficGen\\venv\\Scripts\\python.exe ga_sim.py
"""
import asyncio
import json
import sys
import threading
import http.server
import time
import statistics
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse, parse_qs

TG = Path(__file__).resolve().parent
sys.path.insert(0, str(TG))

from bot import run_visit          # noqa: E402
from config import load_config     # noqa: E402

PORT = 8770
HITS = []

PAGE = """<!doctype html><html><head><meta charset="utf-8">
<title>GA Test Site</title></head><body>
<h1>Organic Traffic Test Site</h1>
<p>Yeh page GA4-style tag load karta hai.</p>
<a href="/page2">Page 2 ka link</a>
<script src="/ga.js"></script>
</body></html>"""

GA_JS = """
(() => {
  const rid = () => Math.random().toString(36).slice(2, 10);
  const cid = sessionStorage.getItem('cid') ||
    (sessionStorage.setItem('cid', rid()), sessionStorage.getItem('cid'));
  const sid = sessionStorage.getItem('sid') ||
    (sessionStorage.setItem('sid', rid()), sessionStorage.getItem('sid'));
  const t0 = Date.now();
  const send = (en, extra) => {
    const p = new URLSearchParams({
      v: '2', tid: 'G-TEST', cid, sid, en,
      dl: location.href, dr: document.referrer || '(not set)'
    });
    for (const [k, v] of Object.entries(extra || {})) p.set(k, v);
    fetch('/g/collect?' + p.toString(), { method: 'GET', keepalive: true })
      .catch(() => {});
  };
  const dc = /Mobi|Android|iPhone/i.test(navigator.userAgent) ? 'mobile' : 'desktop';
  send('app_info', { ua: navigator.userAgent,
                     sr: screen.width + 'x' + screen.height, dc,
                     lang: navigator.language });
  send('page_view', {});
  setInterval(() => send('user_engagement', { et: String(Date.now() - t0) }), 5000);
  window.addEventListener('beforeunload',
    () => send('user_engagement', { et: String(Date.now() - t0), final: '1' }));
})();
"""


class Handler(http.server.BaseHTTPRequestHandler):
    def _send(self, body, ctype="text/html"):
        b = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/g/collect":
            HITS.append(parse_qs(u.query))
            self._send("1", "text/plain")
        elif u.path in ("/", "/page2"):
            self._send(PAGE)
        elif u.path == "/ga.js":
            self._send(GA_JS, "application/javascript")
        else:
            self._send(PAGE)

    def log_message(self, *a):
        pass


def source_medium(dr):
    dr = (dr or "").lower()
    if "google." in dr and "mail." not in dr:
        return "google / organic"
    if "bing." in dr:
        return "bing / organic"
    if "facebook." in dr:
        return "facebook / social"
    if "twitter." in dr:
        return "twitter / social"
    if "linkedin." in dr:
        return "linkedin / social"
    if "youtube." in dr:
        return "youtube / referral"
    if "mail.google" in dr:
        return "mail.google.com / referral"
    if not dr or dr == "(not set)":
        return "direct / none"
    return urlparse(dr).netloc + " / referral"


async def main():
    srv = http.server.HTTPServer(("127.0.0.1", PORT), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"[ga-sim] test site + collector: http://127.0.0.1:{PORT}")

    cfg = load_config()
    cfg.update({"target_website": f"http://127.0.0.1:{PORT}/",
                "headless": True, "use_proxies": False,
                "min_session_time": 25, "max_session_time": 40})
    N = 8
    print(f"[ga-sim] {N} real browser visits chala raha hoon...")
    for i in range(N):
        r = await run_visit(cfg)
        print(f"  visit {i+1}: {r}")

    await asyncio.sleep(1)  # hits settle hone ka time
    srv.shutdown()

    # ── analysis: GA4-style signals ────────────────────────────────────
    pv = [h for h in HITS if h.get("en", [""])[0] == "page_view"]
    ai = [h for h in HITS if h.get("en", [""])[0] == "app_info"]
    ue = [h for h in HITS if h.get("en", [""])[0] == "user_engagement"]

    sessions = {}
    for h in pv:
        sid = h.get("sid", ["?"])[0]
        sessions.setdefault(sid, {"pages": 0, "dr": h.get("dr", [""])[0],
                                  "eng": 0})
        sessions[sid]["pages"] += 1
    for h in ue:
        sid = h.get("sid", ["?"])[0]
        if sid in sessions:
            sessions[sid]["eng"] = max(sessions[sid]["eng"],
                                       int(h.get("et", ["0"])[0] or 0))

    src = Counter(source_medium(s["dr"]) for s in sessions.values())
    devices = Counter(h.get("dc", ["?"])[0] for h in ai)
    screens = Counter(h.get("sr", ["?"])[0] for h in ai)
    uas = [h.get("ua", [""])[0] for h in ai]
    durs = [s["eng"] / 1000.0 for s in sessions.values()]
    pages_avg = statistics.mean(s["pages"] for s in sessions.values()) if sessions else 0
    engaged = sum(1 for s in sessions.values()
                  if s["pages"] >= 2 or s["eng"] >= 10000)
    eng_rate = engaged / len(sessions) if sessions else 0

    checks = [
        ("GA hits receive hue (page_view)", len(pv) >= N, f"{len(pv)} page_views"),
        ("Source mix organic (organic search + mix)",
         len(src) >= 3 and ("google / organic" in src or "bing / organic" in src),
         dict(src)),
        ("Engaged sessions >= 50%", eng_rate >= 0.5, f"{eng_rate:.0%}"),
        ("Pages/session > 1.2", pages_avg > 1.2, f"{pages_avg:.1f}"),
        ("Device diversity >= 2", len(devices) >= 2, dict(devices)),
        ("Screen diversity >= 3", len(screens) >= 3, f"{len(screens)} sizes"),
        ("Koi Headless/bot UA nahi",
         all("headless" not in u.lower() and "bot" not in u.lower() for u in uas),
         f"{len(set(uas))} unique UAs"),
        ("Session durations varied (std > 0)",
         len(durs) > 1 and statistics.pstdev(durs) > 0,
         f"{durs}"),
    ]

    print("\n========== GA4-SIGNALS REPORT ==========")
    fails = 0
    for name, ok, detail in checks:
        print(("PASS  " if ok else "FAIL  ") + name + "  | " + str(detail))
        if not ok:
            fails += 1
    print(f"\n{len(checks)} signals | {len(checks)-fails} PASS | {fails} FAIL")
    if not fails:
        print("VERDICT: traffic GA-style organic count hota hai — "
              "sources, engagement, devices sab real jaise.")
    else:
        print("VERDICT: kuch signals fail — gaps fix karo.")
    return fails


sys.exit(asyncio.run(main()))
