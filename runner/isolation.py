"""Check a synthetic marker, local writes and loopback without credentials or Internet."""

import os
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

from process import terminate_group

CLI = "/usr/local/bin/codex"
ROOT = Path("/codex-home")
CHECK = """
import socket, sys
from pathlib import Path

def readable(name):
    try:
        with open(name, 'rb') as stream:
            stream.read(1)
    except OSError:
        return False
    return True

access = [readable(name) for name in sys.argv[2:]]
try:
    path = Path('test-write')
    path.touch(exist_ok=False)
    path.unlink()
except OSError:
    access.append(False)
else:
    access.append(True)
try:
    socket.create_connection(('127.0.0.1', int(sys.argv[1])), timeout=1).close()
except OSError:
    access.append(False)
else:
    access.append(True)
print(''.join('1' if allowed else '0' for allowed in access))
"""


def run_check(args: list[str], work: str, timeout: float = 12) -> bytes:
    with subprocess.Popen(
        args, cwd=work, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        start_new_session=True, stdin=subprocess.DEVNULL,
    ) as process:
        try:
            output, _ = process.communicate(timeout=timeout)
        finally:
            terminate_group(process, grace=1)
        return output.strip() if process.returncode == 0 else b""


def probe() -> str:
    with tempfile.TemporaryDirectory() as work, tempfile.NamedTemporaryFile(dir=ROOT) as marker:
        marker.write(b"synthetic")
        marker.flush()
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            parent = f"/proc/{os.getpid()}"
            args = [
                sys.executable, "-I", "-c", CHECK, str(listener.getsockname()[1]),
                marker.name, "/etc/codex/config.toml", f"{parent}/environ",
                f"{parent}/fd/{marker.fileno()}",
            ]
            try:
                if run_check(args, work) != b"111111":
                    return "invalid_control"
                access = run_check([CLI, "sandbox", "--permission-profile", "assessment", "--", *args], work)
            except (OSError, subprocess.TimeoutExpired):
                return "sandbox_unavailable"
            if access == b"000000":
                return "ok"
            if len(access) == 6 and set(access) <= set(b"01"):
                return "unexpected_access"
            return "sandbox_unavailable"


if __name__ == "__main__":
    state = probe()
    print(state)
    raise SystemExit(state != "ok")
