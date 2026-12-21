"""Per-owner preference storage (selected theme, low-power mode)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime

from app.auth.provider import OwnerType
from app.storage.database import Database, utc_now_iso


@dataclass(frozen=True)
class UserPreferences:
    """Saved UI preferences scoped to a guest or registered account."""

    owner_type: OwnerType
    owner_id: str
    theme_id: str | None
    low_power_mode: bool
    updated_at: str


class PreferencesStore:
    """SQLite persistence for lightweight UI preferences."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def get(
        self,
        *,
        owner_type: OwnerType,
        owner_id: str,
    ) -> UserPreferences | None:
        with self.database.connect() as conn:
            row = conn.execute(
                """
                SELECT owner_type, owner_id, theme_id, low_power_mode, updated_at
                FROM user_preferences
                WHERE owner_type = ? AND owner_id = ?
                """,
                (owner_type, owner_id.strip()),
            ).fetchone()
        return self._row_to_prefs(row) if row is not None else None

    def set(
        self,
        *,
        owner_type: OwnerType,
        owner_id: str,
        theme_id: str | None = None,
        low_power_mode: bool | None = None,
        now: datetime | None = None,
    ) -> UserPreferences:
        cleaned_owner_id = owner_id.strip()
        if not cleaned_owner_id:
            raise ValueError("owner_id must not be empty.")
        existing = self.get(owner_type=owner_type, owner_id=cleaned_owner_id)
        next_theme = existing.theme_id if (theme_id is None and existing is not None) else theme_id
        if low_power_mode is None:
            next_low_power = existing.low_power_mode if existing is not None else False
        else:
            next_low_power = bool(low_power_mode)
        timestamp = utc_now_iso(now)

        with self.database.connect() as conn:
            conn.execute(
                """
                INSERT INTO user_preferences (
                    owner_type, owner_id, theme_id, low_power_mode, updated_at
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(owner_type, owner_id) DO UPDATE SET
                    theme_id = excluded.theme_id,
                    low_power_mode = excluded.low_power_mode,
                    updated_at = excluded.updated_at
                """,
                (
                    owner_type,
                    cleaned_owner_id,
                    next_theme,
                    int(next_low_power),
                    timestamp,
                ),
            )
        return UserPreferences(
            owner_type=owner_type,
            owner_id=cleaned_owner_id,
            theme_id=next_theme,
            low_power_mode=next_low_power,
            updated_at=timestamp,
        )

    @staticmethod
    def _row_to_prefs(row: sqlite3.Row) -> UserPreferences:
        return UserPreferences(
            owner_type=row["owner_type"],
            owner_id=row["owner_id"],
            theme_id=row["theme_id"],
            low_power_mode=bool(row["low_power_mode"]),
            updated_at=row["updated_at"],
        )
