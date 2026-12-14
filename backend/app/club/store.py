"""Single-server storage for authenticated OpenTrip instances."""
import hashlib
import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ENABLED = os.getenv("OPENTRIP_AUTH_ENABLED", "false").lower() == "true"
DATA = Path(os.getenv("OPENTRIP_CLUB_DATA", "/app/backend/data"))
DB = DATA / "opentrip.db"
ORIGIN = os.getenv("OPENTRIP_ORIGIN", "").rstrip("/")
LOCAL_HTTP = os.getenv("OPENTRIP_ALLOW_LOCAL_HTTP", "") == "1"
LOCAL_SHORT_ADMIN = LOCAL_HTTP and os.getenv("OPENTRIP_LOCAL_ADMIN_SHORT", "") == "1"
COOKIE = "opentrip_session" if LOCAL_HTTP else "__Host-opentrip"
TTL = 60 * 60 * 24 * 7
RUNNING_LIMIT = 1
PENDING_LIMIT = 8

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
 id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('user','admin')), active INTEGER NOT NULL DEFAULT 1,
 quota INTEGER NOT NULL DEFAULT 3 CHECK(quota BETWEEN 0 AND 100), created INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions(
 digest TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS session_owner ON sessions(user_id);
CREATE TABLE IF NOT EXISTS invites(
 id TEXT PRIMARY KEY, digest TEXT NOT NULL UNIQUE, label TEXT NOT NULL,
 expires INTEGER NOT NULL, max_uses INTEGER NOT NULL CHECK(max_uses BETWEEN 1 AND 20),
 uses INTEGER NOT NULL DEFAULT 0, revoked INTEGER NOT NULL DEFAULT 0, created INTEGER NOT NULL,
 code_ciphertext BLOB
);
CREATE TABLE IF NOT EXISTS invite_uses(
 invite_id TEXT NOT NULL REFERENCES invites(id), user_id TEXT NOT NULL REFERENCES users(id),
 created INTEGER NOT NULL, PRIMARY KEY(invite_id,user_id)
);
CREATE TABLE IF NOT EXISTS trips(
 id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id), request_key TEXT,
 city TEXT NOT NULL, start_date TEXT NOT NULL, end_date TEXT NOT NULL,
 status TEXT NOT NULL, payload TEXT NOT NULL, created INTEGER NOT NULL,
 updated INTEGER NOT NULL, UNIQUE(owner,request_key)
);
CREATE INDEX IF NOT EXISTS trip_owner_updated ON trips(owner,updated DESC);
CREATE TABLE IF NOT EXISTS plan_meter_runs(
 trip_id TEXT PRIMARY KEY REFERENCES trips(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS plan_meter_totals(
 trip_id TEXT NOT NULL REFERENCES plan_meter_runs(trip_id) ON DELETE CASCADE,
 provider TEXT NOT NULL, service TEXT NOT NULL,
 attempts INTEGER NOT NULL DEFAULT 0, ok INTEGER NOT NULL DEFAULT 0,
 usage_samples INTEGER NOT NULL DEFAULT 0, input_tokens INTEGER NOT NULL DEFAULT 0,
 output_tokens INTEGER NOT NULL DEFAULT 0,
 PRIMARY KEY(trip_id,provider,service)
);
CREATE TABLE IF NOT EXISTS plan_meter_failures(
 trip_id TEXT NOT NULL REFERENCES plan_meter_runs(trip_id) ON DELETE CASCADE,
 provider TEXT NOT NULL, service TEXT NOT NULL, reason TEXT NOT NULL,
 count INTEGER NOT NULL DEFAULT 0,
 PRIMARY KEY(trip_id,provider,service,reason)
);
CREATE TABLE IF NOT EXISTS plan_agent_events(
 id INTEGER PRIMARY KEY, trip_id TEXT NOT NULL REFERENCES plan_meter_runs(trip_id) ON DELETE CASCADE,
 phase TEXT NOT NULL, action TEXT NOT NULL, outcome TEXT NOT NULL, elapsed_ms INTEGER NOT NULL,
 day INTEGER, round INTEGER, at INTEGER NOT NULL, tool_args TEXT
);
CREATE INDEX IF NOT EXISTS plan_agent_event_trip ON plan_agent_events(trip_id,id);
CREATE INDEX IF NOT EXISTS plan_agent_event_time ON plan_agent_events(at,phase);
CREATE TABLE IF NOT EXISTS plan_meter_daily(
 day TEXT NOT NULL, provider TEXT NOT NULL, service TEXT NOT NULL,
 attempts INTEGER NOT NULL DEFAULT 0, ok INTEGER NOT NULL DEFAULT 0,
 failures INTEGER NOT NULL DEFAULT 0, usage_samples INTEGER NOT NULL DEFAULT 0,
 input_tokens INTEGER NOT NULL DEFAULT 0, output_tokens INTEGER NOT NULL DEFAULT 0,
 PRIMARY KEY(day,provider,service)
);
CREATE TABLE IF NOT EXISTS plan_stats_metadata(key TEXT PRIMARY KEY, value INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS usage(
 owner TEXT NOT NULL REFERENCES users(id), day TEXT NOT NULL, kind TEXT NOT NULL,
 count INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(owner,day,kind)
);
CREATE TABLE IF NOT EXISTS audit(
 id INTEGER PRIMARY KEY, actor TEXT NOT NULL REFERENCES users(id), action TEXT NOT NULL,
 target TEXT NOT NULL, recorded INTEGER NOT NULL
);
"""

def now():
    return int(time.time())

def digest(raw):
    return hashlib.sha256(raw.encode()).hexdigest()

def password_hash(raw, salt=None):
    salt = salt or secrets.token_hex(16)
    value = hashlib.scrypt(raw.encode(), salt=bytes.fromhex(salt), n=32768, r=8, p=3, maxmem=64*1024**2)
    return salt + "$" + value.hex()

def check_password(raw, stored):
    candidate = password_hash(raw, stored.partition("$")[0] if stored else "0" * 32)
    return bool(stored) and secrets.compare_digest(candidate, stored)

@contextmanager
def connection(write=False):
    con = sqlite3.connect(DB, timeout=4)
    con.row_factory = sqlite3.Row
    try:
        con.execute("PRAGMA foreign_keys=ON")
        if write:
            con.execute("BEGIN IMMEDIATE")
        yield con
        con.commit()
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()

def initialize():
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    with connection() as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript(SCHEMA)
    with connection(True) as con:
        # Do not invalidate invitations created before recoverable codes were supported.
        if not any(row["name"] == "code_ciphertext" for row in con.execute("PRAGMA table_info(invites)")):
            con.execute("ALTER TABLE invites ADD COLUMN code_ciphertext BLOB")
        # 老任务的调用参数没有记录，新增可空列，不伪造历史。
        if not any(row["name"]=="tool_args" for row in con.execute("PRAGMA table_info(plan_agent_events)")):
            con.execute("ALTER TABLE plan_agent_events ADD COLUMN tool_args TEXT")
        con.execute("INSERT OR IGNORE INTO plan_stats_metadata(key,value) VALUES('daily_since',?)",(now(),))
    os.chmod(DB, 0o600)

def fail_interrupted():
    with connection(True) as con:
        rows = con.execute("SELECT id,payload FROM trips WHERE status='processing'").fetchall()
        for row in rows:
            data = json.loads(row["payload"])
            msg = "服务已重启，未完成的任务已停止。"
            data.update(status="failed", stage="failed", progress=100, message=msg, error=msg)
            con.execute("UPDATE trips SET status='failed',payload=?,updated=? WHERE id=?", (json.dumps(data,ensure_ascii=False),now(),row["id"]))
        con.execute("DELETE FROM sessions WHERE expires<=?", (now(),))

def session(raw):
    if not raw or len(raw) > 128:
        return None
    with connection() as con:
        row = con.execute("""SELECT u.id,u.username,u.role,u.quota FROM sessions s JOIN users u ON s.user_id=u.id
            WHERE s.digest=? AND s.expires>? AND u.active=1""", (digest(raw),now())).fetchone()
    return dict(row) if row else None

def owns(trip, user_id):
    with connection() as con:
        return con.execute("SELECT 1 FROM trips WHERE id=? AND owner=?", (trip,user_id)).fetchone() is not None

def read_task(task_id):
    with connection() as con:
        row = con.execute("SELECT payload FROM trips WHERE id=?", (task_id,)).fetchone()
    return json.loads(row["payload"]) if row else None

def club_history(owner, limit):
    with connection() as con:
        rows = con.execute("SELECT id,payload,updated FROM trips WHERE owner=? AND status='completed' ORDER BY updated DESC LIMIT ?", (owner,limit)).fetchall()
    return [(r["id"],json.loads(r["payload"]),r["updated"]) for r in rows]

def audit(con, actor, action, target):
    con.execute("INSERT INTO audit(actor,action,target,recorded) VALUES(?,?,?,?)", (actor,action,target,now()))

def day():
    return datetime.now(ZoneInfo("Asia/Shanghai")).date().isoformat()

def take_usage(con, user_id, kind, quota):
    today = day()
    row = con.execute("SELECT count FROM usage WHERE owner=? AND day=? AND kind=?", (user_id,today,kind)).fetchone()
    if (row["count"] if row else 0) >= quota:
        return False
    con.execute("""INSERT INTO usage VALUES(?,?,?,1)
        ON CONFLICT(owner,day,kind) DO UPDATE SET count=count+1""", (user_id,today,kind))
    return True

def save_task(task_id, payload):
    with connection(True) as con:
        con.execute("UPDATE trips SET payload=?,status=?,updated=? WHERE id=?", (json.dumps(payload,ensure_ascii=False),payload["status"],now(),task_id))

def job_owner_active(task_id):
    with connection() as con:
        return con.execute("SELECT 1 FROM trips t JOIN users u ON t.owner=u.id WHERE t.id=? AND u.active=1",(task_id,)).fetchone() is not None

def job_owner_is_admin(task_id):
    """本地个人美团凭据仅供管理员任务使用。"""
    with connection() as con:
        return con.execute("SELECT 1 FROM trips t JOIN users u ON t.owner=u.id WHERE t.id=? AND u.active=1 AND u.role='admin'",(task_id,)).fetchone() is not None

def reserve_task(user, task_id, request_key, payload):
    actor = user["id"]
    req = payload["request_payload"]
    with connection(True) as con:
        row = con.execute("SELECT id,status FROM trips WHERE owner=? AND request_key=?", (actor,request_key)).fetchone()
        if row:
            return ("duplicate",row["id"],row["status"])
        user_row = con.execute("SELECT quota FROM users WHERE id=? AND active=1", (actor,)).fetchone()
        if not user_row:
            return ("inactive",None,None)
        active = con.execute("SELECT id,status FROM trips WHERE owner=? AND status='processing' LIMIT 1", (actor,)).fetchone()
        if active:
            return ("active",active["id"],active["status"])
        if con.execute("SELECT COUNT(*) FROM trips WHERE status='processing'").fetchone()[0] >= PENDING_LIMIT:
            return ("busy",None,None)
        if not take_usage(con,actor,"plan",user_row["quota"]):
            return ("quota",None,None)
        cities = " → ".join(c.get("city","") for c in req.get("cities") or []) or req.get("city","")
        stamp = now()
        con.execute("INSERT INTO trips VALUES(?,?,?,?,?,?,?,?,?,?)",
            (task_id,actor,request_key,cities[:320],req.get("start_date",""),req.get("end_date",""),
             "processing",json.dumps(payload,ensure_ascii=False),stamp,stamp))
        con.execute("INSERT INTO plan_meter_runs(trip_id) VALUES(?)",(task_id,))
        return ("created",task_id,"processing")
