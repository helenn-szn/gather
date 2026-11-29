"""Gather's memory: one SQLite file on the Sprite's persistent disk.

Tables
  hosts      people who signed up on the public page (the Sprite owner is host 0)
  event      the gatherings; any number can be live at once
  guests     who's invited, how to reach them, and what they told us
  messages   every message in and out, per guest
  activity   the feed shown on the host dashboard
  flags      things that need the host's attention
  seen       external message ids already handled (email ids, Telegram updates)
  kv         small settings, e.g. the Telegram update offset
"""
import json
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager

from .config import ROOT

DB_FILE = ROOT / "gather.db"
_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS event (
    id INTEGER PRIMARY KEY,
    data TEXT NOT NULL,              -- JSON: name, date, time, location, details...
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS guests (
    id INTEGER PRIMARY KEY,
    event_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    email TEXT,
    telegram_chat_id TEXT,
    invite_code TEXT UNIQUE NOT NULL,
    preferred_channel TEXT NOT NULL DEFAULT 'email',
    status TEXT NOT NULL DEFAULT 'new',   -- new, invited, attending, declined, maybe
    party_size INTEGER NOT NULL DEFAULT 1,
    dietary TEXT NOT NULL DEFAULT '[]',
    bringing TEXT,
    notes TEXT,
    invited_at REAL,
    last_inbound_at REAL,
    last_outbound_at REAL,
    followups_sent INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    guest_id INTEGER,
    channel TEXT NOT NULL,
    direction TEXT NOT NULL,        -- in / out
    text TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS activity (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,             -- invite, reply, answer, followup, ignored, blocked, flag, info
    text TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS flags (
    id INTEGER PRIMARY KEY,
    guest_id INTEGER,
    kind TEXT NOT NULL,             -- suspicious, question, no_reply, blocked, unknown_sender
    text TEXT NOT NULL,
    resolved INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS seen (
    channel TEXT NOT NULL,
    external_id TEXT NOT NULL,
    PRIMARY KEY (channel, external_id)
);
CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS hosts (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    token_hash TEXT UNIQUE NOT NULL,  -- sha256 of their private dashboard key
    ip TEXT,
    created_at REAL NOT NULL
);
"""


@contextmanager
def db():
    with _lock:
        conn = sqlite3.connect(DB_FILE)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()


GUEST_COLUMNS = {  # added after the first release; created if missing
    "telegram_user_id": "TEXT",
    "group_link": "TEXT",
    "group_link_sent": "INTEGER NOT NULL DEFAULT 0",
    "group_joined": "INTEGER NOT NULL DEFAULT 0",
    "bring_category": "TEXT",
    "wishlist": "TEXT",
    "likes": "TEXT",          # JSON list: foods they'd love (not restrictions)
}


_ctx = threading.local()


@contextmanager
def for_event(event_id):
    """Activity and flags written inside this block belong to that event,
    so each host only sees their own."""
    old = getattr(_ctx, "event_id", None)
    _ctx.event_id = event_id
    try:
        yield
    finally:
        _ctx.event_id = old


def _ctx_event():
    return getattr(_ctx, "event_id", None)


def init() -> None:
    with db() as c:
        c.executescript(SCHEMA)
        have = {r[1] for r in c.execute("PRAGMA table_info(guests)").fetchall()}
        for col, decl in GUEST_COLUMNS.items():
            if col not in have:
                c.execute(f"ALTER TABLE guests ADD COLUMN {col} {decl}")
        for table in ("activity", "flags"):
            cols = {r[1] for r in c.execute(f"PRAGMA table_info({table})").fetchall()}
            if "event_id" not in cols:
                c.execute(f"ALTER TABLE {table} ADD COLUMN event_id INTEGER")
        migrated = c.execute("SELECT value FROM kv WHERE key='multi_live'").fetchone()
    if not migrated:
        _migrate_multi_live()
    if not get_kv("diet_split_v1"):
        _migrate_diet_split()


def _migrate_multi_live() -> None:
    """Older versions had one active event. Keep only that one live; pause the
    rest, so Gus doesn't suddenly start chasing guests of old events."""
    active = get_kv("active_event")
    for ev in list_events():
        if ev.get("status") == "live" and str(ev["id"]) != str(active or ""):
            update_event(ev["id"], status="paused")
    set_kv("multi_live", "1")


def _migrate_diet_split() -> None:
    """Older versions sometimes recorded liked foods ("chicken", "chips") as dietary
    needs. Move anything that isn't a restriction into the guest's food wishes."""
    from . import diet
    with db() as c:
        rows = c.execute("SELECT id, dietary, likes FROM guests").fetchall()
    for r in rows:
        items = json.loads(r["dietary"] or "[]")
        needs, wishes = diet.split(items)
        if wishes:
            likes = json.loads(r["likes"] or "[]")
            update_guest(r["id"], dietary=needs, likes=likes + [w for w in wishes if w not in likes])
    set_kv("diet_split_v1", "1")


# ---------- hosts ----------
def _hash(token: str) -> str:
    import hashlib
    return hashlib.sha256(token.encode()).hexdigest()


def create_host(name: str, ip: str = "") -> tuple[int, str]:
    token = "g-" + secrets.token_urlsafe(18)
    with db() as c:
        cur = c.execute("INSERT INTO hosts (name, token_hash, ip, created_at) VALUES (?, ?, ?, ?)",
                        (name, _hash(token), ip, time.time()))
        return cur.lastrowid, token


def host_by_token(token: str) -> dict | None:
    if not token or not token.startswith("g-"):
        return None
    with db() as c:
        row = c.execute("SELECT id, name, created_at FROM hosts WHERE token_hash=?",
                        (_hash(token),)).fetchone()
    return dict(row) if row else None


def host_by_id(host_id: int) -> dict | None:
    with db() as c:
        row = c.execute("SELECT id, name, ip, created_at FROM hosts WHERE id=?", (host_id,)).fetchone()
    return dict(row) if row else None


def list_hosts() -> list[dict]:
    with db() as c:
        return [dict(r) for r in c.execute("SELECT id, name, ip, created_at FROM hosts ORDER BY id").fetchall()]


def signups_since(seconds: float, ip: str | None = None) -> int:
    with db() as c:
        if ip is None:
            return c.execute("SELECT COUNT(*) FROM hosts WHERE created_at>?",
                             (time.time() - seconds,)).fetchone()[0]
        return c.execute("SELECT COUNT(*) FROM hosts WHERE created_at>? AND ip=?",
                         (time.time() - seconds, ip)).fetchone()[0]


# ---------- event ----------
def create_event(data: dict) -> int:
    with db() as c:
        cur = c.execute("INSERT INTO event (data, created_at) VALUES (?, ?)",
                        (json.dumps(data), time.time()))
        return cur.lastrowid


def _event(row) -> dict | None:
    if not row:
        return None
    return {"id": row["id"], **json.loads(row["data"]), "created_at": row["created_at"]}


def event_by_id(event_id: int) -> dict | None:
    with db() as c:
        return _event(c.execute("SELECT * FROM event WHERE id=?", (event_id,)).fetchone())


def list_events(owner: int | None = None) -> list[dict]:
    """All events, or only one host's (owner 0 is the Sprite's owner)."""
    with db() as c:
        rows = c.execute("SELECT * FROM event ORDER BY id DESC").fetchall()
    evs = [_event(r) for r in rows]
    return evs if owner is None else [e for e in evs if owner_of(e) == owner]


def owner_of(event: dict) -> int:
    return int(event.get("owner") or 0)


def live_events() -> list[dict]:
    """Every event Uncle Gus is looking after right now (launched, not finished)."""
    import datetime as dt
    out = []
    for e in list_events():
        if e.get("status") != "live":
            continue
        iso = e.get("date_iso") or ""
        try:
            if iso and dt.date.fromisoformat(iso) < dt.date.today() - dt.timedelta(days=2):
                continue  # a couple of days after the event, Gus stops (thank-yous and photos still fine)
        except ValueError:
            pass
        out.append(e)
    return out


def guest_anywhere(code: str) -> dict | None:
    """A guest by invite code, whatever the event (codes are unique)."""
    with db() as c:
        return _guest(c.execute("SELECT * FROM guests WHERE invite_code=?", (code.strip(),)).fetchone())


def current_event() -> dict | None:
    """The event Uncle Gus is working on: the one the host launched last
    (or, for older databases, the newest event)."""
    active = get_kv("active_event")
    if active:
        ev = event_by_id(int(active))
        if ev:
            return ev
    with db() as c:
        return _event(c.execute("SELECT * FROM event ORDER BY id DESC LIMIT 1").fetchone())


def set_active_event(event_id: int) -> None:
    set_kv("active_event", str(event_id))


def update_event(event_id: int, **fields) -> None:
    with db() as c:
        row = c.execute("SELECT data FROM event WHERE id=?", (event_id,)).fetchone()
        data = {**json.loads(row["data"]), **fields}
        c.execute("UPDATE event SET data=? WHERE id=?", (json.dumps(data), event_id))


def guest_by_telegram_user(event_id: int, user_id: str) -> dict | None:
    with db() as c:
        return _guest(c.execute(
            "SELECT * FROM guests WHERE event_id=? AND (telegram_user_id=? OR telegram_chat_id=?)",
            (event_id, str(user_id), str(user_id))).fetchone())


# ---------- guests ----------
def _guest(row) -> dict | None:
    if not row:
        return None
    g = dict(row)
    g["dietary"] = json.loads(g["dietary"] or "[]")
    g["likes"] = json.loads(g.get("likes") or "[]")
    return g


def add_guest(event_id: int, name: str, email: str | None = None) -> int:
    code = secrets.token_urlsafe(6).replace("-", "x").replace("_", "y")
    with db() as c:
        cur = c.execute(
            "INSERT INTO guests (event_id, name, email, invite_code) VALUES (?, ?, ?, ?)",
            (event_id, name, (email or "").strip().lower() or None, code))
        return cur.lastrowid


def remove_guest(guest_id: int) -> None:
    with db() as c:
        c.execute("DELETE FROM guests WHERE id=?", (guest_id,))


def guests(event_id: int) -> list[dict]:
    with db() as c:
        rows = c.execute("SELECT * FROM guests WHERE event_id=? ORDER BY id",
                         (event_id,)).fetchall()
    return [_guest(r) for r in rows]


def guest_by_id(guest_id: int) -> dict | None:
    with db() as c:
        return _guest(c.execute("SELECT * FROM guests WHERE id=?", (guest_id,)).fetchone())


def guest_by_email(event_id: int, email: str) -> dict | None:
    with db() as c:
        return _guest(c.execute(
            "SELECT * FROM guests WHERE event_id=? AND email=?",
            (event_id, email.strip().lower())).fetchone())


def guest_by_telegram(event_id: int, chat_id: str) -> dict | None:
    with db() as c:
        return _guest(c.execute(
            "SELECT * FROM guests WHERE event_id=? AND telegram_chat_id=?",
            (event_id, str(chat_id))).fetchone())


def guest_by_code(event_id: int, code: str) -> dict | None:
    with db() as c:
        return _guest(c.execute(
            "SELECT * FROM guests WHERE event_id=? AND invite_code=?",
            (event_id, code.strip())).fetchone())


def update_guest(guest_id: int, **fields) -> None:
    if not fields:
        return
    if "dietary" in fields:
        fields["dietary"] = json.dumps(fields["dietary"])
    if "likes" in fields:
        fields["likes"] = json.dumps(fields["likes"])
    cols = ", ".join(f"{k}=?" for k in fields)
    with db() as c:
        c.execute(f"UPDATE guests SET {cols} WHERE id=?", (*fields.values(), guest_id))


# ---------- messages, activity, flags ----------
def log_message(guest_id, channel: str, direction: str, text: str) -> None:
    with db() as c:
        c.execute("INSERT INTO messages (guest_id, channel, direction, text, created_at) "
                  "VALUES (?, ?, ?, ?, ?)", (guest_id, channel, direction, text, time.time()))


def recent_outbound_count(guest_id: int, seconds: int) -> int:
    with db() as c:
        return c.execute(
            "SELECT COUNT(*) FROM messages WHERE guest_id=? AND direction='out' AND created_at>?",
            (guest_id, time.time() - seconds)).fetchone()[0]


def recent_group_outbound(seconds: int, event_id=None) -> int:
    """Group messages sent lately (for one event's group, when event_id is given)."""
    channel = "group" if event_id is None else f"group:{event_id}"
    with db() as c:
        return c.execute(
            "SELECT COUNT(*) FROM messages WHERE (channel=? OR (? = 'group' AND channel LIKE 'group:%')) "
            "AND direction='out' AND created_at>?",
            (channel, channel, time.time() - seconds)).fetchone()[0]


def conversation(guest_id: int, limit: int = 8) -> list[dict]:
    with db() as c:
        rows = c.execute("SELECT direction, text FROM messages WHERE guest_id=? "
                         "ORDER BY id DESC LIMIT ?", (guest_id, limit)).fetchall()
    return [dict(r) for r in reversed(rows)]


def activity(kind: str, text: str) -> None:
    print(f"[{kind}] {text}", flush=True)
    with db() as c:
        c.execute("INSERT INTO activity (kind, text, created_at, event_id) VALUES (?, ?, ?, ?)",
                  (kind, text, time.time(), _ctx_event()))


def flag(kind: str, text: str, guest_id: int | None = None) -> None:
    """Raise something for the host. Identical open flags aren't repeated."""
    with db() as c:
        if c.execute("SELECT 1 FROM flags WHERE resolved=0 AND kind=? AND text=? AND event_id IS ?",
                     (kind, text, _ctx_event())).fetchone():
            return
        c.execute("INSERT INTO flags (guest_id, kind, text, created_at, event_id) VALUES (?, ?, ?, ?, ?)",
                  (guest_id, kind, text, time.time(), _ctx_event()))
    activity("flag", text)


def _scope(event_ids, include_unscoped: bool, col: str = "event_id") -> tuple[str, list]:
    """SQL for "rows of these events" (plus rows with no event, for the Sprite owner)."""
    if event_ids is None:
        return "1=1", []
    ids = [int(i) for i in event_ids]
    parts = [f"{col} IN ({','.join('?' * len(ids))})"] if ids else []
    if include_unscoped:
        parts.append(f"{col} IS NULL")
    return ("(" + " OR ".join(parts) + ")") if parts else "0=1", ids


def recent_activity(limit: int = 40, event_ids=None, include_unscoped: bool = True) -> list[dict]:
    where, args = _scope(event_ids, include_unscoped)
    with db() as c:
        rows = c.execute(f"SELECT kind, text, created_at FROM activity WHERE {where} "
                         "ORDER BY id DESC LIMIT ?", (*args, limit)).fetchall()
    return [dict(r) for r in rows]


def open_flags(event_ids=None, include_unscoped: bool = True) -> list[dict]:
    where, args = _scope(event_ids, include_unscoped, "f.event_id")
    with db() as c:
        rows = c.execute("SELECT f.id, f.kind, f.text, f.created_at, g.name AS guest "
                         "FROM flags f LEFT JOIN guests g ON g.id=f.guest_id "
                         f"WHERE f.resolved=0 AND {where} ORDER BY f.id DESC", args).fetchall()
    return [dict(r) for r in rows]


def flag_event(flag_id: int):
    with db() as c:
        row = c.execute("SELECT event_id FROM flags WHERE id=?", (flag_id,)).fetchone()
    return row[0] if row else None


def resolve_flag(flag_id: int) -> None:
    with db() as c:
        c.execute("UPDATE flags SET resolved=1 WHERE id=?", (flag_id,))


# ---------- seen ids and small settings ----------
def seen_ids(channel: str) -> set[str]:
    with db() as c:
        rows = c.execute("SELECT external_id FROM seen WHERE channel=?", (channel,)).fetchall()
    return {r[0] for r in rows}


def mark_seen(channel: str, external_id: str) -> None:
    with db() as c:
        c.execute("INSERT OR IGNORE INTO seen VALUES (?, ?)", (channel, external_id))


def get_kv(key: str, default: str | None = None) -> str | None:
    with db() as c:
        row = c.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
    return row[0] if row else default


def set_kv(key: str, value: str) -> None:
    with db() as c:
        c.execute("INSERT INTO kv VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                  (key, value))
