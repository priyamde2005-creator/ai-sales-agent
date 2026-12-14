"""SQLite storage. Or Postgres when DATABASE_URL is set."""
import sqlite3, json, time, threading
from .config import env

_lock = threading.RLock()
_conn = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS leads(
  id TEXT PRIMARY KEY, name TEXT, channel TEXT, address TEXT, email TEXT,
  facts TEXT DEFAULT '{}', stage TEXT DEFAULT 'new', disposition TEXT DEFAULT 'open',
  plan TEXT, score INTEGER DEFAULT 0, consent INTEGER DEFAULT 1, lost_reason TEXT,
  followups_sent INTEGER DEFAULT 0, next_followup REAL, followup_note TEXT,
  created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id TEXT, role TEXT, text TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id TEXT, kind TEXT, data TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS reports(
  id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT, body TEXT, delivered TEXT, ts REAL);
"""

def _pg():
    return env("DATABASE_URL")

def conn():
    """Postgres when DATABASE_URL is set (survives restarts), otherwise a local SQLite file."""
    global _conn
    if _conn is None or getattr(_conn, "closed", False):
        if _pg():
            import psycopg
            from psycopg.rows import dict_row
            _conn = psycopg.connect(_pg(), autocommit=True, row_factory=dict_row)
            ddl = SCHEMA.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY").replace(" REAL", " DOUBLE PRECISION")
            for statement in ddl.split(";"):
                if statement.strip():
                    _conn.execute(statement)
        else:
            _conn = sqlite3.connect(env("DB_PATH", "sales.db"), check_same_thread=False, isolation_level=None)
            _conn.row_factory = sqlite3.Row
            _conn.executescript(SCHEMA)
    return _conn

def reset():
    global _conn
    if _conn is not None:
        _conn.close()
    _conn = None

def _execute(sql, args):
    if not _pg():
        return conn().execute(sql, args)
    import psycopg
    sql = sql.replace("?", "%s")
    try:
        return conn().execute(sql, args)
    except psycopg.OperationalError:     # hosted Postgres drops idle connections
        reset()
        return conn().execute(sql, args)

def run(sql, args=()):
    with _lock:
        _execute(sql, args)

def rows(sql, args=()):
    with _lock:
        return [dict(r) for r in _execute(sql, args).fetchall()]

def get_lead(lead_id):
    r = rows("SELECT * FROM leads WHERE id=?", (lead_id,))
    if not r:
        return None
    r[0]["facts"] = json.loads(r[0]["facts"] or "{}")
    return r[0]

def create_lead(lead_id, name="", channel="web", address="", email=""):
    now = time.time()
    run("INSERT INTO leads(id,name,channel,address,email,created,updated) VALUES(?,?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING",
        (lead_id, name, channel, address, email, now, now))
    return get_lead(lead_id)

def save_lead(lead):
    d = dict(lead, facts=json.dumps(lead["facts"]), updated=time.time())
    cols = [c for c in d if c != "id"]
    run(f"UPDATE leads SET {','.join(c + '=?' for c in cols)} WHERE id=?", [d[c] for c in cols] + [d["id"]])

def add_message(lead_id, role, text):
    run("INSERT INTO messages(lead_id,role,text,ts) VALUES(?,?,?,?)", (lead_id, role, text, time.time()))

def history(lead_id, limit=12):
    return rows("SELECT role,text,ts FROM messages WHERE lead_id=? ORDER BY id DESC LIMIT ?", (lead_id, limit))[::-1]

def event(lead_id, kind, **data):
    run("INSERT INTO events(lead_id,kind,data,ts) VALUES(?,?,?,?)", (lead_id, kind, json.dumps(data), time.time()))
