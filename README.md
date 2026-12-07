# AIRSTRINGS

AIRSTRINGS is a camera-controlled virtual string instrument.

## Setup

```powershell
py -3.14 -m venv .venv
.\\.venv\\Scripts\\python.exe -m pip install --upgrade pip
.\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt
New-Item -ItemType Directory -Force models | Out-Null
Invoke-WebRequest `
  -Uri "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task" `
  -OutFile "models\\hand_landmarker.task"
```

## Run

```powershell
.\\.venv\\Scripts\\python.exe main.py
```

Press `ESC` or `Q` to exit.

Run with `--debug` to show the hand landmarks and diagnostics, or with
`--diagnostics` to show only the diagnostics overlay:

```powershell
.\.venv\Scripts\python.exe main.py --debug
.\.venv\Scripts\python.exe main.py --diagnostics
```

Both overlays are off by default; run `.\.venv\Scripts\python.exe main.py` for
normal mode.

The default requested webcam resolution is 1280x720. For smaller or more
distant hands, try a camera-supported 1920x1080 input:

```powershell
.\.venv\Scripts\python.exe main.py --debug --camera-width 1920 --camera-height 1080
```

In debug mode, AIRSTRINGS prints the actual delivered frame dimensions and
pinch thresholds. Cameras may ignore unsupported resolution requests; the
reported dimensions are the ones actually processed. Higher resolution
increases per-frame processing cost and may lower frame rate.

## Milestone 1

The application retains the live mirrored webcam feed, startup error handling,
window instructions, and camera cleanup behavior.

## Milestone 2

The mirrored webcam image is processed continuously for up to two hands, with
all 21 landmarks and separate thumb/index pinch states tracked per hand. Pinch
distance is measured from normalized 3D landmarks relative to palm width, with
hysteresis; pinch start and release thresholds, confirmation frames, landmark
smoothing, and tracking-loss grace are configurable through `HandTracker`
(`pinch_start_threshold`, `pinch_release_threshold`, `confirmation_frames`,
`smoothing_alpha`, and `tracking_loss_grace_ms`). The prior
`pinch_threshold`/`release_threshold` arguments remain accepted. Tracking
data is not drawn during normal operation; debug overlays show both hands
only with `--debug`.

## Milestone 3

Pinch and drag with either hand to stretch a string from the midpoint of the
thumb and index fingertips. Release the pinch to keep the string on screen.
Completed strings stay visible while new strings are created, and both hands
can create strings independently. Active strings are highlighted differently
from completed strings. Pinch distance is normalized by 3D palm width. The
default start/release ratios are 0.42/0.72: a pinch must meet the start ratio
for three frames, and release must meet the wider release ratio for three
frames. Ratios in between preserve the current state. These values,
confirmation counts, smoothing, tracking-loss grace, and MediaPipe detection,
presence, tracking, and handedness-confidence thresholds can be tuned through
`HandTracker` without changing dependencies.

Landmarks are smoothed at alpha 0.65; the string endpoint uses a responsive
0.72 smoothing factor with a small normalized deadband. A hand is allowed a
450 ms tracking gap before its active string is finalized; reacquisition with
the same handedness resumes that string. Handedness score is used as a
per-hand confidence proxy (default minimum 0.35), not as a landmark-quality
score.

Click a completed string to select it; **Delete** or **Backspace** removes only
that string. The selected string is shown in white. **Clear All Strings**
remains available with the existing confirmation step. Debug overlays are
still optional. Audio and plucking are not part of this milestone.

Use the **CLEAR ALL STRINGS** button or press `C` to request clearing. Confirm
by clicking the button again, pressing `C` again, or pressing `Y`. Press `N`
to cancel.

## Distance and motion testing

Run the app with `--debug` first, and note the actual delivered resolution and
per-hand confidence. Test a close hand, normal sitting distance, and standing
farther away; move each hand horizontally and vertically, then test both hands
together. Hold a confirmed pinch while moving across the frame, vary fingertip
spacing slightly, and briefly occlude then restore a hand within 450 ms. A
supported 1080p input may provide more pixels for distant hands, but actual
range depends on the webcam, focus, lighting, and frame rate.

The MediaPipe Tasks `HandLandmarkerOptions` used by this project exposes
detection/presence/tracking confidence settings but no model-complexity option;
the bundled task model remains unchanged. Automated tests validate normalized
ratios, hysteresis, smoothing, identity retention, and configurable resolution,
but do not establish distant-camera performance. Run all tests with:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Temporary performance diagnostics

The `--diagnostics` overlay reports the actual frame dimensions, timestamp-based
camera capture and MediaPipe processing rates, and rolling average inference
time over the most recent 60 MediaPipe calls. Per-hand rows show the normalized
thumb/index pinch ratio and `IDLE`, `STARTING`, `HOLDING`, or `RELEASED` state.
When no hand is detected, the ratio is shown as `N/A`; the retained pinch state
can remain `HOLDING` during the tracking-loss grace interval. `--debug` also
shows this overlay alongside the landmark drawing.

### Progress Update — 7 December 2026

**Testing and Debugging**

1. Tested AIRSTRINGS with one hand kept outside the camera frame while drawing with the other hand.
2. Drawing worked smoothly when only one hand was visible.
3. Observed occasional string breaks during two-hand tracking.
4. Observed landmark instability, where the string sometimes shifts towards the centre between both hands.

**Camera Diagnostics**

- Camera: Dell built-in webcam
- Resolution: 1280 × 720
- Camera FPS: 9.9–10.1
- MediaPipe FPS: 9.9–10.1
- Average inference time: Approximately 50 ms

**Current Observations**

The low camera FPS could be contributing to broken strings during drawing. However, this has not yet been confirmed.

**Next Steps — 8 December 2026**

1. Create an independent camera performance testing script (`camera_test.py`).
2. Measure actual webcam FPS without MediaPipe.
3. Compare camera performance with AIRSTRINGS diagnostics.
4. Investigate two-hand landmark instability.
5. Improve string continuity without breaking existing functionality.

**Current Status:** Two-hand tracking and pinch detection are functional. Camera performance and landmark stability require further investigation.
