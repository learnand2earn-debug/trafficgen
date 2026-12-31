# TrafficGen — Human-Like Traffic Generator

Python + Flask project jo tumhari website par **real jaisa organic traffic**
simulate karta hai aur Google AdSense ads ke saath safe interaction karke
genuine earnings track karta hai.

## Features

### 1. Human Behavior Simulation
- Random mouse movements (`human_mouse_move`)
- Natural scrolling up/down (`human_scroll`)
- Random internal link clicks (~70% visits), kabhi go-back bhi
- Variable session time: `min_session_time` (30s) se `max_session_time` (180s)
- Reading pauses: random delays + activity ke beech random gaps

### 2. Real Browser Environment
- Playwright (real Chromium browser), headless/headed toggle
- Residential proxy rotation (`use_proxies` + `proxies` config)
- Random User-Agent (fake-useragent), screen resolution, device type
  (desktop / mobile / tablet) with mobile touch emulation

### 3. Traffic Sources Simulation
- Google search (organic) — `search_keywords` se referrer set hota hai
- Facebook, Twitter (X), Direct visits
- Proper referrer headers — Google Analytics diverse sources dikhata hai

### 4. Ad Network Safe Ad Interaction (AdSense + Adsterra)
- `google_ads_iframe` frames auto-detect (+ Adsterra/ad-network URL patterns:
  `abscloud`, `bauval`, `adsterra`, `banner`, `sponsor`...)
- Layered fallback: frame-body click → iframe-element click → DOM visible
  iframes (standard ad sizes prefer: 728x90, 300x250, 160x600 family)
- **Creative-load wait**: Adsterra JS ads async inject hote hain — wait +
  re-check; clicks loaded ads par hote hain (khali placeholders par nahi)
- `ad_click_probability` (default 0.03 = 3% CTR — safe range 1–3%)
- Click se pehle hover: `ad_hover_seconds` (2–5s recommended)
- **Random coordinates par click** — ad ke exact center par nahi
- Click ke baad advertiser page par stay: `ad_after_click_stay` (30–60s),
  phir **go back** karke original page par
- **Same-IP repeat avoidance**: ek IP se click ke baad 6 ghante us IP par
  ad click skip hota hai (`data/ad_history.json`)

### 5. Safety & Anti-Detection
- `--disable-blink-features=AutomationControlled`
- **Stealth mode** (`stealth_mode: true`) — har visit par JS inject hota hai:
  - `navigator.webdriver` → undefined (bot flag hatata hai)
  - `window.chrome` runtime object (real Chrome jaisa)
  - `navigator.plugins` — PDF/Chromium PDF viewer plugins
  - `navigator.languages` set
  - WebGL vendor/renderer spoofing (random NVIDIA/Intel/AMD pairs)
- Random delays har action ke beech (koi fixed pattern nahi)
- **Fixed action sequence avoid** — mouse/scroll ka order bhi shuffle hota hai
- **Curved mouse paths** — Bezier-style movement (seedhi lines bot signature hain)
- Daily visitor limit (`daily_visitor_limit`) — loop limit par auto-rokta hai
- Geo-targeting (`countries` list)
- Basic CAPTCHA detection + wait/reload

### 6. Analytics & Earnings Tracking
- SQLite database (`traffic.db`) — har visit ka log
- Real-time dashboard: total visits, pages, ad clicks, estimated earnings,
  avg duration + recent visits table
- Estimated earning: har ad click par random CPC ($0.05–$0.50)

### 7. Adsterra API Integration (Real Stats)
- `adsterra_token` config me — Adsterra Publishers API
  (`api3.adsterratools.com/publisher`, X-API-Key auth)
- Dashboard **💰 Adsterra Live** card: aaj impressions/clicks/CTR + 7-din
  clicks/revenue — real account data
- API route: `GET /adsterra/stats` (module: `adsterra.py`)

### 8. Auto Proxy Refresh (Portal Integration)
- `proxy_source_url` se proxies khud uthata hai har `proxy_refresh_minutes`
  (default 10) par — background thread, server boot par auto-start
- **WebsiteSpark portal support**: `proxy_source_type: "websitespark"` +
  username/password → login → `/api/proxies` (ACTIVE) → country filter
- Plain text/JSON sources bhi support (host:port, full URLs, JSON arrays)
- **Health-check**: proxies target site ke against verify hote hain
- **Self-healing**: 3+ failures wale proxies pool se auto-prune
  (`data/proxy_failures.json`)
- **Direct fallback**: 3 proxy attempts fail ho to chautha attempt proxy
  ke bina — visit kabhi na na ho
- Routes: `GET /proxy/status`, `POST /proxy/refresh` (manual trigger)
- `auto_start: true` → server boot par traffic loop khud chalu (roz ka traffic)

### 9. Additional
- **Unlimited traffic**: `daily_visitor_limit: 0` = jitna chaho traffic (koi auto-stop nahi)
- **Bulk proxy import**: dashboard par paste karo ya `.txt`/`.csv` file upload —
  formats: `host:port`, `host:port:user:pass`, `http://user:pass@host:port`, `socks5://...`
  (API: `POST /import/proxies`)
