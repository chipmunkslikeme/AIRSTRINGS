"""Tests for local SQLite authentication and guest sessions."""

import tempfile
import unittest
from pathlib import Path

from app.auth.guest_session import (
    DEFAULT_GUEST_ID,
    GUEST_HISTORY_DISCLOSURE,
    create_guest_session,
)
from app.auth.local_sqlite import LocalSqliteAuthProvider
from app.auth.provider import LOCAL_ACCOUNT_DISCLOSURE, AuthError
from app.storage.database import Database


class LocalAuthTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self._tmp.name) / "auth.db")
        self.db.initialize()
        self.auth = LocalSqliteAuthProvider(self.db)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_sign_up_hashes_password_with_random_salt_and_discloses_local_scope(self):
        session = self.auth.sign_up(
            "PlayerOne",
            "StrongPass!9",
            display_name="Player One",
            email="player1@example.com",
        )
        self.assertFalse(session.is_guest)
        self.assertEqual(session.owner_type, "local_user")
        self.assertEqual(session.storage_scope, "local")
        self.assertEqual(session.disclosure, LOCAL_ACCOUNT_DISCLOSURE)
        self.assertIsNotNone(session.account)
        self.assertTrue(session.account.is_local_only)

        # Ensure plaintext password is never stored in SQLite.
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT password_hash, password_salt, hash_algorithm FROM users"
            ).fetchone()
        self.assertNotEqual(row["password_hash"], "StrongPass!9")
        self.assertNotIn("StrongPass!9", row["password_hash"])
        self.assertTrue(row["hash_algorithm"].startswith("scrypt$"))
        self.assertEqual(len(bytes.fromhex(row["password_salt"])), 16)

    def test_sign_in_supports_username_or_email_case_insensitively(self):
        created = self.auth.sign_up(
            "StringMaker",
            "CorrectHorse1!",
            email="Maker@Example.com",
        )
        self.auth.sign_out()
        self.assertIsNone(self.auth.get_current_session())

        by_username = self.auth.sign_in("stringmaker", "CorrectHorse1!")
        self.assertEqual(by_username.owner_id, created.owner_id)

        by_email = self.auth.sign_in("maker@example.com", "CorrectHorse1!")
        self.assertEqual(by_email.owner_id, created.owner_id)

    def test_wrong_password_and_duplicate_accounts_are_rejected(self):
        self.auth.sign_up("Alice", "Password123!", email="alice@example.com")

        with self.assertRaises(AuthError) as wrong_pw:
            self.auth.sign_in("Alice", "WrongPassword!")
        self.assertEqual(wrong_pw.exception.code, "invalid_credentials")

        with self.assertRaises(AuthError) as dup_user:
            self.auth.sign_up("alice", "AnotherPass123!")
        self.assertEqual(dup_user.exception.code, "username_taken")

        with self.assertRaises(AuthError) as dup_email:
            self.auth.sign_up("Bob", "AnotherPass123!", email="ALICE@example.com")
        self.assertEqual(dup_email.exception.code, "email_taken")

    def test_validation_rejects_short_password_and_bad_username(self):
        with self.assertRaises(AuthError):
            self.auth.sign_up("ab", "ValidPass123!")
        with self.assertRaises(AuthError):
            self.auth.sign_up("bad name!", "ValidPass123!")
        with self.assertRaises(AuthError):
            self.auth.sign_up("validuser", "short")
        with self.assertRaises(AuthError):
            self.auth.sign_up("validuser", "ValidPass123!", email="not-an-email")

    def test_two_users_with_same_password_get_different_salts_and_hashes(self):
        self.auth.sign_up("UserOne", "SharedSecret9!")
        self.auth.sign_up("UserTwo", "SharedSecret9!")
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT password_hash, password_salt FROM users ORDER BY username"
            ).fetchall()
        self.assertEqual(len(rows), 2)
        self.assertNotEqual(rows[0]["password_salt"], rows[1]["password_salt"])
        self.assertNotEqual(rows[0]["password_hash"], rows[1]["password_hash"])

    def test_guest_session_marks_guest_and_discloses_retention(self):
        session = create_guest_session()
        self.assertTrue(session.is_guest)
        self.assertEqual(session.owner_type, "guest")
        self.assertEqual(session.owner_id, DEFAULT_GUEST_ID)
        self.assertIsNone(session.account)
        self.assertEqual(session.disclosure, GUEST_HISTORY_DISCLOSURE)


if __name__ == "__main__":
    unittest.main()
