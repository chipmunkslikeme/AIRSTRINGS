"""Tests for temporary guest history and 7-day automatic wipeout."""

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.storage.arrangement_store import ArrangementStore, SerializedString
from app.storage.database import Database
from app.storage.guest_history import GUEST_HISTORY_RETENTION_DAYS, GuestHistoryStore


class GuestHistoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self._tmp.name) / "history.db")
        self.db.initialize()
        self.history = GuestHistoryStore(self.db)
        self.arrangements = ArrangementStore(self.db)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_entries_expire_after_seven_days(self):
        start = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
        self.history.record("session_started", {"mode": "DRAW"}, now=start)
        self.history.record(
            "session_started",
            {"mode": "PLAY"},
            now=start + timedelta(days=3),
        )

        # At day 6, both remain active.
        day_6 = start + timedelta(days=6)
        self.assertEqual(len(self.history.list_recent(now=day_6)), 2)

        # At day 7 exactly, the first entry expires and the second remains.
        day_7 = start + timedelta(days=GUEST_HISTORY_RETENTION_DAYS)
        purged = self.history.purge_expired(now=day_7)
        self.assertEqual(purged, 1)
        remaining = self.history.list_recent(now=day_7)
        self.assertEqual(len(remaining), 1)
        self.assertEqual(remaining[0].summary, {"mode": "PLAY"})

    def test_history_wipeout_never_deletes_saved_guest_arrangements(self):
        start = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
        saved = self.arrangements.create(
            owner_type="guest",
            owner_id="guest-local",
            name="Keep Me",
            strings=[
                SerializedString(
                    string_id=1,
                    start=(0.1, 0.2),
                    end=(0.9, 0.2),
                    color_bgr=(255, 170, 90),
                    midi_note=60,
                )
            ],
            now=start,
        )
        self.history.record("session_ended", {"string_count": 1}, now=start)

        after_week = start + timedelta(days=8)
        self.assertEqual(self.history.purge_expired(now=after_week), 1)
        self.assertEqual(self.history.list_recent(now=after_week), [])
        self.history.clear_all()

        loaded = self.arrangements.get(
            saved.arrangement_id,
            owner_type="guest",
            owner_id="guest-local",
        )
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.name, "Keep Me")
        self.assertEqual(len(loaded.strings), 1)


if __name__ == "__main__":
    unittest.main()
