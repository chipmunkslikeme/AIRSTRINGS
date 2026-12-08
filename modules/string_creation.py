"""Create, retain, and draw strings from confirmed hand pinch gestures."""

import math
import time
from collections.abc import Callable, Sequence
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
    ) -> None:
        current_time = time.monotonic() if now is None else now
        for hand_id, state in tuple(self.interaction_states.items()):
            if state is InteractionState.STRING_COMPLETED:
                self.interaction_states[hand_id] = InteractionState.IDLE

        self._finalize_expired_strings(current_time)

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

        for string in self.completed_strings:
            selected = string.string_id == self.selected_string_id
            self._draw_string(
                frame,
                string,
                pixel,
                (255, 255, 255) if selected else (255, 190, 40),
                3 if selected else 2,
            )

        for string in self.active_strings.values():
            self._draw_string(frame, string, pixel, (0, 255, 255), 3)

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
        string = StringSegment(start, start, self._next_string_id)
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
        color: tuple[int, int, int],
        thickness: int,
    ) -> None:
        start = pixel(string.start)
        end = pixel(string.end)
        cv2.line(frame, start, end, color, thickness, cv2.LINE_AA)
        cv2.circle(frame, start, 5, color, -1, cv2.LINE_AA)
        cv2.circle(frame, end, 5, color, -1, cv2.LINE_AA)
