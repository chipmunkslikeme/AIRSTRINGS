"""Lightweight timing and hand-state diagnostics for the debug overlay."""

import time
from collections import deque

import cv2
import numpy as np

from modules.hand_tracking import HandTrackingResult


FPS_WINDOW_SIZE = 30


class PerformanceDiagnostics:
    def __init__(self) -> None:
        self._capture_timestamps: deque[float] = deque(maxlen=FPS_WINDOW_SIZE)

    def record_capture(self, timestamp: float | None = None) -> None:
        self._capture_timestamps.append(
            time.perf_counter() if timestamp is None else timestamp
        )

    @property
    def capture_fps(self) -> float:
        if len(self._capture_timestamps) < 2:
            return 0.0
        elapsed = self._capture_timestamps[-1] - self._capture_timestamps[0]
        if elapsed <= 0:
            return 0.0
        return (len(self._capture_timestamps) - 1) / elapsed

    @staticmethod
    def draw(
        frame: np.ndarray,
        tracking_results: tuple[HandTrackingResult, ...],
        capture_fps: float,
        mediapipe_fps: float,
        average_inference_ms: float,
        missing_hand_state: str = "IDLE",
    ) -> None:
        height, width = frame.shape[:2]
        x = max(24, width - 410)
        y = 28
        lines = [
            f"Frame: {width} x {height}",
            f"Camera capture FPS: {capture_fps:.1f}",
            f"MediaPipe FPS: {mediapipe_fps:.1f}",
            f"Avg inference: {average_inference_ms:.1f} ms",
            f"Hand detected: {'YES' if tracking_results else 'NO'}"
            + (f" ({len(tracking_results)})" if tracking_results else ""),
        ]
        if tracking_results:
            lines.extend(
                f"{tracking.handedness}: pinch {tracking.pinch_ratio:.3f} | "
                f"{tracking.pinch_state}"
                for tracking in tracking_results
            )
        else:
            lines.append(f"Pinch ratio: N/A | {missing_hand_state}")

        for line in lines:
            cv2.putText(
                frame,
                line,
                (x, y),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.48,
                (255, 255, 255),
                1,
                cv2.LINE_AA,
            )
            y += 21
