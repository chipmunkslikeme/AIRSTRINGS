# AIRSTRINGS

AIRSTRINGS is a camera-controlled virtual instrument that uses a webcam and
MediaPipe hand tracking to let users create and manipulate virtual strings
with their hands.

## Application Preview

### Welcome Page
![AIRSTRINGS Welcome Page](assets/screenshots/Welcome%20Page.jpeg)

### Theme Collection

AIRSTRINGS offers four visual themes, each with its own colour palette and visual identity.

#### Theme 1
![AIRSTRINGS Theme 1](assets/screenshots/Theme%20%231.jpeg)

#### Theme 2
![AIRSTRINGS Theme 2](assets/screenshots/Theme%20%232.jpeg)

#### Theme 3
![AIRSTRINGS Theme 3](assets/screenshots/Theme%20%233.jpeg)

#### Theme 4
![AIRSTRINGS Theme 4](assets/screenshots/Theme%20%234.jpeg)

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
- See each string's assigned musical note beside it; plucked strings briefly
  highlight.
- See a string ID label only while that string is selected.
- Switch between DRAW mode for creating strings and PLAY mode for plucking
  completed strings with index-finger crossings.
- Hear synthesized C Major string notes when plucking in PLAY mode.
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

### Milestone 4 - IMPLEMENTED; webcam validation pending

- Detect index-finger crossings of completed strings in PLAY mode.
- Filter jitter and duplicate crossings with confidence-aware deadbands,
  crossing latches, and per-string cooldowns.
- Physical webcam validation is still required.

### Milestone 5 - STAGE 1 IMPLEMENTED

Milestone 5 Stage 1 provides synthesized string playback through the pygame-ce
mixer. Newly created strings receive stable C Major notes, ascending from C4
through C6. Additional strings repeat that 15-note sequence from C4. Each
string displays its assigned note, and plucking briefly highlights that string
and its label. Pluck position changes harmonic balance without changing the
assigned pitch. Audio initialization errors are reported while camera
tracking and string interaction remain available. Instrument selection and
additional sound design are not part of this stage.

### Milestone 6 - COMPLETED

Pluck events carry a confidence-weighted, normalized intensity, and each
string stores its latest pluck intensity and animation start time independently.
The event timestamp is shared by the string highlight and animation state;
audio remains queued on its asynchronous playback worker.
The renderer uses that state for anchored, damped string vibration, travelling
wave pulses, and intensity-scaled glow and colour responses. Effects are drawn
on the existing shared glow layer and fade using elapsed time.

## Technology Stack

- Python
- OpenCV
- MediaPipe Tasks Hand Landmarker
- NumPy
- pygame-ce mixer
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
cleared. Its note label remains beside it; its compact ID label appears only
while selected. Selection, deletion, and clear-all remain available in either
interaction mode.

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
states, string creation, DRAW/PLAY behavior, pluck detection, audio synthesis
and controls, stable note assignment, selection and deletion, clear controls,
and developer diagnostics.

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
|   |-- interaction_mode.py         DRAW/PLAY interaction routing
|   |-- pluck_detection.py          Index-finger string crossing detection
|   |-- string_creation.py          String creation, retention and selection
|   |-- clear_control.py            Clear-all confirmation controls
|   |-- performance_diagnostics.py  Optional developer performance overlay
|   |-- audio_engine.py             Asynchronous synthesized audio playback
|   `-- note_assignment.py          Stable C Major string-note mapping
`-- tests/
    |-- test_camera.py
    |-- test_hand_tracking.py
    |-- test_interaction_mode.py
    |-- test_main.py
    |-- test_pluck_detection.py
    |-- test_string_creation.py
    |-- test_audio_engine.py
    |-- test_note_assignment.py
    |-- test_clear_control.py
    `-- test_performance_diagnostics.py
```

## Future Roadmap

- **Milestone 4: Plucking detection** - Implemented; physical webcam validation
  is pending before completion.
- **Milestone 5: Sound generation** - Stage 1 integrated; instrument selection
  and richer sound design remain.
- **Milestone 6: Visual effects** - Complete: normalized pluck
  intensity, per-string animation timing, vibration, travelling waves, and
  dynamic glow and colour responses synchronized to pluck event timestamps.
