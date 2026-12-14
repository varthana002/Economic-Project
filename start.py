"""Start both the FastAPI backend and Streamlit frontend together.

Useful for single-service hosting (such as Render) as well as local testing:
    python start.py
"""
import os
import signal
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND_DIR = ROOT / "backend"
FRONTEND_DIR = ROOT / "frontend"


def main():
    port = os.getenv("PORT", "8501")
    api_port = os.getenv("API_PORT", "8000")

    backend_cmd = [
        sys.executable, "-m", "uvicorn", "main:app",
        "--host", "127.0.0.1", "--port", api_port,
    ]
    backend = subprocess.Popen(backend_cmd, cwd=str(BACKEND_DIR))

    frontend_env = os.environ.copy()
    frontend_env.setdefault("API_URL", f"http://127.0.0.1:{api_port}")
    frontend_env["WAIT_FOR_BACKEND"] = "1"
    frontend_cmd = [
        sys.executable, "-m", "streamlit", "run", str(FRONTEND_DIR / "app.py"),
        "--server.address", "0.0.0.0",
        "--server.port", port,
        "--server.headless", "true",
    ]
    frontend = subprocess.Popen(frontend_cmd, cwd=str(FRONTEND_DIR), env=frontend_env)

    def shutdown(signum=None, frame=None):
        for proc in (frontend, backend):
            if proc.poll() is None:
                proc.terminate()

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)

    try:
        exit_code = frontend.wait()
    finally:
        shutdown()
        try:
            backend.wait(timeout=5)
        except subprocess.TimeoutExpired:
            backend.kill()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
