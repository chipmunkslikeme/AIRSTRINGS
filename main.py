"""AIRSTRINGS application entry point."""

import argparse
import time

import cv2

from config import CAMERA_HEIGHT, CAMERA_WIDTH, WINDOW_NAME
from modules.camera import Camera
from modules.clear_control import ClearAllController
from modules.hand_tracking import HandTracker
from modules.performance_diagnostics import PerformanceDiagnostics
from modules.string_creation import StringManager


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

    print("AIRSTRINGS - Milestone 3: string creation")
    print("Press ESC or Q to quit.")
    if debug:
        print("DEBUG MODE enabled.")

    hand_tracker: HandTracker | None = None
    string_manager = StringManager()
    diagnostics = PerformanceDiagnostics()
    clear_controller = ClearAllController(string_manager.clear_all)

    def handle_mouse(event: int, x: int, y: int, flags: int, parameter: object) -> None:
        if clear_controller.handle_mouse(event, x, y, flags, parameter):
            return
        string_manager.select_at(x, y, frame_width, frame_height)

    frame_width = camera_width
    frame_height = camera_height
    printed_frame_settings = False

    try:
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
            string_manager.update(tracking)
            string_manager.draw(frame)
            if debug:
                hand_tracker.draw_debug(frame, tracking)
            if debug or diagnostics_enabled:
                PerformanceDiagnostics.draw(
                    frame,
                    tracking,
                    diagnostics.capture_fps,
                    hand_tracker.inference_fps,
                    hand_tracker.average_inference_ms,
                    hand_tracker.diagnostic_pinch_state,
                )

            cv2.putText(
                frame,
                "AIRSTRINGS",
                (24, 42),
                cv2.FONT_HERSHEY_SIMPLEX,
                1.1,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )
            cv2.putText(
                frame,
                "PINCH + DRAG = CREATE STRING",
                (24, 82),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (180, 220, 255),
                1,
                cv2.LINE_AA,
            )
            cv2.putText(
                frame,
                "RELEASE PINCH TO KEEP STRING",
                (24, 108),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (180, 220, 255),
                1,
                cv2.LINE_AA,
            )
            cv2.putText(
                frame,
                "CLICK STRING TO SELECT | DELETE/BACKSPACE TO REMOVE",
                (24, max(frame_height - 76, 145)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.48,
                (180, 220, 255),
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
            if key in (8, 127) or raw_key == 301:
                string_manager.delete_selected()
    except KeyboardInterrupt:
        pass
    finally:
        if hand_tracker is not None:
            hand_tracker.close()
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
