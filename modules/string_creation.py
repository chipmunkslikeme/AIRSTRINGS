"""Create, retain, and draw strings from confirmed hand pinch gestures."""

import math
import time
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from enum import Enum

import cv2
import numpy as np

from modules.hand_tracking import HandTrackingResult, Point


TRACKING_LOSS_GRACE_SECONDS = 0.45
MIN_STRING_CONFIDENCE = 0.35
ENDPOINT_SMOOTHING_ALPHA = 0.72
ENDPOINT_DEADBAND = 0.0015
STRING_SELECTION_RADIUS = 18
STRING_COLOR_PALETTE: tuple[tuple[int, int, int], ...] = (
    (255, 170, 90),
    (220, 95, 255),
    (110, 245, 180),
    (80, 190, 255),
    (255, 125, 145),
    (120, 230, 255),
    (210, 150, 100),
    (135, 255, 225),
)
GLOW_KERNEL_SIZE = 9
GLOW_SIGMA = 2.0
GLOW_BLEND_ALPHA = 0.22


class InteractionState(str, Enum):
    IDLE = "idle"
    DRAWING = "drawing"
    STRING_COMPLETED = "string_completed"
    PLUCKING = "plucking"


@dataclass
class StringSegment:
    start: Point
    end: Point
    string_id: int = 0
    color: tuple[int, int, int] = STRING_COLOR_PALETTE[0]


