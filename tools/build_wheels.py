# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 the diplomacy-adjudicator contributors
"""wheels/ に、使う wheel を作る。

    uv run --no-project --with pip python tools/build_wheels.py

1. diplomacy 1.1.2：PyPI の配布物（sdist）を取り、確認用の値（SHA-256）が
   下の値と一致することを確かめてから、wheel に組み立てる（中身は無改変）。
2. tornado・bcrypt・ujson の代役：stubs/ の中身から、標準の zipfile だけで wheel を作る。
"""

import base64
import hashlib
import os
import subprocess
import sys
import zipfile

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
WHEELS = os.path.join(ROOT, "wheels")
BUILD = os.path.join(ROOT, "build")

DIPLOMACY_SDIST = "diplomacy-1.1.2.tar.gz"
# PyPI の diplomacy 1.1.2 の配布物の SHA-256（https://pypi.org/project/diplomacy/1.1.2/#files）
DIPLOMACY_SHA256 = "ca325a89617131967f2762ae536595f4f0085f5a4c13cc84c0ad690c11882fea"

STUBS = [("tornado", "6.6.1+stub"), ("bcrypt", "5.0.0+stub"), ("ujson", "6.1.0+stub")]


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_diplomacy():
    os.makedirs(BUILD, exist_ok=True)
    subprocess.run([sys.executable, "-m", "pip", "download", "diplomacy==1.1.2",
                    "--no-deps", "--no-binary", ":all:", "-d", BUILD], check=True)
    sdist = os.path.join(BUILD, DIPLOMACY_SDIST)
    actual = _sha256_file(sdist)
    if actual != DIPLOMACY_SHA256:
        print("止めました：配布物の SHA-256 が一致しません")
        print("  期待:", DIPLOMACY_SHA256)
        print("  実際:", actual)
        sys.exit(1)
    print("配布物の SHA-256 が一致しました:", actual)
    subprocess.run([sys.executable, "-m", "pip", "wheel", sdist, "--no-deps",
                    "-w", WHEELS], check=True)


def _record_hash(data):
    d = hashlib.sha256(data).digest()
    return "sha256=" + base64.urlsafe_b64encode(d).rstrip(b"=").decode()


def build_stub(name, version):
    distinfo = f"{name}-{version}.dist-info"
    files = {}
    base = os.path.join(ROOT, "stubs", name)
    for root, _dirs, names in os.walk(os.path.join(base, name)):
        for n in sorted(names):
            if n.endswith(".pyc"):
                continue
            full = os.path.join(root, n)
            rel = os.path.relpath(full, base).replace(os.sep, "/")
            with open(full, "rb") as f:
                files[rel] = f.read()
    files[f"{distinfo}/METADATA"] = (
        "Metadata-Version: 2.1\n"
        f"Name: {name}\n"
        f"Version: {version}\n"
        f"Summary: Stub of {name} for diplomacy-adjudicator (not the real {name})\n"
        "License: AGPL-3.0-or-later\n").encode()
    files[f"{distinfo}/WHEEL"] = (
        "Wheel-Version: 1.0\nGenerator: diplomacy-adjudicator\n"
        "Root-Is-Purelib: true\nTag: py3-none-any\n").encode()
    lines = [f"{p},{_record_hash(d)},{len(d)}" for p, d in files.items()]
    lines.append(f"{distinfo}/RECORD,,")
    files[f"{distinfo}/RECORD"] = ("\n".join(lines) + "\n").encode()
    path = os.path.join(WHEELS, f"{name}-{version}-py3-none-any.whl")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for p, d in files.items():
            zi = zipfile.ZipInfo(p, date_time=(2026, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, d)
    print("作りました:", os.path.relpath(path, ROOT))


def main():
    os.makedirs(WHEELS, exist_ok=True)
    for name, version in STUBS:
        build_stub(name, version)
    if "--stubs-only" not in sys.argv:
        build_diplomacy()
    return 0


if __name__ == "__main__":
    sys.exit(main())
