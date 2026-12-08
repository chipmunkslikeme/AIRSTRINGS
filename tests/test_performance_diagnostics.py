"""Tests for timestamp-based performance diagnostics and overlay labels."""

import unittest
from unittest.mock import patch

import numpy as np

from modules.hand_tracking import HandTrackingResult
from modules.performance_diagnostics import PerformanceDiagnostics


class PerformanceDiagnosticsTests(unittest.TestCase):
    def test_capture_fps_uses_timestamp_intervals(self):
        diagnostics = PerformanceDiagnostics()

        diagnostics.record_capture(1.0)
        diagnostics.record_capture(1.1)
        diagnostics.record_capture(1.2)

        self.assertAlmostEqual(diagnostics.capture_fps, 10.0)

    def test_overlay_reports_metrics_and_pinch_state(self):
        hand = HandTrackingResult(
            handedness="Left",
            landmarks=(),
            thumb_tip=(0.2, 0.3),
            index_tip=(0.25, 0.3),
            tip_distance=0.05,
            is_pinching=True,
            pinch_ratio=0.125,
            pinch_state="HOLDING",
        )
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)

        with patch("modules.performance_diagnostics.cv2.putText") as put_text:
            PerformanceDiagnostics.draw(
                frame,
                (hand,),
                capture_fps=29.8,
                mediapipe_fps=28.4,
                average_inference_ms=17.6,
            )

        labels = [call.args[1] for call in put_text.call_args_list]
        self.assertIn("Frame: 1280 x 720", labels)
        self.assertIn("Camera capture FPS: 29.8", labels)
        self.assertIn("MediaPipe FPS: 28.4", labels)
        self.assertIn("Avg inference: 17.6 ms", labels)
        self.assertIn("Hand detected: YES (1)", labels)
        self.assertIn("Left: pinch 0.125 | HOLDING", labels)

    def test_no_hand_overlay_includes_absence_and_retained_state(self):
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)

        with patch("modules.performance_diagnostics.cv2.putText") as put_text:
            PerformanceDiagnostics.draw(
                frame,
                (),
                capture_fps=0.0,
                mediapipe_fps=0.0,
                average_inference_ms=0.0,
                missing_hand_state="HOLDING",
            )

        labels = [call.args[1] for call in put_text.call_args_list]
        self.assertIn("Hand detected: NO", labels)
        self.assertIn("Pinch ratio: N/A | HOLDING", labels)


if __name__ == "__main__":
    unittest.main()
