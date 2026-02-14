from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from app.config import settings


def _connect() -> sqlite3.Connection:
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS wine_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                wine_name TEXT NOT NULL,
                image_filename TEXT NOT NULL,
                rating REAL NOT NULL,
                drink_date TEXT NOT NULL,
                situation TEXT,
                acidity TEXT,
                body TEXT,
                tannin TEXT,
                sweetness TEXT,
                aromas TEXT,
                notes TEXT
            )
            """
        )
        conn.commit()


def save_entry(entry: dict) -> None:
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO wine_entries (
                created_at, wine_name, image_filename, rating, drink_date, situation,
                acidity, body, tannin, sweetness, aromas, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                datetime.now(timezone.utc).isoformat(),
                entry["wine_name"],
                entry["image_filename"],
                entry["rating"],
                entry["date"],
                entry.get("situation", ""),
                entry.get("acidity", ""),
                entry.get("body", ""),
                entry.get("tannin", ""),
                entry.get("sweetness", ""),
                ", ".join(entry.get("aromas", [])),
                entry.get("notes", ""),
            ),
        )
        conn.commit()


def get_recent_entries(limit: int = 20) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, created_at, wine_name, image_filename, rating, drink_date, situation,
                   acidity, body, tannin, sweetness, aromas, notes
            FROM wine_entries
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    return [dict(row) for row in rows]