- **Milestone 7: Integration and optimization** - Improve end-to-end latency,
  stability and hardware compatibility.
- **Future: Windows executable packaging** - Package AIRSTRINGS as a
  distributable Windows application.
---

## Development Timeline & Progress

AIRSTRINGS has evolved from a camera-based virtual instrument into a desktop music application. Development is organized into milestones, with each stage adding a distinct capability.

### Original Instrument — Core Milestones

| Date | Milestone | Progress | Commit |
|---|---|---|---|
| Dec 6, 2026 | M1 — Project Setup & Camera Integration | Completed | `ed85cd5` |
| Dec 6, 2026 | M2 — Two-Hand Tracking | Completed | `4112be7` |
| Dec 7, 2026 | Camera Diagnostics & Testing Documentation | Completed | `9e98999` |
| Dec 8, 2026 | M3 — Virtual String Creation | Completed | `6e963c8` |
| Dec 8, 2026 | Documentation Polish | Completed | `ee22def` |
| Dec 8, 2026 | Virtual String Visual Improvements | Completed | `788d748` |
| Dec 9, 2026 | M4 — Pluck Detection & Interaction Modes | Completed | `3993b70` |
| Dec 14, 2026 | M5 & M6 — Audio Generation & Visual Effects | Completed | `2fd06d6` |

**Core instrument capabilities completed:**

- Real-time webcam input and hand tracking using OpenCV and MediaPipe.
- Two-hand tracking with 21 hand landmarks per hand.
- Virtual string creation and interaction.
- Drawing and playing interaction modes.
- Finger movement-based string pluck detection.
- Synthesized audio playback and musical note assignment.
- Visual feedback for plucking, including glow and wave effects.
- Rendering and performance improvements.

### Desktop Application — Development Phases

The project was subsequently expanded into a Windows desktop application.

| Phase | Feature | Status |
|---|---|---|
| Phase 1 | Backend Foundation & Services | Completed |
| Phase 2 | Desktop Shell, Router & Theme Engine | Completed |
| Phase 3 | Onboarding, Authentication Flow & Feedback | Completed |
| Phase 4 | Main Menu, Theme Collection & Animated Neon Logo | Core features implemented |

**Desktop application features implemented:**

- Windows desktop interface using Python, pywebview and WebView2.
- Welcome screen and onboarding flow.
- Local account registration and sign-in foundation.
- Guest access with temporary session-history handling.
- Theme selection with instant previews and saved preferences.
- Four visual themes:
  - AIRSTRINGS Pink
  - Vintage Delight
  - Lime Punch
  - Blue Sunset
- Animated broken-neon AIRSTRINGS logo.
- Main menu with navigation for the application's major sections.
- Local SQLite-based storage and feedback services.
- Low Power Mode support for reducing visual animations.

The desktop application is being developed alongside the original camera-controlled instrument. The existing instrument can still be launched independently through `main.py`.

### Latest Project Status — December 21, 2026

**Completed:**

- Original instrument milestones M1–M6.
- Desktop backend foundation and services.
- Desktop shell, routing and theme engine.
- Onboarding and feedback flow.
- Theme collection and main menu implementation.

**Still in development:**

- Integrating the original virtual instrument into the desktop application's main experience.
- Building the complete Create New String workflow.
- Expanding arrangement management and application settings.
- Further testing, performance refinement and Windows packaging.

*Note: The desktop application is an active development effort. Implemented interface features should not be mistaken for a fully integrated, production-ready application.*

### Repository Development History

The commit history provides a record of the project's development:

- `ed85cd5` — Initial AIRSTRINGS project
- `4112be7` — Complete Milestone 2: Two-hand tracking
- `9e98999` — Document camera diagnostics and testing progress
- `6e963c8` — Complete Milestone 3: Virtual string creation
- `ee22def` — Polish README documentation
- `788d748` — Polish virtual string visuals
- `3993b70` — Complete Milestone 4: Pluck detection and interaction modes
- `2fd06d6` — Complete Milestones 5 and 6: Sound generation and visual effects
- `974eb4e` — Build AIRSTRINGS desktop app with onboarding, themes and main menu
- `9453c58` — Update README with development timeline and project progress

For the complete implementation history, see the [Git commit history](https://github.com/chipmunkslikeme/AIRSTRINGS/commits/main).