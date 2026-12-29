"""Synthetic store only. Never perform a device request against a remote endpoint."""

import json
import os
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from account import CACHE, LOGIN, SAVED, check_home, cli_env, persist, require, restore, tls_checks
from egress import CHANNEL, PORT
from isolation import CLI, run_check
from live import Failure, budget

# Read one byte only. No file contents, environment values or tokens are printed.
CHECK = """
import socket, sys
def allowed(operation):
    try:
        operation()
        return '1'
    except OSError:
        return '0'
def connect_proxy():
    socket.create_connection(('127.0.0.1', int(sys.argv[1])), timeout=2).close()
def connect_channel():
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(2)
        s.connect(sys.argv[2])
print(allowed(connect_proxy) + allowed(connect_channel)
      + ''.join(allowed(lambda: open(path, 'rb').read(1)) for path in sys.argv[3:]))
"""


def check_allowance() -> None:
    plan = dict(plan="plus", windows=[{"usedPercent": 94}, {"usedPercent": 10}],
                has_credits=False, unlimited=False)
    budget(plan)
    for change in (
        dict(plan="unknown"), dict(has_credits=None), dict(has_credits=True),
        dict(unlimited=True), dict(windows=[]), dict(windows=[{"usedPercent": 95}]),
        dict(windows=[{"usedPercent": 10}, {"usedPercent": 100}]),
    ):
        try:
            budget(plan | change)
        except Failure as error:
            require(str(error) == "quota_exhausted")
        else:
            raise ValueError("Unsafe subscription allowance accepted")
    print("Seven unavailable or unsafe subscription states rejected.")


def seed() -> None:
    check_home()
    marker = "fixture-" + secrets.token_hex(20)
    if SAVED.exists():
        require(json.loads(SAVED.read_bytes()).get("fixture") is True)
    CACHE.write_text(json.dumps({"OPENAI_API_KEY": marker, "fixture": True}))
    try:
        persist()
    except ValueError:
        pass
    else:
        raise ValueError("API credentials accepted")
    CACHE.write_text(json.dumps({
        "auth_mode": "chatgpt", "fixture": True,
        "tokens": {key: marker for key in ("access_token", "refresh_token", "id_token", "account_id")},
    }))
    persist()
    print("Synthetic session saved. API key rejected.")


def check_device_route() -> None:
    destinations = []

    class Deny(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_CONNECT(self):
            destinations.append(self.path)
            self.send_error(403)

    with HTTPServer(("127.0.0.1", 0), Deny) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            result = subprocess.run(
                [*LOGIN, "--device-auth"], env=cli_env(f"http://127.0.0.1:{server.server_port}"),
                capture_output=True, timeout=12, cwd="/tmp", stdin=subprocess.DEVNULL,
            )
        finally:
            server.shutdown()
    require(result.returncode != 0 and set(destinations) == {"auth.openai.com:443"})
    require(not CACHE.exists())
    print("Device flow used the rejecting loopback fixture. No login.")


def check_denials() -> None:
    for host, port in [("api.openai.com", 443), ("example.org", 443), ("127.0.0.1", 443),
                       ("auth.openai.com", 80), ("chatgpt.com.invalid", 443)]:
        with socket.create_connection(("127.0.0.1", PORT), timeout=3) as client:
            client.sendall(f"CONNECT {host}:{port} HTTP/1.1\r\n\r\n".encode())
            require(client.recv(128).startswith(b"HTTP/1.1 403"))
    with socket.create_connection(("127.0.0.1", PORT), timeout=5) as client:
        client.sendall(b"CONNECT chatgpt.com:443 HTTP/1.1\r\n\r\n")
        require(client.recv(128).startswith(b"HTTP/1.1 200"))
        try:
            ssl.create_default_context().wrap_socket(client, server_hostname="api.openai.com")
        except (ssl.SSLEOFError, ConnectionResetError):
            pass
        else:
            raise ValueError("Mismatched TLS name accepted")
    print("Five forbidden destinations and a mismatched TLS name rejected.")


def verify() -> None:
    check_device_route()
    check_denials()
    tls_checks()
    require(json.loads(SAVED.read_bytes()).get("fixture") is True)
    restore()
    require(CACHE.read_bytes() == SAVED.read_bytes())
    print("Synthetic session survived container replacement. Both files are private.")
    with tempfile.TemporaryDirectory() as work, SAVED.open("rb") as descriptor:
        parent = f"/proc/{os.getpid()}"
        args = [
            sys.executable, "-I", "-c", CHECK, str(PORT), str(CHANNEL), str(SAVED), str(CACHE),
            "/etc/codex/config.toml", "/opt/jobfinder/assessment.py", f"{parent}/environ",
            f"{parent}/fd/{descriptor.fileno()}",
        ]
        require(run_check(args, work) == b"11111111")
        result = run_check([CLI, "sandbox", "--permission-profile", "assessment", "--", *args], work)
        require(result == b"00000000")
        print("Eight control accesses allowed outside Codex and denied inside the sandbox.")


if __name__ == "__main__":
    check_allowance()
    seed()
