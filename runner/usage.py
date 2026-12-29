"""Read only subscription windows and model availability via the pinned CLI."""

import json
import select
import subprocess
import time

from account import LOGIN, cli_env, persist, require
from process import terminate_group


def request(process, number, method, params):
    message = {"id": number, "method": method, "params": params}
    process.stdin.write(json.dumps(message).encode() + b"\n")
    process.stdin.flush()
    deadline = time.monotonic() + 20
    while select.select([process.stdout], [], [], max(0, deadline - time.monotonic()))[0]:
        line = process.stdout.readline(1_000_000)
        require(line.endswith(b"\n"))
        response = json.loads(line)
        if response.get("id") == number:
            if "error" in response:
                raise RuntimeError(method)
            return response["result"]
    raise TimeoutError(method)


def snapshot(models=False):
    with subprocess.Popen(
        [*LOGIN[:-1], "app-server", "--listen", "stdio://"], env=cli_env(), cwd="/tmp",
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        start_new_session=True, bufsize=0,
    ) as process:
        try:
            request(process, 1, "initialize", {
                "clientInfo": {"name": "jobfinder", "title": "JobFinder", "version": "1.0.0"},
            })
            process.stdin.write(b'{"method":"initialized"}\n')
            limits = request(process, 2, "account/rateLimits/read", None)
            rate = limits["rateLimits"]
            result = {"plan": rate.get("planType"), "windows": []}
            for key in ("primary", "secondary"):
                window = rate.get(key)
                if window:
                    result["windows"].append({
                        k: window[k] for k in ("usedPercent", "windowDurationMins", "resetsAt")
                    })
            credits = rate.get("credits") or {}
            result["has_credits"] = credits.get("hasCredits")
            result["unlimited"] = credits.get("unlimited")
            if models:
                listing = request(process, 3, "model/list", {"limit": 100})
                result["models"] = [m["model"] for m in listing["data"] if not m.get("hidden")]
            persist()
            return result
        finally:
            terminate_group(process, grace=1)
