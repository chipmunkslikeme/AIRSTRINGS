"""Tests for pinch-driven string creation and drawing."""

import unittest
from unittest.mock import patch

import numpy as np

from modules.hand_tracking import HandTrackingResult
from modules.string_creation import (
    InteractionState,
    StringManager,
    StringSegment,
)


def make_hand(
    handedness: str,
    is_pinching: bool,
    thumb_tip: tuple[float, float],
    index_tip: tuple[float, float],
    confidence: float = 0.95,
    pinch_release_pending: bool = False,
) -> HandTrackingResult:
    return HandTrackingResult(
        handedness=handedness,
        landmarks=(),
        thumb_tip=thumb_tip,
        index_tip=index_tip,
        tip_distance=0.0,
        is_pinching=is_pinching,
        pinch_ratio=0.0,
        confidence=confidence,
        pinch_release_pending=pinch_release_pending,
    )


class StringManagerTests(unittest.TestCase):
    def setUp(self):
        self.manager = StringManager()

    def test_pinch_stretches_then_release_keeps_string(self):
        self.manager.update(
            (make_hand("Left", True, (0.2, 0.3), (0.3, 0.3)),),
            now=0.0,
        )
        self.assertEqual(self.manager.active_strings["left"].start, (0.25, 0.3))
        self.assertEqual(self.manager.active_strings["left"].end, (0.25, 0.3))

        self.manager.update(
            (make_hand("Left", True, (0.6, 0.7), (0.8, 0.7)),),
            now=0.1,
        )
        stretched = self.manager.active_strings["left"]
        self.assertEqual(stretched.start, (0.25, 0.3))
        self.assertAlmostEqual(stretched.end[0], 0.25 + 0.72 * (0.7 - 0.25))
        self.assertAlmostEqual(stretched.end[1], 0.3 + 0.72 * (0.7 - 0.3))

        self.manager.update(
            (make_hand("Left", False, (0.7, 0.7), (0.9, 0.7)),),
            now=0.2,
        )
        self.assertEqual(self.manager.completed_strings, [stretched])
        self.assertEqual(self.manager.completed_strings[0].start, (0.25, 0.3))
        self.assertEqual(self.manager.completed_strings[0].end, stretched.end)
        self.assertEqual(self.manager.active_strings, {})

    def test_continuous_pinch_does_not_create_duplicate_strings(self):
        for position in (0.2, 0.3, 0.4):
            self.manager.update(
                (make_hand("Left", True, (position, 0.5), (position, 0.5)),),
                now=position,
            )

        self.assertEqual(len(self.manager.active_strings), 1)
        self.assertEqual(self.manager.completed_strings, [])
        self.assertEqual(self.manager.active_strings["left"].start, (0.2, 0.5))
        self.assertAlmostEqual(self.manager.active_strings["left"].end[0], 0.36416)

    def test_release_candidate_does_not_drag_string_endpoint(self):
        self.manager.update(
            (make_hand("Left", True, (0.2, 0.2), (0.2, 0.2)),),
            now=0.0,
        )
        self.manager.update(
            (
                make_hand(
                    "Left",
                    True,
                    (0.7, 0.7),
                    (0.7, 0.7),
                    pinch_release_pending=True,
                ),
            ),
            now=0.1,
        )

        self.assertEqual(self.manager.active_strings["left"].end, (0.2, 0.2))

    def test_multiple_hands_and_repeated_strings_are_retained(self):
        self.manager.update(
            (
                make_hand("Left", True, (0.1, 0.2), (0.1, 0.2)),
                make_hand("Right", True, (0.8, 0.2), (0.8, 0.2)),
            ),
            now=0.0,
        )
        self.manager.update(
            (
                make_hand("Left", True, (0.4, 0.2), (0.4, 0.2)),
                make_hand("Right", False, (0.8, 0.2), (0.8, 0.2)),
            ),
            now=0.1,
        )
        self.manager.update(
            (
                make_hand("Left", False, (0.4, 0.2), (0.4, 0.2)),
                make_hand("Right", True, (0.7, 0.8), (0.7, 0.8)),
            ),
            now=0.2,
        )
        self.manager.update(
            (make_hand("Right", False, (0.7, 0.8), (0.7, 0.8)),),
            now=0.3,
        )

        self.assertEqual(len(self.manager.completed_strings), 3)
        self.assertEqual(
            (self.manager.completed_strings[0].start, self.manager.completed_strings[0].end),
            ((0.8, 0.2), (0.8, 0.2)),
        )
        self.assertEqual(self.manager.completed_strings[1].start, (0.1, 0.2))
        self.assertAlmostEqual(self.manager.completed_strings[1].end[0], 0.316)
        self.assertEqual(self.manager.completed_strings[1].end[1], 0.2)
        self.assertEqual(
            (self.manager.completed_strings[2].start, self.manager.completed_strings[2].end),
            ((0.7, 0.8), (0.7, 0.8)),
        )

    def test_missing_frame_does_not_duplicate_a_continuous_pinch(self):
        self.manager.update(
            (make_hand("Left", True, (0.2, 0.2), (0.2, 0.2)),),
            now=0.0,
        )
        segment = self.manager.active_strings["left"]
        self.manager.update((), now=0.1)
        self.assertIs(self.manager.active_strings["left"], segment)
        self.manager.update(
            (make_hand("Left", True, (0.4, 0.2), (0.4, 0.2)),),
            now=0.2,
        )
        self.manager.update(
            (make_hand("Left", False, (0.4, 0.2), (0.4, 0.2)),),
            now=0.3,
        )

        self.assertEqual(len(self.manager.completed_strings), 1)
        self.assertEqual(self.manager.active_strings, {})
        self.assertEqual(self.manager.completed_strings[0].start, (0.2, 0.2))
        self.assertAlmostEqual(self.manager.completed_strings[0].end[0], 0.344)
        self.assertEqual(self.manager.completed_strings[0].end[1], 0.2)
        self.assertEqual(
            self.manager.state_for("Left"),
            InteractionState.STRING_COMPLETED,
        )

    def test_expired_tracking_finalizes_string(self):
        self.manager.update(
            (make_hand("Right", True, (0.2, 0.2), (0.2, 0.2)),),
            now=0.0,
        )
        self.manager.update((), now=0.451)

        self.assertEqual(len(self.manager.completed_strings), 1)
        self.assertEqual(self.manager.active_strings, {})

    def test_unpinched_hand_movement_never_creates_a_string(self):
        self.manager.update(
            (make_hand("Left", False, (0.1, 0.1), (0.1, 0.1)),),
            now=0.0,
        )
        self.manager.update(
            (make_hand("Left", False, (0.8, 0.8), (0.8, 0.8)),),
            now=0.1,
        )

        self.assertEqual(self.manager.completed_strings, [])
        self.assertEqual(self.manager.active_strings, {})
        self.assertEqual(self.manager.state_for("Left"), InteractionState.IDLE)

    def test_low_confidence_pinch_does_not_create_a_string(self):
        self.manager.update(
            (
                make_hand(
                    "Left",
                    True,
                    (0.1, 0.1),
                    (0.1, 0.1),
                    confidence=0.2,
                ),
            ),
            now=0.0,
        )

        self.assertEqual(self.manager.active_strings, {})
        self.assertEqual(self.manager.completed_strings, [])

    def test_clear_all_resets_completed_active_and_interaction_state(self):
        self.manager.update(
            (make_hand("Left", True, (0.1, 0.1), (0.1, 0.1)),),
            now=0.0,
        )
        self.manager.update(
            (make_hand("Left", False, (0.1, 0.1), (0.1, 0.1)),),
            now=0.1,
        )
        self.manager.update(
            (make_hand("Right", True, (0.8, 0.8), (0.8, 0.8)),),
            now=0.2,
        )

        self.manager.clear_all()

        self.assertEqual(self.manager.completed_strings, [])
        self.assertEqual(self.manager.active_strings, {})
        self.assertEqual(self.manager.interaction_states, {})
        self.assertEqual(self.manager._last_seen, {})

    def test_individual_selection_and_deletion_preserve_other_string_ids(self):
        self.manager.update(
            (make_hand("Left", True, (0.1, 0.2), (0.1, 0.2)),),
            now=0.0,
        )
        self.manager.update(
            (make_hand("Left", False, (0.1, 0.2), (0.1, 0.2)),),
            now=0.1,
        )
        first_id = self.manager.completed_strings[0].string_id

        self.manager.update(
            (make_hand("Right", True, (0.8, 0.8), (0.8, 0.8)),),
            now=0.2,
        )
        self.manager.update(
            (make_hand("Right", False, (0.8, 0.8), (0.8, 0.8)),),
            now=0.3,
        )
        second_id = self.manager.completed_strings[1].string_id

        selected_id = self.manager.select_at(64, 20, 640, 100)
        self.assertEqual(selected_id, first_id)
        self.assertTrue(self.manager.delete_selected())
        self.assertEqual(
            [string.string_id for string in self.manager.completed_strings],
            [second_id],
        )
        self.assertFalse(self.manager.delete_selected())

    def test_string_ids_are_not_reused_after_clear_all(self):
        self.manager.update(
            (make_hand("Left", True, (0.1, 0.1), (0.1, 0.1)),),
            now=0.0,
        )
        first_id = self.manager.active_strings["left"].string_id
        self.manager.clear_all()
        self.manager.update(
            (make_hand("Left", False, (0.1, 0.1), (0.1, 0.1)),),
            now=0.1,
        )
        self.manager.update(
            (make_hand("Left", True, (0.2, 0.2), (0.2, 0.2)),),
            now=0.2,
        )

        self.assertGreater(self.manager.active_strings["left"].string_id, first_id)

    def test_clearing_during_a_pinch_does_not_restart_the_same_string(self):
        self.manager.update(
            (make_hand("Left", True, (0.1, 0.1), (0.1, 0.1)),),
            now=0.0,
        )
        self.manager.clear_all()
        self.manager.update(
            (make_hand("Left", True, (0.8, 0.8), (0.8, 0.8)),),
            now=0.1,
        )

        self.assertEqual(self.manager.active_strings, {})
        self.assertEqual(self.manager.completed_strings, [])

        self.manager.update(
            (make_hand("Left", False, (0.8, 0.8), (0.8, 0.8)),),
            now=0.2,
        )
        self.manager.update(
            (make_hand("Left", True, (0.8, 0.8), (0.8, 0.8)),),
            now=0.3,
        )
        self.assertEqual(len(self.manager.active_strings), 1)

    def test_draw_uses_distinct_styles_for_active_and_completed_strings(self):
        completed = StringSegment((0.1, 0.1), (0.2, 0.2))
        active = StringSegment((0.3, 0.3), (0.4, 0.4))
        self.manager.completed_strings.append(completed)
        self.manager.active_strings["left"] = active

        with patch("modules.string_creation.cv2.line") as draw_line:
            self.manager.draw(np.zeros((100, 100, 3), dtype=np.uint8))

        self.assertEqual(draw_line.call_count, 2)
        completed_color = draw_line.call_args_list[0].args[3]
        active_color = draw_line.call_args_list[1].args[3]
        self.assertNotEqual(completed_color, active_color)
        self.assertEqual(draw_line.call_args_list[0].args[4], 2)
        self.assertEqual(draw_line.call_args_list[1].args[4], 3)


if __name__ == "__main__":
    unittest.main()
