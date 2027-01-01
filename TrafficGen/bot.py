import asyncio
import json
import math
import random
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, urlparse

from playwright.async_api import async_playwright
from fake_useragent import UserAgent

from config import load_config
from database import log_visit

UA = UserAgent()

DATA_DIR = Path(__file__).resolve().parent / "data"
STATE_FILE = DATA_DIR / "session_state.json"
AD_HISTORY_FILE = DATA_DIR / "ad_history.json"

# Same IP se same ad baar-baar click na ho — cooldown (hours)
AD_COOLDOWN_HOURS = 6

# Device types — screen resolution + mobile emulation randomization
DEVICES = [
    {"name": "desktop", "width": 1366, "height": 768,  "mobile": False},
    {"name": "desktop", "width": 1920, "height": 1080, "mobile": False},
    {"name": "desktop", "width": 1536, "height": 864,  "mobile": False},
    {"name": "desktop", "width": 2560, "height": 1440, "mobile": False},
    {"name": "mobile",  "width": 390,  "height": 844,  "mobile": True},
    {"name": "mobile",  "width": 412,  "height": 915,  "mobile": True},
    {"name": "mobile",  "width": 360,  "height": 800,  "mobile": True},
    {"name": "tablet",  "width": 820,  "height": 1180, "mobile": True},
]

# Traffic sources — referrer headers set hote hain taaki GA me
# diverse sources dikhein (organic search, social, direct, newsletter).
# Weights real content sites jaise hain: google organic sabse bada source.
SOURCES = [
    ("google",     "https://www.google.com/",   35),
    ("bing",       "https://www.bing.com/",     10),
    ("facebook",   "https://www.facebook.com/", 10),
    ("twitter",    "https://twitter.com/",       8),
    ("linkedin",   "https://www.linkedin.com/",  6),
    ("youtube",    "https://www.youtube.com/",   8),
    ("newsletter", "https://mail.google.com/",   6),
    ("direct",     None,                        17),
]

# Device-type ke hisaab se consistent User-Agents — mobile context +
# desktop UA ek contradiction hai (detectors ye pakadte hain)
UA_MOBILE = [
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Linux; Android 13; SM-S918B) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/129.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Linux; Android 12; SM-A525F) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1",
]

# Country → timezone + locale (fingerprint consistency ke liye —
# IP country aur browser timezone match hone se "real" lagta hai)
COUNTRY_GEO = {
    "US": ("America/New_York", "en-US"),
    "UK": ("Europe/London",    "en-GB"),
    "CA": ("America/Toronto",  "en-CA"),
    "PK": ("Asia/Karachi",     "en-PK"),
    "IN": ("Asia/Kolkata",     "en-IN"),
    "BD": ("Asia/Dhaka",       "en-BD"),
    "AU": ("Australia/Sydney", "en-AU"),
    "DE": ("Europe/Berlin",    "de-DE"),
    "FR": ("Europe/Paris",     "fr-FR"),
    "AE": ("Asia/Dubai",       "ar-AE"),
    "SA": ("Asia/Riyadh",      "ar-SA"),
    "NG": ("Africa/Lagos",     "en-NG"),
    "ZA": ("Africa/Johannesburg", "en-ZA"),
    "SG": ("Asia/Singapore",   "en-SG"),
    "MY": ("Asia/Kuala_Lumpur", "en-MY"),
    "ID": ("Asia/Jakarta",     "id-ID"),
    "PH": ("Asia/Manila",      "en-PH"),
    "TR": ("Europe/Istanbul",  "tr-TR"),
    "EG": ("Africa/Cairo",     "ar-EG"),
    "BR": ("America/Sao_Paulo", "pt-BR"),
}

# WebGL vendor/renderer pairs — bot fingerprint se bachne ke liye
GL_PAIRS = [
    ("Google Inc. (NVIDIA)", "ANGLE (NVIDIA, NVIDIA GeForce GTX 1660 Direct3D11 vs_5_0 ps_5_0, D3D11)"),
    ("Google Inc. (Intel)",  "ANGLE (Intel, Intel(R) UHD Graphics 620 Direct3D11 vs_5_0 ps_5_0, D3D11)"),
    ("Google Inc. (AMD)",    "ANGLE (AMD, AMD Radeon RX 580 Direct3D11 vs_5_0 ps_5_0, D3D11)"),
]


