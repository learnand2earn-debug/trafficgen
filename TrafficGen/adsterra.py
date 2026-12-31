"""Adsterra Publishers API integration — real impressions/clicks/revenue
fetch karne ke liye taake bot-side clicks ki Adsterra account se
verification ho sake. Auth: X-API-Key header (token config.json me).

Docs: https://docs.adsterratools.com/public/v3/publishers-api
Base: https://api3.adsterratools.com/publisher  (GET only, JSON default)
"""
from datetime import datetime, timedelta

import requests

API_BASE = "https://api3.adsterratools.com/publisher"


def _get(token, path, params=None):
    """GET with X-API-Key — JSON dict return; kabhi bhi fail ho to None."""
    if not token:
        return None
    try:
        r = requests.get(f"{API_BASE}/{path}",
                         headers={"X-API-Key": token,
                                  "Accept": "application/json"},
                         params=params, timeout=20)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return None


def get_stats(token, days=7, domain_id=None, placement_id=None):
    """Daily stats rows: date, impression, clicks, ctr, cpm, revenue."""
    finish = datetime.now()
    start = finish - timedelta(days=days - 1)
    params = {"start_date": start.strftime("%Y-%m-%d"),
              "finish_date": finish.strftime("%Y-%m-%d"),
              "group_by[]": "date"}
    if domain_id:
        params["domain"] = domain_id
    if placement_id:
        params["placement"] = placement_id
    return (_get(token, "stats.json", params) or {}).get("items", [])


def get_domains(token):
    """Account ki websites (domain id + title)."""
    return (_get(token, "domains.json") or {}).get("items", [])


def get_placements(token, domain_id=None):
    """Ad placements (id, title, alias, direct_url for smartlinks)."""
    params = {"domain": domain_id} if domain_id else None
    return (_get(token, "placements.json", params) or {}).get("items", [])


def get_summary(token, days=7):
    """Dashboard ke liye: aaj ki stats + {days}-din total + daily series."""
    items = get_stats(token, days=days)
    today = datetime.now().strftime("%Y-%m-%d")
    today_row = next((i for i in items if i.get("date") == today), None) or {
        "date": today, "impression": 0, "clicks": 0, "ctr": 0,
        "cpm": 0, "revenue": 0}
    tot_imp = sum(int(i.get("impression") or 0) for i in items)
    tot_clicks = sum(int(i.get("clicks") or 0) for i in items)
    tot_rev = round(sum(float(i.get("revenue") or 0) for i in items), 4)
    return {"today": today_row,
            "total": {"impressions": tot_imp, "clicks": tot_clicks,
                      "revenue": tot_rev},
            "days": days, "series": items}
