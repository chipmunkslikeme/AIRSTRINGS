# AIRSTRINGS

AIRSTRINGS is a camera-controlled virtual string instrument.

## Setup

```powershell
py -3.14 -m venv .venv
.\\.venv\\Scripts\\python.exe -m pip install --upgrade pip
.\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt
```

## Run

```powershell
.\\.venv\\Scripts\\python.exe main.py
```

Press `ESC` or `Q` to exit.

## Milestone 1

The current milestone provides a live, mirrored webcam feed, graceful camera
initialization/release, window instructions, and an error path for unavailable
cameras.
