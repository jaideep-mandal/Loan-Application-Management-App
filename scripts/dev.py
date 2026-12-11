"""Start the whole app with one command:  make dev

Runs the API (8000), the React UI (3000) and the AI chat window (8504) together,
prefixes their output, and stops everything on Ctrl+C or if one of them exits.
"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / ".venv" / "bin"

SERVICES = [
    ("api", "\033[36m", [str(BIN / "uvicorn"), "app.main:app", "--reload", "--port", "8000"], ROOT / "backend", {}),
    ("web", "\033[35m", ["npm", "run", "dev"], ROOT / "frontend", {}),
    ("chat", "\033[33m", [str(BIN / "streamlit"), "run", "mcp_server/chat_interface.py", "--server.port", "8504",
                          "--server.headless", "true"], ROOT, {"PYTHONPATH": str(ROOT)}),
]


def pump(name: str, color: str, proc: subprocess.Popen) -> None:
    for line in proc.stdout:
        print(f"{color}[{name}]\033[0m {line.rstrip()}", flush=True)


def wait_ready(url: str, timeout: int = 60) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            urllib.request.urlopen(url, timeout=2)
            return True
        except Exception:
            time.sleep(1)
    return False


def main() -> int:
    if not BIN.exists():
        print("Run `make install` first (virtualenv missing).")
        return 1
    if shutil.which("npm") is None:
        print("Node.js/npm not found on PATH; install Node 18+ to run the React UI.")
        return 1
    if not (ROOT / "frontend" / "node_modules").exists():
        print("Installing frontend dependencies...")
        subprocess.run(["npm", "install"], cwd=ROOT / "frontend", check=True)

    procs: list[tuple[str, subprocess.Popen]] = []

    def stop(*_: object) -> None:
        for _, proc in procs:
            if proc.poll() is None:
                proc.terminate()
        for _, proc in procs:
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()

    signal.signal(signal.SIGINT, lambda *_: (stop(), sys.exit(0)))
    signal.signal(signal.SIGTERM, lambda *_: (stop(), sys.exit(0)))

    for name, color, cmd, cwd, extra_env in SERVICES:
        proc = subprocess.Popen(cmd, cwd=cwd, env={**os.environ, **extra_env},
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        procs.append((name, proc))
        threading.Thread(target=pump, args=(name, color, proc), daemon=True).start()

    if wait_ready("http://localhost:8000/docs"):
        print("\n\033[32mLoanDesk is up:\033[0m  React UI http://localhost:3000   |   Chat http://localhost:8504   |   API docs http://localhost:8000/docs\n", flush=True)

    while True:
        for name, proc in procs:
            if proc.poll() is not None:
                print(f"\n[{name}] exited with code {proc.returncode}; stopping the rest.")
                stop()
                return proc.returncode or 1
        time.sleep(1)


if __name__ == "__main__":
    raise SystemExit(main())
