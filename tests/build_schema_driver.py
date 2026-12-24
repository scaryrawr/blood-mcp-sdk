#!/usr/bin/env python3
"""Build the conformance adapter, compiling the vendored regexp engine as C11, not C++."""
import os
import argparse
from pathlib import Path
import shlex
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sanitize", action="store_true", help="Enable AddressSanitizer and UndefinedBehaviorSanitizer")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    output = root / "build"
    output.mkdir(exist_ok=True)
    cc = shlex.split(os.environ.get("CC", "clang"))
    cxx = shlex.split(os.environ.get("CXX", "clang++"))
    objects = []
    sanitizer = ["-fsanitize=address,undefined", "-fno-omit-frame-pointer"] if args.sanitize else []
    suffix = "-sanitized" if args.sanitize else ""
    for source in ("libregexp", "libunicode"):
        target = output / f"schema-{source}{suffix}.o"
        subprocess.run([*cc, "-std=c11", "-D_GNU_SOURCE", "-O1", *sanitizer, "-Ivendor/quickjs-regexp", "-c",
                        f"vendor/quickjs-regexp/{source}.c", "-o", str(target)], cwd=root, check=True)
        objects.append(str(target))
    subprocess.run([*cxx, "-std=c++17", "-O1", *sanitizer, "-Ivendor/jsoncons/include", "-Ivendor/quickjs-regexp",
                    "tests/schema_driver.cpp", "native/schema.cpp", "native/ecma_regex.cpp", *objects,
                    "-lcrypto", "-o", str(output / f"schema-driver{suffix}")], cwd=root, check=True)
    print(f"Built build/schema-driver{suffix} (jsoncons + bounded ECMAScript regexp engine)")


if __name__ == "__main__":
    main()
