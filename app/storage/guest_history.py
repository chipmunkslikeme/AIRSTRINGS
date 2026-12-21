"""Temporary guest activity history with automatic 7-day wipeout.

Kept strictly separate from saved string arrangements so retention policies
for each store can evolve independently.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from app.auth.guest_session import DEFAULT_GUEST_ID
from app.storage.database import Database, parse_utc_iso, utc_now_iso


GUEST_HISTORY_RETENTION_DAYS = 7


@dataclass(frozen=True)
class GuestHistoryEntry:
    """A single temporary guest activity event."""

    entry_id: str
    guest_id: str
    event_type: str
    summary: dict[str, Any]
    created_at: str
    expires_at: str


class GuestHistoryStore:
    """Stores ephemeral guest events that automatically expire after 7 days."""

    def __init__(
        self,
        database: Database,
        *,
        retention_days: int = GUEST_HISTORY_RETENTION_DAYS,
    ) -> None:
        if retention_days <= 0:
            raise ValueError("retention_days must be positive.")
        self.database = database
        self.retention_days = retention_days

    def record(
        self,
        event_type: str,
        summary: dict[str, Any] | None = None,
        *,
        guest_id: str = DEFAULT_GUEST_ID,
        now: datetime | None = None,
    ) -> GuestHistoryEntry:
        cleaned_type = event_type.strip()
        if not cleaned_type:
            raise ValueError("event_type must not be empty.")
        cleaned_guest_id = guest_id.strip()
        if not cleaned_guest_id:
            raise ValueError("guest_id must not be empty.")

        created_dt = (
            datetime.now(timezone.utc)
            if now is None
            else (now.replace(tzinfo=timezone.utc) if now.tzinfo is None else now.astimezone(timezone.utc))
        )
        expires_dt = created_dt + timedelta(days=self.retention_days)
        created_at = utc_now_iso(created_dt)
        expires_at = utc_now_iso(expires_dt)
        payload = summary if summary is not None else {}
        summary_json = json.dumps(payload, separators=(",", ":"), sort_keys=True)
        entry_id = str(uuid.uuid4())

        with self.database.connect() as conn:
            conn.execute(
                """
                INSERT INTO guest_history (
                    id, guest_id, event_type, summary_json, created_at, expires_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    entry_id,
                    cleaned_guest_id,
                    cleaned_type,
                    summary_json,
                    created_at,
                    expires_at,
                ),
            )

        return GuestHistoryEntry(
            entry_id=entry_id,
            guest_id=cleaned_guest_id,
            event_type=cleaned_type,
            summary=dict(payload),
            created_at=created_at,
            expires_at=expires_at,
        )

    def purge_expired(self, *, now: datetime | None = None) -> int:
        """Delete guest history records whose expiration time has passed."""
        cutoff_dt = (
            datetime.now(timezone.utc)
            if now is None
            else (now.replace(tzinfo=timezone.utc) if now.tzinfo is None else now.astimezone(timezone.utc))
        )
        with self.database.connect() as conn:
            rows = conn.execute(
                "SELECT id, expires_at FROM guest_history"
            ).fetchall()
            expired_ids = [
                row["id"]
                for row in rows
                if parse_utc_iso(row["expires_at"]) <= cutoff_dt
            ]
            if not expired_ids:
                return 0
            conn.executemany(
                "DELETE FROM guest_history WHERE id = ?",
                [(entry_id,) for entry_id in expired_ids],
            )
            return len(expired_ids)

    def list_recent(
        self,
        *,
        guest_id: str = DEFAULT_GUEST_ID,
        limit: int = 50,
        now: datetime | None = None,
    ) -> list[GuestHistoryEntry]:
        """Purge expired entries and return active history newest-first."""
        if limit <= 0:
            raise ValueError("limit must be positive.")
        self.purge_expired(now=now)
        with self.database.connect() as conn:
            rows = conn.execute(
                """
                SELECT id, guest_id, event_type, summary_json, created_at, expires_at
                FROM guest_history
                WHERE guest_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (guest_id.strip(), limit),
            ).fetchall()
        return [self._row_to_entry(row) for row in rows]

    def clear_all(self, *, guest_id: str = DEFAULT_GUEST_ID) -> int:
        """Delete all temporary history for a guest without touching arrangements."""
        with self.database.connect() as conn:
            cursor = conn.execute(
                "DELETE FROM guest_history WHERE guest_id = ?",
                (guest_id.strip(),),
            )
            return cursor.rowcount

    @staticmethod
    def _row_to_entry(row: sqlite3.Row) -> GuestHistoryEntry:
        return GuestHistoryEntry(
            entry_id=row["id"],
            guest_id=row["guest_id"],
            event_type=row["event_type"],
            summary=json.loads(row["summary_json"]),
            created_at=row["created_at"],
            expires_at=row["expires_at"],
        )
