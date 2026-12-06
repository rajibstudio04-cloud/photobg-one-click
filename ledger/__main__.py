"""CLI & Windows Desktop App launcher for Smart Customer Ledger."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

from .server import create_server


def launch_desktop_window(url: str) -> None:
    """Open Smart Customer Ledger in Windows Edge/Chrome app mode, or default browser."""
    candidates = [
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    ]
    for exe in candidates:
        if exe.exists():
            try:
                subprocess.Popen([str(exe), f"--app={url}", "--window-size=1360,860"])
                return
            except OSError:
                continue
    webbrowser.open(url)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Smart Customer Ledger (PhotoBG)")
    parser.add_argument("--port", type=int, default=0, help="Localhost port (0 = auto)")
    parser.add_argument("--db", type=str, default=None, help="Optional SQLite DB path")
    parser.add_argument("--no-browser", action="store_true", help="Run server without opening browser window")
    args = parser.parse_args(argv)

    srv, _ = create_server(db_path=args.db, port=args.port)
    actual_port = srv.server_address[1]
    url = f"http://127.0.0.1:{actual_port}/"
    print(f"Smart Customer Ledger running at {url} (offline localhost)")

    if not args.no_browser:
        threading.Timer(0.25, launch_desktop_window, args=(url,)).start()

    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.shutdown()
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
