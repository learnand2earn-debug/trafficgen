import asyncio
import os
import random
import sqlite3
import threading
import time
from datetime import datetime

from flask import Flask, render_template, jsonify, request

from config import load_config, save_config
from database import init_db, get_stats, get_recent, get_daily, DB_PATH
from bot import run_visit
from adsterra import get_summary as adsterra_summary
from proxy_refresh import (refresh_once as proxy_refresh_once,
                           start_proxy_refresh_thread, get_proxy_status)

app = Flask(__name__)
init_db()

running = False


def visits_today():
    """Aaj ke visits — daily_visitor_limit control ke liye."""
    con = sqlite3.connect(DB_PATH)
    n = con.execute(
        "SELECT COUNT(*) FROM visits WHERE date(timestamp) = date('now')"
    ).fetchone()[0]
    con.close()
    return n


def in_schedule(c):
    """Schedule window check — overnight window (22:00 -> 06:00) bhi support."""
    if not c.get('schedule_enabled'):
        return True
    now = datetime.now().strftime('%H:%M')
    start = c.get('schedule_start', '00:00')
    end = c.get('schedule_end', '23:59')
    if start <= end:
        return start <= now <= end
    return now >= start or now <= end


def loop():
    global running
    while running:
        c = load_config()  # har baar re-read — dashboard edits apply ho jayein
        if not in_schedule(c):
            print('[TrafficGen] schedule window ke bahar — wait')
            time.sleep(30)
            continue
        limit = c.get('daily_visitor_limit', 50)   # 0 = unlimited traffic
        if limit and visits_today() >= limit:
            print("[TrafficGen] daily limit reached — loop roka")
            break
        asyncio.run(run_visit(c))
        # random gap between visits (fixed timing pattern avoid)
        time.sleep(random.uniform(8, 25))
    running = False


@app.route('/')
def index():
    c = load_config()
    daily = get_daily(7)
    max_daily = max((d[1] for d in daily), default=0) or 1
    return render_template('dashboard.html',
                           stats=get_stats(),
                           visits=get_recent(),
                           config=c,
                           daily=daily,
                           max_daily=max_daily,
                           running=running,
                           visits_today=visits_today(),
                           in_schedule=in_schedule(c))


@app.route('/start', methods=['POST'])
def start():
    global running
    if not running:
        running = True
        threading.Thread(target=loop, daemon=True).start()
    return jsonify({'status': 'started'})


@app.route('/stop', methods=['POST'])
def stop():
    global running
    running = False
    return jsonify({'status': 'stopped'})


@app.route('/update', methods=['POST'])
def update():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'status': 'error', 'message': 'invalid JSON body'}), 400
    save_config(data)
    return jsonify({'status': 'saved'})


@app.route('/config')
def get_config():
    return jsonify(load_config())


@app.route('/import/proxies', methods=['POST'])
def import_proxies():
    """Bulk proxy import — JSON {text}, {proxies: [...]}, ya file upload.
    Har format support: host:port, host:port:user:pass, full URL."""
    from bot import normalize_proxy
    text = ""
    if request.files:
        text = request.files[list(request.files)[0]].read().decode("utf-8", "ignore")
    data = request.get_json(silent=True)
    if isinstance(data, dict):
        if isinstance(data.get('proxies'), list):
            cleaned = [normalize_proxy(str(p)) for p in data['proxies']]
        else:
            text = data.get('text', '') or text
            cleaned = [normalize_proxy(p) for p in text.splitlines()]
    else:
        cleaned = [normalize_proxy(p) for p in text.splitlines()]
    cleaned = [p for p in cleaned if p]
    cfg = load_config()
    merged = list(dict.fromkeys((cfg.get('proxies') or []) + cleaned))
    cfg['proxies'] = merged
    save_config(cfg)
    return jsonify({'imported': len(cleaned), 'total': len(merged)})


@app.route('/proxy/status')
def proxy_status():
    """Auto-proxy-refresh ka current state."""
    return jsonify(get_proxy_status())


@app.route('/proxy/refresh', methods=['POST'])
def proxy_refresh():
    """Manual trigger — ek refresh cycle abhi chalao."""
    c = load_config()
    return jsonify(proxy_refresh_once(
        max_keep=int(c.get('proxy_max_count') or 200),
        health_check=bool(c.get('proxy_health_check', True))))


@app.route('/adsterra/stats')
def adsterra_stats():
    """Adsterra Publishers API se real stats — dashboard card ke liye.
    Token: env var ADSTERRA_TOKEN priority, phir config.json."""
    c = load_config()
    days = int(c.get('adsterra_stats_days') or 7)
    token = os.environ.get('ADSTERRA_TOKEN') or c.get('adsterra_token', '')
    return jsonify(adsterra_summary(token, days=days))


@app.route('/status')
def status():
    c = load_config()
    return jsonify({'running': running,
                    'visits_today': visits_today(),
                    'daily_limit': c.get('daily_visitor_limit'),
                    'in_schedule': in_schedule(c),
                    'stats': get_stats()})


if __name__ == '__main__':
    # Production-ready run: PORT env (Render/cloud), host 0.0.0.0,
    # debug sirf local ke liye (FLASK_DEBUG=1 default)
    debug = os.environ.get('FLASK_DEBUG', '1') == '1'
    reloaded = os.environ.get('WERKZEUG_RUN_MAIN') == 'true'
    # auto_start: server boot par traffic loop khud chalu (roz ka traffic)
    # debug reloader me double-start se bachne ke liye guard
    if load_config().get('auto_start') and (not debug or reloaded):
        running = True
        threading.Thread(target=loop, daemon=True).start()
        print('[TrafficGen] auto_start ON — traffic loop boot par chalu')
    if not debug or reloaded:
        start_proxy_refresh_thread()
        print('[TrafficGen] auto proxy refresh thread shuru')
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=debug)
