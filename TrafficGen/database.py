import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "traffic.db")


def init_db():
    c = sqlite3.connect(DB_PATH)
    c.execute('CREATE TABLE IF NOT EXISTS visits('
              'id INTEGER PRIMARY KEY AUTOINCREMENT,'
              'timestamp TEXT,ip TEXT,country TEXT,pages_visited INTEGER,'
              'ad_clicks INTEGER,duration INTEGER,estimated_earning REAL,'
              'status TEXT)')
    c.commit()
    c.close()


def log_visit(t, ip, co, p, a, d, e, s='success'):
    c = sqlite3.connect(DB_PATH)
    c.execute('INSERT INTO visits(timestamp,ip,country,pages_visited,'
              'ad_clicks,duration,estimated_earning,status) '
              'VALUES(?,?,?,?,?,?,?,?)',
              (t, ip, co, p, a, d, e, s))
    c.commit()
    c.close()


def get_stats():
    c = sqlite3.connect(DB_PATH)
    r = c.execute('SELECT COUNT(*),SUM(pages_visited),SUM(ad_clicks),'
                  'SUM(estimated_earning),AVG(duration) FROM visits').fetchone()
    c.close()
    return {'total_visits': r[0] or 0,
            'total_pages': r[1] or 0,
            'total_ad_clicks': r[2] or 0,
            'total_earnings': round(r[3] or 0, 4),
            'avg_duration': round(r[4] or 0, 1)}


def get_recent(l=50):
    c = sqlite3.connect(DB_PATH)
    r = c.execute('SELECT * FROM visits ORDER BY id DESC LIMIT ?', (l,)).fetchall()
    c.close()
    return r


def get_daily(l=7):
    """Last l din ka data — dashboard chart ke liye."""
    c = sqlite3.connect(DB_PATH)
    r = c.execute('SELECT date(timestamp), COUNT(*), SUM(ad_clicks), '
                  'SUM(estimated_earning) FROM visits '
                  'GROUP BY date(timestamp) ORDER BY date(timestamp) DESC LIMIT ?',
                  (l,)).fetchall()
    c.close()
    return list(reversed(r))
