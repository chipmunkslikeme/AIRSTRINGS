"""Detect fingertip crossings of completed virtual strings."""

import math
import time
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field

from modules.hand_tracking import HandTrackingResult, Point
from modules.string_creation import StringSegment


DEFAULT_CROSSING_DEADBAND_PX = 3.0
DEFAULT_REARM_DISTANCE_PX = 6.0
DEFAULT_PLUCK_COOLDOWN_SECONDS = 0.12
DEFAULT_TRACKING_LOSS_GRACE_SECONDS = 0.45
DEFAULT_MINIMUM_CONFIDENCE = 0.35
DEFAULT_MINIMUM_STRING_LENGTH_PX = 2.0
DEFAULT_LOW_CONFIDENCE_DEADBAND_BOOST_PX = 4.0
DEFAULT_MAXIMUM_SAMPLE_GAP_SECONDS = 0.3
MAX_PLUCK_SPEED_PX_PER_SECOND = 1200.0
_INTERSECTION_EPSILON = 1e-9


@dataclass(frozen=True)
class PluckEvent:
    """A detected pluck, with its crossing position in frame pixels."""

    handedness: str
    string_id: int
    position: Point
    intensity: float = 0.0
    occurred_at: float | None = None

    def __post_init__(self) -> None:
        if not math.isfinite(self.intensity) or not 0.0 <= self.intensity <= 1.0:
            raise ValueError("intensity must be finite and between 0 and 1.")
        if self.occurred_at is not None and not math.isfinite(self.occurred_at):
            raise ValueError("occurred_at must be finite when provided.")


@dataclass
class _StringCrossingState:
    stable_position: Point | None = None
    stable_side: int = 0
    latched: bool = False
    latched_side: int = 0
    last_event_time: float | None = None


@dataclass
class _HandState:
    previous_position: Point | None = None
    previous_confidence: float | None = None
    last_seen_time: float = 0.0
    strings: dict[int, _StringCrossingState] = field(default_factory=dict)


