"""Data store: SQLite for events, swipes, requests, chat and confirmations.

Businesses are read from data/businesses.json. The database path can be
overridden with the COLLABMATCH_DB environment variable (the tests use this).
"""

import json
import os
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
    event_id INTEGER, business_id INTEGER, sender TEXT, body TEXT,
    sent_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS custom_businesses (
    id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT
);
CREATE TABLE IF NOT EXISTS confirmed (
    event_id INTEGER, business_id INTEGER,
    PRIMARY KEY (event_id, business_id)
);
"""

# Events from other (fictional) clubs, so businesses have something to browse
DEMO_EVENTS = [
    dict(organizer="Jordan Lee", club="Student Government Association", name="Spring Fling Formal",
         date="April 16, 2027", attendance=300, needs=["decorations", "music", "photography"],
         perks="Logo on every ticket and a thank-you from the stage",
         description="The biggest dance of the year, with a DJ, photo booth and a dessert table."),
    dict(organizer="Sam Rivera", club="Coding Club", name="Hack the Harbor",
         date="February 6, 2027", attendance=120, needs=["food & drinks", "prizes", "merch"],
         perks="Your logo on the event T-shirt and a sponsor table",
         description="A 24-hour hackathon where students build apps for local nonprofits."),
    dict(organizer="Alex Chen", club="Running Club", name="Charity 5K Fun Run",
         date="March 13, 2027", attendance=250, needs=["prizes", "food & drinks", "banners"],
         perks="Banner at the finish line and a shout-out on our Instagram",
         description="A campus 5K raising money for the local food bank."),
    dict(organizer="Riley Brooks", club="Poetry Society", name="Open Mic Night",
         date="December 4, 2026", attendance=80, needs=["venue", "food & drinks", "music"],
         perks="Mention in our newsletter and a sponsor spotlight between sets",
         description="An evening of poetry, music and comedy from student performers."),
]


def connect(path: Path | None = None) -> sqlite3.Connection:
    path = path or Path(os.getenv("COLLABMATCH_DB", DB_PATH))
    con = sqlite3.connect(path, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    if con.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0:
        for e in DEMO_EVENTS:
            add_event(con, **e)
    return con


CUSTOM_ID_START = 1000  # businesses added in the app get ids 1001, 1002, ...


def load_businesses() -> list[dict]:
    return json.loads(SEED_PATH.read_text(encoding="utf-8"))


def add_business(con, **b) -> int:
    cur = con.execute("INSERT INTO custom_businesses (data) VALUES (?)", (json.dumps(b),))
    con.commit()
    return CUSTOM_ID_START + cur.lastrowid


def custom_businesses(con) -> list[dict]:
    rows = con.execute("SELECT id, data FROM custom_businesses ORDER BY id")
    return [{**json.loads(r["data"]), "id": CUSTOM_ID_START + r["id"]} for r in rows]


def _event(row) -> dict | None:
    if row is None:
        return None
    e = dict(row)
    e["needs"] = json.loads(e["needs"])
    return e


# ---- events ----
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


def events_for(con, organizer: str, club: str) -> list[dict]:
    rows = con.execute(
        "SELECT * FROM events WHERE organizer = ? AND club = ? ORDER BY id", (organizer, club)
    )
    return [_event(r) for r in rows]


def get_event(con, event_id: int) -> dict | None:
    return _event(con.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone())


# ---- swipes ----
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


# ---- requests (the student's pitch) ----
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


def request_count(con, event_id: int) -> int:
    return con.execute("SELECT COUNT(*) FROM requests WHERE event_id = ?", (event_id,)).fetchone()[0]


# ---- matches, chat, confirmations ----
def matches(con) -> list[tuple[int, int]]:
    rows = con.execute(
        "SELECT s.event_id, s.business_id FROM swipes s JOIN swipes b"
        " ON s.event_id = b.event_id AND s.business_id = b.business_id"
        " WHERE s.side = 'student' AND b.side = 'business' AND s.liked = 1 AND b.liked = 1"
    )
    return [(r["event_id"], r["business_id"]) for r in rows]


def is_match(con, event_id: int, business_id: int) -> bool:
    return liked(con, event_id, business_id, "student") and liked(con, event_id, business_id, "business")


def add_message(con, event_id: int, business_id: int, sender: str, body: str) -> None:
    con.execute(
        "INSERT INTO messages (event_id, business_id, sender, body) VALUES (?, ?, ?, ?)",
        (event_id, business_id, sender, body),
    )
    con.commit()


def get_messages(con, event_id: int, business_id: int) -> list[dict]:
    rows = con.execute(
        "SELECT sender, body, sent_at FROM messages WHERE event_id = ? AND business_id = ? ORDER BY id",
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
