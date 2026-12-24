"""Rockbell CLI Entrypoint.

Usage:
    python app.py                  # Auto-detect live SolidWorks (falls back to Demo Mode if not open)
    python app.py --demo           # Start directly in offline Demo Mode
    python app.py --port 8788      # Custom local HTTP port
    python app.py --no-browser     # Do not auto-open browser window
"""

import argparse
import os
import subprocess
import threading
import time
import webbrowser

from rockbell.server import run_server


def _open_ui(url: str, prefer_app_window: bool):
    if prefer_app_window and os.name == "nt":
        for root in (os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", "")):
            if not root:
                continue
            edge = os.path.join(root, "Microsoft", "Edge", "Application", "msedge.exe")
            if os.path.exists(edge):
                try:
                    subprocess.Popen([edge, f"--app={url}"])
                    return
                except Exception:
                    pass
    try:
        webbrowser.open(url)
    except Exception:
        pass


def main():
    ap = argparse.ArgumentParser(description="Rockbell — Multi-Version SolidWorks Pre-Flight & Release Kit")
    ap.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    ap.add_argument("--port", type=int, default=8788, help="HTTP port (default: 8788)")
    ap.add_argument("--demo", action="store_true", help="Start in offline Demo Mode")
    ap.add_argument("--no-browser", action="store_true", help="Do not open browser automatically")
    ap.add_argument("--app-window", action="store_true", help="Open as standalone frameless desktop app window")
    args = ap.parse_args()

    url = f"http://{args.host}:{args.port}/"
    if not args.no_browser:
        def _open():
            time.sleep(0.6)
            _open_ui(url, prefer_app_window=args.app_window)
        threading.Thread(target=_open, daemon=True).start()

    run_server(host=args.host, port=args.port, force_demo=args.demo)


if __name__ == "__main__":
    main()
