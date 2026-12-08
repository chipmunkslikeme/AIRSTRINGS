"""Tests for background hand tracking and debug-only visualization."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from modules.hand_tracking import HandTracker, LANDMARK_COUNT, PinchDetector


def make_hand(
    thumb_index_distance: float,
    handedness: str = "Left",
    offset=(0.0, 0.0),
    confidence: float = 0.95,
    palm_scale: float = 1.0,
):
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
    landmarks[5] = SimpleNamespace(
        x=0.25 - 0.1 * palm_scale + offset_x,
        y=0.3 + offset_y,
        z=0.0,
    )
    landmarks[17] = SimpleNamespace(
        x=0.25 + 0.3 * palm_scale + offset_x,
        y=0.3 + offset_y,
        z=0.0,
    )
    category = SimpleNamespace(
        category_name=handedness,
        display_name=handedness,
        score=confidence,
    )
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
        for _ in range(3):
            pinching = self.process(make_hand(0.04))[0]
        held_in_hysteresis_band = self.process(make_hand(0.20))[0]
        for _ in range(3):
            released = self.process(make_hand(0.40))[0]

        self.assertEqual(len(pinching.landmarks), LANDMARK_COUNT)
        self.assertEqual(pinching.thumb_tip, (0.25, 0.3))
        self.assertEqual(pinching.index_tip, (0.29, 0.3))
        self.assertAlmostEqual(pinching.tip_distance, 0.06)
        self.assertTrue(pinching.is_pinching)
        self.assertTrue(held_in_hysteresis_band.is_pinching)
        self.assertFalse(released.is_pinching)

    def test_pinch_is_position_independent_across_frame(self):
        for _ in range(3):
            first_position = self.process(make_hand(0.16, offset=(0.0, 0.0)))[0]
        for _ in range(3):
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

        for _ in range(3):
            tracking = tracker.process(np.zeros((80, 120, 3), dtype=np.uint8))[0]

        self.assertTrue(tracking.is_pinching)

    def test_tracks_two_hands_with_independent_pinch_states(self):
        for _ in range(3):
            both = self.process(make_hand(0.04, "Left"), make_hand(0.32, "Right"))
        for _ in range(6):
            swapped = self.process(make_hand(0.32, "Left"), make_hand(0.04, "Right"))

        self.assertEqual(len(both), 2)
        self.assertEqual([len(hand.landmarks) for hand in both], [LANDMARK_COUNT] * 2)
        self.assertEqual([hand.handedness for hand in both], ["Left", "Right"])
        self.assertEqual([hand.is_pinching for hand in both], [True, False])
        self.assertEqual([hand.is_pinching for hand in swapped], [False, True])

    def test_disappearing_hands_clear_only_their_own_pinch_state(self):
        for _ in range(3):
            self.process(make_hand(0.04, "Left"), make_hand(0.04, "Right"))
        only_right = self.process(make_hand(0.20, "Right"))
        left_reappears = self.process(make_hand(0.20, "Left"))

        self.assertEqual([hand.handedness for hand in only_right], ["Right"])
        self.assertTrue(only_right[0].is_pinching)
        self.assertEqual([hand.handedness for hand in left_reappears], ["Left"])
        self.assertTrue(left_reappears[0].is_pinching)

    def test_short_no_hand_gap_preserves_pinch_state(self):
        for _ in range(3):
            self.process(make_hand(0.04, "Left"), make_hand(0.04, "Right"))
        missing = self.process()
        reopened = self.process(make_hand(0.20, "Left"), make_hand(0.20, "Right"))

        self.assertEqual(missing, ())
        self.assertEqual([hand.is_pinching for hand in reopened], [True, True])

    def test_long_no_hand_gap_resets_pinch_state(self):
        for _ in range(3):
            self.process(make_hand(0.04))
        elapsed_ms = self.tracker._last_timestamp_ms + 500
        with patch(
            "modules.hand_tracking.time.monotonic_ns",
            return_value=elapsed_ms * 1_000_000,
        ):
            self.process()
        reopened = self.process(make_hand(0.20))[0]

        self.assertFalse(reopened.is_pinching)

    def test_pinch_requires_three_stable_frames_and_uses_release_hysteresis(self):
        detector = PinchDetector(0.45, 0.60, confirmation_frames=3)

        self.assertFalse(detector.update("left", 0.4, 1))
        self.assertFalse(detector.update("left", 0.4, 2))
        self.assertTrue(detector.update("left", 0.4, 3))
        self.assertTrue(detector.update("left", 0.55, 4))
        self.assertTrue(detector.update("left", 0.7, 5))
        self.assertTrue(detector.update("left", 0.7, 6))
        self.assertFalse(detector.update("left", 0.7, 7))

    def test_release_requires_three_frames_beyond_release_threshold(self):
        detector = PinchDetector(
            0.42,
            0.72,
            confirmation_frames=3,
            release_confirmation_frames=3,
        )
        for timestamp in range(3):
            is_pinching = detector.update("left", 0.2, timestamp)
        self.assertTrue(is_pinching)

        self.assertTrue(detector.update("left", 0.8, 3))
        self.assertTrue(detector.is_release_pending("left"))
        self.assertTrue(detector.update("left", 0.8, 4))
        self.assertTrue(detector.update("left", 0.7, 5))
        self.assertFalse(detector.is_release_pending("left"))
        self.assertTrue(detector.update("left", 0.8, 6))
        self.assertTrue(detector.update("left", 0.8, 7))
        self.assertFalse(detector.update("left", 0.8, 8))
        self.assertEqual(detector.diagnostic_state("left"), "RELEASED")
        self.assertFalse(detector.update("left", 0.8, 9))
        self.assertEqual(detector.diagnostic_state("left"), "IDLE")

    def test_pinch_diagnostic_state_reports_starting_and_holding(self):
        detector = PinchDetector(0.42, 0.72, confirmation_frames=3)

        self.assertEqual(detector.diagnostic_state("left"), "IDLE")
        detector.update("left", 0.2, 1)
        self.assertEqual(detector.diagnostic_state("left"), "STARTING")
        detector.update("left", 0.2, 2)
        detector.update("left", 0.2, 3)
        self.assertEqual(detector.diagnostic_state("left"), "HOLDING")

    def test_distance_is_normalized_to_palm_size(self):
        smaller_hand = self.process(
            make_hand(0.04, palm_scale=1.0)
        )[0]
        larger_hand = self.process(
            make_hand(0.08, palm_scale=2.0)
        )[0]

        self.assertAlmostEqual(smaller_hand.pinch_ratio, larger_hand.pinch_ratio)

    def test_landmark_positions_are_smoothed(self):
        self.process(make_hand(0.16))
        smoothed = self.process(make_hand(0.16, offset=(0.4, 0.5)))[0]

        self.assertAlmostEqual(smoothed.thumb_tip[0], 0.25 + 0.4 * 0.65)
        self.assertAlmostEqual(smoothed.thumb_tip[1], 0.3 + 0.5 * 0.65)

    def test_inference_timing_measures_the_mediapipe_call(self):
        with patch(
            "modules.hand_tracking.time.perf_counter",
            side_effect=(1.0, 1.012, 1.1, 1.12),
        ):
            self.process()
            self.process()

        self.assertAlmostEqual(self.tracker.average_inference_ms, 16.0)
        self.assertAlmostEqual(self.tracker.inference_fps, 1 / 0.108)

    def test_low_confidence_does_not_confirm_a_pinch(self):
        for _ in range(4):
            tracking = self.process(make_hand(0.04, confidence=0.2))[0]

        self.assertFalse(tracking.is_pinching)

    def test_handedness_confidence_gate_can_be_tuned_for_distance(self):
        tracker = HandTracker(
            self.model_path,
            min_handedness_confidence=0.25,
        )
        self.addCleanup(tracker.close)
        self.detector.detect_for_video.return_value = make_detection(
            make_hand(0.04, confidence=0.3)
        )
        for _ in range(3):
            tracking = tracker.process(np.zeros((80, 120, 3), dtype=np.uint8))[0]

        self.assertTrue(tracking.is_pinching)

    def test_debug_draws_landmarks_connections_and_gesture(self):
        for _ in range(3):
            tracking = self.process(
                make_hand(0.04, "Left"),
                make_hand(0.32, "Right"),
            )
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
        self.assertEqual(options.min_hand_detection_confidence, 0.45)
        self.assertEqual(options.min_hand_presence_confidence, 0.45)
        self.assertEqual(options.min_tracking_confidence, 0.45)

    def test_tracker_rejects_more_than_two_hands(self):
        with self.assertRaisesRegex(ValueError, "max_hands must be 1 or 2"):
            HandTracker(self.model_path, max_hands=3)


if __name__ == "__main__":
    unittest.main()
