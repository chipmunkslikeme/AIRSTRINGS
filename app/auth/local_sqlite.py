"""Real device-local account authentication backed by SQLite and scrypt."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
import uuid
from datetime import datetime

from app.auth.provider import (
    LOCAL_ACCOUNT_DISCLOSURE,
    AuthError,
    AuthSession,
    StorageScope,
    UserAccount,
)
from app.storage.database import Database, utc_now_iso


SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
SALT_BYTES = 16
HASH_ALGORITHM_ID = f"scrypt$n={SCRYPT_N},r={SCRYPT_R},p={SCRYPT_P}$dklen={SCRYPT_DKLEN}"

MIN_USERNAME_LENGTH = 3
MAX_USERNAME_LENGTH = 32
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 256
MAX_DISPLAY_NAME_LENGTH = 64

_USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+$")
_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_ALGORITHM_PATTERN = re.compile(
    r"^scrypt\$n=(\d+),r=(\d+),p=(\d+)\$dklen=(\d+)$"
)


def hash_password(
    password: str,
    *,
    salt: bytes | None = None,
    n: int = SCRYPT_N,
    r: int = SCRYPT_R,
    p: int = SCRYPT_P,
    dklen: int = SCRYPT_DKLEN,
) -> tuple[str, str, str]:
    """Return (password_hash_hex, salt_hex, algorithm_id) using scrypt."""
    raw_salt = secrets.token_bytes(SALT_BYTES) if salt is None else salt
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=raw_salt,
        n=n,
        r=r,
        p=p,
        dklen=dklen,
    )
    algorithm = f"scrypt$n={n},r={r},p={p}$dklen={dklen}"
    return derived.hex(), raw_salt.hex(), algorithm


def verify_password(
    password: str,
    password_hash_hex: str,
    salt_hex: str,
    algorithm: str,
) -> bool:
    """Verify a password against a stored scrypt hash in constant time."""
    match = _ALGORITHM_PATTERN.match(algorithm)
    if match is None:
        return False
    n, r, p, dklen = (int(group) for group in match.groups())
    try:
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(password_hash_hex)
    except ValueError:
        return False
    candidate = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        dklen=dklen,
    )
    return hmac.compare_digest(candidate, expected)


def _validate_username(username: str) -> str:
    cleaned = username.strip()
    if not MIN_USERNAME_LENGTH <= len(cleaned) <= MAX_USERNAME_LENGTH:
        raise AuthError(
            f"Username must be between {MIN_USERNAME_LENGTH} and "
            f"{MAX_USERNAME_LENGTH} characters.",
            code="invalid_username",
        )
    if not _USERNAME_PATTERN.match(cleaned):
        raise AuthError(
            "Username may only contain letters, numbers, '.', '_', or '-'.",
            code="invalid_username",
        )
    return cleaned


def _validate_password(password: str) -> str:
    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
        raise AuthError(
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.",
            code="invalid_password",
        )
    if len(password) > MAX_PASSWORD_LENGTH:
        raise AuthError(
            f"Password must be at most {MAX_PASSWORD_LENGTH} characters long.",
            code="invalid_password",
        )
    return password


def _validate_email(email: str | None) -> str | None:
    if email is None:
        return None
    cleaned = email.strip()
    if not cleaned:
        return None
    if not _EMAIL_PATTERN.match(cleaned):
        raise AuthError("Please enter a valid email address.", code="invalid_email")
    return cleaned


def _validate_display_name(display_name: str | None, fallback: str) -> str:
    cleaned = (display_name or "").strip()
    if not cleaned:
        return fallback
    if len(cleaned) > MAX_DISPLAY_NAME_LENGTH:
        raise AuthError(
            f"Display name must be at most {MAX_DISPLAY_NAME_LENGTH} characters.",
            code="invalid_display_name",
        )
    return cleaned


class LocalSqliteAuthProvider:
    """Device-local AuthProvider storing scrypt-hashed credentials in SQLite."""

    storage_scope: StorageScope = "local"
    disclosure: str = LOCAL_ACCOUNT_DISCLOSURE

    def __init__(self, database: Database) -> None:
        self.database = database
        self._current_session: AuthSession | None = None

    def sign_up(
        self,
        username: str,
        password: str,
        *,
        display_name: str | None = None,
        email: str | None = None,
        now: datetime | None = None,
    ) -> AuthSession:
        cleaned_username = _validate_username(username)
        validated_password = _validate_password(password)
        cleaned_email = _validate_email(email)
        cleaned_display_name = _validate_display_name(display_name, cleaned_username)

        password_hash, password_salt, algorithm = hash_password(validated_password)
        user_id = str(uuid.uuid4())
        timestamp = utc_now_iso(now)

        try:
            with self.database.connect() as conn:
                conn.execute(
                    """
                    INSERT INTO users (
                        id,
                        username,
                        username_normalized,
                        email,
                        email_normalized,
                        display_name,
                        password_hash,
                        password_salt,
                        hash_algorithm,
                        storage_scope,
                        created_at,
                        updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        user_id,
                        cleaned_username,
                        cleaned_username.casefold(),
                        cleaned_email,
                        cleaned_email.casefold() if cleaned_email else None,
                        cleaned_display_name,
                        password_hash,
                        password_salt,
                        algorithm,
                        self.storage_scope,
                        timestamp,
                        timestamp,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            message = str(exc).lower()
            if "email_normalized" in message:
                raise AuthError(
                    "An account with this email already exists on this device.",
                    code="email_taken",
                ) from exc
            raise AuthError(
                "This username is already taken on this device.",
                code="username_taken",
            ) from exc

        account = UserAccount(
            user_id=user_id,
            username=cleaned_username,
            display_name=cleaned_display_name,
            email=cleaned_email,
            owner_type="local_user",
            storage_scope=self.storage_scope,
            created_at=timestamp,
            updated_at=timestamp,
        )
        session = self._build_session(account)
        self._current_session = session
        return session

    def sign_in(self, identifier: str, password: str) -> AuthSession:
        cleaned_identifier = identifier.strip()
        if not cleaned_identifier or not password:
            raise AuthError(
                "Enter both your username/email and password.",
                code="missing_credentials",
            )
        normalized = cleaned_identifier.casefold()

        with self.database.connect() as conn:
            row = conn.execute(
                """
                SELECT id, username, email, display_name, password_hash,
                       password_salt, hash_algorithm, storage_scope,
                       created_at, updated_at
                FROM users
                WHERE username_normalized = ? OR email_normalized = ?
                """,
                (normalized, normalized),
            ).fetchone()

        if row is None or not verify_password(
            password,
            row["password_hash"],
            row["password_salt"],
            row["hash_algorithm"],
        ):
            raise AuthError(
                "Invalid username/email or password.",
                code="invalid_credentials",
            )

        account = self._row_to_account(row)
        session = self._build_session(account)
        self._current_session = session
        return session

    def sign_out(self) -> None:
        self._current_session = None

    def get_current_session(self) -> AuthSession | None:
        return self._current_session

    def _build_session(self, account: UserAccount) -> AuthSession:
        return AuthSession(
            owner_type=account.owner_type,
            owner_id=account.user_id,
            display_name=account.display_name,
            is_guest=False,
            storage_scope=account.storage_scope,
            account=account,
            disclosure=self.disclosure,
        )

    @staticmethod
    def _row_to_account(row: sqlite3.Row) -> UserAccount:
        return UserAccount(
            user_id=row["id"],
            username=row["username"],
            display_name=row["display_name"],
            email=row["email"],
            owner_type="local_user",
            storage_scope=row["storage_scope"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
