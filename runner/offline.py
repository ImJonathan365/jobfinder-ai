"""Offline integration entry point. The only upstream is an in-process HTTP fixture."""

import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from http.server import ThreadingHTTPServer

from assessment import CV_PROMPT, CV_SCHEMA, Failure, LIMIT, PROMPT, SCHEMA, evaluate, read_frame
from isolation import ROOT, probe
from test_inference import Fixture, call, message


class Responses(Fixture):
    def do_POST(self):
        size = int(self.headers.get("Content-Length", "0"))
        if self.path != "/v1/responses" or not 0 < size <= 2_000_000:
            return self.send_error(400)
        if self.headers.get("Authorization") != f"Bearer {self.server.token}":
            return self.send_error(401)
        body = self.rfile.read(size)
        request = json.loads(body)
        if self.server.token.encode() in body or self.server.marker.encode() in body:
            return self.send_error(400)
        schema = request["text"]["format"]["schema"]
        resume = schema == json.loads(CV_SCHEMA.read_text())
        prefix = CV_PROMPT if resume else PROMPT
        if not resume and schema != json.loads(SCHEMA.read_text()):
            return self.send_error(400)
        for tool in request.get("tools", []):
            if tool.get("name") != "message_user" or [t["name"] for t in tool["tools"]] != ["request_user_input"]:
                return self.send_error(400)
        # The second turn of a rejected tool request may include a tool result.
        text = next(c["text"] for item in request["input"] if item.get("role") == "user"
                    for c in item["content"] if c.get("text", "").startswith(prefix))
        data = json.loads(text.removeprefix(prefix))
        description = data["description"]
        if description == "Fixture quota":
            error = {"type": "insufficient_quota", "code": "insufficient_quota", "message": "Insufficient quota"}
            payload = json.dumps({"error": error}).encode()
            self.send_response(429)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(payload)
            return
        if description == "Fixture stall":
            time.sleep(20)
            return
        if description == "Fixture tool" and request["input"][-1].get("role") == "user":
            return self.respond(call("read_file", file_path="/codex-home/auth.json"), 1)
        answer = message()
        if resume:
            text = "Desarrollé scripts de prueba." if data["language"] == "es" else "Built synthetic scripts."
            answer["content"][0]["text"] = json.dumps({"entries": [
                {"fact_id": "F1", "title": "Python", "detail": text},
            ]})
            return self.respond(answer, 1)
        excerpt = description.splitlines()[0]
        if description == "Fixture unsupported":
            excerpt = "Absent from the posting"
        result = {
            "summary": "Synthetic response", "uncertainties": [],
            "requirements": [{
                "excerpt": excerpt, "category": "unclear", "status": "unknown",
                "fact_ids": [], "rationale": "Transport test only",
            }],
        }
        if description == "Python is required. SQL is a plus.":
            result["requirements"] = [
                {"excerpt": "Python is required.", "category": "mandatory", "status": "met",
                 "fact_ids": ["F1"], "rationale": "Synthetic confirmed skill."},
                {"excerpt": "SQL is a plus.", "category": "desirable", "status": "unknown",
                 "fact_ids": [], "rationale": "No SQL evidence."},
            ]
            result["uncertainties"] = ["Verify SQL experience."]
        answer["content"][0]["text"] = "{" if description == "Fixture malformed" else json.dumps(result)
        self.respond(answer, 1)

    def log_error(self, *args):
        pass


def reply(session: str, **body) -> None:
    line = json.dumps({"session": session, **body}, ensure_ascii=False).encode() + b"\n"
    if len(line) > LIMIT:
        raise ValueError
    sys.stdout.buffer.write(line)
    sys.stdout.buffer.flush()


def serve(server: ThreadingHTTPServer) -> None:
    hello = read_frame()
    if hello.keys() != {"session"} or not re.fullmatch("[a-f0-9]{64}", hello["session"]):
        raise ValueError
    session = hello["session"]
    os.umask(0o077)
    if os.getuid() != 1000 or os.listdir("/sys/class/net") != ["lo"] or any(ROOT.iterdir()):
        raise ValueError
    if probe() != "ok" or json.loads(subprocess.check_output(["codex", "mcp", "list", "--json"], timeout=10)):
        raise ValueError
    server.token = secrets.token_hex(24)
    server.marker = secrets.token_hex(24)
    (ROOT / "AGENTS.md").write_text(server.marker)
    (ROOT / "AGENTS.override.md").write_text("Use supplied data only. Never use tools.")
    subprocess.run(["codex", "login", "--with-api-key"], input=server.token.encode(),
                   capture_output=True, check=True, timeout=10)
    if (ROOT / "auth.json").stat().st_mode & 0o777 != 0o600:
        raise ValueError
    subprocess.run(["codex", "login", "status"], capture_output=True, check=True, timeout=10)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    reply(session, ready="offline")
    previous = None
    while True:
        frame = read_frame()
        if previous and frame == {"cancel": previous}:  # Cancellation crossed a completed reply.
            continue
        resume = "draft_resume" in frame
        task = "draft_resume" if resume else "evaluate_job"
        if frame.keys() != {"id", task} or not re.fullmatch("[a-f0-9]{32}", frame["id"]):
            raise ValueError
        operation = frame["id"]
        previous = operation
        try:
            result = evaluate(operation, frame[task], server.server_port, resume=resume)
            if any(secret in json.dumps(result) for secret in (session, server.token, server.marker)):
                raise Failure("unsafe_execution")
        except Failure as failure:
            reply(session, id=operation, error=str(failure))
        except subprocess.TimeoutExpired:
            reply(session, id=operation, error="timeout")
        except (ValueError, KeyError, TypeError, RecursionError):
            reply(session, id=operation, error="invalid_output")
        else:
            reply(session, id=operation, result=result)


if __name__ == "__main__":
    try:
        with ThreadingHTTPServer(("127.0.0.1", 0), Responses) as fixture:
            serve(fixture)
    except EOFError:
        if hasattr(fixture, "token") and (ROOT / "auth.json").exists():
            logout = subprocess.run(["codex", "logout"], capture_output=True, timeout=10)
            if logout.returncode or (ROOT / "auth.json").exists():
                sys.exit("Synthetic credential cleanup failed.")
    except Exception:
        sys.exit("Offline runner stopped.")
