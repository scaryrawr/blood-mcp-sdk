#!/usr/bin/env python3
"""Run pinned upstream reference and regexp conformance through the shipped Blood validator.

Build the adapter with:
python3 tests/build_schema_driver.py

Pass the official JSON-Schema-Test-Suite checkout explicitly; no files are downloaded.
Only offline cases for the target dialect are selected; external-resource fixtures and
cases for other dialects are counted and reported explicitly, never treated as passes.
"""
import argparse
import json
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--driver", type=Path, default=Path("build/schema-driver"))
    parser.add_argument("--suite", type=Path, required=True)
    parser.add_argument("--all-keywords", action="store_true", help="Run every top-level keyword file")
    parser.add_argument("--dialect", type=int, choices=(7, 2019, 2020), default=2020)
    args = parser.parse_args()
    draft = {7: "draft7", 2019: "draft2019-09", 2020: "draft2020-12"}[args.dialect]
    folders = [args.suite / f"validation/tests/{draft}", args.suite / f"tests/{draft}", args.suite / "validation/tests"]
    folder = next((p for p in folders if p.is_dir()), None)
    if folder is None:
        raise SystemExit(f"Could not find {draft} validation tests")
    names = ("anchor", "ref", "dynamicRef", "defs", "id", "pattern", "patternProperties",
             "optional/ecmascript-regex", "optional/non-bmp-regex")
    if args.all_keywords:
        names = tuple(sorted(path.stem for path in folder.glob("*.json"))) + (
            "optional/ecmascript-regex", "optional/non-bmp-regex")
    cases = []
    external_groups = 0
    other_dialect_groups = 0
    format_assertion_groups = 0
    counts = {}

    def compatible(expression):
        # The unified suite expresses a union of exact versions and ordered min/max ranges.
        target = args.dialect
        minimum = None
        for token in expression.split(","):
            if token.startswith("<="):
                if (minimum is None or target >= minimum) and target <= int(token[2:]):
                    return True
                minimum = None
            elif token.startswith("="):
                if target == int(token[1:]):
                    return True
            else:
                minimum = int(token)
        return minimum is not None and target >= minimum

    for name in names:
        path = folder / f"{name}.json"
        if not path.exists():
            continue
        document = json.loads(path.read_text())
        groups = document["tests"] if isinstance(document, dict) else document
        for group in groups:
            if "compatibility" in group and not compatible(group["compatibility"]):
                other_dialect_groups += 1
                continue
            if "format-assertion" in group.get("tags", []):
                format_assertion_groups += 1
                continue
            if group.get("externalSchemas"):
                external_groups += 1
                continue
            for test in group["tests"]:
                schema = group["schema"]
                if isinstance(schema, dict) and args.dialect != 2020 and "$schema" not in schema:
                    uri = {7: "http://json-schema.org/draft-07/schema#",
                           2019: "https://json-schema.org/draft/2019-09/schema"}[args.dialect]
                    schema = {"$schema": uri, **schema}
                cases.append((f"{name}: {group['description']} / {test['description']}",
                              {"schema": schema, "instance": test["data"]}, test["valid"]))
                counts[name] = counts.get(name, 0) + 1
    if not cases:
        raise SystemExit("No conformance cases selected")
    result = subprocess.run([str(args.driver.resolve())],
        input="".join(json.dumps(case, ensure_ascii=False) + "\n" for _, case, _ in cases),
        text=True, capture_output=True, timeout=120)
    if result.returncode:
        raise AssertionError(f"Schema adapter crashed: {result.returncode}\n{result.stderr}")
    outputs = result.stdout.splitlines()
    assert len(outputs) == len(cases), (len(outputs), len(cases), result.stderr)
    failures = []
    for (name, _, valid), raw in zip(cases, outputs):
        output = json.loads(raw)
        if output.get("status") != (0 if valid else 1):
            failures.append(f"{name}: expected {valid}, got {output}")
    if failures:
        raise AssertionError(f"{len(failures)}/{len(cases)} conformance failures:\n" + "\n".join(failures))
    print(f"JSON Schema {draft} conformance passed: {len(cases)} upstream offline cases; "
          f"{external_groups} external-retriever fixture groups, {other_dialect_groups} other-dialect groups, "
          f"and {format_assertion_groups} opt-in format-assertion groups excluded")
    print("Cases by file: " + ", ".join(f"{name}={count}" for name, count in counts.items()))


if __name__ == "__main__":
    main()
