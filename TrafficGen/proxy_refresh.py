"""Auto proxy refresh — external proxy portal/source se proxies khud
utha kar health-check ke baad TrafficGen config me add karta rehta hai.

Supported source formats (auto-detect):
- Plain text: har line me ek proxy — host:port, host:port:user:pass,
  http://user:pass@host:port, socks5://host:port (# comments skip)
- JSON array: ["host:port", ...]
- JSON objects: [{"host": "...", "port": ..., "username": ..., "password": ...}, ...]
- JSON wrapped: {"proxies": [...]}, {"items": [...]}, {"data": [...]}

Config keys: proxy_source_url, proxy_refresh_minutes, proxy_max_count,
proxy_health_check. Background thread app.py boot par start hoti hai.
"""
import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path

import requests

from bot import normalize_proxy, filter_healthy_proxies
from config import load_config, save_config

_lock = threading.Lock()
_state = {"last_run": None, "added": 0, "healthy": 0, "total": 0,
          "message": "never run", "errors": 0}


def _rows_from_json(data):
    """JSON structures se raw rows ki list nikalo."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("proxies", "items", "data", "results", "list"):
            if isinstance(data.get(key), (list, dict)):
                return data[key]
    return []


def _row_to_str(row):
    """Ek row (str ya dict) → proxy string; None agar unknown shape."""
    if isinstance(row, str):
        return row.strip() or None
    if isinstance(row, dict):
        host = (row.get("host") or row.get("ip") or row.get("address")
                or row.get("server") or row.get("ip_address"))
        port = row.get("port")
        if host and port:
            scheme = str(row.get("scheme") or row.get("type") or "http").lower()
            if not scheme.startswith(("http", "socks")):
                scheme = "http"
            s = f"{scheme}://{host}:{port}"
            user = row.get("username") or row.get("user")
            pw = row.get("password") or row.get("pass")
            if user:
                s += f":{user}" + (f":{pw}" if pw else "")
            return s
        # ya to poora URL field ho
        for key in ("url", "proxy", "proxy_url", "link"):
            if isinstance(row.get(key), str) and row[key].strip():
                return row[key].strip()
    return None


def fetch_proxies(url, timeout=20):
    """Source URL se raw proxy strings — text/JSON auto-detect."""
    r = requests.get(url, timeout=timeout,
                     headers={"Accept": "*/*", "User-Agent": "TrafficGen/1.0"})
    text = (r.text or "").strip()
    if not text:
        return []
    ctype = (r.headers.get("Content-Type") or "").lower()
    if text[:1] in "[{" or "json" in ctype:
        try:
            data = json.loads(text)
        except Exception:
            data = None
        if data is not None:
            out = []
            for row in _rows_from_json(data):
                s = _row_to_str(row)
                if s:
                    out.append(s)
            if out:
                return out
    # plain text fallback (comments skip)
    return [l.strip() for l in text.splitlines()
            if l.strip() and not l.strip().startswith("#")]


def _websitespark_login(base, username, password, timeout=20):
    """WebsiteSpark portal login → session token (None agar fail)."""
    base = base.rstrip("/")
    r = requests.post(f"{base}/api/auth/login",
                      json={"usernameOrKey": username, "password": password,
                            "origin": base},
                      headers={"Content-Type": "application/json"},
                      timeout=timeout)
    j = r.json()
    if j.get("success") and j.get("session"):
        return j["session"].get("session_token")
    return None


def fetch_websitespark_proxies(base, username, password, country="",
                               status="ACTIVE", max_pages=60, timeout=20):
    """WebsiteSpark portal se proxies — login + /api/proxies (paginated).
    Portal khud health-monitor karta hai (ACTIVE = verified proxy)."""
    token = _websitespark_login(base, username, password, timeout)
    if not token:
        return []
    base = base.rstrip("/")
    headers = {"Authorization": f"Bearer {token}", "x-session-token": token}
    out = []
    for page in range(1, max_pages + 1):
        try:
            r = requests.get(f"{base}/api/proxies",
                             params={"page": page, "limit": 50,
                                     "status": status},
                             headers=headers, timeout=timeout)
        except Exception:
            break
        if r.status_code != 200:
            break
        j = r.json()
        rows = j.get("data") or []
        for p in rows:
            ep = p.get("normalized_endpoint")
            if not ep:
                host = p.get("host") or p.get("ip")
                port = p.get("port")
                proto = str(p.get("protocol") or "http").lower()
                if host and port:
                    ep = f"{proto}://{host}:{port}"
            if not ep:
                continue
            cc = str(p.get("country_code") or "").upper()
            if country and cc and cc != country.upper():
                continue
            out.append(ep)
        total = j.get("total") or 0
        if not rows or page * 50 >= total:
            break
    return out


def get_proxy_status():
    """Dashboard/status ke liye current refresh state."""
    c = load_config()
    return {**_state,
            "configured_proxies": len(c.get("proxies") or []),
            "source_url": c.get("proxy_source_url", ""),
            "refresh_minutes": c.get("proxy_refresh_minutes", 10)}


def refresh_once(max_keep=200, health_check=True, url=None):
    """Ek refresh cycle: fetch → normalize → health filter → merge config."""
    c = load_config()
    src = (url or c.get("proxy_source_url") or "").strip()
    with _lock:
        if not src:
            _state.update(
                message="proxy_source_url set nahi hai (dashboard se enter karein)",
                last_run=datetime.now().isoformat(timespec="seconds"))
            return dict(_state)
        try:
            src_type = (c.get("proxy_source_type") or "").strip().lower()
            # env vars priority (Render deploy) — phir config.json
            user = (os.environ.get("PROXY_SOURCE_USERNAME")
                    or c.get("proxy_source_username") or "").strip()
            pw = (os.environ.get("PROXY_SOURCE_PASSWORD")
                  or c.get("proxy_source_password") or "").strip()
            country = (c.get("proxy_source_country") or "").strip()
            if src_type == "websitespark" or (user and pw):
                # Portal ACTIVE batata hai, lekin target-site ke against
                # apna health-check bhi karo — sirf verified proxies add hon
                fetched = fetch_websitespark_proxies(
                    src, user, pw, country=country)
                fetched = list(dict.fromkeys(fetched))
                if health_check and fetched:
                    # Health-check sirf first 250 par (fast refresh cycles) —
                    # baqi portal-verified ACTIVE maane jayenge
                    checked = filter_healthy_proxies(
                        fetched[:250],
                        url=c.get("target_website") or "https://example.com/",
                        timeout=15, workers=12)
                    healthy = checked + fetched[250:]
                else:
                    healthy = fetched
                n_src = len(fetched)
            else:
                raw = fetch_proxies(src)
                normalized = [normalize_proxy(p) for p in raw]
                normalized = [p for p in normalized if p]
                normalized = list(dict.fromkeys(normalized))   # dedupe
                if health_check and normalized:
                    healthy = filter_healthy_proxies(
                        normalized,
                        url=c.get("target_website") or "https://example.com/",
                        timeout=12, workers=12)
                else:
                    healthy = normalized
                n_src = len(normalized)
            old = c.get("proxies") or []
            merged = list(dict.fromkeys(healthy + old))        # naye + purane
            if len(merged) > max_keep:
                merged = merged[:max_keep]                     # cap: naye first
            # self-healing: 3+ failures wale proxies pool se nikaal do
            try:
                pf = (Path(__file__).resolve().parent / "data"
                      / "proxy_failures.json")
                if pf.exists():
                    fails = json.loads(pf.read_text())
                    merged = [p for p in merged if fails.get(p, 0) < 3]
            except Exception:
                pass
            added = len(set(healthy) - set(old))
            c["proxies"] = merged
            c["use_proxies"] = True
            save_config(c)
            _state.update(
                last_run=datetime.now().isoformat(timespec="seconds"),
                added=added, healthy=len(healthy), total=len(merged),
                message=f"{len(healthy)}/{n_src} source proxies mile, "
                        f"{added} naye add hue", errors=0)
        except Exception as e:
            _state.update(
                last_run=datetime.now().isoformat(timespec="seconds"),
                message=f"error: {e}", errors=_state["errors"] + 1)
    return dict(_state)


def start_proxy_refresh_thread():
    """Background loop — har proxy_refresh_minutes par refresh_once."""
    def _loop():
        while True:
            c = load_config()
            try:
                refresh_once(max_keep=int(c.get("proxy_max_count") or 200),
                             health_check=bool(c.get("proxy_health_check", True)))
            except Exception:
                pass
            try:
                wait_min = int(c.get("proxy_refresh_minutes") or 10)
            except Exception:
                wait_min = 10
            time.sleep(max(1, wait_min) * 60)
    t = threading.Thread(target=_loop, daemon=True, name="proxy-refresh")
    t.start()
    return t
