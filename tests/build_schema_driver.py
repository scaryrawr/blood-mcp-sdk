#!/usr/bin/env python3
"""Build the Blood conformance adapter using the SDK's shipped schema validator."""
import argparse
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dev", action="store_true", help="Build with Blood development checks")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    output = root / "build"
    output.mkdir(exist_ok=True)
    flags = ["--dev"] if args.dev else []
    subprocess.run(["blood", "build", "mcp.test_driver.main", *flags, "-o", str(output / "schema-driver")],
                   cwd=root, check=True)
    print("Built build/schema-driver (pure Blood JSON Schema and ECMAScript regexp validator)")


if __name__ == "__main__":
    main()
