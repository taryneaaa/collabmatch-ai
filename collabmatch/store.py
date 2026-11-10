"""Data store: SQLite for events, swipes, requests and chat messages.

Businesses are seeded from data/businesses.json.
"""

import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "collabmatch.db"
SEED_PATH = ROOT / "data" / "businesses.json"

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    organizer TEXT, club TEXT, name TEXT, date TEXT,
    attendance INTEGER, needs TEXT, perks TEXT, description TEXT
);
CREATE TABLE IF NOT EXISTS swipes (
    event_id INTEGER, business_id INTEGER,
    side TEXT CHECK (side IN ('student', 'business')),
    liked INTEGER,
    PRIMARY KEY (event_id, business_id, side)
);
CREATE TABLE IF NOT EXISTS requests (
    event_id INTEGER, business_id INTEGER, message TEXT, source TEXT,
    PRIMARY KEY (event_id, business_id)
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id INTEGER, business_id INTEGER, sender TEXT, body TEXT
);
CREATE TABLE IF NOT EXISTS confirmed (
    event_id INTEGER, business_id INTEGER,
    PRIMARY KEY (event_id, business_id)
);
"""


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    con = sqlite3.connect(path, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def load_businesses() -> list[dict]:
    return json.loads(SEED_PATH.read_text())


def _event(row) -> dict:
    e = dict(row)
    e["needs"] = json.loads(e["needs"])
    return e


def add_event(con, **e) -> int:
    cur = con.execute(
        "INSERT INTO events (organizer, club, name, date, attendance, needs, perks, description)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (e["organizer"], e["club"], e["name"], e["date"], e["attendance"],
         json.dumps(e["needs"]), e["perks"], e["description"]),
    )
    con.commit()
    return cur.lastrowid


def events(con) -> list[dict]:
    return [_event(r) for r in con.execute("SELECT * FROM events ORDER BY id")]


def get_event(con, event_id: int) -> dict:
    return _event(con.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone())


def swipe(con, event_id: int, business_id: int, side: str, liked: bool) -> None:
    con.execute(
        "INSERT OR REPLACE INTO swipes VALUES (?, ?, ?, ?)",
        (event_id, business_id, side, int(liked)),
    )
    con.commit()


def swiped_ids(con, event_id: int, side: str) -> set[int]:
    rows = con.execute(
        "SELECT business_id FROM swipes WHERE event_id = ? AND side = ?", (event_id, side)
    )
    return {r["business_id"] for r in rows}


def business_swiped_events(con, business_id: int) -> set[int]:
    rows = con.execute(
        "SELECT event_id FROM swipes WHERE business_id = ? AND side = 'business'", (business_id,)
    )
    return {r["event_id"] for r in rows}


def liked(con, event_id: int, business_id: int, side: str) -> bool:
    row = con.execute(
        "SELECT liked FROM swipes WHERE event_id = ? AND business_id = ? AND side = ?",
        (event_id, business_id, side),
    ).fetchone()
    return bool(row and row["liked"])


def save_request(con, event_id: int, business_id: int, message: str, source: str) -> None:
    con.execute(
        "INSERT OR REPLACE INTO requests VALUES (?, ?, ?, ?)",
        (event_id, business_id, message, source),
    )
    con.commit()


def get_request(con, event_id: int, business_id: int):
    return con.execute(
        "SELECT * FROM requests WHERE event_id = ? AND business_id = ?", (event_id, business_id)
    ).fetchone()


def matches(con) -> list[tuple[int, int]]:
    rows = con.execute(
        "SELECT s.event_id, s.business_id FROM swipes s JOIN swipes b"
        " ON s.event_id = b.event_id AND s.business_id = b.business_id"
        " WHERE s.side = 'student' AND b.side = 'business' AND s.liked = 1 AND b.liked = 1"
    )
    return [(r["event_id"], r["business_id"]) for r in rows]


def add_message(con, event_id: int, business_id: int, sender: str, body: str) -> None:
    con.execute(
        "INSERT INTO messages (event_id, business_id, sender, body) VALUES (?, ?, ?, ?)",
        (event_id, business_id, sender, body),
    )
    con.commit()


def get_messages(con, event_id: int, business_id: int) -> list[dict]:
    rows = con.execute(
        "SELECT sender, body FROM messages WHERE event_id = ? AND business_id = ? ORDER BY id",
        (event_id, business_id),
    )
    return [dict(r) for r in rows]


def confirm(con, event_id: int, business_id: int) -> None:
    con.execute("INSERT OR IGNORE INTO confirmed VALUES (?, ?)", (event_id, business_id))
    con.commit()


def is_confirmed(con, event_id: int, business_id: int) -> bool:
    return con.execute(
        "SELECT 1 FROM confirmed WHERE event_id = ? AND business_id = ?", (event_id, business_id)
    ).fetchone() is not None
