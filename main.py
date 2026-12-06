"""AIRSTRINGS application entry point."""

import cv2

from config import WINDOW_NAME
from modules.camera import Camera


def main() -> int:
    camera = Camera()
    if not camera.open():
        print("ERROR: Could not open webcam 0.")
        print("Check that the camera is connected and not used by another application.")
        return 1

    print("AIRSTRINGS - Milestone 1: live mirrored webcam")
    print("Press ESC or Q to quit.")

    try:
        while True:
            frame = camera.read()
            if frame is None:
                print("ERROR: Webcam stopped returning frames.")
                return 1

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
                "DOWNWARD SWIPE = PLUCK STRING",
                (24, 108),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (180, 220, 255),
                1,
                cv2.LINE_AA,
            )

            cv2.imshow(WINDOW_NAME, frame)
            key = cv2.waitKey(1) & 0xFF
            if key in (27, ord("q"), ord("Q")):
                break
    except KeyboardInterrupt:
        pass
    finally:
        camera.release()
        cv2.destroyAllWindows()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
