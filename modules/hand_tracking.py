"""Background hand landmark detection and optional debug visualization."""

import math
import time
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TypeAlias

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision
from mediapipe.tasks.python.vision.hand_landmarker import (
    HandLandmarkerResult as MediaPipeHandLandmarkerResult,
)


Point: TypeAlias = tuple[float, float]
LANDMARK_COUNT = 21
THUMB_TIP_INDEX = 4
INDEX_TIP_INDEX = 8
INDEX_MCP_INDEX = 5
PINKY_MCP_INDEX = 17
DEFAULT_MAX_HANDS = 2
PINCH_START_THRESHOLD = 0.42
PINCH_RELEASE_THRESHOLD = 0.72
PINCH_CONFIRMATION_FRAMES = 3
PINCH_RELEASE_CONFIRMATION_FRAMES = 3
LANDMARK_SMOOTHING_ALPHA = 0.65
TRACKING_LOSS_GRACE_MS = 450
INFERENCE_METRICS_WINDOW = 60
MIN_HAND_DETECTION_CONFIDENCE = 0.45
MIN_HAND_PRESENCE_CONFIDENCE = 0.45
MIN_TRACKING_CONFIDENCE = 0.45
MIN_HANDEDNESS_CONFIDENCE = 0.35
DEFAULT_PINCH_THRESHOLD = PINCH_START_THRESHOLD
DEFAULT_RELEASE_THRESHOLD = PINCH_RELEASE_THRESHOLD
MODEL_PATH = Path(__file__).resolve().parents[1] / "models" / "hand_landmarker.task"


@dataclass(frozen=True)
class HandTrackingResult:
    handedness: str
    landmarks: tuple[Point, ...]
    thumb_tip: Point
    index_tip: Point
    tip_distance: float
    is_pinching: bool
    pinch_ratio: float
    confidence: float = 1.0
    pinch_release_pending: bool = False
    pinch_state: str = "IDLE"