class StringManager:
    def __init__(
        self,
        tracking_loss_grace_seconds: float = TRACKING_LOSS_GRACE_SECONDS,
        minimum_confidence: float = MIN_STRING_CONFIDENCE,
        endpoint_smoothing_alpha: float = ENDPOINT_SMOOTHING_ALPHA,
        endpoint_deadband: float = ENDPOINT_DEADBAND,
    ) -> None:
        if (
            not math.isfinite(tracking_loss_grace_seconds)
            or tracking_loss_grace_seconds < 0
        ):
            raise ValueError(
                "tracking_loss_grace_seconds must be finite and non-negative."
            )
        if not math.isfinite(minimum_confidence) or not 0 <= minimum_confidence <= 1:
            raise ValueError("minimum_confidence must be between 0 and 1.")
        if (
            not math.isfinite(endpoint_smoothing_alpha)
            or not 0 < endpoint_smoothing_alpha <= 1
        ):
            raise ValueError(
                "endpoint_smoothing_alpha must be greater than 0 and at most 1."
            )
        if not math.isfinite(endpoint_deadband) or endpoint_deadband < 0:
            raise ValueError("endpoint_deadband must be finite and non-negative.")

        self.tracking_loss_grace_seconds = tracking_loss_grace_seconds
        self.minimum_confidence = minimum_confidence
        self.endpoint_smoothing_alpha = endpoint_smoothing_alpha
        self.endpoint_deadband = endpoint_deadband
        self.completed_strings: list[StringSegment] = []
        self.active_strings: dict[str, StringSegment] = {}
        self.interaction_states: dict[str, InteractionState] = {}
        self._last_seen: dict[str, float] = {}
        self._blocked_hands: set[str] = set()
        self._next_string_id = 1
        self.selected_string_id: int | None = None

    def update(
        self,
        tracking_results: Sequence[HandTrackingResult],
        now: float | None = None,
        *,
        allow_creation: bool = True,
    ) -> None:
        current_time = time.monotonic() if now is None else now
        for hand_id, state in tuple(self.interaction_states.items()):
            if state is InteractionState.STRING_COMPLETED:
                self.interaction_states[hand_id] = InteractionState.IDLE

        self._finalize_expired_strings(current_time)

        if not allow_creation:
            for tracking in tracking_results:
                hand_id = tracking.handedness.casefold()
                if tracking.confidence < self.minimum_confidence:
                    continue
                self._last_seen[hand_id] = current_time
                if tracking.is_pinching:
                    self._blocked_hands.add(hand_id)
                else:
                    self._blocked_hands.discard(hand_id)
                self.interaction_states[hand_id] = InteractionState.IDLE
            return

        for tracking in tracking_results:
            hand_id = tracking.handedness.casefold()
            if tracking.confidence < self.minimum_confidence:
                continue

            if hand_id in self._blocked_hands:
                if not tracking.is_pinching:
                    self._blocked_hands.discard(hand_id)
                    self._last_seen[hand_id] = current_time
                    self.interaction_states[hand_id] = InteractionState.IDLE
                continue

            self._last_seen[hand_id] = current_time
            if tracking.is_pinching:
                active_string = self.active_strings.get(hand_id)
                if active_string is not None and tracking.pinch_release_pending:
                    self.interaction_states[hand_id] = InteractionState.DRAWING
                    continue
                pinch_position = (
                    (tracking.thumb_tip[0] + tracking.index_tip[0]) / 2,
                    (tracking.thumb_tip[1] + tracking.index_tip[1]) / 2,
                )
                if active_string is None:
                    self.active_strings[hand_id] = self._new_string(pinch_position)
                else:
                    active_string.end = self._smooth_endpoint(
                        active_string.end,
                        pinch_position,
                    )
                self.interaction_states[hand_id] = InteractionState.DRAWING
            elif hand_id in self.active_strings:
                self._complete_string(hand_id)
            else:
                self.interaction_states[hand_id] = InteractionState.IDLE

    def cancel_active_strings(
        self,
        pinching_hand_ids: Collection[str] = (),
    ) -> None:
        """Discard unfinished strings and block held pinches until release."""
        for hand_id in self.active_strings:
            self._blocked_hands.add(hand_id)
            self.interaction_states[hand_id] = InteractionState.IDLE
        self._blocked_hands.update(
            hand_id.casefold() for hand_id in pinching_hand_ids
        )
        self.active_strings.clear()

    def clear_all(self) -> None:
        self._blocked_hands.update(self.active_strings)
        self.completed_strings.clear()
        self.active_strings.clear()
        self.interaction_states.clear()
        self._last_seen.clear()
        self.selected_string_id = None

    def select_at(
        self,
        x: int,
        y: int,
        frame_width: int,
        frame_height: int,
        tolerance: float = STRING_SELECTION_RADIUS,
    ) -> int | None:
        closest_id: int | None = None
        closest_distance = tolerance
        for string in self.completed_strings:
            distance = self._distance_to_segment(
                (x, y),
                (
                    round(string.start[0] * frame_width),
                    round(string.start[1] * frame_height),
                ),
                (
                    round(string.end[0] * frame_width),
                    round(string.end[1] * frame_height),
                ),
            )
            if distance <= closest_distance:
                closest_id = string.string_id
                closest_distance = distance
        self.selected_string_id = closest_id
        return closest_id

    def delete_selected(self) -> bool:
        for index, string in enumerate(self.completed_strings):
            if string.string_id == self.selected_string_id:
                del self.completed_strings[index]
                self.selected_string_id = None
                return True
        self.selected_string_id = None
        return False

    def draw(self, frame: np.ndarray) -> None:
        height, width = frame.shape[:2]

        def pixel(point: Point) -> tuple[int, int]:
            x = min(max(round(point[0] * width), 0), width - 1)
            y = min(max(round(point[1] * height), 0), height - 1)
            return x, y

        strings = [
            (string, False, string.string_id == self.selected_string_id)
            for string in self.completed_strings
        ] + [(string, True, False) for string in self.active_strings.values()]
        if not strings:
            return

        glow_layer = np.zeros_like(frame)
        for string, active, selected in strings:
            glow_strength = 1.0 if active else 0.85 if selected else 0.48
            self._draw_glow(
                glow_layer,
                string,
                pixel,
                self._scale_color(string.color, glow_strength),
                active,
            )

        blurred_glow = cv2.GaussianBlur(
            glow_layer,
            (GLOW_KERNEL_SIZE, GLOW_KERNEL_SIZE),
            GLOW_SIGMA,
        )
        cv2.addWeighted(
            frame,
            1.0,
            blurred_glow,
            GLOW_BLEND_ALPHA,
            0,
            dst=frame,
        )

        selected_string: StringSegment | None = None
        for string, active, selected in strings:
            self._draw_string(
                frame,
                string,
                pixel,
                active,
                selected,
            )
            if selected:
                selected_string = string

        if selected_string is not None:
            self._draw_selected_label(frame, selected_string, pixel)

    def state_for(self, handedness: str) -> InteractionState:
        return self.interaction_states.get(
            handedness.casefold(),
            InteractionState.IDLE,
        )

    def _finalize_expired_strings(self, now: float) -> None:
        expired_hand_ids = [
            hand_id
            for hand_id in self.active_strings
            if now - self._last_seen[hand_id] > self.tracking_loss_grace_seconds
        ]
        for hand_id in expired_hand_ids:
            self._complete_string(hand_id)

    def _complete_string(self, hand_id: str) -> None:
        self.completed_strings.append(self.active_strings.pop(hand_id))
        self.interaction_states[hand_id] = InteractionState.STRING_COMPLETED

    def _new_string(self, start: Point) -> StringSegment:
        string_id = self._next_string_id
        color = STRING_COLOR_PALETTE[(string_id - 1) % len(STRING_COLOR_PALETTE)]
        string = StringSegment(start, start, string_id, color)
        self._next_string_id += 1
        return string

    def _smooth_endpoint(self, previous: Point, current: Point) -> Point:
        if math.dist(previous, current) <= self.endpoint_deadband:
            return previous
        alpha = self.endpoint_smoothing_alpha
        return (
            previous[0] + alpha * (current[0] - previous[0]),
            previous[1] + alpha * (current[1] - previous[1]),
        )

    @staticmethod
    def _distance_to_segment(
        point: tuple[int, int],
        start: tuple[int, int],
        end: tuple[int, int],
    ) -> float:
        dx = end[0] - start[0]
        dy = end[1] - start[1]
        length_squared = dx * dx + dy * dy
        if length_squared == 0:
            return math.dist(point, start)
        projection = max(
            0.0,
            min(
                1.0,
                ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy)
                / length_squared,
            ),
        )
        closest = (start[0] + projection * dx, start[1] + projection * dy)
        return math.dist(point, closest)

    @staticmethod
    def _draw_string(
        frame: np.ndarray,
        string: StringSegment,
        pixel: Callable[[Point], tuple[int, int]],
        active: bool,
        selected: bool,
    ) -> None:
        start = pixel(string.start)
        end = pixel(string.end)
        color = string.color if active else StringManager._scale_color(
            string.color,
            0.82,
        )

        if selected:
            cv2.line(frame, start, end, (235, 245, 255), 3, cv2.LINE_AA)
            cv2.line(frame, start, end, string.color, 1, cv2.LINE_AA)
        else:
            cv2.line(frame, start, end, color, 2, cv2.LINE_AA)

        endpoint_radius = 3 if active else 2
        cv2.circle(frame, start, endpoint_radius, color, -1, cv2.LINE_AA)
        cv2.circle(frame, end, endpoint_radius, color, -1, cv2.LINE_AA)
        if selected:
            cv2.circle(frame, start, 5, (235, 245, 255), 1, cv2.LINE_AA)
            cv2.circle(frame, end, 5, (235, 245, 255), 1, cv2.LINE_AA)

    @staticmethod
    def _draw_glow(
        frame: np.ndarray,
        string: StringSegment,
        pixel: Callable[[Point], tuple[int, int]],
        color: tuple[int, int, int],
        active: bool,
    ) -> None:
        start = pixel(string.start)
        end = pixel(string.end)
        thickness = 6 if active else 5
        endpoint_radius = 5 if active else 4
        cv2.line(frame, start, end, color, thickness, cv2.LINE_AA)
        cv2.circle(frame, start, endpoint_radius, color, -1, cv2.LINE_AA)
        cv2.circle(frame, end, endpoint_radius, color, -1, cv2.LINE_AA)

    @staticmethod
    def _draw_selected_label(
        frame: np.ndarray,
        string: StringSegment,
        pixel: Callable[[Point], tuple[int, int]],
    ) -> None:
        start = pixel(string.start)
        end = pixel(string.end)
        dx = end[0] - start[0]
        dy = end[1] - start[1]
        length = math.hypot(dx, dy)
        if length == 0:
            offset_x, offset_y = 0, -12
        else:
            offset_x = round(-dy / length * 12)
            offset_y = round(dx / length * 12)

        label = f"#{string.string_id}"
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.42
        thickness = 1
        padding = 3
        text_size, baseline = cv2.getTextSize(label, font, font_scale, thickness)
        box_width = text_size[0] + padding * 2
        box_height = text_size[1] + baseline + padding * 2
        height, width = frame.shape[:2]
        left = min(max(start[0] + offset_x, 0), max(width - box_width, 0))
        baseline_y = start[1] + offset_y
        top = min(
            max(baseline_y - text_size[1] - padding, 0),
            max(height - box_height, 0),
        )
        bottom_right = (
            min(left + box_width - 1, width - 1),
            min(top + box_height - 1, height - 1),
        )
        cv2.rectangle(frame, (left, top), bottom_right, (18, 22, 32), -1)
        cv2.rectangle(frame, (left, top), bottom_right, string.color, 1)
        cv2.putText(
            frame,
            label,
            (left + padding, top + padding + text_size[1]),
            font,
            font_scale,
            (245, 248, 255),
            thickness,
            cv2.LINE_AA,
        )

    @staticmethod
    def _scale_color(
        color: tuple[int, int, int],
        factor: float,
    ) -> tuple[int, int, int]:
        return (
            min(round(color[0] * factor), 255),
            min(round(color[1] * factor), 255),
            min(round(color[2] * factor), 255),
        )
