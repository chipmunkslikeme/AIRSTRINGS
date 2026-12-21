"""Guest session creation with clear separation from registered accounts."""

from __future__ import annotations

from app.auth.provider import AuthSession


DEFAULT_GUEST_ID = "guest-local"
DEFAULT_GUEST_DISPLAY_NAME = "Guest"
GUEST_HISTORY_DISCLOSURE = (
    "Guest activity history is temporary and automatically cleared after 7 days. "
    "Saved string arrangements are stored separately on this device."
)


def create_guest_session(
    guest_id: str = DEFAULT_GUEST_ID,
    display_name: str = DEFAULT_GUEST_DISPLAY_NAME,
) -> AuthSession:
    """Create a local guest session without requiring an account."""
    cleaned_id = guest_id.strip()
    if not cleaned_id:
        raise ValueError("guest_id must not be empty.")
    cleaned_name = display_name.strip() or DEFAULT_GUEST_DISPLAY_NAME
    return AuthSession(
        owner_type="guest",
        owner_id=cleaned_id,
        display_name=cleaned_name,
        is_guest=True,
        storage_scope="local",
        account=None,
        disclosure=GUEST_HISTORY_DISCLOSURE,
    )
