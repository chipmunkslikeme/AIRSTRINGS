"""AIRSTRINGS application entry point."""

import argparse
import time

import cv2

from config import CAMERA_HEIGHT, CAMERA_WIDTH, WINDOW_NAME
from modules.camera import Camera
from modules.clear_control import ClearAllController
from modules.audio_engine import AudioEngine, normalized_position_along_string
from modules.hand_tracking import HandTracker
from modules.interaction_mode import InteractionMode, InteractionModeController
from modules.note_assignment import note_for_string_id
from modules.performance_diagnostics import PerformanceDiagnostics
from modules.pluck_detection import PluckDetector
from modules.string_creation import StringManager


MODE_TOGGLE_KEY = ord("m")
DIAGNOSTICS_TOGGLE_KEY = ord("d")


def main(
    debug: bool = False,
    camera_width: int = CAMERA_WIDTH,
    camera_height: int = CAMERA_HEIGHT,
    diagnostics_enabled: bool = False,
) -> int:
    camera = Camera(width=camera_width, height=camera_height)
    if not camera.open():
        print("ERROR: Could not open webcam 0.")
        print("Check that the camera is connected and not used by another application.")
        return 1

    print("AIRSTRINGS - DRAW mode")
    print("Press M to switch modes, D for diagnostics, ESC or Q to quit.")
    if debug:
        print("DEBUG MODE enabled.")

    audio_engine = AudioEngine()
    hand_tracker: HandTracker | None = None
    string_manager = StringManager()
    pluck_detector = PluckDetector()
    interaction = InteractionModeController(string_manager, pluck_detector)
    diagnostics = PerformanceDiagnostics()
    clear_controller = ClearAllController(string_manager.clear_all)
    diagnostics_visible = debug or diagnostics_enabled

    def handle_mouse(event: int, x: int, y: int, flags: int, parameter: object) -> None:
        if clear_controller.handle_mouse(event, x, y, flags, parameter):
            return
        string_manager.select_at(x, y, frame_width, frame_height)

    frame_width = camera_width
    frame_height = camera_height
    printed_frame_settings = False

    try:
        if not audio_engine.initialize():
            print(
                "WARNING: Audio is unavailable; continuing without sound. "
                f"{audio_engine.error or 'No audio device could be initialized.'}"
            )
        cv2.namedWindow(WINDOW_NAME)
        cv2.setMouseCallback(WINDOW_NAME, handle_mouse)
        hand_tracker = HandTracker()
        while True:
            frame = camera.read()
            if frame is None:
                print("ERROR: Webcam stopped returning frames.")
                return 1

            frame_height, frame_width = frame.shape[:2]
            diagnostics.record_capture(time.perf_counter())
            if debug and not printed_frame_settings:
                print(
                    f"Actual webcam frame: {frame_width}x{frame_height}; "
                    f"pinch ratio thresholds: "
                    f"{hand_tracker.pinch_start_threshold:.2f}/"
                    f"{hand_tracker.pinch_release_threshold:.2f}; "
                    f"tracking grace: {hand_tracker.tracking_loss_grace_ms} ms."
                )
                printed_frame_settings = True
            tracking = hand_tracker.process(frame)
            pluck_events = interaction.update(
                tracking,
                frame_width,
                frame_height,
            )
            for event in pluck_events:
                event_time = event.occurred_at
                if event_time is None:
                    event_time = time.monotonic()
                if debug:
                    print(
                        f"PLUCK: {event.handedness} hand crossed "
                        f"string {event.string_id}."
                    )
                string = next(
                    (
                        candidate
                        for candidate in string_manager.completed_strings
                        if candidate.string_id == event.string_id
                    ),
                    None,
                )
                if string is None:
                    print(
                        f"WARNING: String {event.string_id} was not found; "
                        "its pluck was not played."
                    )
                    continue
                string_manager.highlight_pluck(event.string_id, now=event_time)
                position = normalized_position_along_string(
                    event.position,
                    string.start,
                    string.end,
                    frame_width,
                    frame_height,
                )
                if position is None:
                    print(
                        f"WARNING: String {event.string_id} has no playable "
                        "length; its pluck was not played."
                    )
                    continue
                string_manager.trigger_pluck_animation(
                    event.string_id,
                    event.intensity,
                    now=event_time,
                    position=position,
                )
                note = (
                    string.midi_note
                    if string.midi_note is not None
                    else note_for_string_id(string.string_id)
                )
                audio_engine.play_note(note, position)
            string_manager.draw(frame)
            if debug and diagnostics_visible:
                hand_tracker.draw_debug(frame, tracking)
            if diagnostics_visible:
                PerformanceDiagnostics.draw(
                    frame,
                    tracking,
                    diagnostics.capture_fps,
                    hand_tracker.inference_fps,
                    hand_tracker.average_inference_ms,
                    hand_tracker.diagnostic_pinch_state,
                )

            mode_color = (
                (110, 245, 180)
                if interaction.mode is InteractionMode.DRAW
                else (255, 170, 90)
            )
            cv2.putText(
                frame,
                f"{interaction.mode.value} MODE",
                (24, 36),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.62,
                mode_color,
                1,
                cv2.LINE_AA,
            )
            clear_controller.draw(frame)

            cv2.imshow(WINDOW_NAME, frame)
            raw_key = cv2.waitKey(1)
            key = raw_key & 0xFF
            if key in (27, ord("q"), ord("Q")):
                break
            if raw_key != -1:
                clear_controller.handle_key(key)
            if key in (MODE_TOGGLE_KEY, MODE_TOGGLE_KEY - 32):
                interaction.toggle()
            elif key in (
                DIAGNOSTICS_TOGGLE_KEY,
                DIAGNOSTICS_TOGGLE_KEY - 32,
            ):
                diagnostics_visible = not diagnostics_visible
            if key in (8, 127) or raw_key == 301:
                string_manager.delete_selected()
    except KeyboardInterrupt:
        pass
    finally:
        if hand_tracker is not None:
            hand_tracker.close()
        audio_engine.close()
        camera.release()
        cv2.destroyAllWindows()

    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the AIRSTRINGS webcam experience.")
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Show hand landmarks and the performance diagnostics overlay.",
    )
    parser.add_argument(
        "--diagnostics",
        action="store_true",
        help="Show the performance diagnostics overlay without hand landmarks.",
    )
    parser.add_argument(
        "--camera-width",
        type=int,
        default=CAMERA_WIDTH,
        help="Requested webcam frame width (try 1920 for small/distant hands).",
    )
    parser.add_argument(
        "--camera-height",
        type=int,
        default=CAMERA_HEIGHT,
        help="Requested webcam frame height (try 1080 with a 1920-pixel width).",
    )
    arguments = parser.parse_args()
    raise SystemExit(
        main(
            debug=arguments.debug,
            camera_width=arguments.camera_width,
            camera_height=arguments.camera_height,
            diagnostics_enabled=arguments.diagnostics,
        )
    )
