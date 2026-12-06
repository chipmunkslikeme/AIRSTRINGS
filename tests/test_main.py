"""Tests for default-clean and optional debug display behavior."""

import unittest
from unittest.mock import patch

import numpy as np

from main import main


class MainTests(unittest.TestCase):
    def run_main(self, debug):
        with (
            patch("main.Camera") as camera_type,
            patch("main.HandTracker") as tracker_type,
            patch("main.cv2.imshow"),
            patch("main.cv2.waitKey", return_value=ord("q")),
            patch("main.cv2.destroyAllWindows"),
            patch("main.cv2.putText") as draw_text,
        ):
            camera = camera_type.return_value
            camera.open.return_value = True
            camera.read.return_value = np.zeros((120, 160, 3), dtype=np.uint8)
            tracker = tracker_type.return_value

            result = main(debug=debug)

        self.assertEqual(result, 0)
        tracker.process.assert_called_once()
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


if __name__ == "__main__":
    unittest.main()
