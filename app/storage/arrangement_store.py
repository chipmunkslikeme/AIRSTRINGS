"""Persistent storage and JSON codec for saved string arrangements (My Strings).

Stored separately from temporary guest history so guest history wipeouts never
delete saved arrangements.
"""

from __future__ import annotations

import json
import math
import sqlite3
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.auth.provider import OwnerType
from app.storage.database import Database, utc_now_iso


ARRANGEMENT_SCHEMA_VERSION = 1
DEFAULT_REFERENCE_WIDTH = 1280
DEFAULT_REFERENCE_HEIGHT = 720
MAX_ARRANGEMENT_NAME_LENGTH = 80


def bgr_to_hex(color_bgr: tuple[int, int, int]) -> str:
    """Convert an OpenCV BGR triplet to a CSS '#rrggbb' hex string."""
    b, g, r = color_bgr
    return f"#{r:02x}{g:02x}{b:02x}"


def _validate_point(point: Sequence[float], label: str) -> tuple[float, float]:
    if len(point) != 2:
        raise ValueError(f"{label} must contain exactly two coordinates.")
    x, y = float(point[0]), float(point[1])
    if not (math.isfinite(x) and math.isfinite(y)):
        raise ValueError(f"{label} coordinates must be finite.")
    return (x, y)


def _validate_bgr(color: Sequence[int]) -> tuple[int, int, int]:
    if len(color) != 3:
        raise ValueError("color_bgr must contain exactly three channel values.")
    channels: list[int] = []
    for channel in color:
        if isinstance(channel, bool) or not isinstance(channel, int):
            raise ValueError("color_bgr channels must be integers.")
        if not 0 <= channel <= 255:
            raise ValueError("color_bgr channels must be between 0 and 255.")
        channels.append(channel)
    return (channels[0], channels[1], channels[2])


def _validate_midi_note(midi_note: int | None) -> int | None:
    if midi_note is None:
        return None
    if isinstance(midi_note, bool) or not isinstance(midi_note, int):
        raise ValueError("midi_note must be an integer or None.")
    if not 0 <= midi_note <= 127:
        raise ValueError("midi_note must be between 0 and 127.")
    return midi_note


def _validate_name(name: str) -> str:
    cleaned = name.strip()
    if not cleaned:
        raise ValueError("Arrangement name must not be empty.")
    if len(cleaned) > MAX_ARRANGEMENT_NAME_LENGTH:
        raise ValueError(
            f"Arrangement name must be at most {MAX_ARRANGEMENT_NAME_LENGTH} characters."
        )
    return cleaned


