"""Observe nested namespaces from the supervisor in a disposable Podman probe."""

import os
import subprocess
import time
import unittest
from pathlib import Path

from process import terminate_group


class NamespaceTests(unittest.TestCase):
    def test_container_restrictions(self):
        self.assertEqual((os.getuid(), os.getgid()), (1000, 1000))
        status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines())
        for key in ("CapEff", "CapBnd"):
            self.assertEqual(int(status[key], 16), 0)
        self.assertEqual(int(status["NoNewPrivs"]), 1)
        self.assertEqual(int(status["Seccomp"]), 2)
        self.assertEqual(os.listdir("/sys/class/net"), ["lo"])
        self.assertTrue(os.statvfs("/").f_flag & os.ST_RDONLY)
        home = Path("/codex-home").stat()
        self.assertEqual((home.st_uid, home.st_gid, home.st_mode & 0o777), (1000, 1000, 0o700))
        for path in ("/tmp", "/codex-home"):
            flags = os.ST_NOEXEC | os.ST_NODEV | os.ST_NOSUID
            self.assertEqual(os.statvfs(path).f_flag & flags, flags)

    def check_namespaces(self, command):
        # Only the test payload runs sleep in this container. The sandbox may hide procfs.
        with subprocess.Popen(
            [*command, "/usr/bin/sleep", "1"], cwd="/tmp", start_new_session=True,
        ) as process:
            try:
                deadline = time.monotonic() + 12
                while process.poll() is None and time.monotonic() < deadline:
                    for entry in Path("/proc").glob("[0-9]*/comm"):
                        try:
                            if entry.read_text().strip() != "sleep":
                                continue
                        except FileNotFoundError:
                            continue
                        for name in ("user", "mnt", "pid", "net"):
                            outer = os.readlink(Path("/proc/self/ns") / name)
                            self.assertNotEqual(os.readlink(entry.parent / "ns" / name), outer, name)
                        self.assertEqual(process.wait(timeout=5), 0)
                        return
                    time.sleep(0.02)
                self.fail("Did not observe the sandboxed process")
            finally:
                terminate_group(process, grace=1)

    def test_bundled_bubblewrap(self):
        self.check_namespaces([
            "bwrap", "--unshare-user", "--unshare-pid", "--unshare-net", "--die-with-parent",
            "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib",
            "--symlink", "usr/lib64", "/lib64", "--chdir", "/",
        ])

    def test_codex_assessment(self):
        self.check_namespaces(["codex", "sandbox", "--permission-profile", "assessment", "--"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
