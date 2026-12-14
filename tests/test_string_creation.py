"""Tests for pinch-driven string creation and drawing."""

import unittest
from unittest.mock import patch

import numpy as np

from modules.hand_tracking import HandTrackingResult
from modules.string_creation import (
    InteractionState,
    STRING_COLOR_PALETTE,
    StringManager,
    StringAnimationState,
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

    def create_completed_string(
        self,
        handedness: str,
        position: tuple[float, float],
        now: float,
    ) -> StringSegment:
        hand = make_hand(handedness, True, position, position)
        self.manager.update((hand,), now=now)
        self.manager.update(
            (make_hand(handedness, False, position, position),),
            now=now + 0.01,
        )
        return self.manager.completed_strings[-1]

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

    def test_clear_all_removes_animation_states(self):
        self.manager.completed_strings.append(
            StringSegment((0.1, 0.2), (0.4, 0.2), 1)
        )
        self.assertTrue(self.manager.trigger_pluck_animation(1, 0.8, now=2.0))

        self.manager.clear_all()

        self.assertEqual(self.manager.animation_states, {})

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

    def test_created_strings_keep_notes_assigned_by_stable_id(self):
        first = self.create_completed_string("Left", (0.2, 0.3), 0.0)
        second = self.create_completed_string("Right", (0.4, 0.5), 1.0)
        self.manager.completed_strings.remove(first)
        third = self.create_completed_string("Left", (0.6, 0.7), 2.0)

        self.assertEqual(first.midi_note, 60)
        self.assertEqual(second.midi_note, 62)
        self.assertEqual(third.midi_note, 64)

    def test_string_colors_rotate_through_the_palette(self):
        created = [
            self.create_completed_string(
                "Left",
                (0.1 + index * 0.01, 0.2),
                index * 0.1,
            )
            for index in range(len(STRING_COLOR_PALETTE) + 1)
        ]

        self.assertEqual(
            [string.color for string in created],
            [
                STRING_COLOR_PALETTE[index % len(STRING_COLOR_PALETTE)]
                for index in range(len(created))
            ],
        )
        self.assertEqual(len(set(STRING_COLOR_PALETTE)), len(STRING_COLOR_PALETTE))
        self.assertEqual(created[0].color, created[-1].color)

    def test_deleting_a_string_does_not_change_other_assigned_colors(self):
        first = self.create_completed_string("Left", (0.1, 0.1), 0.0)
        second = self.create_completed_string("Left", (0.5, 0.5), 1.0)
        second_color = second.color

        self.assertEqual(self.manager.select_at(10, 10, 100, 100), first.string_id)
        self.assertTrue(self.manager.delete_selected())
        self.assertEqual(second.color, second_color)

        third = self.create_completed_string("Left", (0.8, 0.8), 2.0)
        self.assertEqual(second.color, STRING_COLOR_PALETTE[1])
        self.assertEqual(third.color, STRING_COLOR_PALETTE[2])

    def test_pluck_animation_states_are_independent_and_repeated_plucks_replace_state(self):
        first = StringSegment((0.1, 0.2), (0.4, 0.2), 1)
        second = StringSegment((0.1, 0.5), (0.4, 0.5), 2)
        self.manager.completed_strings.extend((first, second))

        self.assertTrue(self.manager.trigger_pluck_animation(1, 0.3, now=10.0))
        self.assertTrue(self.manager.trigger_pluck_animation(2, 0.7, now=10.1))
        second_state = self.manager.animation_states[2]
        self.assertTrue(self.manager.trigger_pluck_animation(1, 0.9, now=10.2))

        self.assertEqual(self.manager.animation_states[1].intensity, 0.9)
        self.assertEqual(self.manager.animation_states[1].started_at, 10.2)
        self.assertIs(self.manager.animation_states[2], second_state)
        self.assertEqual(second_state.intensity, 0.7)

    def test_animation_state_supports_elapsed_time_decay(self):
        state = StringAnimationState(intensity=0.8, started_at=2.0)

        self.assertAlmostEqual(
            state.decayed_intensity(now=2.35, decay_seconds=0.35),
            0.8 / np.e,
        )
        self.assertEqual(state.decayed_intensity(now=1.0), 0.8)

    def test_vibration_anchors_endpoints_and_scales_with_intensity(self):
        low_manager = StringManager()
        high_manager = StringManager()
        low_manager.completed_strings.append(
            StringSegment((0.1, 0.5), (0.9, 0.5), 1)
        )
        high_manager.completed_strings.append(
            StringSegment((0.1, 0.5), (0.9, 0.5), 1)
        )
        low_manager.trigger_pluck_animation(1, 0.25, now=0.0)
        high_manager.trigger_pluck_animation(1, 0.8, now=0.0)
        low = low_manager.animation_states[1]
        high = high_manager.animation_states[1]
        time_at_peak = 1.0 / 32.0

        self.assertEqual(low.vibration_offset_at(0.0, time_at_peak), 0.0)
        self.assertEqual(low.vibration_offset_at(1.0, time_at_peak), 0.0)
        self.assertGreater(
            high.vibration_offset_at(0.5, time_at_peak),
            low.vibration_offset_at(0.5, time_at_peak),
        )

    def test_rendered_vibration_keeps_both_endpoints_fixed(self):
        string = StringSegment((0.1, 0.5), (0.9, 0.5), 1)
        self.manager.completed_strings.append(string)
        self.manager.trigger_pluck_animation(1, 0.8, now=0.0, position=0.3)
        frame = np.zeros((100, 200, 3), dtype=np.uint8)

        with patch("modules.string_creation.cv2.polylines") as draw_polyline:
            self.manager.draw(frame, now=1.0 / 32.0)

        path = draw_polyline.call_args_list[-1].args[1][0]
        self.assertEqual(tuple(path[0, 0]), (20, 50))
        self.assertEqual(tuple(path[-1, 0]), (180, 50))
        self.assertTrue(np.any(path[1:-1, 0, 1] != 50))

    def test_vibration_decays_over_elapsed_time(self):
        string = StringSegment((0.1, 0.5), (0.9, 0.5), 1)
        self.manager.completed_strings.append(string)
        self.manager.trigger_pluck_animation(1, 0.8, now=0.0)
        animation = self.manager.animation_states[1]

        self.assertGreater(
            animation.vibration_envelope_at(0.1),
            animation.vibration_envelope_at(1.0),
        )

    def test_traveling_wave_propagates_and_decays(self):
        string = StringSegment((0.1, 0.5), (0.9, 0.5), 1)
        self.manager.completed_strings.append(string)
        self.manager.trigger_pluck_animation(
            1,
            0.8,
            now=0.0,
            position=0.3,
        )
        animation = self.manager.animation_states[1]
        early_left, early_right = animation.traveling_wave_centers_at(0.1)[0]
        later_left, later_right = animation.traveling_wave_centers_at(0.2)[0]

        self.assertLess(later_left, early_left)
        self.assertGreater(later_right, early_right)
        self.assertGreater(
            animation.traveling_wave_strength_at(0.2),
            animation.traveling_wave_strength_at(1.2),
        )

    def test_repeated_plucks_preserve_existing_motion_and_other_strings(self):
        self.manager.completed_strings.extend(
            (
                StringSegment((0.1, 0.2), (0.9, 0.2), 1),
                StringSegment((0.1, 0.5), (0.9, 0.5), 2),
            )
        )
        self.manager.trigger_pluck_animation(1, 0.5, now=0.0, position=0.2)
        self.manager.trigger_pluck_animation(2, 0.4, now=0.0, position=0.4)
        old_second_state = self.manager.animation_states[2]
        old_first_state = self.manager.animation_states[1]
        displacement_before = old_first_state.vibration_offset_at(0.5, 0.06)

        self.manager.trigger_pluck_animation(
            1,
            0.9,
            now=0.06,
            position=0.8,
        )

        repeated_state = self.manager.animation_states[1]
        self.assertAlmostEqual(
            repeated_state.vibration_offset_at(0.5, 0.06),
            displacement_before,
        )
        self.assertEqual(repeated_state.intensity, 0.9)
        self.assertEqual(repeated_state.position, 0.8)
        self.assertEqual(len(repeated_state.waves), 2)
        self.assertIs(self.manager.animation_states[2], old_second_state)

    def test_dynamic_glow_responds_to_intensity(self):
        def glow_color_for(intensity):
            manager = StringManager()
            manager.completed_strings.append(
                StringSegment((0.1, 0.5), (0.9, 0.5), 1, (20, 30, 40))
            )
            manager.trigger_pluck_animation(1, intensity, now=1.0)
            with patch.object(StringManager, "_draw_glow") as draw_glow:
                manager.draw(np.zeros((100, 100, 3), dtype=np.uint8), now=1.0)
            return draw_glow.call_args.args[3]

        low_glow = glow_color_for(0.2)
        high_glow = glow_color_for(0.8)

        self.assertGreater(sum(high_glow), sum(low_glow))

    def test_dynamic_glow_fades_with_elapsed_time(self):
        string = StringSegment((0.1, 0.5), (0.9, 0.5), 1)
        self.manager.completed_strings.append(string)
        self.manager.trigger_pluck_animation(1, 0.8, now=0.0)
        animation = self.manager.animation_states[1]

        self.assertGreater(
            animation.decayed_glow_intensity(0.0),
            animation.decayed_glow_intensity(0.8),
        )

    def test_color_reaction_fades_without_changing_assigned_color(self):
        original_color = (20, 40, 60)
        string = StringSegment((0.1, 0.5), (0.9, 0.5), 1, original_color)
        self.manager.completed_strings.append(string)
        self.manager.trigger_pluck_animation(1, 0.8, now=0.0)
        animation = self.manager.animation_states[1]
        faded_intensity = animation.decayed_glow_intensity(0.8)
        plucked_color = StringManager._react_color(
            original_color,
            0.4 * animation.decayed_glow_intensity(0.0),
        )
        faded_color = StringManager._react_color(
            original_color,
            0.4 * faded_intensity,
        )

        self.assertNotEqual(plucked_color, original_color)
        self.assertLess(
            sum(abs(value - base) for value, base in zip(faded_color, original_color)),
            sum(abs(value - base) for value, base in zip(plucked_color, original_color)),
        )
        self.assertEqual(string.color, original_color)

    def test_deleting_a_string_removes_only_its_animation_state(self):
        self.manager.completed_strings.extend(
            (
                StringSegment((0.1, 0.2), (0.3, 0.2), 1),
                StringSegment((0.7, 0.8), (0.9, 0.8), 2),
            )
        )
        self.manager.trigger_pluck_animation(1, 0.5, now=1.0)
        self.manager.trigger_pluck_animation(2, 0.6, now=1.0)
        self.manager.select_at(20, 20, 100, 100)

        self.assertTrue(self.manager.delete_selected())

        self.assertNotIn(1, self.manager.animation_states)
        self.assertIn(2, self.manager.animation_states)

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

    def test_draw_blends_one_glow_layer_and_brightens_active_strings(self):
        color = (100, 100, 100)
        completed = StringSegment((0.1, 0.1), (0.2, 0.2), 1, color)
        active = StringSegment((0.3, 0.3), (0.4, 0.4), 2, color)
        self.manager.completed_strings.append(completed)
        self.manager.active_strings["left"] = active

        with (
            patch("modules.string_creation.cv2.line") as draw_line,
            patch("modules.string_creation.cv2.GaussianBlur") as blur,
            patch("modules.string_creation.cv2.addWeighted") as blend,
        ):
            self.manager.draw(np.zeros((100, 100, 3), dtype=np.uint8))

        self.assertEqual(draw_line.call_count, 4)
        self.assertEqual(draw_line.call_args_list[0].args[3], (48, 48, 48))
        self.assertEqual(draw_line.call_args_list[1].args[3], color)
        self.assertEqual(draw_line.call_args_list[2].args[3], (82, 82, 82))
        self.assertEqual(draw_line.call_args_list[3].args[3], color)
        self.assertEqual(blur.call_count, 1)
        self.assertEqual(blend.call_count, 1)

    def test_selected_string_keeps_its_color_with_a_bright_highlight(self):
        selected = StringSegment((0.1, 0.1), (0.2, 0.2), 1, (255, 170, 90))
        self.manager.completed_strings.append(selected)
        self.manager.selected_string_id = selected.string_id

        with patch("modules.string_creation.cv2.line") as draw_line:
            self.manager.draw(np.zeros((100, 100, 3), dtype=np.uint8))

        self.assertEqual(draw_line.call_count, 3)
        self.assertEqual(draw_line.call_args_list[1].args[3], (235, 245, 255))
        self.assertEqual(draw_line.call_args_list[2].args[3], selected.color)

    def test_note_label_is_always_visible_and_id_only_when_selected(self):
        string = StringSegment((0.1, 0.2), (0.4, 0.2), 43)
        self.manager.completed_strings.append(string)

        with patch("modules.string_creation.cv2.putText") as draw_text:
            self.manager.draw(np.zeros((100, 100, 3), dtype=np.uint8))

        self.assertEqual(
            [call.args[1] for call in draw_text.call_args_list],
            ["A5"],
        )
        self.manager.select_at(20, 20, 100, 100)
        with patch("modules.string_creation.cv2.putText") as draw_text:
            self.manager.draw(np.zeros((100, 100, 3), dtype=np.uint8))

        self.assertEqual(
            [call.args[1] for call in draw_text.call_args_list],
            ["A5", "#43"],
        )

    def test_each_string_note_label_follows_its_string(self):
        self.manager.completed_strings.extend(
            (
                StringSegment((0.1, 0.2), (0.4, 0.2), 1, midi_note=60),
                StringSegment((0.1, 0.5), (0.4, 0.5), 2, midi_note=62),
            )
        )
        self.manager.active_strings["left"] = StringSegment(
            (0.5, 0.7),
            (0.8, 0.7),
            3,
            midi_note=64,
        )

        with patch("modules.string_creation.cv2.putText") as draw_text:
            self.manager.draw(np.zeros((100, 100, 3), dtype=np.uint8))

        self.assertEqual(
            [call.args[1] for call in draw_text.call_args_list],
            ["C4", "D4", "E4"],
        )

    def test_simultaneous_plucks_keep_both_string_highlights(self):
        self.manager.completed_strings.extend(
            (
                StringSegment((0.1, 0.2), (0.4, 0.2), 1, midi_note=60),
                StringSegment((0.1, 0.5), (0.4, 0.5), 2, midi_note=62),
            )
        )

        self.assertTrue(self.manager.highlight_pluck(1, now=10.0))
        self.assertTrue(self.manager.highlight_pluck(2, now=10.0))
        self.assertEqual(set(self.manager._pluck_highlights), {1, 2})

    def test_plucked_string_and_note_label_highlight_briefly(self):
        string = StringSegment(
            (0.1, 0.5),
            (0.9, 0.5),
            string_id=1,
            midi_note=60,
        )
        self.manager.completed_strings.append(string)
        self.assertTrue(self.manager.highlight_pluck(1, now=10.0))

        with (
            patch("modules.string_creation.time.monotonic", return_value=10.1),
            patch("modules.string_creation.cv2.line") as draw_line,
            patch("modules.string_creation.cv2.rectangle") as draw_rectangle,
            patch("modules.string_creation.cv2.putText") as draw_text,
        ):
            self.manager.draw(np.zeros((100, 100, 3), dtype=np.uint8))

        self.assertEqual(draw_line.call_args_list[-2].args[3], (255, 255, 255))
        self.assertEqual(draw_rectangle.call_args_list[1].args[3], (255, 255, 255))
        self.assertEqual(draw_text.call_args.args[1], "C4")

        with (
            patch("modules.string_creation.time.monotonic", return_value=10.36),
            patch("modules.string_creation.cv2.line") as draw_line,
        ):
            self.manager.draw(np.zeros((100, 100, 3), dtype=np.uint8))

        self.assertNotIn(
            (255, 255, 255),
            [call.args[3] for call in draw_line.call_args_list],
        )
        self.assertNotIn(1, self.manager._pluck_highlights)

    def test_label_uses_stable_id_after_deleting_another_string(self):
        first = StringSegment((0.1, 0.2), (0.3, 0.2), 42)
        remaining = StringSegment((0.7, 0.8), (0.9, 0.8), 43)
        self.manager.completed_strings.extend((first, remaining))
        self.manager.select_at(20, 20, 100, 100)
        self.assertTrue(self.manager.delete_selected())
        self.manager.select_at(80, 80, 100, 100)

        with patch("modules.string_creation.cv2.putText") as draw_text:
            self.manager.draw(np.zeros((100, 100, 3), dtype=np.uint8))

        self.assertEqual(draw_text.call_args.args[1], "#43")

    def test_label_changes_with_selection_and_disappears_when_deselected(self):
        first = StringSegment((0.1, 0.2), (0.3, 0.2), 8)
        second = StringSegment((0.7, 0.8), (0.9, 0.8), 9)
        self.manager.completed_strings.extend((first, second))

        self.manager.select_at(20, 20, 100, 100)
        with patch("modules.string_creation.cv2.putText") as draw_text:
            self.manager.draw(np.zeros((100, 100, 3), dtype=np.uint8))
        self.assertEqual(draw_text.call_args.args[1], "#8")

        self.manager.select_at(80, 80, 100, 100)
        with patch("modules.string_creation.cv2.putText") as draw_text:
            self.manager.draw(np.zeros((100, 100, 3), dtype=np.uint8))
        self.assertEqual(draw_text.call_args.args[1], "#9")

        self.manager.select_at(50, 50, 100, 100)
        with patch("modules.string_creation.cv2.putText") as draw_text:
            self.manager.draw(np.zeros((100, 100, 3), dtype=np.uint8))
        self.assertEqual(
            [call.args[1] for call in draw_text.call_args_list],
            ["C5", "D5"],
        )


if __name__ == "__main__":
    unittest.main()
