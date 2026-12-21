"""JSON-safe bridge exposing Phase 1 AIRSTRINGS services to pywebview JS.

Every internal dependency is prefixed with '_' so pywebview only exposes the
intended public RPC methods to JavaScript.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from app import APP_NAME, APP_VERSION
from app.auth.guest_session import create_guest_session
from app.auth.local_sqlite import LocalSqliteAuthProvider
from app.auth.provider import AuthError, AuthSession
from app.feedback.service import (
    FeedbackCategory,
    FeedbackSink,
    FeedbackSubmission,
    GitHubIssueFeedbackSink,
    build_github_issue_url,
    build_report_text,
)
from app.paths import AppPaths, resolve_app_paths
from app.storage.arrangement_store import ArrangementRecord, ArrangementStore
from app.storage.database import Database
from app.storage.guest_history import GuestHistoryStore
from app.storage.preferences import PreferencesStore, UserPreferences
from app.themes.registry import ThemeManifest, ThemeRegistry


DEFAULT_BUILTIN_THEMES_DIR = (
    __import__("pathlib").Path(__file__).resolve().parent / "themes" / "manifests"
)

SHELL_ROUTES: tuple[str, ...] = (
    "shell",
    "welcome",
    "auth",
    "theme-select",
    "wip-notice",
    "main-menu",
    "my-strings",
    "settings",
    "profile",
)


def _serialize_session(session: AuthSession | None) -> dict[str, Any] | None:
    if session is None:
        return None
    account_data = None
    if session.account is not None:
        account_data = {
            "user_id": session.account.user_id,
            "username": session.account.username,
            "display_name": session.account.display_name,
            "email": session.account.email,
            "owner_type": session.account.owner_type,
            "storage_scope": session.account.storage_scope,
            "is_local_only": session.account.is_local_only,
            "created_at": session.account.created_at,
            "updated_at": session.account.updated_at,
        }
    return {
        "owner_type": session.owner_type,
        "owner_id": session.owner_id,
        "display_name": session.display_name,
        "is_guest": session.is_guest,
        "storage_scope": session.storage_scope,
        "disclosure": session.disclosure,
        "account": account_data,
    }


def _serialize_preferences(prefs: UserPreferences | None) -> dict[str, Any]:
    if prefs is None:
        return {"theme_id": None, "low_power_mode": False, "persisted": False}
    return {
        "theme_id": prefs.theme_id,
        "low_power_mode": prefs.low_power_mode,
        "updated_at": prefs.updated_at,
        "persisted": True,
    }


def _serialize_theme(manifest: ThemeManifest) -> dict[str, Any]:
    data = manifest.to_dict()
    data["css_variables"] = manifest.to_css_variables()
    return data


def _serialize_arrangement(record: ArrangementRecord) -> dict[str, Any]:
    data = record.to_dict()
    for raw_string, item in zip(data["strings"], record.strings):
        raw_string["color_hex"] = item.color_hex
    data["string_count"] = len(record.strings)
    return data


class AppAPI:
    """Public JS API surface exposed via pywebview's js_api."""

    def __init__(
        self,
        paths: AppPaths | None = None,
        *,
        feedback_sink: FeedbackSink | None = None,
        extra_theme_dirs: tuple[str, ...] = (),
        purge_on_init: bool = True,
        now: datetime | None = None,
    ) -> None:
        self._paths = paths if paths is not None else resolve_app_paths()
        self._paths.ensure_directories()

        self._database = Database(self._paths.db_path)
        self._database.initialize()

        self._auth = LocalSqliteAuthProvider(self._database)
        self._guest_history = GuestHistoryStore(self._database)
        self._arrangements = ArrangementStore(self._database)
        self._preferences = PreferencesStore(self._database)
        self._feedback_sink: FeedbackSink = (
            feedback_sink if feedback_sink is not None else GitHubIssueFeedbackSink()
        )

        search_dirs = [
            DEFAULT_BUILTIN_THEMES_DIR,
            self._paths.builtin_themes_dir,
            self._paths.user_themes_dir,
            *extra_theme_dirs,
        ]
        self._themes = ThemeRegistry(search_dirs)
        self._themes.refresh()

        self._session: AuthSession | None = None
        self._pending_theme_id: str | None = None
        self._pending_low_power_mode: bool = False
        self._purged_on_startup = (
            self._guest_history.purge_expired(now=now) if purge_on_init else 0
        )

    def health_check(self) -> dict[str, Any]:
        """Lightweight liveness check used by the frontend bridge and smoke tests."""
        return {
            "ok": True,
            "app_name": APP_NAME,
            "app_version": APP_VERSION,
            "schema_version": self._database.get_schema_version(),
        }

    def get_bootstrap(self) -> dict[str, Any]:
        """Return initial shell state, available themes, and active preferences."""
        themes = self._themes.refresh()
        serialized_themes = [_serialize_theme(item) for item in themes]
        prefs = self._current_preferences_dict()
        active_theme = self._resolve_active_theme(prefs["theme_id"], themes)

        return {
            "ok": True,
            "app": {
                "name": APP_NAME,
                "version": APP_VERSION,
                "data_dir": str(self._paths.data_dir),
            },
            "session": _serialize_session(self._session),
            "preferences": prefs,
            "themes": serialized_themes,
            "theme_errors": [
                {"path": path.name, "error": message}
                for path, message in self._themes.errors
            ],
            "active_theme": (
                _serialize_theme(active_theme) if active_theme is not None else None
            ),
            "purged_guest_history_count": self._purged_on_startup,
            "routes": list(SHELL_ROUTES),
            "auth_disclosure": self._auth.disclosure,
        }

    def list_themes(self) -> dict[str, Any]:
        themes = self._themes.refresh()
        return {
            "ok": True,
            "themes": [_serialize_theme(item) for item in themes],
            "errors": [
                {"path": path.name, "error": message}
                for path, message in self._themes.errors
            ],
        }

    def get_theme(self, theme_id: str) -> dict[str, Any]:
        manifest = self._themes.get(str(theme_id))
        if manifest is None:
            return {"ok": False, "error": f"Unknown theme '{theme_id}'."}
        return {"ok": True, "theme": _serialize_theme(manifest)}

    def set_theme(self, theme_id: str) -> dict[str, Any]:
        manifest = self._themes.get(str(theme_id))
        if manifest is None:
            return {"ok": False, "error": f"Unknown theme '{theme_id}'."}
        if self._session is None:
            self._pending_theme_id = manifest.theme_id
            prefs = self._current_preferences_dict()
        else:
            saved = self._preferences.set(
                owner_type=self._session.owner_type,
                owner_id=self._session.owner_id,
                theme_id=manifest.theme_id,
            )
            prefs = _serialize_preferences(saved)
        return {
            "ok": True,
            "active_theme": _serialize_theme(manifest),
            "preferences": prefs,
        }

    def set_low_power_mode(self, enabled: bool) -> dict[str, Any]:
        flag = bool(enabled)
        if self._session is None:
            self._pending_low_power_mode = flag
            prefs = self._current_preferences_dict()
        else:
            saved = self._preferences.set(
                owner_type=self._session.owner_type,
                owner_id=self._session.owner_id,
                low_power_mode=flag,
            )
            prefs = _serialize_preferences(saved)
        return {"ok": True, "preferences": prefs}

    def sign_up(
        self,
        username: str,
        password: str,
        display_name: str = "",
        email: str = "",
    ) -> dict[str, Any]:
        try:
            session = self._auth.sign_up(
                username,
                password,
                display_name=display_name or None,
                email=email or None,
            )
        except AuthError as exc:
            return {"ok": False, "code": exc.code, "error": str(exc)}
        self._session = session
        return {
            "ok": True,
            "session": _serialize_session(session),
            "preferences": self._current_preferences_dict(),
        }

    def sign_in(self, identifier: str, password: str) -> dict[str, Any]:
        try:
            session = self._auth.sign_in(identifier, password)
        except AuthError as exc:
            return {"ok": False, "code": exc.code, "error": str(exc)}
        self._session = session
        return {
            "ok": True,
            "session": _serialize_session(session),
            "preferences": self._current_preferences_dict(),
        }

    def continue_as_guest(self) -> dict[str, Any]:
        purged = self._guest_history.purge_expired()
        self._auth.sign_out()
        self._session = create_guest_session()
        return {
            "ok": True,
            "session": _serialize_session(self._session),
            "preferences": self._current_preferences_dict(),
            "purged_guest_history_count": purged,
        }

    def sign_out(self) -> dict[str, Any]:
        self._auth.sign_out()
        self._session = None
        return {"ok": True, "session": None}

    def list_arrangements(self) -> dict[str, Any]:
        session = self._session
        if session is None:
            return {"ok": False, "code": "not_signed_in", "error": "Select an account or guest session first."}
        records = self._arrangements.list_for_owner(
            owner_type=session.owner_type,
            owner_id=session.owner_id,
        )
        return {
            "ok": True,
            "arrangements": [_serialize_arrangement(item) for item in records],
        }

    def rename_arrangement(self, arrangement_id: str, new_name: str) -> dict[str, Any]:
        session = self._session
        if session is None:
            return {"ok": False, "code": "not_signed_in", "error": "Select an account or guest session first."}
        try:
            updated = self._arrangements.rename(
                arrangement_id,
                new_name,
                owner_type=session.owner_type,
                owner_id=session.owner_id,
            )
        except ValueError as exc:
            return {"ok": False, "code": "invalid_input", "error": str(exc)}
        if updated is None:
            return {"ok": False, "code": "not_found", "error": "Arrangement not found."}
        return {"ok": True, "arrangement": _serialize_arrangement(updated)}

    def duplicate_arrangement(
        self,
        arrangement_id: str,
        new_name: str | None = None,
    ) -> dict[str, Any]:
        session = self._session
        if session is None:
            return {"ok": False, "code": "not_signed_in", "error": "Select an account or guest session first."}
        try:
            copied = self._arrangements.duplicate(
                arrangement_id,
                owner_type=session.owner_type,
                owner_id=session.owner_id,
                new_name=new_name,
            )
        except ValueError as exc:
            return {"ok": False, "code": "invalid_input", "error": str(exc)}
        if copied is None:
            return {"ok": False, "code": "not_found", "error": "Arrangement not found."}
        return {"ok": True, "arrangement": _serialize_arrangement(copied)}

    def delete_arrangement(self, arrangement_id: str) -> dict[str, Any]:
        session = self._session
        if session is None:
            return {"ok": False, "code": "not_signed_in", "error": "Select an account or guest session first."}
        deleted = self._arrangements.delete(
            arrangement_id,
            owner_type=session.owner_type,
            owner_id=session.owner_id,
        )
        if not deleted:
            return {"ok": False, "code": "not_found", "error": "Arrangement not found."}
        return {"ok": True, "deleted_id": arrangement_id}

    def prepare_feedback(
        self,
        category: str,
        title: str,
        message: str,
        include_system_info: bool = True,
        current_screen: str | None = None,
    ) -> dict[str, Any]:
        try:
            submission = FeedbackSubmission(
                category=FeedbackCategory(category),
                title=title,
                message=message,
                include_system_info=bool(include_system_info),
                current_screen=current_screen,
            )
        except ValueError as exc:
            return {"ok": False, "code": "invalid_input", "error": str(exc)}
        return {
            "ok": True,
            "url": build_github_issue_url(submission),
            "report_markdown": build_report_text(submission),
        }

    def open_feedback_issue(
        self,
        category: str,
        title: str,
        message: str,
        include_system_info: bool = True,
        current_screen: str | None = None,
    ) -> dict[str, Any]:
        try:
            submission = FeedbackSubmission(
                category=FeedbackCategory(category),
                title=title,
                message=message,
                include_system_info=bool(include_system_info),
                current_screen=current_screen,
            )
        except ValueError as exc:
            return {"ok": False, "code": "invalid_input", "error": str(exc)}
        result = self._feedback_sink.submit(submission)
        return {"ok": True, **result}

    def _current_preferences_dict(self) -> dict[str, Any]:
        if self._session is None:
            return {
                "theme_id": self._pending_theme_id,
                "low_power_mode": self._pending_low_power_mode,
                "persisted": False,
            }
        stored = self._preferences.get(
            owner_type=self._session.owner_type,
            owner_id=self._session.owner_id,
        )
        return _serialize_preferences(stored)

    def _resolve_active_theme(
        self,
        preferred_id: str | None,
        themes: list[ThemeManifest],
    ) -> ThemeManifest | None:
        if preferred_id:
            found = self._themes.get(preferred_id)
            if found is not None:
                return found
        if themes:
            return themes[0]
        return None
