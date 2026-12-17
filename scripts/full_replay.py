#!/usr/bin/env python3
"""Rebuild both replay trees in an isolated directory. No model imports here."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "replay"
URL = "https://github.com/yiyi02915/Holt/releases/download/v1.0.0/"


def manifest(name):
    result = {}
    for line in (SOURCE / name).read_text(encoding="utf-8").splitlines():
        digest, path = line.split("  ", 1)
        if path in result or Path(path).is_absolute() or ".." in Path(path).parts:
            raise ValueError(f"Unexpected manifest path {path}")
        result[path] = digest
    return result


def check(path, expected):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda: stream.read(1 << 20), b""):
            h.update(data)
    if h.hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch for {path}. Check the release version or download it again.")


def prepare(directory, offline):
    directory.mkdir(parents=True, exist_ok=True)
    archives = []
    for name, expected in manifest("assets.sha256").items():
        target = directory / name
        if not target.is_file():
            if offline:
                raise FileNotFoundError(f"Missing {target}. Download {URL + name}")
            print(f"Downloading {name}", flush=True)
            with tempfile.TemporaryDirectory(dir=directory) as temp:
                partial = Path(temp) / name
                subprocess.run(["curl", "--fail", "--location", "--silent", "--show-error",
                                "--retry", "3", "--proto", "=https", "--output", str(partial),
                                URL + name], check=True)
                check(partial, expected)
                partial.replace(target)
        check(target, expected)
        print(f"SHA-256 OK  {name}", flush=True)
        archives.append(target)
    return archives


def extract(archives, work):
    records = manifest("records.sha256")
    count = len(records)
    for path in archives:
        with ZipFile(path) as archive:
            for entry in archive.infolist():
                name = entry.filename
                if name not in records:
                    raise ValueError(f"Unexpected or duplicate record {name}")
                target = work / name
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(entry) as src, target.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
                check(target, records.pop(name))
    if records:
        raise ValueError(f"Missing {len(records)} records")
    print(f"Checked {count} individual files", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, default=ROOT / ".replay" / "assets")
    parser.add_argument("--offline", action="store_true", help="Require both local ZIPs")
    parser.add_argument("--prepare-only", action="store_true", help="Verify and extract without running Bash")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Assertions are required. Unset PYTHONOPTIMIZE and omit -O.")
    if not args.prepare_only and not sys.platform.startswith("linux"):
        parser.error("Use Linux or WSL2 for the full replay. The compact verifier is cross-platform.")
    assets = prepare(args.assets.resolve(), args.offline)
    runs = ROOT / ".replay" / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="run-", dir=runs))
    print("Replay directory", work, flush=True)
    shutil.copytree(SOURCE, work, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "tmp"))
    extract(assets, work)
    if args.prepare_only:
        return
    env = dict(os.environ, CUDA_VISIBLE_DEVICES="", HOLT_OFFLINE_REPLAY="1",
               PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    # Use exactly the interpreter that launched this script even without venv activation.
    bindir = work / ".bin"
    bindir.mkdir()
    wrapper = bindir / "python3"
    wrapper.write_text('#!/bin/sh\nexec "$HOLT_PYTHON" "$@"\n', encoding="utf8")
    wrapper.chmod(0o700)
    env["HOLT_PYTHON"] = sys.executable
    env["PATH"] = str(bindir) + os.pathsep + env["PATH"]
    subprocess.run(["bash", "reproduce.sh"], cwd=work, env=env, check=True)


if __name__ == "__main__":
    main()
