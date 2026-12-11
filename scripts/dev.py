"""Start the whole app with one command:  make dev

Runs the API (8000), the React UI (3000) and the AI chat window (8504) together and
prints clickable links once all three are ready. Service logs go to logs/*.log
(use `make dev VERBOSE=1` to stream them to the terminal instead). Ctrl+C stops everything,
as does any one of them exiting.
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


VERBOSE = os.getenv("VERBOSE") == "1"
LOG_DIR = ROOT / "logs"


READY_URLS = ["http://localhost:8000/docs", "http://localhost:3000", "http://localhost:8504"]


def pump(name: str, color: str, proc: subprocess.Popen, log_file) -> None:
    for line in proc.stdout:
        log_file.write(line)
        log_file.flush()
        if VERBOSE:
            print(f"{color}[{name}]\033[0m {line.rstrip()}", flush=True)


def link(url: str) -> str:
    return f"\033]8;;{url}\033\\{url}\033]8;;\033\\"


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

    LOG_DIR.mkdir(exist_ok=True)
    print("Starting API, React UI and AI chat...", flush=True)
    for name, color, cmd, cwd, extra_env in SERVICES:
        proc = subprocess.Popen(cmd, cwd=cwd, env={**os.environ, **extra_env},
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        procs.append((name, proc))
        log_file = open(LOG_DIR / f"{name}.log", "w")
        threading.Thread(target=pump, args=(name, color, proc, log_file), daemon=True).start()

    def ready_all() -> bool:
        return all(wait_ready(url, 90) for url in READY_URLS)

    if ready_all():
        bold, green, reset = "\033[1m", "\033[32m", "\033[0m"
        print(f"""
{green}{bold}LoanDesk is ready{reset}

  {bold}Open the app  ->{reset}  {link("http://localhost:3000")}
  AI chat assistant   {link("http://localhost:8504")}
  API docs            {link("http://localhost:8000/docs")}

  Logs: logs/*.log  (make dev VERBOSE=1 to stream)   Press Ctrl+C to stop all.
""", flush=True)
    else:
        print("A service did not become ready in time; check logs/*.log", flush=True)

    while True:
        for name, proc in procs:
            if proc.poll() is not None:
                print(f"\n[{name}] exited with code {proc.returncode}; see logs/{name}.log. Stopping the rest.")
                stop()
                return proc.returncode or 1
        time.sleep(1)


if __name__ == "__main__":
    raise SystemExit(main())
