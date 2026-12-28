import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from isolation import run_check
from process import terminate_group


class ProcessTests(unittest.TestCase):
    def test_timeout(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(subprocess.TimeoutExpired):
                run_check([sys.executable, "-I", "-c", "import time; time.sleep(30)"],
                          directory, timeout=0.2)

    def test_cancel_group_even_if_child_ignores_term(self):
        with tempfile.TemporaryDirectory() as directory:
            ready = Path(directory, "ready")
            script = """
import os, signal, time
if os.fork() == 0:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    open("ready", "w").close()
time.sleep(30)
"""
            with subprocess.Popen(
                [sys.executable, "-I", "-c", script], start_new_session=True, cwd=directory,
            ) as process:
                try:
                    for _ in range(100):
                        if ready.exists():
                            break
                        time.sleep(0.02)
                    self.assertTrue(ready.exists())
                finally:
                    terminate_group(process, grace=0.2)
                for _ in range(100):
                    try:
                        os.killpg(process.pid, 0)
                    except ProcessLookupError:
                        return
                    time.sleep(0.02)
                self.fail("A process survived cancellation.")
