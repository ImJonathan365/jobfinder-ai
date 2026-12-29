"""Personal device sign-in. The disposable CLI home is never a host directory."""

import asyncio
import fcntl
import http.client
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from egress import CHANNEL, HOSTS, PORT, local
from isolation import CLI, ROOT, probe

STORE = Path("/run/secrets")
CACHE = ROOT / "auth.json"
SAVED = STORE / "auth.json"
LOGIN = [CLI, "-c", 'forced_login_method="chatgpt"', "login"]
PROXY = f"http://127.0.0.1:{PORT}"


def require(condition: bool) -> None:
    if not condition:
        raise ValueError("Account precondition failed")


def subscription(path: Path) -> bytes:
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
            and stat.S_IMODE(info.st_mode) == 0o600 and info.st_size <= 65536)
    raw = path.read_bytes()
    data = json.loads(raw)
    require(isinstance(data, dict) and not data.get("OPENAI_API_KEY"))
    require(data.get("auth_mode", "chatgpt") == "chatgpt")
    tokens = data.get("tokens")
    require(isinstance(tokens, dict) and all(
        isinstance(tokens.get(field), str) and tokens[field]
        for field in ("access_token", "refresh_token", "id_token", "account_id")
    ))
    return raw


def persist() -> None:
    raw = subscription(CACHE)
    with tempfile.NamedTemporaryFile(dir=STORE, delete=False) as file:
        file.write(raw)
        file.flush()
        os.fsync(file.fileno())
    os.replace(file.name, SAVED)


def restore() -> None:
    raw = subscription(SAVED)
    with CACHE.open("xb") as file:
        file.write(raw)


def cli_env(proxy: str = PROXY) -> dict[str, str]:
    return {
        "PATH": os.environ["PATH"], "HOME": "/tmp", "CODEX_HOME": str(ROOT),
        "HTTPS_PROXY": proxy, "https_proxy": proxy,
    }


def tls_checks() -> None:
    for host in HOSTS:
        conn = http.client.HTTPSConnection("127.0.0.1", PORT, timeout=15)
        conn.set_tunnel(host, 443)
        try:
            conn.connect()  # Verify the certificate without sending an application request.
            print(f"Verified TLS to {host}")
        finally:
            conn.close()


def check_home() -> None:
    os.umask(0o077)
    require(os.getuid() == 1000 and os.listdir("/sys/class/net") == ["lo"])
    status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines())
    require(int(status["NoNewPrivs"]) == 1 and int(status["Seccomp"]) == 2)
    require(all(int(status[key], 16) == 0 for key in ("CapEff", "CapBnd")))
    require(not any(ROOT.iterdir()) and os.statvfs("/").f_flag & os.ST_RDONLY)
    for directory in (ROOT, STORE):
        info = directory.stat()
        require(info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700)
        require(os.path.ismount(directory))
        flags = os.ST_NOEXEC | os.ST_NODEV | os.ST_NOSUID
        require(os.statvfs(directory).f_flag & flags == flags)
    require(probe() == "ok")
    (ROOT / "AGENTS.override.md").write_text("Use supplied data only. Never use tools.")


def account(action: str) -> None:
    if action in ("pilot", "live"):
        from live import serve
        serve(action)
        return
    if action == "usage":
        from usage import snapshot
        restore()
        print(json.dumps(snapshot(models=True)))
        return
    if action == "verify":
        from test_account import verify
        verify()
        return
    if action == "login":
        require(sys.stdin.isatty() and sys.stdout.isatty() and sys.stderr.isatty())
        if SAVED.exists():
            sys.exit("A session is already stored. Check status first.")
        tls_checks()
        subprocess.run([*LOGIN, "--device-auth"], env=cli_env(), cwd="/tmp", check=True, timeout=600)
    elif action == "status":
        if not SAVED.exists():
            sys.exit("No stored subscription session.")
        restore()
    else:
        raise ValueError
    subprocess.run([*LOGIN, "status"], env=cli_env(), cwd="/tmp", check=True,
                   capture_output=True, timeout=10)
    if action == "login":
        persist()
    print("ChatGPT session cached. Plan and allowance have not been checked.")


async def main(action: str) -> None:
    check_home()
    with os.fdopen(os.open(STORE / ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600), "r+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if action == "status":
            account(action)
            return
        require(os.statvfs(CHANNEL.parent).f_flag & os.ST_RDONLY)
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            try:
                _, connection = await asyncio.open_unix_connection(CHANNEL)
                connection.close()
                break
            except (ConnectionRefusedError, FileNotFoundError):
                await asyncio.sleep(0.1)
        else:
            raise TimeoutError
        async with await asyncio.start_server(local, "127.0.0.1", PORT):
            await asyncio.to_thread(account, action)


if __name__ == "__main__":
    try:
        asyncio.run(main(sys.argv[1]))
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as error:
        sys.exit(f"Account check stopped ({type(error).__name__}).")
