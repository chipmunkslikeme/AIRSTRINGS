# AIRSTRINGS

AIRSTRINGS is a camera-controlled virtual instrument that uses a webcam and
MediaPipe hand tracking to let users create and manipulate virtual strings
with their hands.

## Features

- Create strings with confirmed pinch gestures.
- Stretch active strings by moving the pinching hand.
- Release a pinch to complete and retain a string.
- Create independent strings with the left and right hands.
- Select a completed string and delete only that string.
- Clear all strings with keyboard or mouse confirmation.
- Preserve active strings briefly when hand tracking is temporarily lost.
- See palette-colored strings with a subtle glow, luminous endpoints, and
  distinct active and selected styling.
- Run optional hand-landmark and performance diagnostics.

## Milestones

### Milestone 1 - COMPLETED

- Live, mirrored webcam capture
- Windows DirectShow camera integration
- Camera startup error handling
- Application window and cleanup behavior

### Milestone 2 - COMPLETED

- Real-time tracking of up to two hands
- 21-point hand landmark detection
- Independent left/right handedness
- Normalized thumb-to-index pinch detection
- Pinch start/release hysteresis
- Landmark smoothing and temporary tracking-loss handling
- Optional hand-landmark debug visualization

### Milestone 3 - COMPLETED

- Pinch-and-drag string creation
- String stretching through hand movement
- Pinch release to complete a string
- Persistent completed strings
- Independent active strings for both hands
- Individual completed-string selection and deletion
- Clear-all control with confirmation
- Grace period for short tracking interruptions

At present, AIRSTRINGS does not implement audio playback, plucking detection,
or visual effects. These features are planned for future milestones.

## Technology Stack

- Python
- OpenCV
- MediaPipe Tasks Hand Landmarker
- NumPy
- DirectShow camera backend
- Windows PowerShell
- Python `unittest`

The Hand Landmarker model is stored locally at `models/hand_landmarker.task`.

## Installation

### Prerequisites

- Windows
- Python 3.14 (verified current project environment)
- A webcam
- Git

The package constraints in `requirements.txt` do not declare a separate Python
language-version requirement. The project environment and automated tests were
verified with Python 3.14.4.

### 1. Clone the repository

```powershell
git clone https://github.com/chipmunkslikeme/AIRSTRINGS.git
cd AIRSTRINGS
```

### 2. Create a virtual environment

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 3. Download the hand-landmark model

`models/hand_landmarker.task` is intentionally excluded from Git. Download it
before starting the application:

```powershell
New-Item -ItemType Directory -Force models | Out-Null
Invoke-WebRequest `
  -Uri "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task" `
  -OutFile "models\hand_landmarker.task"
```

## Running AIRSTRINGS

### Normal mode

```powershell
.\.venv\Scripts\python.exe main.py
```

### Debug mode

Debug mode adds hand landmarks and gesture information:

```powershell
.\.venv\Scripts\python.exe main.py --debug
```

### Diagnostics mode

Diagnostics mode adds the camera and MediaPipe performance overlay without
drawing hand landmarks:

```powershell
.\.venv\Scripts\python.exe main.py --diagnostics
```

Both debug overlays are disabled in normal mode.

### Camera resolution

The default requested resolution is 1280x720. It can be configured from the
command line:

```powershell
.\.venv\Scripts\python.exe main.py --camera-width 640 --camera-height 480
```

Cameras may return a different resolution when an exact size is unsupported.
In testing on the current Dell laptop, 640x480 performed best for camera
capture FPS. This is specific to that device and should not be treated as a
universal requirement.

For optional DirectShow hardware checks, run:

```powershell
.\.venv\Scripts\python.exe camera_benchmark.py
```

The benchmark script is a developer diagnostic tool and does not change
application settings.

## Controls

| Action | Control |
|---|---|
| Create a string | Pinch with a hand, then move |
| Complete a string | Release the pinch |
| Select a completed string | Left-click near or on the string |
| Delete the selected string | `Delete` or `Backspace` |
| Request clear-all | Press `C` or use the clear-all button |
| Confirm clear-all | Press `C` or `Y`, or click the button again |
| Cancel clear-all | Press `N` |
| Quit | `Esc` or `Q` |

A completed string remains visible until it is deleted or all strings are
cleared.

## Testing

Run the complete automated unittest suite from the repository root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The tests cover camera setup, live-loop integration, hand tracking, pinch
states, string creation, selection and deletion, clear controls, and
developer diagnostics.

## Project Structure

```text
AIRSTRINGS/
|-- .gitignore                      Excludes the environment and model asset
|-- main.py                         Application entry point
|-- config.py                       Shared camera and window settings
|-- camera_benchmark.py             DirectShow camera diagnostic utility
|-- requirements.txt                Python dependencies
|-- models/
|   `-- hand_landmarker.task        Local MediaPipe model (download required)
|-- modules/
|   |-- __init__.py
|   |-- camera.py                   Webcam capture and release
|   |-- hand_tracking.py            MediaPipe tracking and pinch detection
|   |-- string_creation.py          String creation, retention and selection
|   |-- clear_control.py            Clear-all confirmation controls
|   `-- performance_diagnostics.py  Optional developer performance overlay
`-- tests/
    |-- test_camera.py
    |-- test_hand_tracking.py
    |-- test_main.py
    |-- test_string_creation.py
    |-- test_clear_control.py
    `-- test_performance_diagnostics.py
```

## Future Roadmap

- **Milestone 4: Plucking detection** - Detect finger or hand gestures that
  pluck completed strings.
- **Milestone 5: Sound generation** - Generate and control audio from string
  interactions.
- **Milestone 6: Visual effects** - Add vibration, color and motion effects.
- **Milestone 7: Integration and optimization** - Improve end-to-end latency,
  stability and hardware compatibility.
- **Future: Windows executable packaging** - Package AIRSTRINGS as a
  distributable Windows application.
