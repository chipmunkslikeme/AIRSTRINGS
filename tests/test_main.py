"""Tests for default-clean and optional debug display behavior."""

import unittest
from unittest.mock import patch

import numpy as np

from main import main


class MainTests(unittest.TestCase):
    def run_main(self, debug, diagnostics_enabled=False):
        with (
            patch("main.Camera") as camera_type,
            patch("main.HandTracker") as tracker_type,
            patch("main.StringManager") as string_manager_type,
            patch("main.cv2.namedWindow") as named_window,
            patch("main.cv2.setMouseCallback") as set_mouse_callback,
            patch("main.cv2.imshow"),
            patch("main.cv2.waitKey", return_value=ord("q")),
            patch("main.cv2.destroyAllWindows"),
            patch("main.cv2.putText") as draw_text,
        ):
            camera = camera_type.return_value
            camera.open.return_value = True
            camera.read.return_value = np.zeros((120, 160, 3), dtype=np.uint8)
            tracker = tracker_type.return_value
            tracker.process.return_value = ()
            tracker.pinch_start_threshold = 0.42
            tracker.pinch_release_threshold = 0.72
            tracker.tracking_loss_grace_ms = 450
            tracker.inference_fps = 30.0
            tracker.average_inference_ms = 5.0
            tracker.diagnostic_pinch_state = "IDLE"
            string_manager = string_manager_type.return_value

            result = main(
                debug=debug,
                diagnostics_enabled=diagnostics_enabled,
            )

        self.assertEqual(result, 0)
        named_window.assert_called_once()
        set_mouse_callback.assert_called_once()
        tracker.process.assert_called_once()
        string_manager.update.assert_called_once_with(())
        string_manager.draw.assert_called_once()
        texts = [call.args[1] for call in draw_text.call_args_list]
        return tracker, texts

    def test_normal_mode_does_not_draw_tracking_debug(self):
        tracker, texts = self.run_main(debug=False)

        tracker.draw_debug.assert_not_called()
        tracker.close.assert_called_once()
        self.assertFalse(
            any(
                status in text
                for text in texts
                for status in ("PINCHING", "OPEN", "NO HAND DETECTED")
            )
        )

    def test_debug_mode_draws_tracking_debug(self):
        tracker, _ = self.run_main(debug=True)

        tracker.draw_debug.assert_called_once()

    def test_diagnostics_can_run_without_landmark_overlay(self):
        with patch("main.PerformanceDiagnostics.draw") as draw_diagnostics:
            tracker, _ = self.run_main(
                debug=False,
                diagnostics_enabled=True,
            )

        tracker.draw_debug.assert_not_called()
        draw_diagnostics.assert_called_once()

    def test_no_key_does_not_delete_a_selected_string(self):
        with (
            patch("main.Camera") as camera_type,
            patch("main.HandTracker") as tracker_type,
            patch("main.StringManager") as string_manager_type,
            patch("main.cv2.namedWindow"),
            patch("main.cv2.setMouseCallback"),
            patch("main.cv2.imshow"),
            patch("main.cv2.waitKey", side_effect=(-1, ord("q"))),
            patch("main.cv2.destroyAllWindows"),
            patch("main.cv2.putText"),
        ):
            camera = camera_type.return_value
            camera.open.return_value = True
            camera.read.return_value = np.zeros((120, 160, 3), dtype=np.uint8)
            tracker = tracker_type.return_value
            tracker.process.return_value = ()
            string_manager = string_manager_type.return_value

            main()

        self.assertEqual(string_manager.update.call_count, 2)
        string_manager.delete_selected.assert_not_called()
        tracker.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
