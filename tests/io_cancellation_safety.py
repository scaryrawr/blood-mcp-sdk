#!/usr/bin/env python3
"""Test the shipped Blood reader's out-of-band cancellation checks."""
from pathlib import Path
import subprocess


def main():
    root = Path(__file__).resolve().parents[1]
    subprocess.run(["blood", "test", "src/concurrent_stdio_tests.blood"], cwd=root, check=True)


if __name__ == "__main__":
    main()
