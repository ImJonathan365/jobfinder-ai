"""Subscription-only evaluations over the owner's private stdio channel."""

import json
import re
import subprocess
import sys
from select import select
from time import monotonic

from account import CACHE, LOGIN, cli_env, persist, require, restore, subscription
from assessment import Failure, MODEL, evaluate, read_frame
from offline import reply
from usage import snapshot


def budget(limits: dict) -> None:
    windows = limits["windows"]
    if (limits["plan"] not in ("plus", "pro") or not windows
            or limits["has_credits"] is not False or limits["unlimited"] is not False
            or any(not 0 <= item["usedPercent"] < 95 for item in windows)):
        raise Failure("quota_exhausted")


def serve(mode: str) -> None:
    # Leave time for the final allowance check and inference before relay expiry.
    deadline = monotonic() + 660
    hello = read_frame()
    require(hello.keys() == {"session"} and re.fullmatch("[a-f0-9]{64}", hello["session"]))
    session = hello["session"]
    restore()
    subprocess.run([*LOGIN, "status"], env=cli_env(), cwd="/tmp", check=True, capture_output=True, timeout=10)
    limits = snapshot(models=True)
    require(MODEL in limits.pop("models"))
    try:
        budget(limits)
    except Failure:
        raise SystemExit("Subscription allowance unavailable or below the safety margin.")
    reply(session, ready=mode, model=MODEL, limits=limits)
    previous = None
    for _ in range(10):
        if not select([sys.stdin.buffer], [], [], max(0, deadline - monotonic()))[0]:
            return
        try:
            frame = read_frame()
        except EOFError:
            return
        if previous and frame == {"cancel": previous}:
            if not select([sys.stdin.buffer], [], [], max(0, deadline - monotonic()))[0]:
                return
            frame = read_frame()
        resume = "draft_resume" in frame
        task = "draft_resume" if resume else "evaluate_job"
        require(frame.keys() == {"id", task} and re.fullmatch("[a-f0-9]{32}", frame["id"]))
        operation = frame["id"]
        previous = operation
        metrics = {}
        start = monotonic()
        try:
            if mode == "live":
                limits = snapshot()
                if select([sys.stdin.buffer], [], [], 0)[0]:
                    if read_frame() == {"cancel": operation}:
                        raise Failure("cancelled")
                    raise Failure("unsafe_execution")
            budget(limits)
            result = evaluate(operation, frame[task], None, metrics, resume=resume)
            body = json.dumps(result)
            tokens = json.loads(subscription(CACHE))["tokens"]
            if any(value in body for value in (session, *[tokens[k] for k in (
                "access_token", "refresh_token", "id_token", "account_id"
            )])):
                raise Failure("unsafe_execution")
            response = {"result": result}
        except Failure as exc:
            response = {"error": str(exc)}
        except (ValueError, TypeError, KeyError, RecursionError):
            response = {"error": "invalid_output"}
        except subprocess.TimeoutExpired:
            response = {"error": "timeout"}
        finally:
            persist()
        metrics["seconds"] = round(monotonic() - start, 3)
        if mode == "pilot":
            limits = snapshot()
            response.update(usage=metrics, limits=limits)
        reply(session, id=operation, **response)
        if response.get("error") not in (None, "invalid_output"):
            return
