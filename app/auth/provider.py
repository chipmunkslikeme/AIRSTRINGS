"""Abstract AuthProvider contract and shared account/session types."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol


OwnerType = Literal["guest", "local_user", "cloud_user"]
StorageScope = Literal["local", "cloud"]

LOCAL_ACCOUNT_DISCLOSURE = (
    "Accounts are currently stored locally on this device only. "
    "Cloud authentication and cross-device sync are not enabled yet."
)


class AuthError(Exception):
    """Raised when authentication or account creation fails."""

    def __init__(self, message: str, *, code: str = "auth_error") -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class UserAccount:
    """Public representation of an authenticated user (no credentials)."""

    user_id: str
    username: str
    display_name: str
    email: str | None
    owner_type: OwnerType
    storage_scope: StorageScope
    created_at: str
    updated_at: str

    @property
    def is_local_only(self) -> bool:
        return self.storage_scope == "local"

    @property
    def disclosure(self) -> str | None:
        return LOCAL_ACCOUNT_DISCLOSURE if self.is_local_only else None


@dataclass(frozen=True)
class AuthSession:
    """Active application session for either a registered user or a guest."""

    owner_type: OwnerType
    owner_id: str
    display_name: str
    is_guest: bool
    storage_scope: StorageScope
    account: UserAccount | None = None
    disclosure: str | None = None


class AuthProvider(Protocol):
    """Interface implemented by local SQLite auth and future cloud providers."""

    storage_scope: StorageScope
    disclosure: str

    def sign_up(
        self,
        username: str,
        password: str,
        *,
        display_name: str | None = None,
        email: str | None = None,
    ) -> AuthSession: ...

    def sign_in(self, identifier: str, password: str) -> AuthSession: ...

    def sign_out(self) -> None: ...

    def get_current_session(self) -> AuthSession | None: ...