@dataclass(frozen=True)
class SerializedString:
    """Backend-agnostic representation of a modules.string_creation.StringSegment."""

    string_id: int
    start: tuple[float, float]
    end: tuple[float, float]
    color_bgr: tuple[int, int, int]
    midi_note: int | None = None

    def __post_init__(self) -> None:
        if isinstance(self.string_id, bool) or not isinstance(self.string_id, int) or self.string_id < 1:
            raise ValueError("string_id must be a positive integer.")
        object.__setattr__(self, "start", _validate_point(self.start, "start"))
        object.__setattr__(self, "end", _validate_point(self.end, "end"))
        object.__setattr__(self, "color_bgr", _validate_bgr(self.color_bgr))
        object.__setattr__(self, "midi_note", _validate_midi_note(self.midi_note))

    @property
    def color_hex(self) -> str:
        return bgr_to_hex(self.color_bgr)

    def to_dict(self) -> dict[str, Any]:
        return {
            "string_id": self.string_id,
            "start": [self.start[0], self.start[1]],
            "end": [self.end[0], self.end[1]],
            "color_bgr": [self.color_bgr[0], self.color_bgr[1], self.color_bgr[2]],
            "midi_note": self.midi_note,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SerializedString:
        return cls(
            string_id=data["string_id"],
            start=tuple(data["start"]),
            end=tuple(data["end"]),
            color_bgr=tuple(data["color_bgr"]),
            midi_note=data.get("midi_note"),
        )

    @classmethod
    def from_string_segment(cls, segment: Any) -> SerializedString:
        """Convert a StringSegment (without importing cv2 at module load time)."""
        return cls(
            string_id=segment.string_id,
            start=(segment.start[0], segment.start[1]),
            end=(segment.end[0], segment.end[1]),
            color_bgr=tuple(segment.color),
            midi_note=segment.midi_note,
        )

    def to_string_segment(self) -> Any:
        """Convert back to modules.string_creation.StringSegment lazily."""
        from modules.string_creation import StringSegment

        return StringSegment(
            start=self.start,
            end=self.end,
            string_id=self.string_id,
            color=self.color_bgr,
            midi_note=self.midi_note,
        )


def next_string_id_for(strings: Sequence[SerializedString]) -> int:
    """Return the safe next string ID so loaded strings never collide."""
    if not strings:
        return 1
    return max(item.string_id for item in strings) + 1


@dataclass(frozen=True)
class ArrangementRecord:
    """A saved collection of completed strings belonging to an owner."""

    arrangement_id: str
    owner_type: OwnerType
    owner_id: str
    name: str
    schema_version: int
    reference_width: int
    reference_height: int
    strings: tuple[SerializedString, ...]
    created_at: str
    updated_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "id": self.arrangement_id,
            "name": self.name,
            "owner_type": self.owner_type,
            "owner_id": self.owner_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "reference_resolution": {
                "width": self.reference_width,
                "height": self.reference_height,
            },
            "strings": [item.to_dict() for item in self.strings],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ArrangementRecord:
        resolution = data.get("reference_resolution") or {}
        return cls(
            arrangement_id=str(data["id"]),
            owner_type=data["owner_type"],
            owner_id=str(data["owner_id"]),
            name=_validate_name(data["name"]),
            schema_version=int(data.get("schema_version", ARRANGEMENT_SCHEMA_VERSION)),
            reference_width=int(resolution.get("width", DEFAULT_REFERENCE_WIDTH)),
            reference_height=int(resolution.get("height", DEFAULT_REFERENCE_HEIGHT)),
            strings=tuple(
                SerializedString.from_dict(item) for item in data.get("strings", ())
            ),
            created_at=str(data["created_at"]),
            updated_at=str(data["updated_at"]),
        )


class ArrangementStore:
    """SQLite CRUD repository for saved string arrangements."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def create(
        self,
        *,
        owner_type: OwnerType,
        owner_id: str,
        name: str,
        strings: Sequence[SerializedString],
        reference_width: int = DEFAULT_REFERENCE_WIDTH,
        reference_height: int = DEFAULT_REFERENCE_HEIGHT,
        now: datetime | None = None,
    ) -> ArrangementRecord:
        cleaned_name = _validate_name(name)
        cleaned_owner_id = owner_id.strip()
        if not cleaned_owner_id:
            raise ValueError("owner_id must not be empty.")
        if reference_width <= 0 or reference_height <= 0:
            raise ValueError("Reference resolution must be positive.")

        serialized_tuple = tuple(strings)
        strings_json = json.dumps(
            [item.to_dict() for item in serialized_tuple],
            separators=(",", ":"),
        )
        arrangement_id = str(uuid.uuid4())
        timestamp = utc_now_iso(now)

        with self.database.connect() as conn:
            conn.execute(
                """
                INSERT INTO arrangements (
                    id, owner_type, owner_id, name, schema_version,
                    reference_width, reference_height, strings_json,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    arrangement_id,
                    owner_type,
                    cleaned_owner_id,
                    cleaned_name,
                    ARRANGEMENT_SCHEMA_VERSION,
                    reference_width,
                    reference_height,
                    strings_json,
                    timestamp,
                    timestamp,
                ),
            )

        return ArrangementRecord(
            arrangement_id=arrangement_id,
            owner_type=owner_type,
            owner_id=cleaned_owner_id,
            name=cleaned_name,
            schema_version=ARRANGEMENT_SCHEMA_VERSION,
            reference_width=reference_width,
            reference_height=reference_height,
            strings=serialized_tuple,
            created_at=timestamp,
            updated_at=timestamp,
        )

    def get(
        self,
        arrangement_id: str,
        *,
        owner_type: OwnerType,
        owner_id: str,
    ) -> ArrangementRecord | None:
        with self.database.connect() as conn:
            row = conn.execute(
                """
                SELECT id, owner_type, owner_id, name, schema_version,
                       reference_width, reference_height, strings_json,
                       created_at, updated_at
                FROM arrangements
                WHERE id = ? AND owner_type = ? AND owner_id = ?
                """,
                (arrangement_id, owner_type, owner_id.strip()),
            ).fetchone()
        return self._row_to_record(row) if row is not None else None

    def list_for_owner(
        self,
        *,
        owner_type: OwnerType,
        owner_id: str,
    ) -> list[ArrangementRecord]:
        with self.database.connect() as conn:
            rows = conn.execute(
                """
                SELECT id, owner_type, owner_id, name, schema_version,
                       reference_width, reference_height, strings_json,
                       created_at, updated_at
                FROM arrangements
                WHERE owner_type = ? AND owner_id = ?
                ORDER BY updated_at DESC, created_at DESC
                """,
                (owner_type, owner_id.strip()),
            ).fetchall()
        return [self._row_to_record(row) for row in rows]

    def update_strings(
        self,
        arrangement_id: str,
        strings: Sequence[SerializedString],
        *,
        owner_type: OwnerType,
        owner_id: str,
        reference_width: int | None = None,
        reference_height: int | None = None,
        now: datetime | None = None,
    ) -> ArrangementRecord | None:
        existing = self.get(
            arrangement_id,
            owner_type=owner_type,
            owner_id=owner_id,
        )
        if existing is None:
            return None
        new_width = existing.reference_width if reference_width is None else reference_width
        new_height = existing.reference_height if reference_height is None else reference_height
        if new_width <= 0 or new_height <= 0:
            raise ValueError("Reference resolution must be positive.")

        serialized_tuple = tuple(strings)
        strings_json = json.dumps(
            [item.to_dict() for item in serialized_tuple],
            separators=(",", ":"),
        )
        timestamp = utc_now_iso(now)
        with self.database.connect() as conn:
            conn.execute(
                """
                UPDATE arrangements
                SET strings_json = ?, reference_width = ?, reference_height = ?,
                    updated_at = ?
                WHERE id = ? AND owner_type = ? AND owner_id = ?
                """,
                (
                    strings_json,
                    new_width,
                    new_height,
                    timestamp,
                    arrangement_id,
                    owner_type,
                    owner_id.strip(),
                ),
            )
        return self.get(arrangement_id, owner_type=owner_type, owner_id=owner_id)

    def rename(
        self,
        arrangement_id: str,
        new_name: str,
        *,
        owner_type: OwnerType,
        owner_id: str,
        now: datetime | None = None,
    ) -> ArrangementRecord | None:
        cleaned_name = _validate_name(new_name)
        timestamp = utc_now_iso(now)
        with self.database.connect() as conn:
            cursor = conn.execute(
                """
                UPDATE arrangements
                SET name = ?, updated_at = ?
                WHERE id = ? AND owner_type = ? AND owner_id = ?
                """,
                (
                    cleaned_name,
                    timestamp,
                    arrangement_id,
                    owner_type,
                    owner_id.strip(),
                ),
            )
        if cursor.rowcount == 0:
            return None
        return self.get(arrangement_id, owner_type=owner_type, owner_id=owner_id)

    def duplicate(
        self,
        arrangement_id: str,
        *,
        owner_type: OwnerType,
        owner_id: str,
        new_name: str | None = None,
        now: datetime | None = None,
    ) -> ArrangementRecord | None:
        source = self.get(
            arrangement_id,
            owner_type=owner_type,
            owner_id=owner_id,
        )
        if source is None:
            return None
        target_name = (
            _validate_name(new_name)
            if new_name is not None
            else _validate_name(f"{source.name[:MAX_ARRANGEMENT_NAME_LENGTH - 7]} (Copy)")
        )
        return self.create(
            owner_type=owner_type,
            owner_id=owner_id,
            name=target_name,
            strings=source.strings,
            reference_width=source.reference_width,
            reference_height=source.reference_height,
            now=now,
        )

    def delete(
        self,
        arrangement_id: str,
        *,
        owner_type: OwnerType,
        owner_id: str,
    ) -> bool:
        with self.database.connect() as conn:
            cursor = conn.execute(
                """
                DELETE FROM arrangements
                WHERE id = ? AND owner_type = ? AND owner_id = ?
                """,
                (arrangement_id, owner_type, owner_id.strip()),
            )
            return cursor.rowcount > 0

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> ArrangementRecord:
        raw_strings = json.loads(row["strings_json"])
        return ArrangementRecord(
            arrangement_id=row["id"],
            owner_type=row["owner_type"],
            owner_id=row["owner_id"],
            name=row["name"],
            schema_version=row["schema_version"],
            reference_width=row["reference_width"],
            reference_height=row["reference_height"],
            strings=tuple(SerializedString.from_dict(item) for item in raw_strings),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
