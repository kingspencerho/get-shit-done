"""
SQLite-backed CRM for tracking companies, contacts, applications, and
follow-up schedules.
"""

import sqlite3
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from .config import CONFIG

logger = logging.getLogger("job_search.database")

DB_PATH = CONFIG["crm_db_path"]


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db() -> None:
    """Create all tables if they do not already exist."""
    with _connect() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS companies (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                name        TEXT NOT NULL UNIQUE,
                website     TEXT,
                industry    TEXT,
                pain_points TEXT,   -- JSON list
                notes       TEXT,
                created_at  TEXT DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS contacts (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                company_id  INTEGER REFERENCES companies(id),
                name        TEXT NOT NULL,
                title       TEXT,
                email       TEXT,
                linkedin    TEXT,
                twitter     TEXT,
                source      TEXT,   -- hunter, linkedin, manual
                notes       TEXT,
                last_contact TEXT,
                next_checkin TEXT,
                created_at  TEXT DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS applications (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                company_id      INTEGER REFERENCES companies(id),
                contact_id      INTEGER REFERENCES contacts(id),
                role            TEXT,
                status          TEXT DEFAULT 'outreach',
                                -- outreach | applied | interview | offer | rejected | closed
                applied_date    TEXT,
                interview_date  TEXT,
                notes           TEXT,
                doc_path        TEXT,   -- path to generated proposal/deck
                created_at      TEXT DEFAULT (datetime('now')),
                updated_at      TEXT DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS activity_log (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                entity_type TEXT,   -- company | contact | application
                entity_id   INTEGER,
                action      TEXT,
                detail      TEXT,
                created_at  TEXT DEFAULT (datetime('now'))
            );
        """)
    logger.info("CRM database initialised at %s", DB_PATH)


# ── Company helpers ────────────────────────────────────────────────────────────

def upsert_company(name: str, website: str = "", industry: str = "",
                   pain_points: str = "[]", notes: str = "") -> int:
    with _connect() as conn:
        cur = conn.execute(
            """INSERT INTO companies (name, website, industry, pain_points, notes)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(name) DO UPDATE SET
                   website=excluded.website,
                   industry=excluded.industry,
                   pain_points=excluded.pain_points,
                   notes=excluded.notes""",
            (name, website, industry, pain_points, notes),
        )
        return cur.lastrowid or conn.execute(
            "SELECT id FROM companies WHERE name=?", (name,)
        ).fetchone()[0]


def list_companies() -> list[sqlite3.Row]:
    with _connect() as conn:
        return conn.execute("SELECT * FROM companies ORDER BY name").fetchall()


def get_company(company_id: int) -> Optional[sqlite3.Row]:
    with _connect() as conn:
        return conn.execute(
            "SELECT * FROM companies WHERE id=?", (company_id,)
        ).fetchone()


# ── Contact helpers ────────────────────────────────────────────────────────────

def add_contact(company_id: int, name: str, title: str = "",
                email: str = "", linkedin: str = "", twitter: str = "",
                source: str = "manual", notes: str = "") -> int:
    checkin = (datetime.utcnow() + timedelta(days=CONFIG["checkin_interval_days"])
               ).strftime("%Y-%m-%d")
    with _connect() as conn:
        cur = conn.execute(
            """INSERT INTO contacts
               (company_id, name, title, email, linkedin, twitter, source, notes, next_checkin)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (company_id, name, title, email, linkedin, twitter, source, notes, checkin),
        )
        return cur.lastrowid


def list_contacts(company_id: Optional[int] = None) -> list[sqlite3.Row]:
    with _connect() as conn:
        if company_id:
            return conn.execute(
                "SELECT * FROM contacts WHERE company_id=? ORDER BY name", (company_id,)
            ).fetchall()
        return conn.execute("SELECT * FROM contacts ORDER BY name").fetchall()


def contacts_due_for_checkin() -> list[sqlite3.Row]:
    today = datetime.utcnow().strftime("%Y-%m-%d")
    with _connect() as conn:
        return conn.execute(
            "SELECT * FROM contacts WHERE next_checkin <= ? ORDER BY next_checkin",
            (today,),
        ).fetchall()


def update_contact_checkin(contact_id: int) -> None:
    next_date = (datetime.utcnow() + timedelta(days=CONFIG["checkin_interval_days"])
                 ).strftime("%Y-%m-%d")
    today = datetime.utcnow().strftime("%Y-%m-%d")
    with _connect() as conn:
        conn.execute(
            "UPDATE contacts SET last_contact=?, next_checkin=? WHERE id=?",
            (today, next_date, contact_id),
        )


# ── Application helpers ────────────────────────────────────────────────────────

def add_application(company_id: int, role: str, contact_id: Optional[int] = None,
                    notes: str = "", doc_path: str = "") -> int:
    today = datetime.utcnow().strftime("%Y-%m-%d")
    with _connect() as conn:
        cur = conn.execute(
            """INSERT INTO applications
               (company_id, contact_id, role, applied_date, notes, doc_path)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (company_id, contact_id, role, today, notes, doc_path),
        )
        return cur.lastrowid


def update_application_status(app_id: int, status: str, notes: str = "") -> None:
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    with _connect() as conn:
        conn.execute(
            "UPDATE applications SET status=?, notes=?, updated_at=? WHERE id=?",
            (status, notes, now, app_id),
        )


def list_applications(status: Optional[str] = None) -> list[sqlite3.Row]:
    with _connect() as conn:
        if status:
            return conn.execute(
                "SELECT * FROM applications WHERE status=? ORDER BY applied_date DESC",
                (status,),
            ).fetchall()
        return conn.execute(
            "SELECT * FROM applications ORDER BY applied_date DESC"
        ).fetchall()


# ── Activity log helpers ───────────────────────────────────────────────────────

def log_activity(entity_type: str, entity_id: int, action: str, detail: str = "") -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT INTO activity_log (entity_type, entity_id, action, detail) VALUES (?,?,?,?)",
            (entity_type, entity_id, action, detail),
        )


def print_pipeline_summary() -> None:
    """Print a text-based application pipeline to stdout."""
    statuses = ["outreach", "applied", "interview", "offer", "rejected", "closed"]
    with _connect() as conn:
        print("\n--- Application Pipeline ---")
        for s in statuses:
            count = conn.execute(
                "SELECT COUNT(*) FROM applications WHERE status=?", (s,)
            ).fetchone()[0]
            bar = "#" * count
            print(f"  {s:<12} {bar} ({count})")
        print()
