"""Temporary DirectShow camera resolution benchmark."""

from time import perf_counter

import cv2

from config import CAMERA_INDEX


RESOLUTIONS = [
    (320, 240),
    (640, 480),
    (800, 600),
    (1280, 720),
    (1920, 1080),
]
REQUESTED_FPS = 30
MEASURE_SECONDS = 5.0


def benchmark_resolution(width: int, height: int) -> dict[str, object]:
    capture = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW)

    if not capture.isOpened():
        capture.release()
        return {
            "requested": f"{width}x{height}",
            "actual": "N/A",
            "accepted": "NO",
            "requested_fps": REQUESTED_FPS,
            "actual_fps": 0.0,
            "failed_reads": 0,
            "open": "FAILED",
        }

    width_set = capture.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    height_set = capture.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    fps_set = capture.set(cv2.CAP_PROP_FPS, REQUESTED_FPS)

    successful_reads = 0
    failed_reads = 0
    frame_width = 0
    frame_height = 0
    start = perf_counter()

    try:
        while perf_counter() - start < MEASURE_SECONDS:
            ok, frame = capture.read()
            if not ok or frame is None:
                failed_reads += 1
                continue

            successful_reads += 1
            if frame_width == 0:
                frame_height, frame_width = frame.shape[:2]
    finally:
        elapsed = perf_counter() - start
        reported_width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        reported_height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
        reported_fps = capture.get(cv2.CAP_PROP_FPS)
        capture.release()

    if frame_width > 0:
        actual_width = frame_width
        actual_height = frame_height
    else:
        actual_width = reported_width
        actual_height = reported_height

    set_calls_accepted = bool(width_set and height_set and fps_set)
    returned_requested_size = (actual_width == width and actual_height == height)
    accepted = set_calls_accepted and returned_requested_size
    measured_fps = successful_reads / elapsed if elapsed > 0 else 0.0

    return {
        "requested": f"{width}x{height}",
        "actual": f"{actual_width}x{actual_height}",
        "accepted": "YES" if accepted else "NO",
        "requested_fps": REQUESTED_FPS,
        "reported_fps": reported_fps,
        "actual_fps": measured_fps,
        "failed_reads": failed_reads,
        "open": "OK",
    }


def print_table(results: list[dict[str, object]]) -> None:
    headers = [
        "Requested",
        "Actual",
        "Accepted",
        "Req FPS",
        "Reported FPS",
        "Measured FPS",
        "Failed Reads",
        "Camera",
    ]
    rows = [
        [
            str(result["requested"]),
            str(result["actual"]),
            str(result["accepted"]),
            str(result["requested_fps"]),
            f"{float(result.get('reported_fps', 0.0)):.2f}",
            f"{float(result['actual_fps']):.2f}",
            str(result["failed_reads"]),
            str(result["open"]),
        ]
        for result in results
    ]

    widths = [
        max(len(headers[index]), *(len(row[index]) for row in rows))
        for index in range(len(headers))
    ]

    def format_row(row: list[str]) -> str:
        return " | ".join(
            value.ljust(widths[index]) for index, value in enumerate(row)
        )

    separator = "-+-".join("-" * width for width in widths)
    print(format_row(headers))
    print(separator)
    for row in rows:
        print(format_row(row))


def main() -> None:
    results = []

    try:
        for width, height in RESOLUTIONS:
            print(f"Testing {width}x{height} at {REQUESTED_FPS} FPS...")
            results.append(benchmark_resolution(width, height))
    except KeyboardInterrupt:
        print("\nBenchmark interrupted by the user.")
    finally:
        cv2.destroyAllWindows()

    print("\nCamera benchmark comparison")
    print_table(results)


if __name__ == "__main__":
    main()
