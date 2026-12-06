"""Tests for background hand tracking and debug-only visualization."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from modules.hand_tracking import HandTracker, LANDMARK_COUNT


def make_hand(thumb_index_distance: float, handedness: str = "Left", offset=(0.0, 0.0)):
    offset_x, offset_y = offset
    landmarks = [
        SimpleNamespace(x=0.25 + offset_x, y=0.3 + offset_y, z=0.0)
        for _ in range(LANDMARK_COUNT)
    ]
    landmarks[4] = SimpleNamespace(x=0.25 + offset_x, y=0.3 + offset_y, z=0.0)
    landmarks[8] = SimpleNamespace(
        x=0.25 + thumb_index_distance + offset_x,
        y=0.3 + offset_y,
        z=0.0,
    )
    landmarks[5] = SimpleNamespace(x=0.15 + offset_x, y=0.3 + offset_y, z=0.0)
    landmarks[17] = SimpleNamespace(x=0.55 + offset_x, y=0.3 + offset_y, z=0.0)
    category = SimpleNamespace(category_name=handedness, display_name=handedness)
    return landmarks, [category]


def make_detection(*hands):
    return SimpleNamespace(
        hand_landmarks=[hand[0] for hand in hands],
        handedness=[hand[1] for hand in hands],
    )


class HandTrackerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        model_path = Path(self.temp_dir.name) / "model.task"
        model_path.touch()
        self.detector = unittest.mock.Mock()
        self.create_detector = patch(
            "modules.hand_tracking.vision.HandLandmarker.create_from_options",
            return_value=self.detector,
        )
        self.detector_factory = self.create_detector.start()
        self.addCleanup(self.create_detector.stop)
        self.model_path = model_path
        self.tracker = HandTracker(model_path, max_hands=2)
        self.addCleanup(self.tracker.close)

    def tearDown(self):
        self.temp_dir.cleanup()

    def process(self, *hands):
        detection = make_detection(*hands)
        self.detector.detect_for_video.return_value = detection
        return self.tracker.process(np.zeros((80, 120, 3), dtype=np.uint8))

    def test_tracks_all_landmarks_and_pinch_release_hysteresis(self):
        pinching = self.process(make_hand(0.04))[0]
        held_in_hysteresis_band = self.process(make_hand(0.20))[0]
        released = self.process(make_hand(0.28))[0]

        self.assertEqual(len(pinching.landmarks), LANDMARK_COUNT)
        self.assertEqual(pinching.thumb_tip, (0.25, 0.3))
        self.assertEqual(pinching.index_tip, (0.29, 0.3))
        self.assertAlmostEqual(pinching.tip_distance, 0.06)
        self.assertTrue(pinching.is_pinching)
        self.assertTrue(held_in_hysteresis_band.is_pinching)
        self.assertFalse(released.is_pinching)

    def test_pinch_is_position_independent_across_frame(self):
        first_position = self.process(make_hand(0.16, offset=(0.0, 0.0)))[0]
        second_position = self.process(make_hand(0.16, offset=(0.4, 0.5)))[0]

        self.assertTrue(first_position.is_pinching)
        self.assertTrue(second_position.is_pinching)
        self.assertAlmostEqual(first_position.pinch_ratio, second_position.pinch_ratio)

    def test_pinch_threshold_is_configurable(self):
        tracker = HandTracker(
            self.model_path,
            pinch_threshold=0.5,
            release_threshold=0.7,
        )
        self.addCleanup(tracker.close)
        self.detector.detect_for_video.return_value = make_detection(make_hand(0.19))

        tracking = tracker.process(np.zeros((80, 120, 3), dtype=np.uint8))[0]

        self.assertTrue(tracking.is_pinching)

    def test_tracks_two_hands_with_independent_pinch_states(self):
        both = self.process(make_hand(0.04, "Left"), make_hand(0.32, "Right"))
        swapped = self.process(make_hand(0.32, "Left"), make_hand(0.04, "Right"))

        self.assertEqual(len(both), 2)
        self.assertEqual([len(hand.landmarks) for hand in both], [LANDMARK_COUNT] * 2)
        self.assertEqual([hand.handedness for hand in both], ["Left", "Right"])
        self.assertEqual([hand.is_pinching for hand in both], [True, False])
        self.assertEqual([hand.is_pinching for hand in swapped], [False, True])

    def test_disappearing_hands_clear_only_their_own_pinch_state(self):
        self.process(make_hand(0.04, "Left"), make_hand(0.04, "Right"))
        only_right = self.process(make_hand(0.20, "Right"))
        left_reappears = self.process(make_hand(0.20, "Left"))

        self.assertEqual([hand.handedness for hand in only_right], ["Right"])
        self.assertTrue(only_right[0].is_pinching)
        self.assertEqual([hand.handedness for hand in left_reappears], ["Left"])
        self.assertFalse(left_reappears[0].is_pinching)

    def test_no_hands_resets_all_pinch_states(self):
        self.process(make_hand(0.04, "Left"), make_hand(0.04, "Right"))
        missing = self.process()
        reopened = self.process(make_hand(0.20, "Left"), make_hand(0.20, "Right"))

        self.assertEqual(missing, ())
        self.assertEqual([hand.is_pinching for hand in reopened], [False, False])

    def test_debug_draws_landmarks_connections_and_gesture(self):
        tracking = self.process(make_hand(0.04, "Left"), make_hand(0.32, "Right"))
        frame = np.zeros((80, 120, 3), dtype=np.uint8)

        with (
            patch("modules.hand_tracking.cv2.line") as draw_line,
            patch("modules.hand_tracking.cv2.circle") as draw_circle,
            patch("modules.hand_tracking.cv2.putText") as draw_text,
        ):
            HandTracker.draw_debug(frame, tracking)

        self.assertEqual(draw_line.call_count, 42)
        self.assertEqual(draw_circle.call_count, LANDMARK_COUNT * 2)
        text = [call.args[1] for call in draw_text.call_args_list]
        self.assertIn("LEFT: PINCHING", text[0])
        self.assertIn("RIGHT: NOT PINCHING", text[1])
        self.assertIn("tip distance", text[0])
        self.assertIn(f"{tracking[0].tip_distance:.3f}", text[0])

    def test_no_hand_status_is_only_part_of_debug_drawing(self):
        frame = np.zeros((80, 120, 3), dtype=np.uint8)
        with patch("modules.hand_tracking.cv2.putText") as draw_text:
            HandTracker.draw_debug(frame, ())

        self.assertIn("NO HAND DETECTED", draw_text.call_args.args[1])

    def test_missing_model_reports_setup_instructions(self):
        missing = Path(self.temp_dir.name) / "missing.task"
        with self.assertRaisesRegex(FileNotFoundError, "README.md"):
            HandTracker(missing)

    def test_tracker_is_configured_for_two_hands_by_default(self):
        options = self.detector_factory.call_args.args[0]

        self.assertEqual(options.num_hands, 2)

    def test_tracker_rejects_more_than_two_hands(self):
        with self.assertRaisesRegex(ValueError, "max_hands must be 1 or 2"):
            HandTracker(self.model_path, max_hands=3)


if __name__ == "__main__":
    unittest.main()
