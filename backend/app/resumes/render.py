"""Offline, single-column rendering. Only the fixed template body is executable."""

import os
import re
import signal
import subprocess
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic
from uuid import UUID

from jinja2 import StrictUndefined
from jinja2.sandbox import ImmutableSandboxedEnvironment

ROOT = Path("/data/artifacts")
LIMIT = 5_000_000
DEFAULT = r"""\documentclass[11pt]{article}
\usepackage[margin=0.8in]{geometry}
\pagestyle{empty}
\setlength{\parindent}{0pt}
\setlength{\parskip}{4pt}
\begin{document}
\raggedright
\hyphenpenalty=10000
{\Large\bfseries [[ name ]]}\par
[[ contact ]]\par
[% for section in sections %]
\medskip
{\large\bfseries [[ section.heading ]]}\par\nopagebreak
[% for entry in section.entries %]
\textbf{[[ entry.title ]]}[% if entry.context %] --- [[ entry.context ]][% endif %]\par
[% if entry.detail %]
\nopagebreak
[[ entry.detail ]]\par
[% endif %]
[% endfor %]
[% endfor %]
\end{document}
"""
ESCAPES = str.maketrans({
    "\\": r"\textbackslash{}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
    **{char: "\\" + char for char in "#$%&_{}"},
})


def escape(text: str) -> str:
    escaped = " ".join(text.split()).translate(ESCAPES)
    # Keep ff, fi and fl as separate PDF characters for keyword matching.
    escaped = re.sub("f(?=[fil])", lambda _: r"f\kern0pt{}", escaped)
    return re.sub(r"[/@.]", lambda match: match[0] + r"\allowbreak{}", escaped)


def validate_template(source: str) -> None:
    # Reviewed templates may change presentation, never add executable TeX or Jinja.
    normalized = re.sub(r"\\documentclass\[(10|11|12)pt\]", lambda _: r"\documentclass[11pt]", source)
    normalized = re.sub(r"margin=(0\.[6789]|1(?:\.0)?)in", "margin=0.8in", normalized)
    normalized = re.sub(r"\{\\parskip\}\{[2-8]pt\}", lambda _: r"{\parskip}{4pt}", normalized)
    if normalized.strip() != DEFAULT.strip():
        raise ValueError("Unsupported layout. Start with the ATS template and edit its layout settings.")


def latex(source: str, data: dict) -> str:
    validate_template(source)
    environment = ImmutableSandboxedEnvironment(
        undefined=StrictUndefined, finalize=escape, autoescape=False,
        variable_start_string="[[", variable_end_string="]]",
        block_start_string="[%", block_end_string="%]", keep_trailing_newline=True,
    )
    return environment.from_string(source.strip() + "\n").render(data)


class RenderError(Exception):
    pass


def compile_pdf(tex: str, stop: Event) -> bytes:
    with TemporaryDirectory() as directory:
        work = Path(directory)
        (work / "resume.tex").write_text(tex)
        with subprocess.Popen(
            ["tectonic", "--only-cached", "--untrusted", "resume.tex"],
            cwd=work, env={"HOME": "/opt/tex", "PATH": "/usr/local/bin:/usr/bin:/bin"},
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            start_new_session=True,
        ) as process:
            deadline = monotonic() + 20
            try:
                while not stop.is_set() and monotonic() < deadline:
                    try:
                        _, errors = process.communicate(timeout=0.15)
                        break
                    except subprocess.TimeoutExpired:
                        continue
                else:
                    raise RenderError("cancelled" if stop.is_set() else "timeout")
            finally:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
        if b"Overfull" in errors:
            raise RenderError("line_overflow")
        if process.returncode or b"Missing character" in errors or b"not representable" in errors:
            raise RenderError("compile_failed")
        with (work / "resume.pdf").open("rb") as stream:
            pdf = stream.read(LIMIT + 1)
        if not pdf.startswith(b"%PDF-") or len(pdf) > LIMIT:
            raise RenderError("compile_failed")
        return pdf


def store(identifier: UUID, tex: str, pdf: bytes) -> dict:
    result = {}
    with TemporaryDirectory(dir=ROOT) as staging:
        for ext, data in (("tex", tex.encode()), ("pdf", pdf)):
            path = Path(staging) / ("resume." + ext)
            with path.open("xb") as out:
                out.write(data)
            path.chmod(0o600)
            result[ext + "_sha256"] = sha256(data).hexdigest()
        os.rename(staging, ROOT / identifier.hex)
    return result


def read(identifier: UUID, ext: str, digest: str) -> bytes:
    if ext not in {"pdf", "tex"}:
        raise ValueError
    directory = os.open(ROOT / identifier.hex, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        descriptor = os.open("resume." + ext, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(descriptor, "rb") as file:
            data = file.read(LIMIT + 1)
        if len(data) > LIMIT or sha256(data).hexdigest() != digest:
            raise ValueError
        return data
    finally:
        os.close(directory)
