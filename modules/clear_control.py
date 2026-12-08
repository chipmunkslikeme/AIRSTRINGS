"""Confirmed keyboard and button control for clearing created strings."""

import math
import time
from collections.abc import Callable

import cv2
import numpy as np


CLEAR_CONFIRMATION_SECONDS = 5.0
BUTTON_MARGIN = 24
BUTTON_HEIGHT = 42
BUTTON_WIDTH = 300


class ClearAllController:
    def __init__(
        self,
        clear_strings: Callable[[], None],
        confirmation_seconds: float = CLEAR_CONFIRMATION_SECONDS,
    ) -> None:
        if not math.isfinite(confirmation_seconds) or confirmation_seconds <= 0:
            raise ValueError("confirmation_seconds must be finite and positive.")
        self._clear_strings = clear_strings
        self.confirmation_seconds = confirmation_seconds
        self._confirmation_deadline: float | None = None
        self._button_bounds: tuple[int, int, int, int] | None = None

    def handle_key(self, key: int, now: float | None = None) -> bool:
        current_time = time.monotonic() if now is None else now
        character = chr(key & 0xFF).lower() if 0 <= key <= 255 else ""
        pending = self._is_confirmation_pending(current_time)

        if character == "c":
            if pending:
                self._confirm_clear()
                return True
            self._request_confirmation(current_time)
        elif character == "y" and pending:
            self._confirm_clear()
            return True
        elif character == "n":
            self._confirmation_deadline = None
        return False

    def handle_mouse(
        self,
        event: int,
        x: int,
        y: int,
        flags: int = 0,
        parameter: object | None = None,
    ) -> bool:
        del flags, parameter
        if event != cv2.EVENT_LBUTTONDOWN or self._button_bounds is None:
            return False

        left, top, right, bottom = self._button_bounds
        if not (left <= x <= right and top <= y <= bottom):
            return False

        current_time = time.monotonic()
        if self._is_confirmation_pending(current_time):
            self._confirm_clear()
        else:
            self._request_confirmation(current_time)
        return True

    def draw(self, frame: np.ndarray, now: float | None = None) -> None:
        current_time = time.monotonic() if now is None else now
        pending = self._is_confirmation_pending(current_time)
        height, width = frame.shape[:2]
        button_width = min(BUTTON_WIDTH, max(width - 2 * BUTTON_MARGIN, 1))
        left = min(BUTTON_MARGIN, max(width - button_width, 0))
        top = max(height - BUTTON_HEIGHT - BUTTON_MARGIN, 0)
        right = left + button_width
        bottom = min(top + BUTTON_HEIGHT, height - 1)
        self._button_bounds = (left, top, right, bottom)

        cv2.rectangle(frame, (left, top), (right, bottom), (55, 55, 55), -1)
        label = (
            "CONFIRM CLEAR: C OR Y  |  N CANCEL"
            if pending
            else "CLEAR ALL STRINGS  |  C"
        )
        cv2.putText(
            frame,
            label,
            (left + 10, min(top + 28, height - 4)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )

    def _request_confirmation(self, now: float) -> None:
        self._confirmation_deadline = now + self.confirmation_seconds

    def _is_confirmation_pending(self, now: float) -> bool:
        if self._confirmation_deadline is None:
            return False
        if now > self._confirmation_deadline:
            self._confirmation_deadline = None
            return False
        return True

    def _confirm_clear(self) -> None:
        self._clear_strings()
        self._confirmation_deadline = None