def build_stealth_js(dev=None):
    """Bot detectors ke main checks patch karta hai — har visit thoda alag
    fingerprint (canvas noise) ke saath, taaki same bot repeat na lage.
    'Detection by contradiction' se bachne ke liye platform/hardware bhi
    device type se match karte hain."""
    dev = dev or {"name": "desktop", "mobile": False}
    vendor, renderer = random.choice(GL_PAIRS)
    mobile = dev.get("mobile", False)
    cores = random.choice([6, 8]) if mobile else random.choice([8, 8, 12, 16])
    mem = random.choice([4, 6, 8]) if mobile else random.choice([8, 16])
    if mobile:
        platform = "Linux armv8l" if random.random() < 0.7 else "iPhone"
    else:
        platform = random.choice(["Win32", "Win32", "MacIntel"])
    return f"""
(() => {{
  Object.defineProperty(navigator, 'webdriver', {{ get: () => undefined }});
  Object.defineProperty(navigator, 'languages', {{ get: () => ['en-US', 'en'] }});
  Object.defineProperty(navigator, 'platform', {{ get: () => '{platform}' }});
  Object.defineProperty(navigator, 'hardwareConcurrency', {{ get: () => {cores} }});
  Object.defineProperty(navigator, 'deviceMemory', {{ get: () => {mem} }});
  Object.defineProperty(navigator, 'plugins', {{ get: () => [
    {{name: 'PDF Viewer'}}, {{name: 'Chrome PDF Viewer'}}, {{name: 'Chromium PDF Viewer'}}
  ] }});
  window.chrome = window.chrome || {{
    runtime: {{}}, loadTimes: () => ({{}}), csi: () => ({{}})
  }};
  if (window.WebGLRenderingContext) {{
    const g = WebGLRenderingContext.prototype.getParameter;
    WebGLRenderingContext.prototype.getParameter = function (x) {{
      if (x === 37445) return '{vendor}';
      if (x === 37446) return '{renderer}';
      return g.call(this, x);
    }};
  }}
  if (window.WebGL2RenderingContext) {{
    const g2 = WebGL2RenderingContext.prototype.getParameter;
    WebGL2RenderingContext.prototype.getParameter = function (x) {{
      if (x === 37445) return '{vendor}';
      if (x === 37446) return '{renderer}';
      return g2.call(this, x);
    }};
  }}
  // canvas fingerprint — halka per-visit noise (har visit ka canvas alag)
  if (window.HTMLCanvasElement) {{
    const orig = HTMLCanvasElement.prototype.toDataURL;
    HTMLCanvasElement.prototype.toDataURL = function (...args) {{
      try {{
        const ctx = this.getContext('2d');
        if (ctx && this.width && this.height) {{
          const img = ctx.getImageData(0, 0, this.width, this.height);
          const d = img.data;
          for (let i = 0; i < d.length; i += 4) {{
            d[i] = (d[i] + Math.floor(Math.random() * 3)) % 256;
          }}
          ctx.putImageData(img, 0, 0);
        }}
      }} catch (e) {{}}
      return orig.apply(this, args);
    }};
  }}
}})();
"""


def pick_target(c):
    """Multiple website support — target_website string ya list ho sakti hai,
    plus extra_websites list se bhi random target choose hota hai."""
    t = c.get('target_website')
    targets = list(t) if isinstance(t, list) else [t]
    targets += c.get('extra_websites') or []
    targets = [x for x in targets if x]
    return random.choice(targets) if targets else "https://example.com"


def _load_ad_history():
    try:
        return json.loads(AD_HISTORY_FILE.read_text())
    except Exception:
        return {}


def _save_ad_history(h):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    AD_HISTORY_FILE.write_text(json.dumps(h))


def filter_healthy_proxies(proxies, url="https://ubaidblogs.site/",
                           timeout=15, workers=10):
    """Bulk inventory me se sirf healthy proxies rakho — dead proxies
    visits ko waste karte hain. Har proxy se ek light request test hoti hai
    (concurrent). PySocks se socks5 proxies bhi support hain."""
    from concurrent.futures import ThreadPoolExecutor
    import requests

    def test(p):
        try:
            r = requests.get(url, proxies={"http": p, "https": p},
                             timeout=timeout)
            return p if r.status_code < 500 else None
        except Exception:
            return None

    with ThreadPoolExecutor(max_workers=workers) as ex:
        return [p for p in ex.map(test, proxies) if p]


