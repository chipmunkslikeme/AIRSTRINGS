"""Tests for index-fingertip crossings of completed strings."""

import unittest

from modules.hand_tracking import HandTrackingResult
from modules.pluck_detection import PluckDetector, PluckEvent
from modules.string_creation import StringSegment


FRAME_WIDTH = 640
FRAME_HEIGHT = 480


def make_hand(
    position: tuple[float, float],
    handedness: str = "Left",
    *,
    pinching: bool = False,
    confidence: float = 0.95,
    release_pending: bool = False,
    pinch_state: str = "IDLE",
) -> HandTrackingResult:
    return HandTrackingResult(
        handedness=handedness,
        landmarks=(),
        thumb_tip=position,
        index_tip=position,
        tip_distance=0.0,
        is_pinching=pinching,
        pinch_ratio=0.0,
        confidence=confidence,
        pinch_release_pending=release_pending,
        pinch_state=pinch_state,
    )


def horizontal_string(
    y: float = 0.5,
    string_id: int = 1,
    start_x: float = 0.2,
    end_x: float = 0.8,
) -> StringSegment:
    return StringSegment((start_x, y), (end_x, y), string_id)


class PluckDetectorTests(unittest.TestCase):
    def setUp(self):
        self.detector = PluckDetector()

    def update(
        self,
        hands=(),
        strings=(),
        *,
        active_hand_ids=(),
        now=0.0,
    ):
        return self.detector.update(
            hands,
            strings,
            FRAME_WIDTH,
            FRAME_HEIGHT,
            active_hand_ids=active_hand_ids,
            now=now,
        )

    def test_horizontal_string_crosses_in_both_directions(self):
        string = horizontal_string()

        self.update((make_hand((0.5, 0.4)),), (string,), now=0.0)
        downward = self.update(
            (make_hand((0.5, 0.6)),),
            (string,),
            now=0.05,
        )
        self.assertEqual(len(downward), 1)
        self.assertEqual(downward[0].string_id, string.string_id)
        self.assertEqual(downward[0].handedness, "Left")
        self.assertAlmostEqual(downward[0].position[0], 320)
        self.assertAlmostEqual(downward[0].position[1], 240)
        self.assertEqual(downward[0].occurred_at, 0.05)

        self.update((make_hand((0.5, 0.65)),), (string,), now=0.1)
        upward = self.update(
            (make_hand((0.5, 0.4)),),
            (string,),
            now=0.3,
        )
        self.assertEqual(len(upward), 1)
        self.assertEqual(upward[0].string_id, string.string_id)

    def test_pluck_event_intensity_is_finite_and_normalized(self):
        for intensity in (float("nan"), float("inf"), -0.01, 1.01):
            with self.subTest(intensity=intensity):
                with self.assertRaises(ValueError):
                    PluckEvent("Left", 1, (10.0, 20.0), intensity)

        self.assertEqual(PluckEvent("Left", 1, (10.0, 20.0)).intensity, 0.0)
        self.assertEqual(
            PluckEvent("Left", 1, (10.0, 20.0), 1.0).intensity,
            1.0,
        )
        with self.assertRaises(ValueError):
            PluckEvent("Left", 1, (10.0, 20.0), occurred_at=float("nan"))

    def test_faster_crossing_has_higher_normalized_intensity(self):
        string = horizontal_string()

        def cross_in(elapsed):
            detector = PluckDetector()
            detector.update(
                (make_hand((0.5, 0.48)),),
                (string,),
                FRAME_WIDTH,
                FRAME_HEIGHT,
                now=0.0,
            )
            return detector.update(
                (make_hand((0.5, 0.52)),),
                (string,),
                FRAME_WIDTH,
                FRAME_HEIGHT,
                now=elapsed,
            )[0]

        fast = cross_in(0.03)
        slow = cross_in(0.2)

        self.assertGreater(fast.intensity, slow.intensity)
        self.assertGreaterEqual(slow.intensity, 0.0)
        self.assertLessEqual(fast.intensity, 1.0)

    def test_intensity_is_capped_and_weighted_by_tracking_confidence(self):
        string = horizontal_string()

        def cross_with_confidence(confidence):
            detector = PluckDetector()
            detector.update(
                (make_hand((0.5, 0.1), confidence=confidence),),
                (string,),
                FRAME_WIDTH,
                FRAME_HEIGHT,
                now=0.0,
            )
            return detector.update(
                (make_hand((0.5, 0.9), confidence=confidence),),
                (string,),
                FRAME_WIDTH,
                FRAME_HEIGHT,
                now=0.03,
            )[0]

        confident = cross_with_confidence(1.0)
        uncertain = cross_with_confidence(0.4)

        self.assertEqual(confident.intensity, 1.0)
        self.assertLess(uncertain.intensity, confident.intensity)
        self.assertGreaterEqual(uncertain.intensity, 0.0)

    def test_fast_crossings_are_detected_in_both_directions(self):
        string = horizontal_string()

        self.update((make_hand((0.5, 0.2)),), (string,), now=0.0)
        first = self.update(
            (make_hand((0.5, 0.8)),),
            (string,),
            now=0.03,
        )
        self.assertEqual([event.string_id for event in first], [string.string_id])

        self.update((make_hand((0.5, 0.9)),), (string,), now=0.06)
        reverse = self.update(
            (make_hand((0.5, 0.1)),),
            (string,),
            now=0.21,
        )
        self.assertEqual([event.string_id for event in reverse], [string.string_id])

    def test_slow_crossing_is_detected_after_moving_through_deadband(self):
        string = horizontal_string()
        positions = (0.45, 0.485, 0.5, 0.515)

        for index, y in enumerate(positions):
            events = self.update(
                (make_hand((0.5, y)),),
                (string,),
                now=index * 0.1,
            )

        self.assertEqual([event.string_id for event in events], [string.string_id])

    def test_jitter_and_uncertain_points_do_not_trigger_crossings(self):
        string = horizontal_string()
        self.update((make_hand((0.5, 0.495)),), (string,), now=0.0)
        jitter = self.update(
            (make_hand((0.5, 0.505)),),
            (string,),
            now=0.05,
        )
        self.assertEqual(jitter, ())

        low_confidence_detector = PluckDetector()
        first = make_hand((0.5, 0.49), confidence=0.4)
        second = make_hand((0.5, 0.51), confidence=0.4)
        low_confidence_detector.update(
            (first,),
            (string,),
            FRAME_WIDTH,
            FRAME_HEIGHT,
            now=0.0,
        )
        uncertain = low_confidence_detector.update(
            (second,),
            (string,),
            FRAME_WIDTH,
            FRAME_HEIGHT,
            now=0.05,
        )
        self.assertEqual(uncertain, ())

    def test_long_sample_gap_reinitializes_instead_of_sweeping(self):
        string = horizontal_string()
        self.update((make_hand((0.5, 0.4)),), (string,), now=0.0)

        after_gap = self.update(
            (make_hand((0.5, 0.6)),),
            (string,),
            now=0.31,
        )
        self.assertEqual(after_gap, ())
        next_crossing = self.update(
            (make_hand((0.5, 0.4)),),
            (string,),
            now=0.36,
        )
        self.assertEqual(len(next_crossing), 1)

    def test_vertical_string_crossing(self):
        string = StringSegment((0.5, 0.2), (0.5, 0.8), 3)

        self.update((make_hand((0.4, 0.5)),), (string,), now=0.0)
        events = self.update(
            (make_hand((0.6, 0.5)),),
            (string,),
            now=0.05,
        )

        self.assertEqual([event.string_id for event in events], [3])

    def test_diagonal_string_crossing(self):
        string = StringSegment((0.2, 0.2), (0.8, 0.8), 4)

        self.update((make_hand((0.5, 0.7)),), (string,), now=0.0)
        events = self.update(
            (make_hand((0.5, 0.3)),),
            (string,),
            now=0.05,
        )

        self.assertEqual([event.string_id for event in events], [4])

    def test_nearby_movement_without_a_crossing_is_ignored(self):
        string = horizontal_string()

        self.update((make_hand((0.5, 0.49)),), (string,), now=0.0)
        events = self.update(
            (make_hand((0.5, 0.495)),),
            (string,),
            now=0.05,
        )

        self.assertEqual(events, ())

    def test_deadband_allows_a_real_crossing_to_settle_on_the_other_side(self):
        string = horizontal_string()

        self.update((make_hand((0.5, 0.48)),), (string,), now=0.0)
        self.update((make_hand((0.5, 0.5)),), (string,), now=0.05)
        events = self.update(
            (make_hand((0.5, 0.52)),),
            (string,),
            now=0.1,
        )

        self.assertEqual([event.string_id for event in events], [string.string_id])

    def test_moving_along_a_string_is_ignored(self):
        string = horizontal_string()

        self.update((make_hand((0.3, 0.5)),), (string,), now=0.0)
        events = self.update(
            (make_hand((0.7, 0.5)),),
            (string,),
            now=0.05,
        )

        self.assertEqual(events, ())

    def test_crossing_outside_string_endpoints_is_ignored(self):
        string = horizontal_string()

        self.update((make_hand((0.1, 0.4)),), (string,), now=0.0)
        events = self.update(
            (make_hand((0.1, 0.6)),),
            (string,),
            now=0.05,
        )

        self.assertEqual(events, ())

    def test_multiple_crossings_return_earliest_string(self):
        first = horizontal_string(y=0.6, string_id=20)
        second = horizontal_string(y=0.4, string_id=10)

        self.update(
            (make_hand((0.5, 0.8)),),
            (first, second),
            now=0.0,
        )
        events = self.update(
            (make_hand((0.5, 0.2)),),
            (first, second),
            now=0.05,
        )

        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].string_id, first.string_id)

    def test_closely_spaced_strings_choose_first_intersection(self):
        first = horizontal_string(y=0.49, string_id=41)
        second = horizontal_string(y=0.51, string_id=42)

        self.update((make_hand((0.5, 0.45)),), (first, second), now=0.0)
        events = self.update(
            (make_hand((0.5, 0.55)),),
            (first, second),
            now=0.05,
        )

        self.assertEqual([event.string_id for event in events], [first.string_id])

    def test_latch_suppresses_jitter_near_the_crossing(self):
        string = horizontal_string()

        self.update((make_hand((0.5, 0.4)),), (string,), now=0.0)
        first = self.update(
            (make_hand((0.5, 0.51)),),
            (string,),
            now=0.05,
        )
        repeated = self.update(
            (make_hand((0.5, 0.49)),),
            (string,),
            now=0.06,
        )
        jitter_back = self.update(
            (make_hand((0.5, 0.51)),),
            (string,),
            now=0.07,
        )

        self.assertEqual(len(first), 1)
        self.assertEqual(repeated, ())
        self.assertEqual(jitter_back, ())

    def test_cooldown_suppresses_a_second_crossing_until_it_expires(self):
        string = horizontal_string()
        detector = PluckDetector(cooldown_seconds=0.18)

        def update_at(y, now):
            return detector.update(
                (make_hand((0.5, y)),),
                (string,),
                FRAME_WIDTH,
                FRAME_HEIGHT,
                now=now,
            )

        self.assertEqual(update_at(0.4, 0.0), ())
        self.assertEqual(len(update_at(0.6, 0.05)), 1)
        self.assertEqual(update_at(0.65, 0.06), ())
        self.assertEqual(update_at(0.4, 0.1), ())
        self.assertEqual(update_at(0.65, 0.12), ())
        self.assertEqual(len(update_at(0.4, 0.24)), 1)

    def test_hands_have_independent_crossing_state(self):
        string = horizontal_string()

        self.update(
            (
                make_hand((0.5, 0.4), "Left"),
                make_hand((0.5, 0.4), "Right"),
            ),
            (string,),
            now=0.0,
        )
        events = self.update(
            (
                make_hand((0.5, 0.6), "Left"),
                make_hand((0.5, 0.6), "Right"),
            ),
            (string,),
            now=0.05,
        )

        self.assertEqual(
            {event.handedness for event in events},
            {"Left", "Right"},
        )
        self.assertEqual({event.string_id for event in events}, {string.string_id})

    def test_pinching_and_drawing_hands_are_ignored(self):
        string = horizontal_string()
        self.update((make_hand((0.5, 0.4)),), (string,), now=0.0)

        pinching = self.update(
            (make_hand((0.5, 0.6), pinching=True),),
            (string,),
            now=0.05,
        )
        self.assertEqual(pinching, ())

        unpinch_baseline = self.update(
            (make_hand((0.5, 0.6)),),
            (string,),
            now=0.1,
        )
        self.assertEqual(unpinch_baseline, ())

        drawing = self.update(
            (make_hand((0.5, 0.4)),),
            (string,),
            active_hand_ids={"left"},
            now=0.2,
        )
        self.assertEqual(drawing, ())

        next_crossing = self.update(
            (make_hand((0.5, 0.6)),),
            (string,),
            now=0.25,
        )
        self.assertEqual(len(next_crossing), 1)

    def test_release_transition_does_not_create_a_pluck(self):
        string = horizontal_string()
        self.update((make_hand((0.5, 0.4)),), (string,), now=0.0)
        release = self.update(
            (
                make_hand(
                    (0.5, 0.6),
                    release_pending=True,
                    pinch_state="RELEASED",
                ),
            ),
            (string,),
            now=0.05,
        )
        self.assertEqual(release, ())
        subsequent = self.update(
            (make_hand((0.5, 0.4)),),
            (string,),
            now=0.1,
        )
        self.assertEqual(len(subsequent), 1)

    def test_tracking_loss_resets_path_then_recovers(self):
        string = horizontal_string()
        self.update((make_hand((0.5, 0.4)),), (string,), now=0.0)
        self.update(strings=(string,), now=0.05)

        reacquired = self.update(
            (make_hand((0.5, 0.6)),),
            (string,),
            now=0.1,
        )
        self.assertEqual(reacquired, ())

        next_crossing = self.update(
            (make_hand((0.5, 0.4)),),
            (string,),
            now=0.15,
        )
        self.assertEqual(len(next_crossing), 1)

    def test_long_tracking_loss_discards_per_hand_state(self):
        string = horizontal_string()
        self.update((make_hand((0.5, 0.4)),), (string,), now=0.0)

        self.update(strings=(string,), now=0.5)

        self.assertNotIn("left", self.detector._hands)

    def test_low_confidence_tracking_does_not_create_a_crossing(self):
        string = horizontal_string()
        self.update((make_hand((0.5, 0.4)),), (string,), now=0.0)

        low_confidence = self.update(
            (make_hand((0.5, 0.6), confidence=0.1),),
            (string,),
            now=0.05,
        )
        self.assertEqual(low_confidence, ())

        baseline = self.update(
            (make_hand((0.5, 0.6)),),
            (string,),
            now=0.1,
        )
        self.assertEqual(baseline, ())

    def test_zero_and_very_short_strings_are_ignored(self):
        zero_length = StringSegment((0.5, 0.5), (0.5, 0.5), 1)
        short_string = StringSegment((0.5, 0.5), (0.501, 0.5), 2)

        self.update((make_hand((0.5, 0.4)),), (zero_length, short_string), now=0.0)
        events = self.update(
            (make_hand((0.5, 0.6)),),
            (zero_length, short_string),
            now=0.05,
        )

        self.assertEqual(events, ())


if __name__ == "__main__":
    unittest.main()
