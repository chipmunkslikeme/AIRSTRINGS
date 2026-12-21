"""Discover, validate, and serve modular AIRSTRINGS theme manifests.

Themes are stored as standalone JSON token files so visual designs can be
created, edited, or swapped later without rewriting application code.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any


THEME_SCHEMA_VERSION = 1
REQUIRED_TOKEN_GROUPS: tuple[str, ...] = (
    "surfaces",
    "accents",
    "typography",
    "controls",
    "instrument",
    "effects",
)
_THEME_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{1,48}$")


class ThemeValidationError(ValueError):
    """Raised when a theme manifest file does not match the contract."""


@dataclass(frozen=True)
class ThemeManifest:
    """Validated theme definition ready for CSS variables or backend hooks."""

    theme_id: str
    name: str
    description: str
    schema_version: int
    is_draft: bool
    source_path: Path | None
    tokens: dict[str, dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.theme_id,
            "name": self.name,
            "description": self.description,
            "schema_version": self.schema_version,
            "is_draft": self.is_draft,
            "tokens": self.tokens,
        }

    def to_css_variables(self) -> dict[str, str]:
        """Flatten nested theme tokens into '--as-<group>-<key>' CSS vars."""
        variables: dict[str, str] = {}
        for group_name, values in self.tokens.items():
            for key, value in values.items():
                if isinstance(value, (str, int, float)) and not isinstance(value, bool):
                    css_name = (
                        f"--as-{group_name.replace('_', '-')}-{key.replace('_', '-')}"
                    )
                    variables[css_name] = str(value)
        return variables


def validate_theme_manifest(
    data: dict[str, Any],
    *,
    source_path: Path | None = None,
) -> ThemeManifest:
    """Validate a parsed theme manifest dict and return a ThemeManifest."""
    if not isinstance(data, dict):
        raise ThemeValidationError("Theme manifest must be a JSON object.")

    theme_id = data.get("id")
    if not isinstance(theme_id, str) or not _THEME_ID_PATTERN.match(theme_id):
        raise ThemeValidationError(
            "Theme 'id' must be 2-49 lowercase alphanumeric, '_' or '-' characters."
        )

    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ThemeValidationError("Theme 'name' must be a non-empty string.")

    description = data.get("description", "")
    if not isinstance(description, str):
        raise ThemeValidationError("Theme 'description' must be a string.")

    schema_version = data.get("schema_version", THEME_SCHEMA_VERSION)
    if isinstance(schema_version, bool) or not isinstance(schema_version, int) or schema_version < 1:
        raise ThemeValidationError("Theme 'schema_version' must be a positive integer.")

    is_draft = data.get("is_draft", False)
    if not isinstance(is_draft, bool):
        raise ThemeValidationError("Theme 'is_draft' must be a boolean.")

    tokens = data.get("tokens")
    if not isinstance(tokens, dict):
        raise ThemeValidationError("Theme 'tokens' must be a JSON object.")

    normalized_tokens: dict[str, dict[str, Any]] = {}
    for group in REQUIRED_TOKEN_GROUPS:
        group_values = tokens.get(group)
        if not isinstance(group_values, dict):
            raise ThemeValidationError(
                f"Theme 'tokens.{group}' must be a JSON object."
            )
        normalized_tokens[group] = dict(group_values)

    # Preserve any extra future token groups without breaking validation.
    for group, group_values in tokens.items():
        if group not in normalized_tokens and isinstance(group_values, dict):
            normalized_tokens[group] = dict(group_values)

    return ThemeManifest(
        theme_id=theme_id,
        name=name.strip(),
        description=description.strip(),
        schema_version=schema_version,
        is_draft=is_draft,
        source_path=source_path,
        tokens=normalized_tokens,
    )


def load_theme_file(path: Path) -> ThemeManifest:
    """Read and validate a single JSON theme manifest file."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ThemeValidationError(f"Failed to read theme '{path.name}': {exc}") from exc
    return validate_theme_manifest(raw, source_path=path.resolve())


class ThemeRegistry:
    """Loads themes from one or more directories (later dirs override earlier)."""

    def __init__(self, search_dirs: Iterable[Path | str] = ()) -> None:
        self.search_dirs: tuple[Path, ...] = tuple(
            Path(directory).expanduser().resolve() for directory in search_dirs
        )
        self._themes: dict[str, ThemeManifest] = {}
        self._errors: list[tuple[Path, str]] = []

    @property
    def errors(self) -> tuple[tuple[Path, str], ...]:
        """Validation errors encountered during the latest refresh()."""
        return tuple(self._errors)

    def refresh(self) -> list[ThemeManifest]:
        """Scan search directories for '*.json' theme manifests."""
        self._themes.clear()
        self._errors.clear()

        for directory in self.search_dirs:
            if not directory.is_dir():
                continue
            for candidate in sorted(directory.glob("*.json")):
                if candidate.name.endswith(".schema.json"):
                    continue
                try:
                    manifest = load_theme_file(candidate)
                except ThemeValidationError as exc:
                    self._errors.append((candidate, str(exc)))
                    continue
                self._themes[manifest.theme_id] = manifest
        return self.list_themes()

    def list_themes(self) -> list[ThemeManifest]:
        return list(self._themes.values())

    def get(self, theme_id: str) -> ThemeManifest | None:
        return self._themes.get(theme_id)

    def register(self, manifest: ThemeManifest) -> None:
        """Programmatically register a validated ThemeManifest."""
        self._themes[manifest.theme_id] = manifest