class PinchDetector:
    def __init__(
        self,
        pinch_start_threshold: float = PINCH_START_THRESHOLD,
        pinch_release_threshold: float = PINCH_RELEASE_THRESHOLD,
        confirmation_frames: int = PINCH_CONFIRMATION_FRAMES,
        release_confirmation_frames: int = PINCH_RELEASE_CONFIRMATION_FRAMES,
        tracking_loss_grace_ms: int = TRACKING_LOSS_GRACE_MS,
    ) -> None:
        if (
            not math.isfinite(pinch_start_threshold)
            or not math.isfinite(pinch_release_threshold)
            or pinch_start_threshold < 0
            or pinch_release_threshold <= pinch_start_threshold
        ):
            raise ValueError(
                "Pinch thresholds must be finite and release_threshold must be "
                "greater than a non-negative pinch_threshold."
            )
        if confirmation_frames < 1:
            raise ValueError("confirmation_frames must be at least 1.")
        if release_confirmation_frames < 1:
            raise ValueError("release_confirmation_frames must be at least 1.")
        if tracking_loss_grace_ms < 0:
            raise ValueError("tracking_loss_grace_ms cannot be negative.")

        self.pinch_start_threshold = pinch_start_threshold
        self.pinch_release_threshold = pinch_release_threshold
        self.pinch_threshold = pinch_start_threshold
        self.release_threshold = pinch_release_threshold
        self.confirmation_frames = confirmation_frames
        self.release_confirmation_frames = release_confirmation_frames
        self.tracking_loss_grace_ms = tracking_loss_grace_ms
        self._states: dict[str, bool] = {}
        self._candidate_frames: dict[str, int] = {}
        self._last_seen_ms: dict[str, int] = {}
        self._released_hands: set[str] = set()

    def update(
        self,
        hand_id: str,
        pinch_ratio: float,
        timestamp_ms: int | None = None,
    ) -> bool:
        if timestamp_ms is None:
            timestamp_ms = time.monotonic_ns() // 1_000_000
        was_pinching = self._states.get(hand_id, False)
        self._released_hands.discard(hand_id)
        is_pinching = self._states.get(hand_id, False)
        candidate_frames = self._candidate_frames.get(hand_id, 0)
        self._last_seen_ms[hand_id] = timestamp_ms

        if not math.isfinite(pinch_ratio):
            candidate_frames = 0
        elif not is_pinching and pinch_ratio <= self.pinch_start_threshold:
            candidate_frames += 1
            if candidate_frames >= self.confirmation_frames:
                is_pinching = True
                candidate_frames = 0
        elif is_pinching and pinch_ratio >= self.pinch_release_threshold:
            candidate_frames += 1
            if candidate_frames >= self.release_confirmation_frames:
                is_pinching = False
                candidate_frames = 0
        else:
            candidate_frames = 0

        self._states[hand_id] = is_pinching
        self._candidate_frames[hand_id] = candidate_frames
        if was_pinching and not is_pinching:
            self._released_hands.add(hand_id)
        return is_pinching

    def diagnostic_state(self, hand_id: str) -> str:
        if hand_id in self._released_hands:
            return "RELEASED"
        if self._states.get(hand_id, False):
            return "HOLDING"
        if self._candidate_frames.get(hand_id, 0) > 0:
            return "STARTING"
        return "IDLE"

    def is_release_pending(self, hand_id: str) -> bool:
        return (
            self._states.get(hand_id, False)
            and self._candidate_frames.get(hand_id, 0) > 0
        )

    def retain_detected_hands(
        self,
        hand_ids: set[str],
        timestamp_ms: int | None = None,
    ) -> None:
        if timestamp_ms is None:
            timestamp_ms = time.monotonic_ns() // 1_000_000
        expired_hand_ids = {
            hand_id
            for hand_id, last_seen in self._last_seen_ms.items()
            if hand_id not in hand_ids
            and timestamp_ms - last_seen > self.tracking_loss_grace_ms
        }
        for hand_id in expired_hand_ids:
            self._states.pop(hand_id, None)
            self._candidate_frames.pop(hand_id, None)
            self._last_seen_ms.pop(hand_id, None)
            self._released_hands.discard(hand_id)

    def pause(self, hand_id: str) -> None:
        self._candidate_frames[hand_id] = 0


class LandmarkSmoother:
    def __init__(
        self,
        alpha: float = LANDMARK_SMOOTHING_ALPHA,
        tracking_loss_grace_ms: int = TRACKING_LOSS_GRACE_MS,
    ) -> None:
        if not math.isfinite(alpha) or not 0 < alpha <= 1:
            raise ValueError("alpha must be greater than 0 and no greater than 1.")
        if tracking_loss_grace_ms < 0:
            raise ValueError("tracking_loss_grace_ms cannot be negative.")

        self.alpha = alpha
        self.tracking_loss_grace_ms = tracking_loss_grace_ms
        self._landmarks: dict[str, tuple[tuple[float, float, float], ...]] = {}
        self._last_seen_ms: dict[str, int] = {}

    def update(
        self,
        hand_id: str,
        landmarks: tuple[tuple[float, float, float], ...],
        timestamp_ms: int,
    ) -> tuple[tuple[float, float, float], ...]:
        previous = self._landmarks.get(hand_id)
        if previous is None or len(previous) != len(landmarks):
            smoothed = landmarks
        else:
            smoothed = tuple(
                tuple(
                    self.alpha * current + (1 - self.alpha) * old
                    for old, current in zip(old_point, current_point)
                )
                for old_point, current_point in zip(previous, landmarks)
            )

        self._landmarks[hand_id] = smoothed
        self._last_seen_ms[hand_id] = timestamp_ms
        return smoothed

    def retain_detected_hands(self, hand_ids: set[str], timestamp_ms: int) -> None:
        expired_hand_ids = {
            hand_id
            for hand_id, last_seen in self._last_seen_ms.items()
            if hand_id not in hand_ids
            and timestamp_ms - last_seen > self.tracking_loss_grace_ms
        }
        for hand_id in expired_hand_ids:
            self._landmarks.pop(hand_id, None)
            self._last_seen_ms.pop(hand_id, None)


