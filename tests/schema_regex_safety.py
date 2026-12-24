#!/usr/bin/env python3
"""Independent bounds/error-recovery checks for the exact schema C ABI; supports sanitized drivers."""
import argparse
import json
from pathlib import Path
import subprocess
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--driver", type=Path, default=Path("build/schema-driver"))
    args = parser.parse_args()
    hostile = "a" * 500 + "!"
    pattern = {"pattern": "^(a+)+$"}
    properties = {"patternProperties": {"^(a+)+$": {"type": "integer"}}, "additionalProperties": False}
    deep = {"pattern": "(?:" * 10000 + "a" + ")" * 10000}
    cases = [
        ({"schema": pattern, "instance": None, "mode": 0}, 0),
        ({"schema": pattern, "instance": hostile}, 2),
        ({"schema": pattern, "instance": "aaa"}, 0),
        ({"schema": properties, "instance": {hostile: 1}}, 2),
        ({"schema": deep, "instance": None, "mode": 0}, 2),
        ({"schema": {"pattern": "["}, "instance": None, "mode": 0}, 2),
        ({"schema": {"pattern": "^(a+)\\1$"}, "instance": "aaa"}, 1),
        ({"schema": {"pattern": "^(a+)\\1$"}, "instance": "aaaa"}, 0),
        ({"schema": {"pattern": "^.$"}, "instance": "😀"}, 0),
        ({"schema": {"pattern": "^a.b$"}, "instance": "a\x00b"}, 0),
    ]
    started = time.monotonic()
    process = subprocess.run([str(args.driver.resolve())],
        input="".join(json.dumps(case) + "\n" for case, _ in cases),
        text=True, capture_output=True, timeout=15)
    assert process.returncode == 0, (process.returncode, process.stderr)
    assert not process.stderr, process.stderr
    results = [json.loads(line) for line in process.stdout.splitlines()]
    assert len(results) == len(cases), (len(results), len(cases))
    for (case, expected), result in zip(cases, results):
        assert result["status"] == expected, (case, expected, result)
    for index in (1, 3, 4):
        assert "budget" in results[index]["error"], results[index]
    print(f"Regexp safety passed: {len(cases)} compile/match/budget/recovery checks in {time.monotonic() - started:.2f}s")


if __name__ == "__main__":
    main()
