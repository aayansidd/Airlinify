"""Start the v2 API and Streamlit together on loopback."""

import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen

API_URL = "http://127.0.0.1:8010"
APP_URL = "http://127.0.0.1:8502"


def responding(url: str) -> bool:
    """Check that a local service answers its readiness endpoint."""
    try:
        with urlopen(url, timeout=0.5) as response:
            return response.status == 200
    except (OSError, URLError):
        return False


def occupied(port: int) -> bool:
    """Detect a listener before attempting to start a second server."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.3):
            return True
    except OSError:
        return False


def main() -> int:
    """Own only the processes started by this invocation."""
    endpoints = (
        (8010, f"{API_URL}/data-info", ["-m", "uvicorn", "src.pricing.api.main:app", "--host", "127.0.0.1", "--port", "8010"]),
        (8502, f"{APP_URL}/_stcore/health", [
            "-m", "streamlit", "run", "dashboard/streamlit_app.py",
            "--server.address", "127.0.0.1", "--server.port", "8502", "--server.headless", "true",
            "--browser.gatherUsageStats", "false", "--theme.base", "dark", "--theme.primaryColor", "#79e5b8",
        ]),
    )
    children = []
    try:
        for port, endpoint, arguments in endpoints:
            if responding(endpoint):
                continue
            if occupied(port):
                raise RuntimeError(f"Port {port} is already in use by a service that did not pass the Airlinify readiness check.")
            process = subprocess.Popen([sys.executable, *arguments])
            children.append(process)
            for _ in range(100):
                if responding(endpoint):
                    break
                if process.poll() is not None:
                    raise RuntimeError(f"The Airlinify service on port {port} exited. See its console output.")
                time.sleep(0.25)
            else:
                raise RuntimeError(f"The Airlinify service on port {port} did not become ready.")
        print(f"PIA dashboard {APP_URL}\nAPI docs {API_URL}/docs", flush=True)
        while children and all(process.poll() is None for process in children):
            time.sleep(0.5)
        return 1 if children else 0
    except KeyboardInterrupt:
        return 0
    except RuntimeError as error:
        print(error, file=sys.stderr)
        return 1
    finally:
        for process in reversed(children):
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


if __name__ == "__main__":
    raise SystemExit(main())