class HandTracker:
    def __init__(
        self,
        model_path: Path = MODEL_PATH,
        max_hands: int = DEFAULT_MAX_HANDS,
        pinch_threshold: float | None = None,
        release_threshold: float | None = None,
        *,
        pinch_start_threshold: float | None = None,
        pinch_release_threshold: float | None = None,
        confirmation_frames: int = PINCH_CONFIRMATION_FRAMES,
        smoothing_alpha: float = LANDMARK_SMOOTHING_ALPHA,
        tracking_loss_grace_ms: int = TRACKING_LOSS_GRACE_MS,
        release_confirmation_frames: int = PINCH_RELEASE_CONFIRMATION_FRAMES,
        min_hand_detection_confidence: float = MIN_HAND_DETECTION_CONFIDENCE,
        min_hand_presence_confidence: float = MIN_HAND_PRESENCE_CONFIDENCE,
        min_tracking_confidence: float = MIN_TRACKING_CONFIDENCE,
        min_handedness_confidence: float = MIN_HANDEDNESS_CONFIDENCE,
    ) -> None:
        if max_hands not in (1, 2):
            raise ValueError("max_hands must be 1 or 2.")
        if pinch_threshold is not None and pinch_start_threshold is not None:
            raise ValueError("Set only one of pinch_threshold and pinch_start_threshold.")
        if release_threshold is not None and pinch_release_threshold is not None:
            raise ValueError(
                "Set only one of release_threshold and pinch_release_threshold."
            )
        confidence_thresholds = (
            min_hand_detection_confidence,
            min_hand_presence_confidence,
            min_tracking_confidence,
            min_handedness_confidence,
        )
        if any(
            not math.isfinite(value) or not 0 <= value <= 1
            for value in confidence_thresholds
        ):
            raise ValueError("Tracking confidence thresholds must be between 0 and 1.")
        if not model_path.is_file():
            raise FileNotFoundError(
                f"Hand landmark model not found at {model_path}. "
                "Download it using the setup instructions in README.md."
            )

        start_threshold = (
            pinch_start_threshold
            if pinch_start_threshold is not None
            else pinch_threshold
            if pinch_threshold is not None
            else PINCH_START_THRESHOLD
        )
        release_threshold_value = (
            pinch_release_threshold
            if pinch_release_threshold is not None
            else release_threshold
            if release_threshold is not None
            else PINCH_RELEASE_THRESHOLD
        )
        self._pinch_detector = PinchDetector(
            start_threshold,
            release_threshold_value,
            confirmation_frames,
            release_confirmation_frames,
            tracking_loss_grace_ms,
        )
        self._landmark_smoother = LandmarkSmoother(
            smoothing_alpha,
            tracking_loss_grace_ms,
        )
        self.tracking_loss_grace_ms = tracking_loss_grace_ms
        self.pinch_start_threshold = start_threshold
        self.pinch_release_threshold = release_threshold_value
        self.confirmation_frames = confirmation_frames
        self.release_confirmation_frames = release_confirmation_frames
        self.min_hand_detection_confidence = min_hand_detection_confidence
        self.min_hand_presence_confidence = min_hand_presence_confidence
        self.min_tracking_confidence = min_tracking_confidence
        options = vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=max_hands,
            min_hand_detection_confidence=min_hand_detection_confidence,
            min_hand_presence_confidence=min_hand_presence_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )
        self.min_handedness_confidence = min_handedness_confidence
        self._landmarker = vision.HandLandmarker.create_from_options(options)
        self._last_timestamp_ms = -1
        self._inference_durations_ms: deque[float] = deque(maxlen=INFERENCE_METRICS_WINDOW)
        self._inference_duration_total_ms = 0.0
        self._inference_completion_times: deque[float] = deque(
            maxlen=INFERENCE_METRICS_WINDOW
        )
        self._last_hand_id: str | None = None

    @property
    def average_inference_ms(self) -> float:
        if not self._inference_durations_ms:
            return 0.0
        return self._inference_duration_total_ms / len(self._inference_durations_ms)

    @property
    def inference_fps(self) -> float:
        if len(self._inference_completion_times) < 2:
            return 0.0
        elapsed = (
            self._inference_completion_times[-1]
            - self._inference_completion_times[0]
        )
        if elapsed <= 0:
            return 0.0
        return (len(self._inference_completion_times) - 1) / elapsed

    @property
    def diagnostic_pinch_state(self) -> str:
        if self._last_hand_id is None:
            return "IDLE"
        return self._pinch_detector.diagnostic_state(self._last_hand_id)

    def process(self, frame: np.ndarray) -> tuple[HandTrackingResult, ...]:
        height, width = frame.shape[:2]
        if height <= 0 or width <= 0:
            raise ValueError("Cannot process an empty camera frame.")

        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
        timestamp_ms = max(self._last_timestamp_ms + 1, time.monotonic_ns() // 1_000_000)
        self._last_timestamp_ms = timestamp_ms
        self._pinch_detector.retain_detected_hands(set(), timestamp_ms)
        self._landmark_smoother.retain_detected_hands(set(), timestamp_ms)
        inference_started = time.perf_counter()
        result = self._landmarker.detect_for_video(image, timestamp_ms)
        inference_finished = time.perf_counter()
        inference_duration_ms = (inference_finished - inference_started) * 1000
        if len(self._inference_durations_ms) == INFERENCE_METRICS_WINDOW:
            self._inference_duration_total_ms -= self._inference_durations_ms[0]
        self._inference_durations_ms.append(inference_duration_ms)
        self._inference_duration_total_ms += inference_duration_ms
        self._inference_completion_times.append(inference_finished)

        tracking_results: list[HandTrackingResult] = []
        detected_hand_ids: set[str] = set()
        reliable_hand_ids: set[str] = set()
        aspect_ratio = width / height

        for hand_index, raw_landmarks in enumerate(result.hand_landmarks):
            if len(raw_landmarks) != LANDMARK_COUNT:
                raise RuntimeError(
                    f"Expected {LANDMARK_COUNT} hand landmarks, got {len(raw_landmarks)}."
                )

            handedness, hand_id = self._identify_hand(result, hand_index, detected_hand_ids)
            detected_hand_ids.add(hand_id)
            self._last_hand_id = hand_id
            confidence = self._hand_confidence(result, hand_index)
            raw_landmarks_3d = tuple(
                (point.x, point.y, point.z) for point in raw_landmarks
            )
            if confidence >= self.min_handedness_confidence:
                reliable_hand_ids.add(hand_id)
                smoothed_landmarks = self._landmark_smoother.update(
                    hand_id,
                    raw_landmarks_3d,
                    timestamp_ms,
                )
            else:
                self._pinch_detector.pause(hand_id)
                smoothed_landmarks = raw_landmarks_3d
            landmarks = tuple((point[0], point[1]) for point in smoothed_landmarks)
            spatial_landmarks = tuple(
                (point[0] * aspect_ratio, point[1], point[2] * aspect_ratio)
                for point in smoothed_landmarks
            )

            thumb_tip = landmarks[THUMB_TIP_INDEX]
            index_tip = landmarks[INDEX_TIP_INDEX]
            palm_width = math.dist(
                spatial_landmarks[INDEX_MCP_INDEX],
                spatial_landmarks[PINKY_MCP_INDEX],
            )
            tip_distance = math.dist(
                spatial_landmarks[THUMB_TIP_INDEX],
                spatial_landmarks[INDEX_TIP_INDEX],
            )
            pinch_ratio = tip_distance / palm_width if palm_width > 0 else math.inf
            is_pinching = (
                confidence >= self.min_handedness_confidence
                and self._pinch_detector.update(
                    hand_id,
                    pinch_ratio,
                    timestamp_ms,
                )
            )
            tracking_results.append(
                HandTrackingResult(
                    handedness=handedness,
                    landmarks=landmarks,
                    thumb_tip=thumb_tip,
                    index_tip=index_tip,
                    tip_distance=tip_distance,
                    is_pinching=is_pinching,
                    pinch_ratio=pinch_ratio,
                    confidence=confidence,
                    pinch_release_pending=self._pinch_detector.is_release_pending(
                        hand_id
                    ),
                    pinch_state=self._pinch_detector.diagnostic_state(hand_id),
                )
            )

        self._pinch_detector.retain_detected_hands(reliable_hand_ids, timestamp_ms)
        self._landmark_smoother.retain_detected_hands(reliable_hand_ids, timestamp_ms)
        return tuple(tracking_results)

    @staticmethod
    def _hand_confidence(
        result: MediaPipeHandLandmarkerResult,
        hand_index: int,
    ) -> float:
        if hand_index >= len(result.handedness) or not result.handedness[hand_index]:
            return 0.0
        score = float(getattr(result.handedness[hand_index][0], "score", 0.0))
        if not math.isfinite(score):
            return 0.0
        return min(max(score, 0.0), 1.0)

    @staticmethod
    def _identify_hand(
        result: MediaPipeHandLandmarkerResult,
        hand_index: int,
        detected_hand_ids: set[str],
    ) -> tuple[str, str]:
        handedness = "Hand"
        if hand_index < len(result.handedness) and result.handedness[hand_index]:
            category = result.handedness[hand_index][0]
            handedness = category.category_name or category.display_name or handedness

        label = handedness.strip().title()
        if label not in ("Left", "Right"):
            label = f"Hand {hand_index + 1}"

        hand_id = label.casefold()
        if hand_id in detected_hand_ids:
            label = f"Hand {hand_index + 1}"
            hand_id = label.casefold()
        return label, hand_id

    @staticmethod
    def draw_debug(
        frame: np.ndarray,
        tracking_results: Sequence[HandTrackingResult],
    ) -> None:
        if not tracking_results:
            cv2.putText(
                frame,
                "NO HAND DETECTED",
                (24, 145),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.65,
                (0, 0, 255),
                2,
                cv2.LINE_AA,
            )
            return

        height, width = frame.shape[:2]

        def pixel(point: Point) -> tuple[int, int]:
            x = min(max(round(point[0] * width), 0), width - 1)
            y = min(max(round(point[1] * height), 0), height - 1)
            return x, y

        colors = ((80, 220, 80), (255, 150, 40))
        for hand_index, tracking in enumerate(tracking_results):
            color = colors[hand_index % len(colors)]
            for connection in vision.HandLandmarksConnections.HAND_CONNECTIONS:
                cv2.line(
                    frame,
                    pixel(tracking.landmarks[connection.start]),
                    pixel(tracking.landmarks[connection.end]),
                    color,
                    2,
                    cv2.LINE_AA,
                )

            for point in tracking.landmarks:
                cv2.circle(frame, pixel(point), 4, color, -1, cv2.LINE_AA)

            gesture = "PINCHING" if tracking.is_pinching else "NOT PINCHING"
            cv2.putText(
                frame,
                f"{tracking.handedness.upper()}: {gesture} | "
                f"tip distance {tracking.tip_distance:.3f} | "
                f"palm ratio {tracking.pinch_ratio:.2f} | "
                f"confidence {tracking.confidence:.2f}",
                (24, 145 + hand_index * 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.65,
                (0, 255, 0) if tracking.is_pinching else (255, 255, 255),
                2,
                cv2.LINE_AA,
            )

    def close(self) -> None:
        self._landmarker.close()