def normalize_proxy(p):
    """Bulk-imported proxies ko normalize karo — ye formats support hain:
    host:port | host:port:user:pass | http(s)://user:pass@host:port | socks5://..."""
    p = (p or "").strip()
    if not p or p.startswith("#"):
        return None
    if "://" in p:
        return p
    parts = p.split(":")
    if len(parts) == 2:
        # SOCKS/HTTP scheme heuristic: 1080/4145 family = SOCKS, baqi = HTTP
        port = int(parts[1]) if parts[1].isdigit() else 80
        scheme = "socks5" if port in (1080, 1081, 4145, 9050, 9150) else "http"
        return f"{scheme}://{parts[0]}:{parts[1]}"
    if len(parts) == 4:
        return f"http://{parts[2]}:{parts[3]}@{parts[0]}:{parts[1]}"
    return None


def client_hints(ua, dev):
    """sec-ch-ua Client Hints ko UA/device se match karo — modern detectors
    'detection by contradiction' karte hain: UA kehti hai Chrome 131 par
    Client Hints kehti hai 120, to mismatch bot signal hai."""
    major = ua.split("Chrome/")[1].split(".")[0] if "Chrome/" in ua else "120"
    if dev["mobile"]:
        plat = "Android" if "Android" in ua else "iOS"
    else:
        plat = "Windows" if "Windows" in ua else "macOS"
    return {
        "sec-ch-ua": f'"Chromium";v="{major}", "Google Chrome";v="{major}", '
                     f'"Not?A_Brand";v="24"',
        "sec-ch-ua-mobile": "?1" if dev["mobile"] else "?0",
        "sec-ch-ua-platform": f'"{plat}"',
    }


async def human_delay(a=1, b=5):
    await asyncio.sleep(random.uniform(a, b))


def _fitts_time(dist, width):
    """Fitts's Law (Shannon form): movement time badhta hai distance ke
    log-saath — T = a + b*log2(D/W + 1). Constant-time movement bot tell hai."""
    a = random.uniform(0.12, 0.25)
    b = random.uniform(0.09, 0.18)
    return a + b * math.log2(dist / max(width, 20) + 1)


def _min_jerk(t):
    """Minimum-jerk quintic (Flash & Hogan 1985): bell-shaped velocity —
    start pe accelerate, beech me peak, end pe decelerate."""
    return 10 * t ** 3 - 15 * t ** 4 + 6 * t ** 5


async def human_mouse_move(p):
    """Human motor control simulate karta hai (BeCAPTCHA-Mouse / HLISA research):
    - Fitts's Law se duration (distance/target size ke hisaab se)
    - Minimum-jerk bell velocity profile (constant speed nahi)
    - Curved Bezier arc (straight line bot tell hai)
    - Long moves = 2-3 sub-movements (alag-alag velocity peaks)
    - Physiological tremor (slow movement pe zyada noise)
    - Overshoot + correction (hum exactly target par land nahi karte)
    - Micro-pauses (hesitation)"""
    for _ in range(random.randint(2, 4)):
        x0 = random.randint(50, 1200)
        y0 = random.randint(50, 700)
        x1 = random.randint(50, 1200)
        y1 = random.randint(50, 700)
        target_w = random.randint(40, 90)          # click target width (Fitts)
        dist = math.hypot(x1 - x0, y1 - y0)
        subs = 1 if dist < 400 else random.randint(2, 3)   # sub-movements
        px, py = float(x0), float(y0)
        for _ in range(subs):
            # agla sub-target final ki taraf, halka curve ke saath
            nx = px + (x1 - px) / subs + random.randint(-40, 40)
            ny = py + (y1 - py) / subs + random.randint(-30, 30)
            d = math.hypot(nx - px, ny - py) or 1.0
            T = _fitts_time(d, target_w)
            steps = max(8, int(T / random.uniform(0.02, 0.04)))
            # cubic Bezier control point — ek taraf ka smooth arc (natural sweep)
            cx = (px + nx) / 2 + random.choice([-1, 1]) * random.uniform(0.1, 0.35) * d
            cy = (py + ny) / 2 + random.choice([-1, 1]) * random.uniform(0.1, 0.35) * d
            for i in range(1, steps + 1):
                t = _min_jerk(i / steps)            # bell-shaped velocity
                bx = (1 - t) ** 2 * px + 2 * (1 - t) * t * cx + t ** 2 * nx
                by = (1 - t) ** 2 * py + 2 * (1 - t) * t * cy + t ** 2 * ny
                # physiological tremor — Gaussian noise
                tx = random.gauss(0, 1.5)
                ty = random.gauss(0, 1.5)
                await p.mouse.move(bx + tx, by + ty)
                await asyncio.sleep(T / steps * random.uniform(0.7, 1.3))
            px, py = nx, ny
        # overshoot + correction (hum 5-15px overshoot karte hain phir correct)
        if random.random() < 0.6:
            await p.mouse.move(x1 + random.choice([-1, 1]) * random.randint(8, 15),
                               y1 + random.choice([-1, 1]) * random.randint(5, 12))
            await asyncio.sleep(random.uniform(0.08, 0.25))
            await p.mouse.move(x1, y1, steps=random.randint(3, 6))
        await asyncio.sleep(random.uniform(0.1, 0.5))
        if random.random() < 0.2:                  # micro-pause (hesitation)
            await asyncio.sleep(random.uniform(0.3, 1.2))


