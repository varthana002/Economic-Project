"""SQLite helper: observations (country, indicator, year, value) + country list."""
import sqlite3
import time
from pathlib import Path

DB_PATH = Path(__file__).parent / "economy.db"


def connect():
    db = sqlite3.connect(DB_PATH, timeout=30)
    db.row_factory = sqlite3.Row
    return db


def init_db():
    with connect() as db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS observations (
                   country   TEXT NOT NULL,
                   indicator TEXT NOT NULL,
                   year      INTEGER NOT NULL,
                   value     REAL NOT NULL,
                   PRIMARY KEY (country, indicator, year))"""
        )
        db.execute(
            """CREATE TABLE IF NOT EXISTS countries (
                   code   TEXT PRIMARY KEY,
                   name   TEXT NOT NULL,
                   region TEXT)"""
        )
        db.execute(
            """CREATE TABLE IF NOT EXISTS meta (
                   key   TEXT PRIMARY KEY,
                   value TEXT NOT NULL)"""
        )


def mark_refreshed():
    """Record the timestamp of the latest successful data refresh."""
    with connect() as db:
        db.execute(
            "INSERT OR REPLACE INTO meta VALUES ('last_refresh', ?)",
            (str(time.time()),),
        )


def is_stale(max_age_hours=24):
    """True if data has never been refreshed with a timestamp or is older than max_age_hours."""
    with connect() as db:
        row = db.execute("SELECT value FROM meta WHERE key = 'last_refresh'").fetchone()
    if not row:
        return True
    try:
        return (time.time() - float(row["value"])) > max_age_hours * 3600
    except ValueError:
        return True


def needs_refresh():
    """True when the database has no countries or no data yet."""
    with connect() as db:
        n_countries = db.execute("SELECT COUNT(*) FROM countries").fetchone()[0]
        n_obs = db.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
    return n_countries == 0 or n_obs == 0
