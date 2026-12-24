#!/usr/bin/env python3
"""Compile and test the shipped native reader's out-of-band cancellation checks."""
import argparse
import os
from pathlib import Path
import shlex
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sanitize", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    output = root / "build" / ("io-cancellation-safety-sanitized" if args.sanitize else "io-cancellation-safety")
    output.parent.mkdir(exist_ok=True)
    sanitize = ["-fsanitize=address,undefined", "-fno-omit-frame-pointer"] if args.sanitize else []
    subprocess.run([*shlex.split(os.environ.get("CXX", "clang++")), "-std=c++17", "-O1", "-pthread",
                    *sanitize, "-Ivendor/jsoncons/include", "tests/io_cancellation_safety.cpp", "-o", str(output)],
                   cwd=root, check=True)
    subprocess.run([str(output)], cwd=root, check=True, timeout=30)


if __name__ == "__main__":
    main()
