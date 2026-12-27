"""Rockbell CLI Entrypoint.

Usage:
    python app.py                              # Auto-detect live SolidWorks (falls back to Demo Mode)
    python app.py --demo                       # Start directly in offline Demo Mode
    python app.py --preset starter             # Apply preset (starter / factory / guardian / full)
    python app.py --modules recipe,finder,tree # Enable custom module subset
    python app.py --list-modules               # Print available presets and modules
"""

import argparse
import os
import subprocess
import threading
import time
import webbrowser

from rockbell.module_registry import ALL_MODULES, MODULE_PRESETS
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


def _print_module_catalog():
    print("=== Rockbell 预设安装套餐 ===")
    for p in MODULE_PRESETS:
        print(f"  [{p['id']:8s}] {p['label']} ({p['badge']}) -> {','.join(p['modules'])}")
    print("\n=== Rockbell 10 项可选功能模块 ===")
    for m in ALL_MODULES:
        print(f"  [{m['id']:9s}] {m['title']} ({m['ram_hint']}) — {m['summary']}")


def main():
    ap = argparse.ArgumentParser(description="Rockbell — Modular Multi-Version SolidWorks Toolkit")
    ap.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    ap.add_argument("--port", type=int, default=8788, help="HTTP port (default: 8788)")
    ap.add_argument("--demo", action="store_true", help="Start in offline Demo Mode")
    ap.add_argument("--no-browser", action="store_true", help="Do not open browser automatically")
    ap.add_argument("--app-window", action="store_true", help="Open as standalone frameless desktop app window")
    ap.add_argument("--preset", default="", help="Apply module preset (starter / factory / guardian / full)")
    ap.add_argument("--modules", default="", help="Comma-separated module IDs to enable (e.g. recipe,finder,audit)")
    ap.add_argument("--list-modules", action="store_true", help="List available presets and feature modules")
    args = ap.parse_args()

    if args.list_modules:
        _print_module_catalog()
        return

    mod_list = [x.strip() for x in args.modules.split(",") if x.strip()] if args.modules else None
    url = f"http://{args.host}:{args.port}/"
    if not args.no_browser:
        def _open():
            time.sleep(0.6)
            _open_ui(url, prefer_app_window=args.app_window)
        threading.Thread(target=_open, daemon=True).start()

    run_server(host=args.host, port=args.port, force_demo=args.demo, preset=args.preset, modules=mod_list)


if __name__ == "__main__":
    main()
