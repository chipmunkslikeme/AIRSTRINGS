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

Run `.\.venv\Scripts\python.exe main.py --debug` to show both hands' landmarks,
connecting lines, detection state, pinch state, and normalized thumb/index tip
distance while troubleshooting. Debug visualization is off by default; run
`.\.venv\Scripts\python.exe main.py` for normal mode.

## Milestone 1

The application retains the live mirrored webcam feed, startup error handling,
window instructions, and camera cleanup behavior.

## Milestone 2

The mirrored webcam image is processed continuously for up to two hands, with
all 21 landmarks and separate thumb/index pinch states tracked per hand. Pinch
distance is measured from normalized 3D landmarks relative to palm width, with
hysteresis; the tracker can be configured through `HandTracker`'s
`max_hands`, `pinch_threshold`, and `release_threshold` arguments (defaults:
2 hands, 0.45 pinch, 0.60 release). Tracking data is not drawn during normal
operation; debug overlays show both hands only with `--debug`.
