"""SQLite persistence for ClipForge automation."""
import sqlite3
import time
from pathlib import Path

DB_PATH = Path(__file__).parent / "clipforge_auto.db"


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db() -> None:
    conn = get_conn()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS oauth_tokens (
        id            INTEGER PRIMARY KEY,
        access_token  TEXT,
        refresh_token TEXT,
        expires_at    INTEGER,
        channel_name  TEXT DEFAULT '',
        channel_id    TEXT DEFAULT ''
    );

    CREATE TABLE IF NOT EXISTS automation_config (
        id              INTEGER PRIMARY KEY,
        source_channels TEXT  DEFAULT '[]',
        schedule_hour   INTEGER DEFAULT 15,
        schedule_minute INTEGER DEFAULT 0,
        days_of_week    TEXT  DEFAULT '["mon","tue","wed","thu","fri","sat","sun"]',
        max_per_run     INTEGER DEFAULT 2,
        enabled         INTEGER DEFAULT 0,
        short_title_tpl TEXT  DEFAULT '{title} #shorts #viral',
        tags            TEXT  DEFAULT '["shorts","viral","fyp","trending"]',
        updated_at      INTEGER DEFAULT (strftime('%s','now'))
    );

    CREATE TABLE IF NOT EXISTS processed_videos (
        id            INTEGER PRIMARY KEY,
        video_id      TEXT UNIQUE,
        video_url     TEXT,
        channel_url   TEXT,
        channel_name  TEXT,
        video_title   TEXT,
        short_path    TEXT,
        youtube_url   TEXT,
        yt_video_id   TEXT,
        status        TEXT DEFAULT 'pending',
        error_msg     TEXT DEFAULT '',
        created_at    INTEGER DEFAULT (strftime('%s','now')),
        uploaded_at   INTEGER
    );

    CREATE TABLE IF NOT EXISTS run_log (
        id          INTEGER PRIMARY KEY,
        started_at  INTEGER DEFAULT (strftime('%s','now')),
        finished_at INTEGER,
        videos_found INTEGER DEFAULT 0,
        clips_made   INTEGER DEFAULT 0,
        uploads_ok   INTEGER DEFAULT 0,
        uploads_fail INTEGER DEFAULT 0,
        notes        TEXT DEFAULT ''
    );
    """)
    conn.commit()
    # Ensure at least one config row exists
    if not conn.execute("SELECT id FROM automation_config LIMIT 1").fetchone():
        conn.execute("INSERT INTO automation_config DEFAULT VALUES")
        conn.commit()
    conn.close()


# ── Config helpers ─────────────────────────────────────────────────────────────

def get_config() -> dict:
    conn = get_conn()
    row = conn.execute("SELECT * FROM automation_config ORDER BY id LIMIT 1").fetchone()
    conn.close()
    if not row:
        return {}
    import json
    return {
        "id": row["id"],
        "source_channels": json.loads(row["source_channels"] or "[]"),
        "schedule_hour": row["schedule_hour"],
        "schedule_minute": row["schedule_minute"],
        "days_of_week": json.loads(row["days_of_week"] or '["mon","tue","wed","thu","fri","sat","sun"]'),
        "max_per_run": row["max_per_run"],
        "enabled": bool(row["enabled"]),
        "short_title_tpl": row["short_title_tpl"],
        "tags": json.loads(row["tags"] or '["shorts","viral"]'),
        "updated_at": row["updated_at"],
    }


def save_config(data: dict) -> None:
    import json
    conn = get_conn()
    conn.execute("""
        UPDATE automation_config SET
            source_channels = ?,
            schedule_hour   = ?,
            schedule_minute = ?,
            days_of_week    = ?,
            max_per_run     = ?,
            enabled         = ?,
            short_title_tpl = ?,
            tags            = ?,
            updated_at      = ?
        WHERE id = (SELECT id FROM automation_config ORDER BY id LIMIT 1)
    """, (
        json.dumps(data.get("source_channels", [])),
        int(data.get("schedule_hour", 15)),
        int(data.get("schedule_minute", 0)),
        json.dumps(data.get("days_of_week", ["mon","tue","wed","thu","fri","sat","sun"])),
        int(data.get("max_per_run", 2)),
        1 if data.get("enabled") else 0,
        data.get("short_title_tpl", "{title} #shorts #viral"),
        json.dumps(data.get("tags", ["shorts", "viral"])),
        int(time.time()),
    ))
    conn.commit()
    conn.close()


# ── OAuth helpers ──────────────────────────────────────────────────────────────

def save_tokens(access_token: str, refresh_token: str, expires_in: int,
                channel_name: str = "", channel_id: str = "") -> None:
    conn = get_conn()
    conn.execute("DELETE FROM oauth_tokens")
    conn.execute(
        "INSERT INTO oauth_tokens (access_token, refresh_token, expires_at, channel_name, channel_id) VALUES (?,?,?,?,?)",
        (access_token, refresh_token, int(time.time()) + expires_in - 60, channel_name, channel_id),
    )
    conn.commit()
    conn.close()


def get_tokens() -> dict | None:
    conn = get_conn()
    row = conn.execute("SELECT * FROM oauth_tokens ORDER BY id DESC LIMIT 1").fetchone()
    conn.close()
    if not row:
        return None
    return dict(row)


def update_access_token(access_token: str, expires_in: int) -> None:
    conn = get_conn()
    conn.execute(
        "UPDATE oauth_tokens SET access_token=?, expires_at=?",
        (access_token, int(time.time()) + expires_in - 60),
    )
    conn.commit()
    conn.close()


def clear_tokens() -> None:
    conn = get_conn()
    conn.execute("DELETE FROM oauth_tokens")
    conn.commit()
    conn.close()


# ── Processed video helpers ────────────────────────────────────────────────────

def is_processed(video_id: str) -> bool:
    conn = get_conn()
    row = conn.execute("SELECT id FROM processed_videos WHERE video_id=?", (video_id,)).fetchone()
    conn.close()
    return row is not None


def insert_video(video_id: str, video_url: str, channel_url: str,
                 channel_name: str, video_title: str) -> None:
    conn = get_conn()
    conn.execute(
        "INSERT OR IGNORE INTO processed_videos "
        "(video_id, video_url, channel_url, channel_name, video_title, status) VALUES (?,?,?,?,?,?)",
        (video_id, video_url, channel_url, channel_name, video_title, "processing"),
    )
    conn.commit()
    conn.close()


def mark_uploaded(video_id: str, short_path: str, youtube_url: str, yt_video_id: str = "") -> None:
    conn = get_conn()
    conn.execute(
        "UPDATE processed_videos SET status='uploaded', short_path=?, youtube_url=?, yt_video_id=?, uploaded_at=? WHERE video_id=?",
        (short_path, youtube_url, yt_video_id, int(time.time()), video_id),
    )
    conn.commit()
    conn.close()


def mark_failed(video_id: str, error_msg: str = "") -> None:
    conn = get_conn()
    conn.execute(
        "UPDATE processed_videos SET status='failed', error_msg=? WHERE video_id=?",
        (error_msg[:500], video_id),
    )
    conn.commit()
    conn.close()


def get_history(limit: int = 20) -> list:
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM processed_videos ORDER BY created_at DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# Initialise on import
init_db()
