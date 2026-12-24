#!/usr/bin/env python3
"""Check the reviewed boundary inventory against four local pinned schemas.

This detects inventory drift and missing evidence files, not behavioral conformance.
Schemas are supplied explicitly; this script never downloads or resolves references.
"""
import argparse
import json
from pathlib import Path


def methods(value):
    if isinstance(value, dict):
        method = value.get("properties", {}).get("method", {}).get("const")
        if isinstance(method, str):
            yield method
        for item in value.values():
            yield from methods(item)
    elif isinstance(value, list):
        for item in value:
            yield from methods(item)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("schema", "events-schema", "skills-schema", "tasks-schema"):
        parser.add_argument("--" + name, type=Path, required=True)
    root = Path(__file__).resolve().parents[1]
    args = parser.parse_args()
    pinned = set()
    counts = []
    for path in (args.schema, args.events_schema, args.skills_schema, args.tasks_schema):
        found = set(methods(json.loads(path.read_text())))
        assert found, f"No pinned methods: {path}"
        counts.append(len(found))
        pinned.update(found)
    inventory = json.loads((root / "docs/protocol-boundaries.json").read_text())
    reviewed = set()
    deferred = set()
    for entry in inventory:
        assert entry["status"] in {"implemented", "mrtr", "deferred-http"}, entry
        names = set(entry["methods"])
        assert names and not names & reviewed, f"Repeated inventory entries: {names & reviewed}"
        reviewed.update(names)
        if entry["status"] == "deferred-http":
            deferred.update(names)
        else:
            assert entry["ingress"] and entry["egress"] and entry["evidence"], entry
            for path in entry["ingress"] + entry["egress"] + entry["evidence"]:
                assert (root / path).is_file(), f"Missing inventory evidence: {path}"
    assert pinned == reviewed, f"Unreviewed: {sorted(pinned - reviewed)}; unpinned: {sorted(reviewed - pinned)}"
    assert deferred == {"events/subscribe", "events/unsubscribe"}, deferred
    print(f"Protocol inventory passed: core/events/skills/tasks={counts}; "
          f"{len(pinned)} unique methods/notifications, {len(pinned)-len(deferred)} non-HTTP/MRTR, "
          f"{len(deferred)} explicitly deferred HTTP methods; all review evidence files present")


if __name__ == "__main__":
    main()
