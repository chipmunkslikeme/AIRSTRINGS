"""SQLite database initialization and versioned schema management."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = 1

_MIGRATION_V1_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS schema_meta (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY,
        username TEXT NOT NULL,
        username_normalized TEXT NOT NULL UNIQUE,
        email TEXT,
        email_normalized TEXT UNIQUE,
        display_name TEXT NOT NULL,
        password_hash TEXT NOT NULL,
        password_salt TEXT NOT NULL,
        hash_algorithm TEXT NOT NULL,
        storage_scope TEXT NOT NULL DEFAULT 'local',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_preferences (
        owner_type TEXT NOT NULL,
        owner_id TEXT NOT NULL,
        theme_id TEXT,
        low_power_mode INTEGER NOT NULL DEFAULT 0,
        updated_at TEXT NOT NULL,
        PRIMARY KEY (owner_type, owner_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS guest_history (
        id TEXT PRIMARY KEY,
        guest_id TEXT NOT NULL,
        event_type TEXT NOT NULL,
        summary_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_guest_history_expires_at
        ON guest_history (expires_at)
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_guest_history_guest_id
        ON guest_history (guest_id)
    """,
    """
    CREATE TABLE IF NOT EXISTS arrangements (
        id TEXT PRIMARY KEY,
        owner_type TEXT NOT NULL,
        owner_id TEXT NOT NULL,
        name TEXT NOT NULL,
        schema_version INTEGER NOT NULL,
        reference_width INTEGER NOT NULL,
        reference_height INTEGER NOT NULL,
        strings_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_arrangements_owner
        ON arrangements (owner_type, owner_id, updated_at DESC)
    """,
)


def utc_now_iso(now: datetime | None = None) -> str:
    """Return an ISO-8601 UTC timestamp string ending in 'Z'."""
    timestamp = datetime.now(timezone.utc) if now is None else now
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    else:
        timestamp = timestamp.astimezone(timezone.utc)
    return timestamp.isoformat().replace("+00:00", "Z")


def parse_utc_iso(value: str) -> datetime:
    """Parse an ISO-8601 UTC timestamp string (with 'Z' or offset)."""
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = f"{normalized[:-1]}+00:00"
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


class Database:
    """Thin SQLite wrapper providing initialized connections and migrations."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path).expanduser().resolve()

    def initialize(self) -> int:
        """Create parent directories, tables, and return the schema version."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            for statement in _MIGRATION_V1_STATEMENTS:
                conn.execute(statement)
            row = conn.execute(
                "SELECT value FROM schema_meta WHERE key = 'schema_version'"
            ).fetchone()
            if row is None:
                conn.execute(
                    "INSERT INTO schema_meta (key, value) VALUES (?, ?)",
                    ("schema_version", str(SCHEMA_VERSION)),
                )
                return SCHEMA_VERSION
            return int(row["value"])

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Yield a transactional SQLite connection with foreign keys enabled."""
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def get_schema_version(self) -> int:
        """Read the stored schema version (0 if not yet initialized)."""
        if not self.db_path.is_file():
            return 0
        with self.connect() as conn:
            row = conn.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type = 'table' AND name = 'schema_meta'"
            ).fetchone()
            if row is None:
                return 0
            version_row = conn.execute(
                "SELECT value FROM schema_meta WHERE key = 'schema_version'"
            ).fetchone()
            return int(version_row["value"]) if version_row is not None else 0
