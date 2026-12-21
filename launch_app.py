"""Desktop shell launcher for AIRSTRINGS using pywebview and Edge WebView2."""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from pathlib import Path

import webview

from app import APP_NAME
from app.api import AppAPI
from app.paths import resolve_app_paths


REPO_ROOT = Path(__file__).resolve().parent
FRONTEND_ENTRY = REPO_ROOT / "frontend" / "index.html"
DEFAULT_WIDTH = 1180
DEFAULT_HEIGHT = 760
MIN_WIDTH = 860
MIN_HEIGHT = 560


def create_desktop_window(api: AppAPI, *, url: Path = FRONTEND_ENTRY) -> webview.Window:
    """Create the configured pywebview window serving the modular frontend shell."""
    if not url.is_file():
        raise FileNotFoundError(f"Frontend entry not found at {url}.")
    return webview.create_window(
        title=APP_NAME,
        url=url.resolve().as_uri(),
        js_api=api,
        width=DEFAULT_WIDTH,
        height=DEFAULT_HEIGHT,
        min_size=(MIN_WIDTH, MIN_HEIGHT),
        background_color="#111111",
    )


def _run_smoke_test(
    window: webview.Window,
    *,
    storage_dir: Path,
    timeout_seconds: float = 45.0,
) -> dict[str, object]:
    """Verify WebView2 loaded the shell, bridge.js connected, and theme vars applied."""
    result: dict[str, object] = {"ok": False, "error": "Timed out waiting for shell."}
    loaded = threading.Event()

    def on_loaded() -> None:
        loaded.set()

    window.events.loaded += on_loaded

    def probe() -> None:
        nonlocal result
        try:
            if not loaded.wait(timeout=timeout_seconds):
                result = {"ok": False, "error": "Window loaded event timed out."}
                return

            deadline = time.monotonic() + timeout_seconds
            state = None
            while time.monotonic() < deadline:
                state = window.evaluate_js(
                    "window.__airstringsShellState ? JSON.stringify(window.__airstringsShellState) : null"
                )
                if state:
                    break
                time.sleep(0.15)

            if not state:
                result = {"ok": False, "error": "Shell bootstrap did not report ready state."}
                return

            parsed = json.loads(state) if isinstance(state, str) else state
            bg_var = window.evaluate_js(
                "getComputedStyle(document.documentElement).getPropertyValue('--as-surfaces-background').trim()"
            )
            title = window.evaluate_js("document.title")
            result = {
                "ok": bool(parsed.get("bridgeReady")) and bool(parsed.get("themeId")),
                "gui": getattr(webview, "guilib", None).__name__
                if getattr(webview, "guilib", None) is not None
                else "unknown",
                "title": title,
                "shell_state": parsed,
                "background_css_var": bg_var,
            }
        except Exception as exc:  # pragma: no cover - diagnostic safety
            result = {"ok": False, "error": str(exc)}
        finally:
            time.sleep(0.3)
            window.destroy()

    webview.start(
        func=probe,
        gui="edgechromium",
        debug=False,
        private_mode=False,
        storage_path=str(storage_dir),
    )
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Launch the AIRSTRINGS desktop shell.")
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable WebView2 developer tools for debugging.",
    )
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Open the desktop window, verify WebView2 + JS bridge + theme tokens, and exit.",
    )
    args = parser.parse_args(argv)

    paths = resolve_app_paths()
    paths.ensure_directories()
    webview_storage_dir = paths.data_dir / "webview2"
    webview_storage_dir.mkdir(parents=True, exist_ok=True)

    api = AppAPI(paths=paths)
    window = create_desktop_window(api)

    if args.smoke_test:
        outcome = _run_smoke_test(window, storage_dir=webview_storage_dir)
        print(json.dumps(outcome, indent=2))
        return 0 if outcome.get("ok") else 1

    webview.start(
        gui="edgechromium",
        debug=args.debug,
        private_mode=False,
        storage_path=str(webview_storage_dir),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
