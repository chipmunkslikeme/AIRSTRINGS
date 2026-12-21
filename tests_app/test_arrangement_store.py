"""Tests for My Strings arrangement CRUD and StringSegment round-tripping."""

import tempfile
import unittest
from pathlib import Path

from app.storage.arrangement_store import (
    ArrangementRecord,
    ArrangementStore,
    SerializedString,
    bgr_to_hex,
    next_string_id_for,
)
from app.storage.database import Database
from modules.string_creation import StringSegment


class ArrangementStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self._tmp.name) / "arrangements.db")
        self.db.initialize()
        self.store = ArrangementStore(self.db)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_string_segment_round_trip_and_bgr_to_hex(self):
        segment = StringSegment(
            start=(0.15, 0.4),
            end=(0.85, 0.6),
            string_id=4,
            color=(90, 170, 255),  # BGR -> #ffaa5a
            midi_note=65,
        )
        serialized = SerializedString.from_string_segment(segment)
        self.assertEqual(serialized.color_hex, "#ffaa5a")
        self.assertEqual(bgr_to_hex((255, 0, 128)), "#8000ff")

        restored = serialized.to_string_segment()
        self.assertIsInstance(restored, StringSegment)
        self.assertEqual(restored.string_id, 4)
        self.assertEqual(restored.start, (0.15, 0.4))
        self.assertEqual(restored.end, (0.85, 0.6))
        self.assertEqual(restored.color, (90, 170, 255))
        self.assertEqual(restored.midi_note, 65)

    def test_next_string_id_avoids_collisions_with_gaps(self):
        self.assertEqual(next_string_id_for([]), 1)
        items = [
            SerializedString(2, (0.1, 0.1), (0.5, 0.1), (100, 100, 100), 62),
            SerializedString(7, (0.1, 0.5), (0.5, 0.5), (100, 100, 100), 71),
        ]
        self.assertEqual(next_string_id_for(items), 8)

    def test_crud_and_owner_isolation(self):
        strings = [
            SerializedString(1, (0.1, 0.3), (0.9, 0.3), (255, 170, 90), 60),
            SerializedString(3, (0.2, 0.7), (0.8, 0.7), (110, 245, 180), 64),
        ]
        created = self.store.create(
            owner_type="local_user",
            owner_id="user-1",
            name="Neon Chord",
            strings=strings,
        )
        # Other owners cannot read, rename, duplicate, or delete it.
        self.assertIsNone(
            self.store.get(
                created.arrangement_id,
                owner_type="local_user",
                owner_id="user-2",
            )
        )
        self.assertFalse(
            self.store.delete(
                created.arrangement_id,
                owner_type="guest",
                owner_id="guest-local",
            )
        )

        # Rename
        renamed = self.store.rename(
            created.arrangement_id,
            "Midnight Chord",
            owner_type="local_user",
            owner_id="user-1",
        )
        self.assertIsNotNone(renamed)
        self.assertEqual(renamed.name, "Midnight Chord")

        # Duplicate
        copy = self.store.duplicate(
            created.arrangement_id,
            owner_type="local_user",
            owner_id="user-1",
        )
        self.assertIsNotNone(copy)
        self.assertNotEqual(copy.arrangement_id, created.arrangement_id)
        self.assertEqual(copy.name, "Midnight Chord (Copy)")
        self.assertEqual(copy.strings, created.strings)

        # JSON dict round-trip
        rehydrated = ArrangementRecord.from_dict(copy.to_dict())
        self.assertEqual(rehydrated, copy)

        # Delete
        self.assertTrue(
            self.store.delete(
                created.arrangement_id,
                owner_type="local_user",
                owner_id="user-1",
            )
        )
        listed = self.store.list_for_owner(
            owner_type="local_user",
            owner_id="user-1",
        )
        self.assertEqual([item.arrangement_id for item in listed], [copy.arrangement_id])

    def test_validation_rejects_invalid_string_fields(self):
        with self.assertRaises(ValueError):
            SerializedString(0, (0.0, 0.0), (1.0, 1.0), (0, 0, 0), 60)
        with self.assertRaises(ValueError):
            SerializedString(1, (0.0, 0.0), (1.0, 1.0), (300, 0, 0), 60)
        with self.assertRaises(ValueError):
            SerializedString(1, (0.0, 0.0), (1.0, 1.0), (0, 0, 0), 128)
        with self.assertRaises(ValueError):
            self.store.create(
                owner_type="guest",
                owner_id="guest-local",
                name="   ",
                strings=[],
            )


if __name__ == "__main__":
    unittest.main()
