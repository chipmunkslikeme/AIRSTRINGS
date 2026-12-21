"""Tests for GitHub Issues feedback URL generation and report text."""

import unittest
from urllib.parse import parse_qs, urlparse

from app.feedback.service import (
    GITHUB_NEW_ISSUE_URL,
    FeedbackCategory,
    FeedbackSubmission,
    GitHubIssueFeedbackSink,
    build_github_issue_url,
    build_report_text,
)


class FeedbackServiceTests(unittest.TestCase):
    def test_builds_prefilled_github_issue_url_for_actual_repo(self):
        submission = FeedbackSubmission(
            category=FeedbackCategory.BUG,
            title="Flicker jitter on resize",
            message="The logo flickered faster after resizing the window.",
            current_screen="main_menu",
        )
        url = build_github_issue_url(submission)
        parsed = urlparse(url)
        expected = urlparse(GITHUB_NEW_ISSUE_URL)
        self.assertEqual(parsed.scheme, expected.scheme)
        self.assertEqual(parsed.netloc, expected.netloc)
        self.assertEqual(parsed.path, expected.path)

        query = parse_qs(parsed.query)
        self.assertEqual(query["labels"], ["bug"])
        self.assertEqual(query["title"], ["[Bug] Flicker jitter on resize"])
        self.assertIn("main_menu", query["body"][0])
        self.assertIn("AIRSTRINGS", query["body"][0])

    def test_sink_uses_injected_opener_and_returns_copyable_markdown(self):
        opened_urls: list[str] = []

        def fake_opener(url: str) -> bool:
            opened_urls.append(url)
            return True

        sink = GitHubIssueFeedbackSink(opener=fake_opener)
        submission = FeedbackSubmission(
            category=FeedbackCategory.FEATURE,
            title="Add pentatonic scale",
            message="Would love a pentatonic mode.",
            include_system_info=False,
        )
        result = sink.submit(submission)
        self.assertTrue(result["opened"])
        self.assertEqual(len(opened_urls), 1)
        self.assertIn("[Feature] Add pentatonic scale", result["report_markdown"])
        self.assertNotIn("### Environment", result["report_markdown"])

    def test_report_text_omits_environment_when_disabled_and_validates_inputs(self):
        submission = FeedbackSubmission(
            category=FeedbackCategory.GENERAL,
            title="Great vibe",
            message="Love the pink and black direction.",
            include_system_info=False,
        )
        text = build_report_text(submission)
        self.assertIn("`feedback`", text)
        self.assertNotIn("### Environment", text)

        with self.assertRaises(ValueError):
            FeedbackSubmission(FeedbackCategory.BUG, "   ", "Details")
        with self.assertRaises(ValueError):
            FeedbackSubmission(FeedbackCategory.BUG, "Title", "   ")


if __name__ == "__main__":
    unittest.main()
