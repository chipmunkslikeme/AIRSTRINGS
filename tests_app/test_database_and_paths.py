"""Tests for runtime paths, SQLite initialization, and preferences storage."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.paths import resolve_app_paths
from app.storage.database import Database, SCHEMA_VERSION
from app.storage.preferences import PreferencesStore


class DatabaseAndPathsTests(unittest.TestCase):
    def test_default_paths_prefer_localappdata_outside_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"LOCALAPPDATA": tmp}, clear=False):
                paths = resolve_app_paths()
        self.assertEqual(paths.data_dir, (Path(tmp) / "AIRSTRINGS").resolve())
        self.assertEqual(paths.db_path.name, "airstrings.db")

    def test_ensure_directories_and_database_initialize_are_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = resolve_app_paths(Path(tmp) / "runtime")
            paths.ensure_directories()
            self.assertTrue(paths.data_dir.is_dir())
            self.assertTrue(paths.logs_dir.is_dir())
            self.assertTrue(paths.user_themes_dir.is_dir())

            db = Database(paths.db_path)
            self.assertEqual(db.get_schema_version(), 0)
            self.assertEqual(db.initialize(), SCHEMA_VERSION)
            self.assertEqual(db.initialize(), SCHEMA_VERSION)
            self.assertEqual(db.get_schema_version(), SCHEMA_VERSION)

    def test_preferences_store_persists_and_merges_updates(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "test.db")
            db.initialize()
            store = PreferencesStore(db)

            self.assertIsNone(store.get(owner_type="guest", owner_id="guest-local"))
            created = store.set(
                owner_type="guest",
                owner_id="guest-local",
                theme_id="draft-obsidian-pink",
                low_power_mode=True,
            )
            self.assertEqual(created.theme_id, "draft-obsidian-pink")
            self.assertTrue(created.low_power_mode)

            updated = store.set(
                owner_type="guest",
                owner_id="guest-local",
                low_power_mode=False,
            )
            self.assertEqual(updated.theme_id, "draft-obsidian-pink")
            self.assertFalse(updated.low_power_mode)


if __name__ == "__main__":
    unittest.main()
