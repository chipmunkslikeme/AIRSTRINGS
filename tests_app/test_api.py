"""Unit tests for the Phase 2 AppAPI JS<->Python bridge."""

import tempfile
import unittest
from pathlib import Path

from app.api import AppAPI
from app.paths import resolve_app_paths
from app.storage.arrangement_store import ArrangementStore, SerializedString
from app.storage.database import Database


class _FakeFeedbackSink:
    def __init__(self) -> None:
        self.calls = 0

    def submit(self, submission):
        self.calls += 1
        return {
            "opened": True,
            "url": f"https://example.test/issues?title={submission.title}",
            "report_markdown": f"# {submission.title}\n\n{submission.message}",
        }


class AppAPITests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.paths = resolve_app_paths(Path(self._tmp.name) / "appdata")
        self.feedback_sink = _FakeFeedbackSink()
        self.api = AppAPI(paths=self.paths, feedback_sink=self.feedback_sink)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_bootstrap_and_health_check_return_json_safe_state(self):
        health = self.api.health_check()
        self.assertTrue(health["ok"])
        self.assertEqual(health["app_name"], "AIRSTRINGS")

        bootstrap = self.api.get_bootstrap()
        self.assertTrue(bootstrap["ok"])
        self.assertIsNone(bootstrap["session"])
        self.assertGreaterEqual(len(bootstrap["themes"]), 1)
        self.assertIsNotNone(bootstrap["active_theme"])
        self.assertIn("css_variables", bootstrap["active_theme"])
        self.assertIn("shell", bootstrap["routes"])

    def test_theme_and_low_power_preferences_persist_after_guest_session(self):
        # Before sign-in/guest, changes are kept in memory only.
        pre = self.api.set_low_power_mode(True)
        self.assertTrue(pre["ok"])
        self.assertTrue(pre["preferences"]["low_power_mode"])
        self.assertFalse(pre["preferences"]["persisted"])

        # After continuing as guest, preferences persist to SQLite.
        guest = self.api.continue_as_guest()
        self.assertTrue(guest["ok"])
        self.assertTrue(guest["session"]["is_guest"])

        saved_theme = self.api.set_theme("draft-obsidian-pink")
        self.assertTrue(saved_theme["ok"])
        self.assertTrue(saved_theme["preferences"]["persisted"])
        self.assertEqual(saved_theme["preferences"]["theme_id"], "draft-obsidian-pink")

        saved_power = self.api.set_low_power_mode(True)
        self.assertTrue(saved_power["preferences"]["low_power_mode"])
        self.assertTrue(saved_power["preferences"]["persisted"])

        bad = self.api.set_theme("nonexistent-theme")
        self.assertFalse(bad["ok"])

    def test_auth_and_arrangements_flow_respects_session_isolation(self):
        self.assertFalse(self.api.list_arrangements()["ok"])

        created_user = self.api.sign_up("ShellUser", "ValidPass!99", display_name="Shell")
        self.assertTrue(created_user["ok"])
        self.assertTrue(created_user["session"]["account"]["is_local_only"])
        owner_id = created_user["session"]["owner_id"]

        db = Database(self.paths.db_path)
        store = ArrangementStore(db)
        arr = store.create(
            owner_type="local_user",
            owner_id=owner_id,
            name="Bridge Test",
            strings=[SerializedString(1, (0.1, 0.2), (0.9, 0.2), (90, 170, 255), 60)],
        )

        listed = self.api.list_arrangements()
        self.assertTrue(listed["ok"])
        self.assertEqual(len(listed["arrangements"]), 1)
        self.assertEqual(listed["arrangements"][0]["strings"][0]["color_hex"], "#ffaa5a")

        renamed = self.api.rename_arrangement(arr.arrangement_id, "Renamed Test")
        self.assertTrue(renamed["ok"])
        self.assertEqual(renamed["arrangement"]["name"], "Renamed Test")

        copied = self.api.duplicate_arrangement(arr.arrangement_id)
        self.assertTrue(copied["ok"])
        self.assertEqual(len(self.api.list_arrangements()["arrangements"]), 2)

        deleted = self.api.delete_arrangement(arr.arrangement_id)
        self.assertTrue(deleted["ok"])

        signed_out = self.api.sign_out()
        self.assertTrue(signed_out["ok"])
        self.assertFalse(self.api.list_arrangements()["ok"])

    def test_feedback_prepare_and_open_issue(self):
        bad = self.api.prepare_feedback("bug", "", "missing title")
        self.assertFalse(bad["ok"])

        prepared = self.api.prepare_feedback("bug", "Test Bug", "Something happened")
        self.assertTrue(prepared["ok"])
        self.assertIn("github.com/chipmunkslikeme/AIRSTRINGS/issues/new", prepared["url"])

        opened = self.api.open_feedback_issue("feature", "Idea", "Add dark mode")
        self.assertTrue(opened["ok"])
        self.assertEqual(self.feedback_sink.calls, 1)


if __name__ == "__main__":
    unittest.main()
