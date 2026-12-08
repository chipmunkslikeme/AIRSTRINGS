"""Coordinate draw/play behavior without coupling string creation to plucking."""

import time
from collections.abc import Sequence
from enum import Enum

from modules.hand_tracking import HandTrackingResult
from modules.pluck_detection import PluckDetector, PluckEvent
from modules.string_creation import StringManager


class InteractionMode(str, Enum):
    DRAW = "DRAW"
    PLAY = "PLAY"


class InteractionModeController:
    def __init__(
        self,
        string_manager: StringManager,
        pluck_detector: PluckDetector,
    ) -> None:
        self.string_manager = string_manager
        self.pluck_detector = pluck_detector
        self.mode = InteractionMode.DRAW
        self._pinching_hand_ids: set[str] = set()

    def toggle(self) -> InteractionMode:
        self.string_manager.cancel_active_strings(self._pinching_hand_ids)
        self.pluck_detector.reset()
        self.mode = (
            InteractionMode.PLAY
            if self.mode is InteractionMode.DRAW
            else InteractionMode.DRAW
        )
        return self.mode

    def update(
        self,
        tracking_results: Sequence[HandTrackingResult],
        frame_width: int,
        frame_height: int,
        now: float | None = None,
    ) -> tuple[PluckEvent, ...]:
        current_time = time.monotonic() if now is None else now
        for tracking in tracking_results:
            hand_id = tracking.handedness.casefold()
            if tracking.is_pinching:
                self._pinching_hand_ids.add(hand_id)
            else:
                self._pinching_hand_ids.discard(hand_id)
        if self.mode is InteractionMode.DRAW:
            self.string_manager.update(tracking_results, now=current_time)
            return ()

        events = self.pluck_detector.update(
            tracking_results,
            self.string_manager.completed_strings,
            frame_width,
            frame_height,
            now=current_time,
        )
        self.string_manager.update(
            tracking_results,
            now=current_time,
            allow_creation=False,
        )
        return events
