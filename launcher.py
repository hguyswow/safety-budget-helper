# -*- coding: utf-8 -*-
import io
import json
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser


class NullStream:
    def write(self, *args, **kwargs):
        pass

    def flush(self, *args, **kwargs):
        pass

    def isatty(self):
        return False


if sys.stdout is None:
    sys.stdout = NullStream()
if sys.stderr is None:
    sys.stderr = NullStream()
if sys.stdin is None:
    sys.stdin = io.StringIO()

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

from core.paths import get_app_dir
from core.version import APP_NAME

sys.path.insert(0, str(get_app_dir()))

import uvicorn
from server import app


def is_port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def is_our_app_running(port: int) -> bool:
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/version")
        with urllib.request.urlopen(req, timeout=1.0) as resp:
            if resp.status != 200:
                return False
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("app") == APP_NAME
    except Exception:
        return False


def check_health(port: int) -> bool:
    try:
        if not is_our_app_running(port):
            return False
        req_css = urllib.request.Request(f"http://127.0.0.1:{port}/static/style.css")
        with urllib.request.urlopen(req_css, timeout=1.0) as resp:
            return resp.status == 200
    except Exception:
        return False


def pick_port(start_port: int = 8100, end_port: int = 8110) -> tuple[int, bool]:
    if is_port_in_use(start_port):
        if is_our_app_running(start_port):
            return start_port, True
        for p in range(start_port + 1, end_port + 1):
            if not is_port_in_use(p):
                return p, False
        raise RuntimeError(f"사용 가능한 포트가 없습니다 ({start_port}~{end_port}).")
    return start_port, False


def main():
    port, already_running = pick_port(8100, 8110)
    url = f"http://127.0.0.1:{port}"

    if already_running:
        if os.environ.get("SAFETY_NO_BROWSER") != "1":
            webbrowser.open(url)
        return

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", access_log=False)
    server = uvicorn.Server(config)

    t = threading.Thread(target=server.run, daemon=True)
    t.start()

    # Wait for server healthcheck
    healthy = False
    for _ in range(60):
        if check_health(port):
            healthy = True
            break
        if not t.is_alive():
            break
        time.sleep(0.25)

    if healthy and os.environ.get("SAFETY_NO_BROWSER") != "1":
        webbrowser.open(url)

    while t.is_alive():
        time.sleep(0.5)


if __name__ == "__main__":
    main()
