"""One private app connection per operation. Only the launcher owns the two pipes."""

import json
import os
import secrets
import socket
import struct
import sys
from select import select

FIXTURE = os.getenv("JOBFINDER_TEST_FIXTURES") == "1" and os.getenv("POSTGRES_DB") == "jobfinder_tests"
ADDRESS = b"\0jobfinder-fixture-v1" if FIXTURE else b"\0jobfinder-codex-v1"
MODEL = "gpt-6-luna"
MAX_BYTES = 262144


def verify_peer(conn: socket.socket) -> None:
    _, uid, _ = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    if uid != os.getuid():
        raise PermissionError("Unexpected bridge user")


def send(frame: dict) -> None:
    sys.stdout.buffer.write(json.dumps(frame, ensure_ascii=False).encode() + b"\n")
    sys.stdout.buffer.flush()


def receive(session: str) -> dict:
    line = sys.stdin.buffer.readline(MAX_BYTES + 1)
    if not line.endswith(b"\n") or len(line) > MAX_BYTES:
        raise ValueError("Invalid runner frame")
    reply = json.loads(line)
    if not isinstance(reply, dict) or reply.pop("session", None) != session:
        raise ValueError("Invalid runner session")
    return reply


def forward(conn: socket.socket, session: str) -> None:
    verify_peer(conn)
    conn.settimeout(5)
    with conn.makefile("rb") as client:
        frame = client.readline(MAX_BYTES + 1)
        if not frame.endswith(b"\n") or len(frame) > MAX_BYTES:
            return
        request = json.loads(frame)
        if not isinstance(request, dict) or request.keys() not in (
            {"id", "evaluate_job"}, {"id", "draft_resume"},
        ):
            return
        send(request)
        # A half-close requests cancellation. Drain its acknowledgement before reuse.
        ready, _, _ = select([conn, 0], [], [], 185)
        if conn in ready and 0 not in ready:
            send({"cancel": request["id"]})
            ready, _, _ = select([0], [], [], 10)
        if 0 not in ready:
            raise TimeoutError("Runner unresponsive")
        reply = receive(session)
        if reply.get("id") != request["id"]:
            raise ValueError("Unexpected operation")
        try:
            conn.sendall(json.dumps(reply, ensure_ascii=False).encode() + b"\n")
        except (BrokenPipeError, ConnectionResetError):
            pass


def serve() -> None:
    # Bootstrap a per-launch secret over the private pipe. Never put it in argv or env.
    session = secrets.token_hex(32)
    send({"session": session})
    if not select([0], [], [], 90)[0]:
        raise TimeoutError
    hello = receive(session)
    if hello.get("ready") != ("offline" if FIXTURE else "live") or (
        not FIXTURE and hello.get("model") != MODEL
    ):
        raise ValueError("Isolation check failed")
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(ADDRESS)
        # Allow short status probes while a single evaluation is in flight.
        server.listen(128)
        print("Codex bridge ready.", file=sys.stderr)
        while True:
            ready, _, _ = select([0, server], [], [])
            if 0 in ready:  # EOF or unsolicited frame
                raise ConnectionError("Runner disconnected")
            conn, _ = server.accept()
            with conn:
                forward(conn, session)


if __name__ == "__main__":
    try:
        serve()
    except (OSError, ValueError, RecursionError):
        sys.exit("Codex bridge closed. Check session status and included usage.")
