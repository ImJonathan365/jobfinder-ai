"""Clean up a process started with start_new_session=True, including its children."""

import os
import signal
from subprocess import Popen
from time import monotonic, sleep


def terminate_group(process: Popen, grace: float = 5) -> None:
    deadline = monotonic() + grace
    try:
        os.killpg(process.pid, signal.SIGTERM)
        while monotonic() < deadline:
            # Reap the leader, but keep checking for surviving children.
            process.poll()
            os.killpg(process.pid, 0)
            sleep(0.05)
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    finally:
        process.wait(timeout=2)