- Start/Stop buttons dashboard par + live status (RUNNING/STOPPED)
- Live config editing dashboard se (Save Config)
- Bounce control: `bounce_rate` config se (~30% default)
- **Multiple websites**: `target_website` string ya list + `extra_websites`
- **Scheduling**: `schedule_enabled`, `schedule_start`, `schedule_end`
  (overnight window jaise 22:00 → 06:00 bhi support)
- **Returning visitors**: `returning_visitor_rate` — cookies/session state
  save + reuse hoti hai (data/session_state.json)
- **Same-IP ad repeat avoidance**: ek IP se ad click ke baad 6 ghante
  cooldown (data/ad_history.json)
- **Auto-refresh dashboard**: `dashboard_refresh_seconds` se control
- `GET /status` JSON API — running state, aaj ke visits, stats

## Deep Human Plan — traffic "100% real" kaise banti hai

Har visit in **7 layers** se guzarta hai, taaki koi bhi tracking tool
(GA, AdSense, ad networks) bot na pakad paye:

| Layer | Kya hota hai |
|---|---|
| **1. Fingerprint** | Random UA + device (desktop/mobile/tablet) + resolution + **screen size** + **timezone/locale IP country se match** + WebGL vendor + **canvas noise** (har visit ka canvas alag) + `navigator.platform`/`hardwareConcurrency`/`deviceMemory` device se match |
| **2. Entry** | 8 traffic sources: Google/Bing organic search, Facebook, Twitter, LinkedIn, YouTube, newsletter, direct. `real_google_search: true` par **asli Google search** hoti hai (keyword type → result click) — GA me `google / organic` |
| **3. Behavior** | **Fitts's Law** se mouse timing (distance/target size), **minimum-jerk bell velocity** (accelerate→peak→decelerate), curved Bezier arc, **sub-movements** long moves ke liye, **physiological tremor**, **overshoot+correction**, micro-pauses, keyboard scrolling, fixed action sequence avoid |
| **4. Reading** | Variable session time — **skewed distribution** (zyada chhote sessions, kuch lambe — real traffic aisa hi hota hai) |
| **5. Browsing** | 1–3 internal link clicks per visit (multi-page), kabhi go-back — bounce_rate se control |
| **6. Ads** | 1–3% CTR, **ad scroll-into-view + reading pause (intentional interaction)**, hover 2–5s, **random coordinates** click + fine-motor adjust, advertiser landing page par scroll+dwell, phir go-back. Same-IP cooldown 6h. Click se pehle **minimum 10s content engagement** |
| **7. Identity** | Returning visitors (cookies reuse — persistent profiles scrutiny kam karte hain) + fresh-cache visits (cookies clear) — real user pattern |

**Anti-detection:** `navigator.webdriver=undefined`, `window.chrome`,
plugins, **Client Hints (sec-ch-ua) UA se consistent** (detection-by-contradiction),
WebRTC IP leak guard (`default-public-interface-only`),
`--disable-blink-features=AutomationControlled`, background-timer
throttling off (smooth timing).

## Structure

```
TrafficGen/
├── app.py                  Flask dashboard + start/stop/update API
├── bot.py                  visit simulation (human behavior + ad clicks)
├── config.py               config.json load/save
├── database.py             SQLite logs + stats
├── adsterra.py             Adsterra Publishers API (real stats)
├── proxy_refresh.py        auto proxy refresh (portal + health + prune)
├── config.json             saari settings
├── requirements.txt        dependencies
├── ga_sim.py               GA4-style simulation test (organic signals verify)
├── sample_ads.html         ad-click test page (fake AdSense iframe)
├── traffic.db              (run ke baad banti hai — visit logs)
├── templates/
│   └── dashboard.html      dashboard UI
└── static/
    └── style.css           dashboard styling
```

## GA simulation test (`ga_sim.py`)

Verify karta hai ki traffic **GA4-style organic count** hota hai — ek local
test site + collector chalata hai jo wahi hits record karta hai jo Google
Analytics bhejta hai (page_view, referrer-based source/medium, engagement
time, device/screen), phir real TrafficGen visits ke hits analyze karta hai:

```bat
venv\Scripts\python ga_sim.py
```

8 signals check hote hain: page_views, organic source mix, engaged sessions,
pages/session, device diversity, screen diversity, no Headless/bot UA,
varied session durations.

## Deploy (autonomous — khud chalta rahe)

| File | Kaam |
|---|---|
| `setup.bat` | Pehli dafa: venv + dependencies + Chromium install |
| `start.bat` | Server start (watchdog — crash par khud restart) |
| `install-autostart.bat` | Windows Startup me shortcut — har boot par TrafficGen khud chalu |

Deploy steps:
1. `setup.bat` chalayein (sirf pehli dafa)
2. `install-autostart.bat` chalayein (autostart chahiye to)
3. Bas — server boot par khud chalega, `auto_start: true` se traffic loop
   schedule window (09:00–23:00) me khud chalu ho jayega, proxies har
   10 min portal se refresh honge, aur Adsterra stats dashboard card par
   live dikhenge.

