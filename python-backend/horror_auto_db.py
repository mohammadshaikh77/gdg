"""SQLite persistence for Horror Auto Mode."""
import json
import sqlite3
import time
from pathlib import Path

DB_PATH = Path(__file__).parent / "clipforge_auto.db"


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_horror_auto_db() -> None:
    conn = get_conn()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS horror_auto_config (
        id              INTEGER PRIMARY KEY,
        enabled         INTEGER DEFAULT 0,
        schedule_hour   INTEGER DEFAULT 15,
        schedule_minute INTEGER DEFAULT 0,
        days_of_week    TEXT    DEFAULT '["mon","tue","wed","thu","fri","sat","sun"]',
        topics          TEXT    DEFAULT '["The Bunny Man","Slender Man","Haunted Hospital","The Black Eyed Kids","Jeff the Killer","The Rake","Room 1408","The Shadow Man","Skinwalker","The Midnight Man"]',
        topic_mode      TEXT    DEFAULT 'random',
        title_tpl       TEXT    DEFAULT '{topic} - Horror Short #shorts #horror #scary',
        tags            TEXT    DEFAULT '["shorts","horror","scary","creepy","supernatural"]',
        updated_at      INTEGER DEFAULT (strftime('%s','now'))
    );

    CREATE TABLE IF NOT EXISTS horror_auto_runs (
        id          INTEGER PRIMARY KEY,
        run_id      TEXT UNIQUE,
        topic       TEXT,
        status      TEXT DEFAULT 'running',
        youtube_url TEXT DEFAULT '',
        yt_video_id TEXT DEFAULT '',
        video_path  TEXT DEFAULT '',
        error_msg   TEXT DEFAULT '',
        started_at  INTEGER DEFAULT (strftime('%s','now')),
        finished_at INTEGER
    );
    """)
    conn.commit()
    if not conn.execute("SELECT id FROM horror_auto_config LIMIT 1").fetchone():
        conn.execute("INSERT INTO horror_auto_config DEFAULT VALUES")
        conn.commit()
    conn.close()


# ── Config ─────────────────────────────────────────────────────────────────────

def get_horror_auto_config() -> dict:
    conn = get_conn()
    row = conn.execute("SELECT * FROM horror_auto_config ORDER BY id LIMIT 1").fetchone()
    conn.close()
    if not row:
        return {}
    return {
        "id":             row["id"],
        "enabled":        bool(row["enabled"]),
        "schedule_hour":  row["schedule_hour"],
        "schedule_minute": row["schedule_minute"],
        "days_of_week":   json.loads(row["days_of_week"] or '["mon","tue","wed","thu","fri","sat","sun"]'),
        "topics":         json.loads(row["topics"] or "[]"),
        "topic_mode":     row["topic_mode"],
        "title_tpl":      row["title_tpl"],
        "tags":           json.loads(row["tags"] or '["shorts","horror"]'),
        "updated_at":     row["updated_at"],
    }


def save_horror_auto_config(data: dict) -> None:
    conn = get_conn()
    conn.execute("""
        UPDATE horror_auto_config SET
            enabled         = ?,
            schedule_hour   = ?,
            schedule_minute = ?,
            days_of_week    = ?,
            topics          = ?,
            topic_mode      = ?,
            title_tpl       = ?,
            tags            = ?,
            updated_at      = ?
        WHERE id = (SELECT id FROM horror_auto_config ORDER BY id LIMIT 1)
    """, (
        1 if data.get("enabled") else 0,
        int(data.get("schedule_hour", 15)),
        int(data.get("schedule_minute", 0)),
        json.dumps(data.get("days_of_week", ["mon","tue","wed","thu","fri","sat","sun"])),
        json.dumps(data.get("topics", [])),
        data.get("topic_mode", "random"),
        data.get("title_tpl", "{topic} - Horror Short #shorts #horror #scary"),
        json.dumps(data.get("tags", ["shorts", "horror"])),
        int(time.time()),
    ))
    conn.commit()
    conn.close()


# ── Run history ────────────────────────────────────────────────────────────────

def insert_horror_run(run_id: str, topic: str) -> None:
    conn = get_conn()
    conn.execute(
        "INSERT OR IGNORE INTO horror_auto_runs (run_id, topic, status) VALUES (?,?,?)",
        (run_id, topic, "running"),
    )
    conn.commit()
    conn.close()


def update_horror_run(run_id: str, status: str, youtube_url: str = "",
                      yt_video_id: str = "", video_path: str = "", error_msg: str = "") -> None:
    conn = get_conn()
    conn.execute("""
        UPDATE horror_auto_runs SET
            status      = ?,
            youtube_url = ?,
            yt_video_id = ?,
            video_path  = ?,
            error_msg   = ?,
            finished_at = ?
        WHERE run_id = ?
    """, (status, youtube_url, yt_video_id, video_path, error_msg[:500], int(time.time()), run_id))
    conn.commit()
    conn.close()


def get_horror_auto_history(limit: int = 20) -> list:
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM horror_auto_runs ORDER BY started_at DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


init_horror_auto_db()
