"""Create, retain, and draw strings from confirmed hand pinch gestures."""

import math
import time
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from enum import Enum

import cv2
import numpy as np

from modules.hand_tracking import HandTrackingResult, Point
from modules.note_assignment import note_for_string_id, note_name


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
PLUCK_HIGHLIGHT_SECONDS = 0.35
DEFAULT_ANIMATION_DECAY_SECONDS = 0.35
VIBRATION_FREQUENCY_HZ = 8.0
VIBRATION_DECAY_SECONDS = 0.42
VIBRATION_LIFETIME_SECONDS = 1.8
MAX_VIBRATION_AMPLITUDE_PX = 7.0
TRAVELING_WAVE_SPEED = 0.9
TRAVELING_WAVE_LENGTH = 0.16
TRAVELING_WAVE_WIDTH = 0.11
TRAVELING_WAVE_DECAY_SECONDS = 0.45
TRAVELING_WAVE_ATTACK_SECONDS = 0.035
TRAVELING_WAVE_LIFETIME_SECONDS = 1.8
MAX_TRAVELING_WAVE_AMPLITUDE_PX = 2.5
MAX_ACTIVE_ANIMATION_IMPULSES = 12
ANIMATION_PATH_SEGMENTS = 32
ANIMATION_ACTIVITY_THRESHOLD = 0.005
NOTE_LABEL_OFFSET = 14
_ANIMATION_SAMPLE_POSITIONS = np.linspace(
    0.0,
    1.0,
    ANIMATION_PATH_SEGMENTS + 1,
)
_STRING_SHAPE = np.sin(math.pi * _ANIMATION_SAMPLE_POSITIONS)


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
    midi_note: int | None = None


@dataclass(frozen=True)
class _VibrationImpulse:
    intensity: float
    started_at: float

    def envelope_at(self, now: float) -> float:
        elapsed = max(0.0, now - self.started_at)
        if elapsed > VIBRATION_LIFETIME_SECONDS:
            return 0.0
        return self.intensity * math.exp(-elapsed / VIBRATION_DECAY_SECONDS)

    def displacement_at(self, now: float) -> float:
        elapsed = max(0.0, now - self.started_at)
        if elapsed > VIBRATION_LIFETIME_SECONDS:
            return 0.0
        phase = 2.0 * math.pi * VIBRATION_FREQUENCY_HZ * elapsed
        return self.envelope_at(now) * math.sin(phase)


@dataclass(frozen=True)
class _TravelingWavePulse:
    intensity: float
    position: float
    started_at: float

    def envelope_at(self, now: float) -> float:
        elapsed = max(0.0, now - self.started_at)
        if elapsed > TRAVELING_WAVE_LIFETIME_SECONDS:
            return 0.0
        damping = math.exp(-elapsed / TRAVELING_WAVE_DECAY_SECONDS)
        attack = 1.0 - math.exp(-elapsed / TRAVELING_WAVE_ATTACK_SECONDS)
        return self.intensity * damping * attack

    def centers_at(self, now: float) -> tuple[float, float]:
        elapsed = max(0.0, now - self.started_at)
        travel_distance = TRAVELING_WAVE_SPEED * elapsed
        return (
            self._reflect(self.position - travel_distance),
            self._reflect(self.position + travel_distance),
        )

    def displacement_at(self, position: float, now: float) -> float:
        envelope = self.envelope_at(now)
        if envelope <= ANIMATION_ACTIVITY_THRESHOLD:
            return 0.0

        pulse = 0.0
        for center in self.centers_at(now):
            distance = position - center
            gaussian = math.exp(
                -0.5 * (distance / TRAVELING_WAVE_WIDTH) ** 2
            )
            carrier = math.sin(
                2.0 * math.pi * distance / TRAVELING_WAVE_LENGTH
            )
            pulse += 0.5 * gaussian * carrier

        return (
            envelope
            * math.sin(math.pi * position)
            * pulse
        )

    @staticmethod
    def _reflect(position: float) -> float:
        reflected = position % 2.0
        return reflected if reflected <= 1.0 else 2.0 - reflected


