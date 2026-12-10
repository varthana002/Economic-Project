"""SQLite helper: observations (country, indicator, year, value) + country list."""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "economy.db"


def connect():
    db = sqlite3.connect(DB_PATH)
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


def needs_refresh():
    """True when the database has no countries or no data yet."""
    with connect() as db:
        n_countries = db.execute("SELECT COUNT(*) FROM countries").fetchone()[0]
        n_obs = db.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
    return n_countries == 0 or n_obs == 0