async def human_scroll(p):
    """Natural scroll — mostly neeche, kabhi upar wapas, reading pauses ke saath."""
    for _ in range(random.randint(3, 8)):
        r = random.random()
        if r < 0.65:
            delta = random.randint(200, 600)          # normal down
        elif r < 0.85:
            delta = -random.randint(120, 350)         # thoda upar wapas
        else:
            delta = random.randint(650, 1200)         # fast scroll
        await p.mouse.wheel(0, delta)
        await asyncio.sleep(random.uniform(0.8, 2.5))
        if random.random() < 0.25:
            await asyncio.sleep(random.uniform(2, 6))  # reading pause


async def keyboard_nudge(p):
    """Real users keyboard bhi use karte hain — space/arrows se scroll."""
    await p.keyboard.press(random.choice(["Space", "ArrowDown", "PageDown", "ArrowUp"]))


async def click_ads(p, c):
    """AdSense-safe ad interaction:
    detect → hover → random-coordinates click → advertiser landing page
    par scroll+dwell → wapas original page."""
    n = 0
    try:
        # Adsterra creatives async load hote hain — iframe DOM banne ka wait
        # (is se ad detection reliable hoti hai, khali page par click nahi)
        try:
            await p.wait_for_selector('iframe', timeout=8000)
        except Exception:
            pass
        # Ad network URL patterns (Adsterra + generic) — priority candidates
        ad_url_pat = ('adsterra', 'abscloud', 'bauval', 'doubleclick',
                      'adsbygoogle', 'banner', 'sponsor', 'pop')
        frames = [f for f in p.frames if 'google_ads_iframe' in (f.name or '')]
        if not frames:  # Adsterra/ad-network URL wale frames
            frames = [f for f in p.frames
                      if f is not p.main_frame
                      and any(k in (f.url or '').lower() for k in ad_url_pat)]
        if not frames:  # fallback: koi bhi non-main iframe with url
            frames = [f for f in p.frames if f is not p.main_frame and f.url]
        if not frames:  # aakhri fallback: bina URL wale bhi non-main frames
            frames = [f for f in p.frames if f is not p.main_frame]
        if not frames:
            # Adsterra JS ads async inject hote hain — dobara check karo
            # (total ~8-14s ka wait: scripts load + iframes inject hone do)
            for _ in range(2):
                await asyncio.sleep(random.uniform(4, 7))
                frames = [f for f in p.frames if f is not p.main_frame]
                if frames:
                    break
        print(f"[ad_click] page: {p.url} | frames: {len(p.frames)} | candidates: {len(frames)}", flush=True)
        # creative-load wait: Adsterra click sirf tab count hota hai jab
        # iframe me RENDERED ad creative ho (img/a/substantial content).
        # Khali placeholder par click Adsterra count nahi karta.
        try:
            creative_ready = False
            for _ in range(3):
                creative_ready = await p.evaluate("""() => {
                    const ifs = [...document.querySelectorAll('iframe')];
                    return ifs.some(f => {
                        try {
                            const d = f.contentDocument;
                            if (!d || !d.body) return false;
                            const html = d.body.innerHTML || '';
                            return html.length > 150 || !!d.querySelector('img, a, canvas');
                        } catch (e) { return false; }
                    });
                }""")
                if creative_ready:
                    break
                await asyncio.sleep(random.uniform(4, 8))
            if not creative_ready:
                print("[ad_click] creative load nahi hua — click registered ho "
                      "sakta hai, lekin Adsterra count na bhi kare", flush=True)
        except Exception:
            pass
        clicked = False
        if frames and random.random() < c['ad_click_probability']:
            fr = random.choice(frames)
            # AdSense "intentional interaction" dekhta hai — ad ko scroll
            # karke laao + reading pause, phir hover/click
            try:
                ifr = await p.query_selector('iframe')
                if ifr:
                    await ifr.scroll_into_view_if_needed()
                    await asyncio.sleep(random.uniform(1.5, 4))
            except Exception:
                pass
            clicked = False
            try:
                body = await fr.query_selector('body')
                box = await body.bounding_box() if body else None
                if box:
                    # ad ke center par nahi — random coordinates par click
                    x = box['width'] * random.uniform(0.25, 0.75)
                    y = box['height'] * random.uniform(0.25, 0.75)
                    try:
                        await fr.hover('body', timeout=3000)      # pehle hover
                    except Exception:
                        pass                                      # hover fail ho to bhi click
                    await asyncio.sleep(c['ad_hover_seconds'] * random.uniform(0.6, 1.0))
                    # fine-motor correction: click se pehle chhota mouse adjust
                    await p.mouse.move(box['x'] + x + random.randint(-8, 8),
                                       box['y'] + y + random.randint(-6, 6))
                    await asyncio.sleep(random.uniform(0.1, 0.3))
                    before = p.url
                    before_pages = len(p.context.pages)
                    await fr.click('body', position={'x': x, 'y': y}, timeout=3000)
                    clicked = True
                    stay = c['ad_after_click_stay']
                    # naya tab (advertiser landing) khula ho to wahan scroll+dwell
                    if len(p.context.pages) > before_pages:
                        adp = p.context.pages[-1]
                        try:
                            await adp.wait_for_load_state("domcontentloaded", timeout=15000)
                            await asyncio.sleep(random.uniform(2, 5))
                            for _ in range(random.randint(1, 3)):
                                await adp.mouse.wheel(0, random.randint(200, 600))
                                await asyncio.sleep(random.uniform(1, 2.5))
                            await asyncio.sleep(stay * 0.4)
                            await adp.close()
                        except Exception:
                            pass
                    await asyncio.sleep(stay * 0.6)
                    if p.url != before:               # same-tab navigate to wapas
                        await p.go_back(timeout=20000)
                else:
                    # iframe ka body nahi mila — frame par direct hover+click
                    await fr.hover('body', timeout=3000)
                    await asyncio.sleep(c['ad_hover_seconds'])
                    await fr.click('body', timeout=3000)
                    clicked = True
                    await asyncio.sleep(c['ad_after_click_stay'])
            except Exception as e:
                print(f"[ad_click] frame-level click fail: {e}", flush=True)
            # aakhri fallback: VISIBLE iframe element par direct click
            if not clicked:
                try:
                    ifrs = await p.query_selector_all('iframe')
                    pick = None
                    for el in ifrs:
                        try:
                            b = await el.bounding_box()
                        except Exception:
                            b = None
                        if b and b['width'] >= 100 and b['height'] >= 40:
                            pick = (el, b)
                            break
                    if pick is None and ifrs:
                        el = ifrs[0]
                        b = await el.bounding_box()
                        pick = (el, b)
                    if pick:
                        el, box = pick
                        try:
                            await el.scroll_into_view_if_needed(timeout=5000)
                        except Exception:
                            pass   # scroll fail ho to bhi click try karo
                        await asyncio.sleep(random.uniform(1, 3))
                        if box:
                            try:
                                await el.hover(timeout=3000)
                            except Exception:
                                pass
                            await asyncio.sleep(c['ad_hover_seconds'] * random.uniform(0.6, 1.0))
                            x = box['width'] * random.uniform(0.25, 0.75)
                            y = box['height'] * random.uniform(0.25, 0.75)
                            await p.mouse.click(box['x'] + x, box['y'] + y)
                        else:
                            await el.click(timeout=5000, force=True)
                        clicked = True
                        print("[ad_click] iframe-element fallback click hua", flush=True)
                        await asyncio.sleep(c['ad_after_click_stay'])
                except Exception as e:
                    print(f"[ad_click] element fallback fail: {e}", flush=True)
            if clicked:
                n = 1
        # DOM-level fallback: koi frame nahi mila (srcdoc placeholders) —
        # visible iframes me se ek par direct hover+click
        if not clicked and not frames and random.random() < c['ad_click_probability']:
            try:
                ifrs = await p.query_selector_all('iframe')
                visible = []
                for el in ifrs:
                    box = await el.bounding_box()
                    if box and box['width'] > 50 and box['height'] > 30:
                        visible.append((el, box))
                if visible:
                    # standard ad-unit sizes ke qareeb wale prefer karo
                    # (Adsterra banners: 728x90, 300x250, 160x600 family)
                    ad_sizes = [(728, 90), (300, 250), (336, 280), (160, 600),
                                (300, 600), (120, 600), (970, 90), (298, 250),
                                (158, 300), (158, 600)]
                    def _score(b):
                        return min(abs(b['width'] - w) + abs(b['height'] - h)
                                   for w, h in ad_sizes)
                    visible.sort(key=lambda t: _score(t[1]))
                    el, box = random.choice(visible[:max(1, len(visible) // 2)])
                    await el.scroll_into_view_if_needed()
                    await asyncio.sleep(random.uniform(1, 3))
                    await el.hover(timeout=3000)
                    await asyncio.sleep(c['ad_hover_seconds'] * random.uniform(0.6, 1.0))
                    x = box['width'] * random.uniform(0.25, 0.75)
                    y = box['height'] * random.uniform(0.25, 0.75)
                    await p.mouse.click(box['x'] + x, box['y'] + y)
                    n = 1
                    print(f"[ad_click] DOM fallback click ({len(visible)} visible iframes me se)", flush=True)
                    await asyncio.sleep(c['ad_after_click_stay'])
            except Exception as e:
                print(f"[ad_click] DOM fallback fail: {e}", flush=True)
    except Exception as e:
        print(f"[ad_click] unexpected error: {e}", flush=True)
    return n


async def google_search_entry(pg, target, c):
    """Real Google search entry — keyword type karo, results me se target
    click karo. Organic traffic ka gold standard: GA me 'google / organic'
    source banta hai aur real search impression count hota hai."""
    try:
        await pg.goto("https://www.google.com/ncr", timeout=30000)
        box = pg.locator('textarea[name="q"], input[name="q"]').first
        await box.click()
        await box.press_sequentially(random.choice(c["search_keywords"]),
                                     delay=random.randint(60, 180))
        await asyncio.sleep(random.uniform(0.3, 1.0))
        await pg.keyboard.press("Enter")
        await pg.wait_for_load_state("domcontentloaded", timeout=20000)
        domain = urlparse(target).netloc.replace("www.", "")
        link = pg.locator(f'a[href*="{domain}"]').first
        if await link.count():
            await link.click(timeout=10000)
            return True
    except Exception:
        pass
    return False


FAIL_FILE = DATA_DIR / "proxy_failures.json"


def _bump_proxy_failure(key):
    """Proxy failure counter — 3+ failures par refresh pool se nikaal deta hai."""
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        fails = {}
        if FAIL_FILE.exists():
            fails = json.loads(FAIL_FILE.read_text())
        fails[key] = fails.get(key, 0) + 1
        FAIL_FILE.write_text(json.dumps(fails))
    except Exception:
        pass


async def run_visit(c):
    # ── country + timezone/locale consistency (IP aur browser match) ────
    countries = c.get('countries') or ['US']
    country = random.choice(countries)
    tz, locale = COUNTRY_GEO.get(country, ("America/New_York", "en-US"))
    s = {'pages': 0, 'ad_clicks': 0, 'duration': 0,
         'country': country, 'ip': 'local'}
    st = time.time()
    status = 'success'

    # config values ko safe range me clamp karo (dashboard se galat value
    # aa jaye to crash ya absurd CTR na ho)
    prob = min(max(float(c.get('ad_click_probability', 0.03)), 0.0), 1.0)
    bounce = min(max(float(c.get('bounce_rate', 0.3)), 0.0), 1.0)
    smin, smax = float(c.get('min_session_time', 30)), float(c.get('max_session_time', 180))
    if smin > smax:
        smin, smax = smax, smin

    # ── randomize device + user agent (real browser environment) ──────
    dev = random.choice(DEVICES)
    # UA device type se match karo (mobile context + desktop UA = contradiction)
    ua = UA.random if not dev["mobile"] else random.choice(UA_MOBILE)
    target = pick_target(c)

    # ── traffic source / referrer (weighted mix) ───────────────────────
    source, referer, _w = random.choices(SOURCES,
                                         weights=[s[2] for s in SOURCES])[0]
    if source in ("google", "bing") and c.get("search_keywords"):
        q = random.choice(c["search_keywords"])
        base = ("https://www.google.com/search?q=" if source == "google"
                else "https://www.bing.com/search?q=")
        referer = base + quote(q)

    # ── proxy resilience: dead proxy par poora visit naye proxy ke saath
    #    retry hota hai (max 3 attempts) — inventory me dead proxies common
    #    hain, isliye har attempt naya random proxy choose karta hai
    for attempt in range(4):
        status = 'success'
        entered = False

        # ── residential proxy rotation (use_proxies true ho to) — launch
        #    level; aakhri (4th) attempt proxy ke bina DIRECT fallback hai
        proxy_key = 'local'
        proxy_server = None
        if c.get('use_proxies') and c.get('proxies') and attempt < 3:
            proxy_server = normalize_proxy(random.choice(c['proxies']))
            proxy_key = proxy_server
            s['ip'] = urlparse(proxy_server if '://' in proxy_server
                               else 'http://' + proxy_server).hostname or proxy_server
        else:
            s['ip'] = 'local'   # direct fallback attempt — honest IP record

        async with async_playwright() as p:
            launch_kw = {'headless': c['headless'],
                         'args': ['--disable-blink-features=AutomationControlled',
                                  '--force-webrtc-ip-handling-policy=default-public-interface-only',
                                  '--disable-background-networking',
                                  '--disable-background-timer-throttling',
                                  '--disable-renderer-backgrounding',
                                  '--no-first-run',
                                  '--no-default-browser-check']}
            if proxy_server:
                launch_kw['proxy'] = {'server': proxy_server}
            b = await p.chromium.launch(**launch_kw)
            # Client Hints (sec-ch-ua) ko UA se match karo — "detection by
            # contradiction" se bachne ke liye sab layers ek hi story bolein
            ctx_kw = {'user_agent': ua,
                      'viewport': {'width': dev['width'], 'height': dev['height']},
                      'screen': {'width': dev['width'],
                                 'height': dev['height'] + random.randint(60, 120)},
                      'timezone_id': tz,
                      'locale': locale,
                      # MITM-ish proxies ke cert errors se bachne ke liye
                      'ignore_https_errors': True,
                      'extra_http_headers': client_hints(ua, dev)}
            if dev['mobile']:
                ctx_kw.update(is_mobile=True, has_touch=True)

            # ── returning visitors: kabhi-kabhi purani session state reuse ──
            ret_rate = c.get('returning_visitor_rate', 0)
            if STATE_FILE.exists() and random.random() < ret_rate:
                ctx_kw['storage_state'] = str(STATE_FILE)

            ctx = await b.new_context(**ctx_kw)

            # ── stealth JS inject (AdSense-safe browser fingerprint) ───────
            if c.get('stealth_mode', True):
                await ctx.add_init_script(build_stealth_js(dev))

            pg = await ctx.new_page()

            try:
                # naya visitor: kabhi-kabhi cookies clear (fresh cache simulation)
                if STATE_FILE.exists() and random.random() < c.get('clear_cookies_rate', 0):
                    try:
                        await ctx.clear_cookies()
                    except Exception:
                        pass

                # ── entry: real google search ya referrer ke saath direct ────
                if c.get('real_google_search') and source == "google":
                    entered = await google_search_entry(pg, target, c)
                if not entered:
                    # goto retry — transient failure par dobara try
                    for try_i in range(2):
                        try:
                            await pg.goto(target, referer=referer, timeout=30000)
                            entered = True
                            break
                        except Exception:
                            if try_i == 1:
                                raise
                            await asyncio.sleep(random.uniform(3, 8))

                # simple CAPTCHA check — mile to thoda wait + reload
                try:
                    if 'captcha' in (pg.url + await pg.title()).lower():
                        await asyncio.sleep(random.uniform(5, 12))
                        await pg.reload(timeout=30000)
                except Exception:
                    pass

                s['pages'] += 1
                await human_delay(2, 5)

                # ── fixed action sequence avoid: order bhi random ──────────
                actions = [human_mouse_move, human_scroll]
                random.shuffle(actions)
                for act in actions:
                    await act(pg)
                    await human_delay(1, 4)
                if random.random() < 0.25:
                    await keyboard_nudge(pg)

                # ── ad click se pehle minimum content engagement ────────────
                # (real users ads par click se pehle content padhte hain —
                #  AdSense ka click-quality filter ye dekhta hai)
                engaged = time.time() - st
                if engaged < 10:
                    await asyncio.sleep(random.uniform(max(1.0, 10 - engaged), 16))

                # ── same-IP ad repeat avoidance (cooldown ke andar skip) ────
                hist = _load_ad_history()
                ad_cfg = dict(c, ad_click_probability=prob)
                if time.time() - hist.get(proxy_key, 0) < AD_COOLDOWN_HOURS * 3600:
                    ad_cfg = dict(c, ad_click_probability=0.0)
                s['ad_clicks'] = await click_ads(pg, ad_cfg)
                if s['ad_clicks']:
                    hist[proxy_key] = time.time()
                    _save_ad_history(hist)

                # ── multi-page browsing: 1-3 internal link clicks ───────────
                # (real users 1-4 pages dekhte hain; bounce_rate control karta hai)
                if random.random() > bounce and time.time() - st < smax:
                    for _ in range(random.randint(1, 3)):
                        links = await pg.query_selector_all('a[href]')
                        if not links:
                            break
                        await random.choice(links).click()
                        await human_delay(3, 8)
                        s['pages'] += 1
                        await human_scroll(pg)
                        if random.random() < 0.3:
                            try:
                                await pg.go_back(timeout=15000)
                            except Exception:
                                pass

                # ── skewed session time: zyada chhote, kuch lambe ───────────
                # (real traffic distribution uniform nahi hoti — log-normal-ish)
                span = smax - smin
                target_time = smin + span * (random.random() ** 1.6)
                while time.time() - st < target_time:
                    await asyncio.sleep(random.uniform(2, 6))
                    r = random.random()
                    if r < 0.4:
                        await human_mouse_move(pg)
                    elif r < 0.7:
                        await pg.mouse.wheel(0, random.randint(150, 500))
                        await asyncio.sleep(random.uniform(1, 2.5))
                    else:
                        await keyboard_nudge(pg)

                # returning visitor ke liye cookies/state save (next visit reuse)
                if ret_rate and random.random() < ret_rate:
                    try:
                        DATA_DIR.mkdir(parents=True, exist_ok=True)
                        await ctx.storage_state(path=str(STATE_FILE))
                    except Exception:
                        pass

            except Exception as e:
                print(f"[visit attempt {attempt+1}] {e}")
                status = 'error'
                if proxy_key != 'local':
                    _bump_proxy_failure(proxy_key)
            await b.close()

        # goto/entry pass ho gaya to visit complete — warna naya proxy try karo
        if entered or attempt == 3:
            break
        await asyncio.sleep(random.uniform(2, 6))

    s['duration'] = int(time.time() - st)
    # estimated earning: ad click * random CPC range
    e = s['ad_clicks'] * random.uniform(0.05, 0.5)
    log_visit(datetime.now().isoformat(), s['ip'], s['country'],
              s['pages'], s['ad_clicks'], s['duration'], e, status)
    return s
