"""Background hand landmark detection and optional debug visualization."""

import math
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TypeAlias

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision


Point: TypeAlias = tuple[float, float]
LANDMARK_COUNT = 21
THUMB_TIP_INDEX = 4
INDEX_TIP_INDEX = 8
INDEX_MCP_INDEX = 5
PINKY_MCP_INDEX = 17
DEFAULT_MAX_HANDS = 2
DEFAULT_PINCH_THRESHOLD = 0.45
DEFAULT_RELEASE_THRESHOLD = 0.60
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


class PinchDetector:
    def __init__(self, pinch_threshold: float, release_threshold: float) -> None:
        if (
            not math.isfinite(pinch_threshold)
            or not math.isfinite(release_threshold)
            or pinch_threshold < 0
            or release_threshold <= pinch_threshold
        ):
            raise ValueError(
                "Pinch thresholds must be finite and release_threshold must be "
                "greater than a non-negative pinch_threshold."
            )

        self.pinch_threshold = pinch_threshold
        self.release_threshold = release_threshold
        self._states: dict[str, bool] = {}

    def update(self, hand_id: str, pinch_ratio: float) -> bool:
        is_pinching = self._states.get(hand_id, False)
        if pinch_ratio <= self.pinch_threshold:
            is_pinching = True
        elif pinch_ratio >= self.release_threshold:
            is_pinching = False

        self._states[hand_id] = is_pinching
        return is_pinching

    def retain_detected_hands(self, hand_ids: set[str]) -> None:
        self._states = {
            hand_id: state
            for hand_id, state in self._states.items()
            if hand_id in hand_ids
        }


class HandTracker:
    def __init__(
        self,
        model_path: Path = MODEL_PATH,
        max_hands: int = DEFAULT_MAX_HANDS,
        pinch_threshold: float = DEFAULT_PINCH_THRESHOLD,
        release_threshold: float = DEFAULT_RELEASE_THRESHOLD,
    ) -> None:
        if max_hands not in (1, 2):
            raise ValueError("max_hands must be 1 or 2.")
        if not model_path.is_file():
            raise FileNotFoundError(
                f"Hand landmark model not found at {model_path}. "
                "Download it using the setup instructions in README.md."
            )

        self._pinch_detector = PinchDetector(pinch_threshold, release_threshold)
        options = vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=max_hands,
            min_hand_detection_confidence=0.6,
            min_hand_presence_confidence=0.6,
            min_tracking_confidence=0.6,
        )
        self._landmarker = vision.HandLandmarker.create_from_options(options)
        self._last_timestamp_ms = -1

    def process(self, frame: np.ndarray) -> tuple[HandTrackingResult, ...]:
        height, width = frame.shape[:2]
        if height <= 0 or width <= 0:
            raise ValueError("Cannot process an empty camera frame.")

        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
        timestamp_ms = max(self._last_timestamp_ms + 1, time.monotonic_ns() // 1_000_000)
        self._last_timestamp_ms = timestamp_ms
        result = self._landmarker.detect_for_video(image, timestamp_ms)

        tracking_results: list[HandTrackingResult] = []
        detected_hand_ids: set[str] = set()
        aspect_ratio = width / height

        for hand_index, raw_landmarks in enumerate(result.hand_landmarks):
            if len(raw_landmarks) != LANDMARK_COUNT:
                raise RuntimeError(
                    f"Expected {LANDMARK_COUNT} hand landmarks, got {len(raw_landmarks)}."
                )

            landmarks = tuple((point.x, point.y) for point in raw_landmarks)
            spatial_landmarks = tuple(
                (point.x * aspect_ratio, point.y, point.z * aspect_ratio)
                for point in raw_landmarks
            )
            handedness, hand_id = self._identify_hand(result, hand_index, detected_hand_ids)
            detected_hand_ids.add(hand_id)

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
            is_pinching = self._pinch_detector.update(hand_id, pinch_ratio)
            tracking_results.append(
                HandTrackingResult(
                    handedness=handedness,
                    landmarks=landmarks,
                    thumb_tip=thumb_tip,
                    index_tip=index_tip,
                    tip_distance=tip_distance,
                    is_pinching=is_pinching,
                    pinch_ratio=pinch_ratio,
                )
            )

        self._pinch_detector.retain_detected_hands(detected_hand_ids)
        return tuple(tracking_results)

    @staticmethod
    def _identify_hand(
        result: vision.HandLandmarkerResult,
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
                f"palm ratio {tracking.pinch_ratio:.2f}",
                (24, 145 + hand_index * 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.65,
                (0, 255, 0) if tracking.is_pinching else (255, 255, 255),
                2,
                cv2.LINE_AA,
            )

    def close(self) -> None:
        self._landmarker.close()