class PluckDetector:
    """Detect one completed-string crossing per hand movement.

    Distances and positions are measured in frame pixels. A crossing must
    move beyond its confidence-adjusted deadband on both sides of a string.
    Higher-confidence points use the configured deadband; lower-confidence
    points require a wider crossing margin to resist jitter. After an event,
    the hand must move beyond the rearm distance on the destination side
    before another event can be armed. The cooldown additionally suppresses
    rapid repeated crossings. Missing/low-confidence tracking and long sample
    gaps reset the sampled path, so reacquisition cannot create a false sweep.
    Defaults are a 3 px base deadband, 6 px rearm, 120 ms cooldown, 450 ms
    tracking grace, 0.35 minimum confidence, and 2 px minimum string length.
    The deadband increases by up to 4 px as confidence falls toward the
    accepted minimum; sample gaps longer than 300 ms reinitialize the path.
    """

    def __init__(
        self,
        crossing_deadband_px: float = DEFAULT_CROSSING_DEADBAND_PX,
        rearm_distance_px: float = DEFAULT_REARM_DISTANCE_PX,
        cooldown_seconds: float = DEFAULT_PLUCK_COOLDOWN_SECONDS,
        tracking_loss_grace_seconds: float = DEFAULT_TRACKING_LOSS_GRACE_SECONDS,
        minimum_confidence: float = DEFAULT_MINIMUM_CONFIDENCE,
        minimum_string_length_px: float = DEFAULT_MINIMUM_STRING_LENGTH_PX,
        low_confidence_deadband_boost_px: float = (
            DEFAULT_LOW_CONFIDENCE_DEADBAND_BOOST_PX
        ),
        maximum_sample_gap_seconds: float = DEFAULT_MAXIMUM_SAMPLE_GAP_SECONDS,
    ) -> None:
        if (
            not math.isfinite(crossing_deadband_px)
            or crossing_deadband_px <= 0
        ):
            raise ValueError("crossing_deadband_px must be finite and positive.")
        if (
            not math.isfinite(rearm_distance_px)
            or rearm_distance_px <= crossing_deadband_px
        ):
            raise ValueError(
                "rearm_distance_px must be finite and greater than the deadband."
            )
        if not math.isfinite(cooldown_seconds) or cooldown_seconds < 0:
            raise ValueError("cooldown_seconds must be finite and non-negative.")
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
            not math.isfinite(minimum_string_length_px)
            or minimum_string_length_px <= 0
        ):
            raise ValueError(
                "minimum_string_length_px must be finite and positive."
            )
        if (
            not math.isfinite(low_confidence_deadband_boost_px)
            or low_confidence_deadband_boost_px < 0
        ):
            raise ValueError(
                "low_confidence_deadband_boost_px must be finite and non-negative."
            )
        if (
            not math.isfinite(maximum_sample_gap_seconds)
            or maximum_sample_gap_seconds <= 0
        ):
            raise ValueError(
                "maximum_sample_gap_seconds must be finite and positive."
            )

        self.crossing_deadband_px = crossing_deadband_px
        self.rearm_distance_px = rearm_distance_px
        self.cooldown_seconds = cooldown_seconds
        self.tracking_loss_grace_seconds = tracking_loss_grace_seconds
        self.minimum_confidence = minimum_confidence
        self.minimum_string_length_px = minimum_string_length_px
        self.low_confidence_deadband_boost_px = low_confidence_deadband_boost_px
        self.maximum_sample_gap_seconds = maximum_sample_gap_seconds
        self._hands: dict[str, _HandState] = {}

    def update(
        self,
        tracking_results: Sequence[HandTrackingResult],
        completed_strings: Sequence[StringSegment],
        frame_width: int,
        frame_height: int,
        *,
        active_hand_ids: Collection[str] = (),
        now: float | None = None,
    ) -> tuple[PluckEvent, ...]:
        """Return pluck events for this frame; active strings are not pluckable."""
        if frame_width <= 0 or frame_height <= 0:
            raise ValueError("Frame dimensions must be positive.")
        current_time = time.monotonic() if now is None else now
        if not math.isfinite(current_time):
            raise ValueError("now must be finite.")

        string_geometries: list[tuple[StringSegment, Point, Point, float]] = []
        for string in completed_strings:
            geometry = self._string_geometry(string, frame_width, frame_height)
            if geometry is not None:
                string_geometries.append(geometry)
        live_string_ids = {geometry[0].string_id for geometry in string_geometries}
        active_ids = {hand_id.casefold() for hand_id in active_hand_ids}
        observed_hands: set[str] = set()
        events: list[PluckEvent] = []

        for tracking in tracking_results:
            hand_id = tracking.handedness.casefold()
            observed_hands.add(hand_id)
            hand_state = self._hands.setdefault(hand_id, _HandState())
            self._retain_live_strings(hand_state, live_string_ids)

            fingertip = tracking.index_tip
            if (
                not math.isfinite(tracking.confidence)
                or tracking.confidence < self.minimum_confidence
                or not self._valid_point(fingertip)
            ):
                self._reset_sampled_path(hand_state)
                continue

            sample_elapsed = current_time - hand_state.last_seen_time
            if (
                hand_state.previous_position is not None
                and sample_elapsed > self.maximum_sample_gap_seconds
            ):
                self._reset_sampled_path(hand_state)
                sample_elapsed = 0.0
            hand_state.last_seen_time = current_time
            position = (fingertip[0] * frame_width, fingertip[1] * frame_height)
            deadband_px = self._deadband_for_confidence(tracking.confidence)
            if hand_state.previous_position is None:
                self._initialize_sides(
                    hand_state,
                    string_geometries,
                    position,
                    deadband_px,
                )
                hand_state.previous_position = position
                hand_state.previous_confidence = tracking.confidence
                continue

            previous_position = hand_state.previous_position
            suppressed = (
                tracking.is_pinching
                or tracking.pinch_release_pending
                or tracking.pinch_state == "RELEASED"
                or hand_id in active_ids
            )
            candidates: list[
                tuple[float, int, Point, _StringCrossingState, int, float]
            ] = []

            for string, start, end, length in string_geometries:
                crossing_state = hand_state.strings.setdefault(
                    string.string_id,
                    _StringCrossingState(),
                )
                distance = self._signed_distance(position, start, end, length)
                side = self._stable_side(distance, deadband_px)
                rearm_distance_px = max(self.rearm_distance_px, 2 * deadband_px)

                if (
                    crossing_state.latched
                    and side == crossing_state.latched_side
                    and abs(distance) >= rearm_distance_px
                ):
                    crossing_state.latched = False

                if suppressed:
                    self._set_stable_position(
                        crossing_state,
                        position,
                        side,
                    )
                    continue

                if crossing_state.stable_position is None:
                    self._set_stable_position(
                        crossing_state,
                        position,
                        side,
                    )
                    continue

                if side == 0:
                    continue
                if side == crossing_state.stable_side:
                    crossing_state.stable_position = position
                    continue

                if (
                    not crossing_state.latched
                    and self._cooldown_elapsed(crossing_state, current_time)
                ):
                    crossing = self._crossing(
                        previous_position,
                        position,
                        start,
                        end,
                    )
                    if crossing is None:
                        crossing = self._crossing(
                            crossing_state.stable_position,
                            position,
                            start,
                            end,
                        )
                    if crossing is not None:
                        fraction, crossing_position = crossing
                        crossing_speed = 0.0
                        if sample_elapsed > 0.0:
                            previous_distance = self._signed_distance(
                                previous_position,
                                start,
                                end,
                                length,
                            )
                            crossing_speed = (
                                abs(distance - previous_distance) / sample_elapsed
                            )
                        candidates.append(
                            (
                                fraction,
                                string.string_id,
                                crossing_position,
                                crossing_state,
                                side,
                                crossing_speed,
                            )
                        )

                crossing_state.stable_position = position
                crossing_state.stable_side = side

            if candidates:
                (
                    _,
                    string_id,
                    crossing_position,
                    crossing_state,
                    side,
                    crossing_speed,
                ) = min(
                    candidates,
                    key=lambda candidate: (candidate[0], candidate[1]),
                )
                crossing_state.latched = True
                crossing_state.latched_side = side
                crossing_state.last_event_time = current_time
                previous_confidence = (
                    hand_state.previous_confidence
                    if hand_state.previous_confidence is not None
                    else tracking.confidence
                )
                events.append(
                    PluckEvent(
                        handedness=tracking.handedness,
                        string_id=string_id,
                        position=crossing_position,
                        intensity=self._normalized_intensity(
                            crossing_speed,
                            min(previous_confidence, tracking.confidence),
                        ),
                        occurred_at=current_time,
                    )
                )

            hand_state.previous_position = position
            hand_state.previous_confidence = tracking.confidence

        for hand_id, hand_state in tuple(self._hands.items()):
            if hand_id not in observed_hands:
                self._reset_sampled_path(hand_state)
            if current_time - hand_state.last_seen_time > self.tracking_loss_grace_seconds:
                del self._hands[hand_id]

        return tuple(events)

    def reset(self) -> None:
        """Forget sampled positions and latches when interaction mode changes."""
        self._hands.clear()

    def _string_geometry(
        self,
        string: StringSegment,
        frame_width: int,
        frame_height: int,
    ) -> tuple[StringSegment, Point, Point, float] | None:
        if not self._valid_point(string.start) or not self._valid_point(string.end):
            return None
        start = (string.start[0] * frame_width, string.start[1] * frame_height)
        end = (string.end[0] * frame_width, string.end[1] * frame_height)
        length = math.dist(start, end)
        if length < self.minimum_string_length_px:
            return None
        return string, start, end, length

    def _initialize_sides(
        self,
        hand_state: _HandState,
        geometries: Sequence[tuple[StringSegment, Point, Point, float]],
        position: Point,
        deadband_px: float,
    ) -> None:
        for string, start, end, length in geometries:
            crossing_state = hand_state.strings.setdefault(
                string.string_id,
                _StringCrossingState(),
            )
            distance = self._signed_distance(position, start, end, length)
            self._set_stable_position(
                crossing_state,
                position,
                self._stable_side(distance, deadband_px),
            )

    def _set_stable_position(
        self,
        crossing_state: _StringCrossingState,
        position: Point,
        side: int,
    ) -> None:
        if side == 0:
            crossing_state.stable_position = None
            crossing_state.stable_side = 0
        else:
            crossing_state.stable_position = position
            crossing_state.stable_side = side

    @staticmethod
    def _retain_live_strings(
        hand_state: _HandState,
        live_string_ids: set[int],
    ) -> None:
        for string_id in tuple(hand_state.strings):
            if string_id not in live_string_ids:
                del hand_state.strings[string_id]

    @staticmethod
    def _reset_sampled_path(hand_state: _HandState) -> None:
        hand_state.previous_position = None
        hand_state.previous_confidence = None
        for crossing_state in hand_state.strings.values():
            crossing_state.stable_position = None
            crossing_state.stable_side = 0

    @staticmethod
    def _valid_point(point: Point) -> bool:
        return len(point) == 2 and all(math.isfinite(value) for value in point)

    def _stable_side(self, signed_distance: float, deadband_px: float) -> int:
        if signed_distance > deadband_px:
            return 1
        if signed_distance < -deadband_px:
            return -1
        return 0

    def _deadband_for_confidence(self, confidence: float) -> float:
        if self.minimum_confidence == 1.0:
            return self.crossing_deadband_px
        bounded_confidence = min(max(confidence, self.minimum_confidence), 1.0)
        confidence_range = 1.0 - self.minimum_confidence
        uncertainty = (1.0 - bounded_confidence) / confidence_range
        return (
            self.crossing_deadband_px
            + uncertainty * self.low_confidence_deadband_boost_px
        )

    @staticmethod
    def _normalized_intensity(speed: float, confidence: float) -> float:
        if not math.isfinite(speed) or speed <= 0.0:
            return 0.0
        bounded_speed = min(speed, MAX_PLUCK_SPEED_PX_PER_SECOND)
        bounded_confidence = min(max(confidence, 0.0), 1.0)
        return (bounded_speed / MAX_PLUCK_SPEED_PX_PER_SECOND) * bounded_confidence

    @staticmethod
    def _signed_distance(
        point: Point,
        start: Point,
        end: Point,
        length: float,
    ) -> float:
        return (
            (end[0] - start[0]) * (point[1] - start[1])
            - (end[1] - start[1]) * (point[0] - start[0])
        ) / length

    @staticmethod
    def _crossing(
        path_start: Point,
        path_end: Point,
        string_start: Point,
        string_end: Point,
    ) -> tuple[float, Point] | None:
        path = (path_end[0] - path_start[0], path_end[1] - path_start[1])
        string = (
            string_end[0] - string_start[0],
            string_end[1] - string_start[1],
        )
        denominator = path[0] * string[1] - path[1] * string[0]
        if abs(denominator) <= _INTERSECTION_EPSILON:
            return None

        offset = (
            string_start[0] - path_start[0],
            string_start[1] - path_start[1],
        )
        fraction = (offset[0] * string[1] - offset[1] * string[0]) / denominator
        string_fraction = (
            offset[0] * path[1] - offset[1] * path[0]
        ) / denominator
        if not (
            -_INTERSECTION_EPSILON <= fraction <= 1 + _INTERSECTION_EPSILON
            and -_INTERSECTION_EPSILON
            <= string_fraction
            <= 1 + _INTERSECTION_EPSILON
        ):
            return None

        fraction = min(max(fraction, 0.0), 1.0)
        return (
            fraction,
            (
                path_start[0] + fraction * path[0],
                path_start[1] + fraction * path[1],
            ),
        )

    def _cooldown_elapsed(
        self,
        crossing_state: _StringCrossingState,
        current_time: float,
    ) -> bool:
        return (
            crossing_state.last_event_time is None
            or current_time - crossing_state.last_event_time >= self.cooldown_seconds
        )
