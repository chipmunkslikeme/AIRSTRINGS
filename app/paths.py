"""Runtime data paths kept outside the repository and OneDrive sync."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from app import APP_NAME


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_USER_THEMES_SUBDIR = "themes"
DEFAULT_LOGS_SUBDIR = "logs"
DEFAULT_DATABASE_FILENAME = "airstrings.db"


@dataclass(frozen=True)
class AppPaths:
    """Resolved filesystem paths for AIRSTRINGS desktop runtime data."""

    data_dir: Path
    db_path: Path
    logs_dir: Path
    user_themes_dir: Path
    builtin_themes_dir: Path

    def ensure_directories(self) -> None:
        """Create writable runtime directories if they do not exist."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.user_themes_dir.mkdir(parents=True, exist_ok=True)


def default_data_dir() -> Path:
    """Return the OS-appropriate per-user local data directory."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / APP_NAME
    xdg_data_home = os.environ.get("XDG_DATA_HOME")
    if xdg_data_home:
        return Path(xdg_data_home) / APP_NAME.lower()
    return Path.home() / ".local" / "share" / APP_NAME.lower()


def resolve_app_paths(
    data_dir: Path | str | None = None,
    *,
    builtin_themes_dir: Path | str | None = None,
) -> AppPaths:
    """Build an AppPaths object with optional overrides for testing."""
    resolved_data_dir = (
        Path(data_dir).expanduser().resolve()
        if data_dir is not None
        else default_data_dir().resolve()
    )
    resolved_builtin_themes = (
        Path(builtin_themes_dir).expanduser().resolve()
        if builtin_themes_dir is not None
        else (REPO_ROOT / "frontend" / "themes").resolve()
    )
    return AppPaths(
        data_dir=resolved_data_dir,
        db_path=resolved_data_dir / DEFAULT_DATABASE_FILENAME,
        logs_dir=resolved_data_dir / DEFAULT_LOGS_SUBDIR,
        user_themes_dir=resolved_data_dir / DEFAULT_USER_THEMES_SUBDIR,
        builtin_themes_dir=resolved_builtin_themes,
    )
