"""Populate a dedicated Docker volume with one pinned public Ollama model."""

import hashlib
import json
import os
import shutil
import time
from pathlib import Path
from urllib.request import urlopen

BASE = "https://registry.ollama.ai/v2/library/qwen3/"
TAG, DIGEST = {
    "17": ("1.7b", "8f68893c685c3ddff2aa3fffce2aa60a30bb2da65ca488b61fff134a4d1730e7"),
    "4": ("4b", "359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7"),
}[os.environ.get("QWEN_SIZE", "17")]
ROOT = Path("/models")
MANIFEST = ROOT / "manifests/registry.ollama.ai/library/qwen3" / TAG


def verify(path, layer):
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if path.stat().st_size != layer["size"] or "sha256:" + digest != layer["digest"]:
        raise ValueError("Unexpected model layer")


def fetch(layer):
    path = ROOT / "blobs" / layer["digest"].replace(":", "-")
    if path.exists():
        verify(path, layer)
        return
    temp = path.with_suffix(".partial")
    for attempt in range(3):
        try:
            with urlopen(BASE + "blobs/" + layer["digest"], timeout=90) as src, temp.open("wb") as dest:
                shutil.copyfileobj(src, dest, length=1024 * 1024)
            verify(temp, layer)
            temp.rename(path)
            return
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


if MANIFEST.exists():
    content = MANIFEST.read_bytes()
else:
    with urlopen(BASE + "manifests/" + TAG, timeout=30) as response:
        content = response.read(65536)
if hashlib.sha256(content).hexdigest() != DIGEST:
    raise ValueError("Unexpected Qwen3 manifest. Review the new digest before use.")
manifest = json.loads(content)
(ROOT / "blobs").mkdir(exist_ok=True)
for layer in [manifest["config"], *manifest["layers"]]:
    fetch(layer)
    print("Verified", layer["size"], "bytes")
if not MANIFEST.exists():
    MANIFEST.parent.mkdir(exist_ok=True, parents=True)
    MANIFEST.write_bytes(content)
