"""Generate pre-filled GitHub Issues URLs and copyable feedback reports.

Uses the verified repository remote without inventing contact details or
collecting credentials. Structured behind FeedbackSink so a hosted endpoint can
be added later without changing the frontend.
"""

from __future__ import annotations

import platform
import sys
import webbrowser
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Protocol
from urllib.parse import urlencode

from app import APP_NAME, APP_VERSION


GITHUB_REPO_URL = "https://github.com/chipmunkslikeme/AIRSTRINGS"
GITHUB_NEW_ISSUE_URL = f"{GITHUB_REPO_URL}/issues/new"
MAX_TITLE_LENGTH = 120
MAX_MESSAGE_LENGTH = 4000


class FeedbackCategory(str, Enum):
    BUG = "bug"
    FEATURE = "feature"
    GENERAL = "general"


_CATEGORY_META: dict[FeedbackCategory, tuple[str, str]] = {
    FeedbackCategory.BUG: ("bug", "[Bug]"),
    FeedbackCategory.FEATURE: ("enhancement", "[Feature]"),
    FeedbackCategory.GENERAL: ("feedback", "[Feedback]"),
}


@dataclass(frozen=True)
class FeedbackSubmission:
    """Validated user feedback payload (no credentials or personal secrets)."""

    category: FeedbackCategory
    title: str
    message: str
    include_system_info: bool = True
    current_screen: str | None = None

    def __post_init__(self) -> None:
        cleaned_title = self.title.strip()
        cleaned_message = self.message.strip()
        if not cleaned_title:
            raise ValueError("Feedback title must not be empty.")
        if len(cleaned_title) > MAX_TITLE_LENGTH:
            raise ValueError(
                f"Feedback title must be at most {MAX_TITLE_LENGTH} characters."
            )
        if not cleaned_message:
            raise ValueError("Feedback message must not be empty.")
        if len(cleaned_message) > MAX_MESSAGE_LENGTH:
            raise ValueError(
                f"Feedback message must be at most {MAX_MESSAGE_LENGTH} characters."
            )
        object.__setattr__(self, "title", cleaned_title)
        object.__setattr__(self, "message", cleaned_message)


class FeedbackSink(Protocol):
    """Extensible interface for submitting feedback to an external target."""

    def submit(self, submission: FeedbackSubmission) -> dict[str, object]: ...


def collect_system_info(current_screen: str | None = None) -> dict[str, str]:
    """Collect safe, non-sensitive environment details for troubleshooting."""
    info = {
        "App": f"{APP_NAME} {APP_VERSION}",
        "OS": f"{platform.system()} {platform.release()}".strip(),
        "Python": sys.version.split()[0],
    }
    if current_screen:
        info["Screen"] = current_screen.strip()
    return info


def build_report_text(submission: FeedbackSubmission) -> str:
    """Build a plain Markdown report suitable for copying to the clipboard."""
    label, prefix = _CATEGORY_META[submission.category]
    lines = [
        f"## {prefix} {submission.title}",
        "",
        f"**Category:** {submission.category.value} (`{label}`)",
        "",
        "### Details",
        submission.message,
    ]
    if submission.include_system_info:
        lines.extend(["", "### Environment"])
        for key, value in collect_system_info(submission.current_screen).items():
            lines.append(f"- **{key}:** {value}")
    return "\n".join(lines)


def build_github_issue_url(
    submission: FeedbackSubmission,
    *,
    new_issue_url: str = GITHUB_NEW_ISSUE_URL,
) -> str:
    """Construct a pre-filled GitHub new-issue URL for this submission."""
    label, prefix = _CATEGORY_META[submission.category]
    full_title = f"{prefix} {submission.title}"
    body_lines = [submission.message]
    if submission.include_system_info:
        body_lines.extend(["", "### Environment"])
        for key, value in collect_system_info(submission.current_screen).items():
            body_lines.append(f"- **{key}:** {value}")
    query = urlencode(
        {
            "title": full_title,
            "body": "\n".join(body_lines),
            "labels": label,
        }
    )
    return f"{new_issue_url}?{query}"


class GitHubIssueFeedbackSink:
    """Opens a pre-filled GitHub Issue in the user's default web browser."""

    def __init__(
        self,
        *,
        new_issue_url: str = GITHUB_NEW_ISSUE_URL,
        opener: Callable[[str], bool] = webbrowser.open,
    ) -> None:
        self.new_issue_url = new_issue_url
        self._opener = opener

    def submit(self, submission: FeedbackSubmission) -> dict[str, object]:
        url = build_github_issue_url(
            submission,
            new_issue_url=self.new_issue_url,
        )
        report_markdown = build_report_text(submission)
        opened = bool(self._opener(url))
        return {
            "opened": opened,
            "url": url,
            "report_markdown": report_markdown,
        }
