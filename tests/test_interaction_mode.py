"""Tests for coordinated DRAW and PLAY interaction behavior."""

import unittest

from modules.hand_tracking import HandTrackingResult
from modules.interaction_mode import InteractionMode, InteractionModeController
from modules.pluck_detection import PluckDetector
from modules.string_creation import StringManager, StringSegment


def make_hand(
    handedness: str,
    position: tuple[float, float],
    *,
    pinching: bool = False,
    confidence: float = 0.95,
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
    )


class InteractionModeTests(unittest.TestCase):
    def setUp(self):
        self.strings = StringManager()
        self.plucks = PluckDetector()
        self.interaction = InteractionModeController(self.strings, self.plucks)

    def update(self, hands, now):
        return self.interaction.update(hands, 640, 480, now=now)

    def test_draw_mode_creates_strings_and_never_emits_plucks(self):
        string = StringSegment((0.2, 0.5), (0.8, 0.5), 1)
        self.strings.completed_strings.append(string)

        self.assertEqual(self.update((make_hand("Left", (0.5, 0.4)),), 0.0), ())
        self.assertEqual(self.update((make_hand("Left", (0.5, 0.6)),), 0.05), ())
        self.assertEqual(self.strings.active_strings, {})

        self.update((make_hand("Left", (0.2, 0.2), pinching=True),), 0.1)
        self.assertIn("left", self.strings.active_strings)

    def test_play_mode_detects_plucks_but_never_creates_strings(self):
        string = StringSegment((0.2, 0.5), (0.8, 0.5), 7)
        self.strings.completed_strings.append(string)
        self.interaction.toggle()

        self.assertEqual(self.interaction.mode, InteractionMode.PLAY)
        self.assertEqual(self.update((make_hand("Left", (0.5, 0.4)),), 0.0), ())
        events = self.update((make_hand("Left", (0.5, 0.6)),), 0.05)

        self.assertEqual([event.string_id for event in events], [7])
        self.update((make_hand("Left", (0.2, 0.2), pinching=True),), 0.1)
        self.assertEqual(self.strings.active_strings, {})
        self.assertEqual(self.strings.completed_strings, [string])

    def test_switching_modes_cancels_active_string_and_waits_for_pinch_release(self):
        pinching = make_hand("Left", (0.2, 0.2), pinching=True)
        self.update((pinching,), 0.0)
        self.assertIn("left", self.strings.active_strings)

        self.assertEqual(self.interaction.toggle(), InteractionMode.PLAY)
        self.assertEqual(self.strings.active_strings, {})
        self.update((pinching,), 0.1)
        self.assertEqual(self.strings.active_strings, {})

        self.assertEqual(self.interaction.toggle(), InteractionMode.DRAW)
        self.update((pinching,), 0.2)
        self.assertEqual(self.strings.active_strings, {})
        self.update((make_hand("Left", (0.2, 0.2)),), 0.3)
        self.update((pinching,), 0.4)
        self.assertIn("left", self.strings.active_strings)

    def test_mode_switch_blocks_a_held_pinch_not_yet_drawn_due_to_low_confidence(self):
        manager = StringManager(minimum_confidence=0.8)
        interaction = InteractionModeController(manager, PluckDetector())
        low_confidence_pinch = make_hand(
            "Left",
            (0.2, 0.2),
            pinching=True,
            confidence=0.5,
        )
        interaction.update((low_confidence_pinch,), 640, 480, now=0.0)
        self.assertEqual(manager.active_strings, {})

        interaction.toggle()
        interaction.toggle()
        interaction.update(
            (make_hand("Left", (0.2, 0.2), pinching=True),),
            640,
            480,
            now=0.1,
        )
        self.assertEqual(manager.active_strings, {})

        interaction.update((make_hand("Left", (0.2, 0.2)),), 640, 480, now=0.2)
        interaction.update(
            (make_hand("Left", (0.2, 0.2), pinching=True),),
            640,
            480,
            now=0.3,
        )
        self.assertIn("left", manager.active_strings)

    def test_both_hands_work_in_draw_and_play_modes(self):
        self.update(
            (
                make_hand("Left", (0.2, 0.2), pinching=True),
                make_hand("Right", (0.8, 0.2), pinching=True),
            ),
            0.0,
        )
        self.assertEqual(set(self.strings.active_strings), {"left", "right"})
        self.strings.cancel_active_strings()
        self.strings.completed_strings.append(
            StringSegment((0.2, 0.5), (0.8, 0.5), 12)
        )
        self.interaction.toggle()

        hands = (
            make_hand("Left", (0.5, 0.4)),
            make_hand("Right", (0.5, 0.4)),
        )
        self.assertEqual(self.update(hands, 0.1), ())
        crossed = (
            make_hand("Left", (0.5, 0.6)),
            make_hand("Right", (0.5, 0.6)),
        )
        events = self.update(crossed, 0.15)
        self.assertEqual({event.handedness for event in events}, {"Left", "Right"})
        self.assertEqual(self.strings.active_strings, {})

    def test_selection_deletion_and_clear_remain_available_in_play_mode(self):
        first = StringSegment((0.1, 0.2), (0.3, 0.2), 1)
        second = StringSegment((0.7, 0.8), (0.9, 0.8), 2)
        self.strings.completed_strings.extend((first, second))
        self.interaction.toggle()

        self.assertEqual(self.strings.select_at(20, 20, 100, 100), 1)
        self.assertTrue(self.strings.delete_selected())
        self.assertEqual(self.strings.completed_strings, [second])
        self.strings.clear_all()
        self.assertEqual(self.strings.completed_strings, [])


if __name__ == "__main__":
    unittest.main()