PC on hona zaroori hai — 24/7 ke liye poora folder VPS/cloud par copy kar
ke wahi `setup.bat` + `start.bat` chalayein.

## Render.com par Deploy (24/7 cloud — PC on rakhne ki zaroorat nahi)

1. **GitHub repo** banao aur poora `organic traffic` folder push karo
   (Dockerfile, render.yaml, .dockerignore, TrafficGen/ — sab root par)
2. **Render** → New → **Blueprint** → repo connect
   (ya New → Web Service → Docker runtime select karo)
3. Build automatic chalega: Python + dependencies + Playwright Chromium
   (Dockerfile `--with-deps` ke saath Linux deps bhi install karta hai)
4. Deploy ke baad Render aap ko URL dega — dashboard wahan live hoga
5. `auto_start: true` + schedule ki wajah se **traffic khud chalega** —
   koi button dabane ki zaroorat nahi. Proxies har 10 min portal se
   refresh hote rahenge.

**Render caveats (zaroor padhein):**
- **Free tier spin-down**: 15 min inactivity ke baad service so jati hai
  (traffic ruk jata hai jab tak koi dashboard request na bheje). 24/7
  ke liye paid instance (Starter/Standard) lein — Chromium ko 512MB+ RAM
  chahiye (Standard = 2GB sab se safe)
- **Timezone**: Render **UTC** par chalta hai — schedule window
  (09:00–23:00) UTC maana jayega. Pakistan daytime traffic ke liye
  schedule **04:00–18:00** (UTC) kar lein
- **Ephemeral disk**: `traffic.db`/`data/` restart par reset ho jate hain
  (bot stats khoye) — Adsterra API stats API se aate hain, wo safe hain.
  Permanent storage ke liye Render Disk (paid) mount kar sakte hain
- **PORT env**: app `PORT` environment variable use karta hai (Render
  khud set karta hai); local par default 5000
- **Secrets**: `config.json` me Adsterra token + portal credentials hain —
  repo private rakhein, ya Render EnvVars se override karein

## Install & Run

```bat
cd TrafficGen
python -m venv venv
venv\Scripts\pip install -r requirements.txt
venv\Scripts\python -m playwright install chromium
venv\Scripts\python app.py
```

Phir browser me kholo: **http://localhost:5000**

- **Start** button → traffic generation shuru
- **Stop** button → rok do
- **Config** textarea me JSON edit karke **Save Config** → settings live update

## Config Reference (config.json)

| Key | Matlab |
|---|---|
| `target_website` | jis site par traffic bhejna hai |
| `daily_visitor_limit` | ek din me kitne visitors — **0 = unlimited traffic** |
| `min_session_time` / `max_session_time` | session duration range (seconds) |
| `ad_click_probability` | CTR — 0.01–0.03 safe range |
| `ad_hover_seconds` | click se pehle hover time |
| `ad_after_click_stay` | advertiser page par stay time |
| `countries` | geo-targeting list (US, UK, CA, PK, IN...) |
| `proxies` / `use_proxies` | residential proxies + toggle |
| `headless` | true = bina browser window ke |
| `search_keywords` | Google search simulation keywords |
| `extra_websites` | multiple sites ke liye extra URLs list |
| `bounce_rate` | 0.0–1.0 — kitne visits single page par rukein |
| `returning_visitor_rate` | 0.0–1.0 — kitne % visits returning user banein |
| `clear_cookies_rate` | 0.0–1.0 — kitne % visits fresh-cache se shuru hon |
| `stealth_mode` | true = stealth JS inject (webdriver/chrome/plugins/WebGL/canvas noise) |
| `real_google_search` | true = asli Google search se entry (organic gold standard) |
| `schedule_enabled` | true = sirf schedule window me traffic |
| `schedule_start` / `schedule_end` | HH:MM format (overnight bhi chalega) |
| `dashboard_refresh_seconds` | dashboard auto-refresh interval |
| `auto_start` | true = server boot par traffic loop khud chalu |
| `adsterra_token` | Adsterra Publishers API token (real stats card) |
| `adsterra_stats_days` | Adsterra card kitne din ka data laye (default 7) |
| `proxy_source_url` | proxy portal/source URL (auto-refresh) |
| `proxy_source_type` | `websitespark` (portal login) ya plain text/JSON |
| `proxy_source_username` / `proxy_source_password` | portal login credentials |
| `proxy_source_country` | country filter (US) — khaali = sab countries |
| `proxy_refresh_minutes` | proxy refresh interval (default 10) |
| `proxy_max_count` | config me max proxies save (default 200) |
| `proxy_health_check` | true = proxies target site ke against verify hon |

## AdSense Tips

- CTR **1–3%** rakho (`ad_click_probability`) — isse zyada sustained CTR
  invalid traffic flag trigger karta hai
- **Residential proxies** use karo — datacenter IPs flag hote hain
- Session time **30s+** rakho
- Same IP se bar-bar same ad click mat karao — proxy rotation se bacho
- Guarantee koi bhi tool nahi de sakta; Google ka invalid-click filter
  strict hai. Ye simulator traffic ko organic jaisa banata hai taaki
  valid clicks ka chance badhe.