@dataclass(frozen=True)
class StringAnimationState:
    intensity: float
    started_at: float
    position: float = 0.5
    vibrations: tuple[_VibrationImpulse, ...] = ()
    waves: tuple[_TravelingWavePulse, ...] = ()
    glow_intensity: float | None = None

    def decayed_intensity(
        self,
        now: float,
        decay_seconds: float = DEFAULT_ANIMATION_DECAY_SECONDS,
    ) -> float:
        if not math.isfinite(now):
            raise ValueError("now must be finite.")
        if not math.isfinite(decay_seconds) or decay_seconds <= 0.0:
            raise ValueError("decay_seconds must be finite and positive.")
        elapsed = max(0.0, now - self.started_at)
        return self.intensity * math.exp(-elapsed / decay_seconds)

    def decayed_glow_intensity(self, now: float) -> float:
        elapsed = max(0.0, now - self.started_at)
        initial_intensity = (
            self.intensity if self.glow_intensity is None else self.glow_intensity
        )
        return initial_intensity * math.exp(
            -elapsed / DEFAULT_ANIMATION_DECAY_SECONDS
        )

    def vibration_envelope_at(self, now: float) -> float:
        return sum(impulse.envelope_at(now) for impulse in self.vibrations)

    def vibration_offset_at(self, position: float, now: float) -> float:
        if not math.isfinite(position):
            raise ValueError("position must be finite.")
        bounded_position = min(max(position, 0.0), 1.0)
        if bounded_position in (0.0, 1.0):
            return 0.0
        modal_displacement = sum(
            impulse.displacement_at(now) for impulse in self.vibrations
        )
        return (
            MAX_VIBRATION_AMPLITUDE_PX
            * math.tanh(modal_displacement)
            * math.sin(math.pi * bounded_position)
        )

    def traveling_wave_strength_at(self, now: float) -> float:
        return sum(pulse.envelope_at(now) for pulse in self.waves)

    def traveling_wave_offset_at(self, position: float, now: float) -> float:
        if not math.isfinite(position):
            raise ValueError("position must be finite.")
        bounded_position = min(max(position, 0.0), 1.0)
        if bounded_position in (0.0, 1.0):
            return 0.0
        wave_displacement = sum(
            pulse.displacement_at(bounded_position, now)
            for pulse in self.waves
        )
        return MAX_TRAVELING_WAVE_AMPLITUDE_PX * math.tanh(wave_displacement)

    def traveling_wave_centers_at(
        self,
        now: float,
    ) -> tuple[tuple[float, float], ...]:
        return tuple(pulse.centers_at(now) for pulse in self.waves)

    def displacement_profile_at(self, now: float) -> np.ndarray:
        modal_displacement = sum(
            impulse.displacement_at(now) for impulse in self.vibrations
        )
        active_waves = [
            pulse
            for pulse in self.waves
            if pulse.envelope_at(now) > ANIMATION_ACTIVITY_THRESHOLD
        ]
        if active_waves:
            centers = np.asarray(
                [pulse.centers_at(now) for pulse in active_waves],
                dtype=np.float64,
            )
            envelopes = np.asarray(
                [pulse.envelope_at(now) for pulse in active_waves],
                dtype=np.float64,
            )
            distances = (
                _ANIMATION_SAMPLE_POSITIONS[None, None, :]
                - centers[:, :, None]
            )
            pulse_profiles = (
                0.5
                * envelopes[:, None, None]
                * np.exp(-0.5 * (distances / TRAVELING_WAVE_WIDTH) ** 2)
                * np.sin(
                    2.0 * math.pi * distances / TRAVELING_WAVE_LENGTH
                )
            )
            wave_profile = (
                np.sum(pulse_profiles, axis=(0, 1)) * _STRING_SHAPE
            )
        else:
            wave_profile = np.zeros_like(_ANIMATION_SAMPLE_POSITIONS)
        vibration_profile = (
            MAX_VIBRATION_AMPLITUDE_PX
            * math.tanh(modal_displacement)
            * _STRING_SHAPE
        )
        wave_profile = (
            MAX_TRAVELING_WAVE_AMPLITUDE_PX * np.tanh(wave_profile)
        )
        return vibration_profile + wave_profile

    def is_active(self, now: float) -> bool:
        return (
            self.decayed_glow_intensity(now) > ANIMATION_ACTIVITY_THRESHOLD
            or self.vibration_envelope_at(now) > ANIMATION_ACTIVITY_THRESHOLD
            or self.traveling_wave_strength_at(now) > ANIMATION_ACTIVITY_THRESHOLD
        )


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
        self._pluck_highlights: dict[int, float] = {}
        self.animation_states: dict[int, StringAnimationState] = {}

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
        self._pluck_highlights.clear()
        self.animation_states.clear()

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
                self._pluck_highlights.pop(string.string_id, None)
                self.animation_states.pop(string.string_id, None)
                self.selected_string_id = None
                return True
        self.selected_string_id = None
        return False

    def highlight_pluck(
        self,
        string_id: int,
        now: float | None = None,
    ) -> bool:
        """Briefly highlight a completed string after a pluck event."""
        if not any(string.string_id == string_id for string in self.completed_strings):
            return False
        current_time = time.monotonic() if now is None else now
        if not math.isfinite(current_time):
            raise ValueError("now must be finite.")
        self._pluck_highlights[string_id] = (
            current_time + PLUCK_HIGHLIGHT_SECONDS
        )
        return True

    def trigger_pluck_animation(
        self,
        string_id: int,
        intensity: float,
        now: float | None = None,
        *,
        position: float = 0.5,
    ) -> bool:
        """Add a pluck impulse while retaining any still-active string motion."""
        if not math.isfinite(intensity) or not 0.0 <= intensity <= 1.0:
            raise ValueError("intensity must be finite and between 0 and 1.")
        if not math.isfinite(position) or not 0.0 <= position <= 1.0:
            raise ValueError("position must be between 0 and 1.")
        if not any(string.string_id == string_id for string in self.completed_strings):
            return False
        current_time = time.monotonic() if now is None else now
        if not math.isfinite(current_time):
            raise ValueError("now must be finite.")
        previous = self.animation_states.get(string_id)
        vibrations = (
            tuple(
                impulse
                for impulse in previous.vibrations
                if impulse.envelope_at(current_time) > ANIMATION_ACTIVITY_THRESHOLD
            )
            if previous is not None
            else ()
        )
        waves = (
            tuple(
                pulse
                for pulse in previous.waves
                if pulse.envelope_at(current_time) > ANIMATION_ACTIVITY_THRESHOLD
            )
            if previous is not None
            else ()
        )
        if intensity > 0.0:
            vibrations += (_VibrationImpulse(intensity, current_time),)
            waves += (
                _TravelingWavePulse(intensity, position, current_time),
            )
        vibrations = vibrations[-MAX_ACTIVE_ANIMATION_IMPULSES:]
        waves = waves[-MAX_ACTIVE_ANIMATION_IMPULSES:]
        previous_glow = (
            previous.decayed_glow_intensity(current_time)
            if previous is not None
            else 0.0
        )
        self.animation_states[string_id] = StringAnimationState(
            intensity=intensity,
            started_at=current_time,
            position=position,
            vibrations=vibrations,
            waves=waves,
            glow_intensity=max(intensity, previous_glow),
        )
        return True

    def draw(self, frame: np.ndarray, now: float | None = None) -> None:
        height, width = frame.shape[:2]

        def pixel(point: Point) -> tuple[int, int]:
            x = min(max(round(point[0] * width), 0), width - 1)
            y = min(max(round(point[1] * height), 0), height - 1)
            return x, y

        current_time = time.monotonic() if now is None else now
        if not math.isfinite(current_time):
            raise ValueError("now must be finite.")
        for string_id, expiry in tuple(self._pluck_highlights.items()):
            if expiry <= current_time:
                del self._pluck_highlights[string_id]

        render_items: list[
            tuple[StringSegment, bool, bool, bool, float, np.ndarray | None]
        ] = []
        for string in self.completed_strings:
            animation = self.animation_states.get(string.string_id)
            if animation is not None and not animation.is_active(current_time):
                del self.animation_states[string.string_id]
                animation = None
            effect_intensity = (
                animation.decayed_glow_intensity(current_time)
                if animation is not None
                else 0.0
            )
            path = (
                self._animated_path(string, pixel, animation, current_time)
                if animation is not None
                else None
            )
            render_items.append(
                (
                    string,
                    False,
                    string.string_id == self.selected_string_id,
                    self._pluck_highlights.get(string.string_id, 0.0)
                    > current_time,
                    effect_intensity,
                    path,
                )
            )
        render_items.extend(
            (string, True, False, False, 0.0, None)
            for string in self.active_strings.values()
        )
        if not render_items:
            return

        glow_layer = np.zeros_like(frame)
        for string, active, selected, highlighted, effect, path in render_items:
            base_glow_strength = (
                1.2
                if highlighted
                else 1.0
                if active
                else 0.85
                if selected
                else 0.48
            )
            glow_strength = base_glow_strength + 0.7 * effect
            glow_color = self._react_color(string.color, 0.4 * effect)
            self._draw_glow(
                glow_layer,
                string,
                pixel,
                self._scale_color(glow_color, glow_strength),
                active or highlighted,
                path,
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
        for string, active, selected, highlighted, effect, path in render_items:
            self._draw_string(
                frame,
                string,
                pixel,
                active,
                selected,
                highlighted,
                path,
                effect,
            )
            self._draw_note_label(frame, string, pixel, highlighted)
            if selected:
                selected_string = string

        if selected_string is not None:
            self._draw_selected_label(frame, selected_string, pixel)

    @staticmethod
    def _animated_path(
        string: StringSegment,
        pixel: Callable[[Point], tuple[int, int]],
        animation: StringAnimationState,
        now: float,
    ) -> np.ndarray:
        start = pixel(string.start)
        end = pixel(string.end)
        dx = end[0] - start[0]
        dy = end[1] - start[1]
        length = math.hypot(dx, dy)
        normal_x = -dy / length if length else 0.0
        normal_y = dx / length if length else 0.0
        displacement = animation.displacement_profile_at(now)
        path = np.empty(
            (ANIMATION_PATH_SEGMENTS + 1, 1, 2),
            dtype=np.int32,
        )
        path[:, 0, 0] = np.rint(
            start[0]
            + dx * _ANIMATION_SAMPLE_POSITIONS
            + normal_x * displacement
        ).astype(np.int32)
        path[:, 0, 1] = np.rint(
            start[1]
            + dy * _ANIMATION_SAMPLE_POSITIONS
            + normal_y * displacement
        ).astype(np.int32)
        path[0, 0] = start
        path[-1, 0] = end
        return path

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
        string = StringSegment(
            start,
            start,
            string_id,
            color,
            note_for_string_id(string_id),
        )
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
        highlighted: bool = False,
        path: np.ndarray | None = None,
        effect_intensity: float = 0.0,
    ) -> None:
        start = pixel(string.start)
        end = pixel(string.end)
        base_color = string.color if active else StringManager._scale_color(
            string.color, 0.82
        )
        color = StringManager._react_color(
            base_color,
            0.4 * effect_intensity,
        )
        palette_color = StringManager._react_color(
            string.color,
            0.4 * effect_intensity,
        )

        if selected:
            StringManager._draw_path(
                frame, start, end, path, (235, 245, 255), 3
            )
            StringManager._draw_path(frame, start, end, path, palette_color, 1)
        elif highlighted:
            StringManager._draw_path(
                frame, start, end, path, (255, 255, 255), 4
            )
            StringManager._draw_path(frame, start, end, path, palette_color, 2)
        else:
            StringManager._draw_path(frame, start, end, path, color, 2)

        endpoint_radius = 3 if active else 2
        cv2.circle(frame, start, endpoint_radius, color, -1, cv2.LINE_AA)
        cv2.circle(frame, end, endpoint_radius, color, -1, cv2.LINE_AA)
        if selected or highlighted:
            cv2.circle(frame, start, 5, (235, 245, 255), 1, cv2.LINE_AA)
            cv2.circle(frame, end, 5, (235, 245, 255), 1, cv2.LINE_AA)

    @staticmethod
    def _draw_glow(
        frame: np.ndarray,
        string: StringSegment,
        pixel: Callable[[Point], tuple[int, int]],
        color: tuple[int, int, int],
        active: bool,
        path: np.ndarray | None = None,
    ) -> None:
        start = pixel(string.start)
        end = pixel(string.end)
        thickness = 6 if active else 5
        endpoint_radius = 5 if active else 4
        StringManager._draw_path(frame, start, end, path, color, thickness)
        cv2.circle(frame, start, endpoint_radius, color, -1, cv2.LINE_AA)
        cv2.circle(frame, end, endpoint_radius, color, -1, cv2.LINE_AA)

    @staticmethod
    def _draw_path(
        frame: np.ndarray,
        start: tuple[int, int],
        end: tuple[int, int],
        path: np.ndarray | None,
        color: tuple[int, int, int],
        thickness: int,
    ) -> None:
        if path is None:
            cv2.line(frame, start, end, color, thickness, cv2.LINE_AA)
        else:
            cv2.polylines(
                frame,
                [path],
                False,
                color,
                thickness,
                cv2.LINE_AA,
            )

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
    def _draw_note_label(
        frame: np.ndarray,
        string: StringSegment,
        pixel: Callable[[Point], tuple[int, int]],
        highlighted: bool,
    ) -> None:
        start = pixel(string.start)
        end = pixel(string.end)
        dx = end[0] - start[0]
        dy = end[1] - start[1]
        length = math.hypot(dx, dy)
        if length == 0:
            normal_x, normal_y = 0.0, -1.0
        else:
            normal_x, normal_y = -dy / length, dx / length

        side = 1 if string.string_id % 2 == 0 else -1
        center_x = round(
            (start[0] + end[0]) / 2
            + normal_x * NOTE_LABEL_OFFSET * side
        )
        center_y = round(
            (start[1] + end[1]) / 2
            + normal_y * NOTE_LABEL_OFFSET * side
        )
        midi_note = (
            string.midi_note
            if string.midi_note is not None
            else note_for_string_id(string.string_id)
        )
        label = note_name(midi_note)
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.42
        thickness = 1
        padding = 4
        text_size, baseline = cv2.getTextSize(label, font, font_scale, thickness)
        box_width = text_size[0] + padding * 2
        box_height = text_size[1] + baseline + padding * 2
        height, width = frame.shape[:2]
        left = min(max(center_x - box_width // 2, 0), max(width - box_width, 0))
        top = min(max(center_y - box_height // 2, 0), max(height - box_height, 0))
        bottom_right = (
            min(left + box_width - 1, width - 1),
            min(top + box_height - 1, height - 1),
        )
        outline = (255, 255, 255) if highlighted else string.color
        cv2.rectangle(frame, (left, top), bottom_right, (18, 22, 32), -1)
        cv2.rectangle(frame, (left, top), bottom_right, outline, 1)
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

    @staticmethod
    def _react_color(
        color: tuple[int, int, int],
        intensity: float,
    ) -> tuple[int, int, int]:
        blend = min(max(intensity, 0.0), 1.0)
        highlight = (255, 245, 225)
        return tuple(
            round(base + (target - base) * blend)
            for base, target in zip(color, highlight)
        )
