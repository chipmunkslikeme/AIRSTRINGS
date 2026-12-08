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
- See a string ID label only while that string is selected.
- Switch between DRAW mode for creating strings and PLAY mode for plucking
  completed strings with index-finger crossings.
- Filter pluck detection with per-hand tracking, confidence-aware deadbands,
  crossing latches, and duplicate-event cooldowns.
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

Plucking events do not produce sound yet. Audio generation and additional
string effects remain future work. Milestone 4's plucking behavior still needs
physical webcam validation before it can be marked complete.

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
| Switch between DRAW and PLAY modes | `M` |
| Create or stretch a string | In DRAW mode, pinch and move |
| Complete a string | In DRAW mode, release the pinch |
| Pluck a completed string | In PLAY mode, move an index fingertip across it |
| Select a completed string | Left-click near or on the string |
| Delete the selected string | `Delete` or `Backspace` |
| Request clear-all | Press `C` or use the clear-all button |
| Confirm clear-all | Press `C` or `Y`, or click the button again |
| Cancel clear-all | Press `N` |
| Show or hide diagnostics | `D` |
| Quit | `Esc` or `Q` |

A completed string remains visible until it is deleted or all strings are
cleared. Its compact ID label appears only while selected. Selection, deletion,
and clear-all remain available in either interaction mode.

The normal view shows the strings and current mode. Press `D` to show or hide
camera, tracking, and inference diagnostics without interrupting interaction.
The `--debug` launch option remains available and starts with diagnostics and
hand-landmark overlays enabled.

## Testing

Run the complete automated unittest suite from the repository root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The tests cover camera setup, live-loop integration, hand tracking, pinch
states, string creation, DRAW/PLAY behavior, pluck detection, selection and
deletion, clear controls, and developer diagnostics.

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
|-- interaction_mode.py         DRAW/PLAY interaction routing
|-- pluck_detection.py          Index-finger string crossing detection
|   |-- string_creation.py          String creation, retention and selection
|   |-- clear_control.py            Clear-all confirmation controls
|   `-- performance_diagnostics.py  Optional developer performance overlay
`-- tests/
    |-- test_camera.py
    |-- test_hand_tracking.py
    |-- test_interaction_mode.py
    |-- test_main.py
    |-- test_pluck_detection.py
    |-- test_string_creation.py
    |-- test_clear_control.py
    `-- test_performance_diagnostics.py
```

## Future Roadmap

- **Milestone 4: Plucking detection** - Implemented; physical webcam validation
  is pending before completion.
- **Milestone 5: Sound generation** - Generate and control audio from string
  interactions.
- **Milestone 6: Visual effects** - Add vibration, color and motion effects.
- **Milestone 7: Integration and optimization** - Improve end-to-end latency,
  stability and hardware compatibility.
- **Future: Windows executable packaging** - Package AIRSTRINGS as a
  distributable Windows application.
