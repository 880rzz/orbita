#!/usr/bin/env python3
"""Build a static Pages artifact with byte-exact, manifest-verified assets."""

import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import sys

source = Path(sys.argv[1]).resolve()
destination = Path(sys.argv[2]).resolve()
manifest = json.loads((source / "assets-manifest.json").read_text(encoding="utf-8"))
CHUNK = 8 * 1024 * 1024
paths = set()
destination.mkdir(parents=True, exist_ok=False)
total = 0

def safe_path(value):
    p = PurePosixPath(value)
    if p.is_absolute() or ".." in p.parts or p.as_posix() != value or not value.startswith("assets/v1/"):
        raise ValueError(f"Invalid asset path: {value}")
    return p

def read_regular(p):
    if not p.is_file() or p.is_symlink():
        raise ValueError(f"Missing/nonregular asset: {p}")
    return p.read_bytes()

for row in manifest["files"]:
    path = safe_path(row["path"])
    if path in paths:
        raise ValueError(f"Duplicate asset: {path}")
    paths.add(path)
    size = int(row["size"])
    if size < 0:
        raise ValueError(f"Invalid size: {path}")
    if size <= CHUNK:
        data = read_regular(source / path)
    else:
        prefix = source / "_asset_chunks" / path.parent / path.name
        chunk_count = (size + CHUNK - 1) // CHUNK
        parts = [read_regular(prefix.with_name(prefix.name + f".part{i:04d}")) for i in range(chunk_count)]
        for i, part in enumerate(parts):
            if len(part) != min(CHUNK, size - i * CHUNK):
                raise ValueError(f"Invalid chunk length: {path}, {i}")
        data = b"".join(parts)
    if len(data) != size or hashlib.sha256(data).hexdigest() != row["sha256"]:
        raise ValueError(f"Asset checksum mismatch: {path}")
    out = destination / path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    total += size

for filename in [".nojekyll", "index.html", "assets-manifest.json"]:
    (destination / filename).write_bytes(read_regular(source / filename))

actual = {p.relative_to(destination).as_posix() for p in destination.rglob("*") if p.is_file()}
expected = {p.as_posix() for p in paths} | {".nojekyll", "index.html", "assets-manifest.json"}
if actual != expected:
    raise ValueError("Artifact contains unexpected paths")
print(f"Verified {len(paths)} assets ({total} bytes), plus three public metadata files.")
