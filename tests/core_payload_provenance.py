#!/usr/bin/env python3
"""Compare bundled core payload definitions with a local pinned MCP schema."""

import argparse
import copy
import json
from pathlib import Path
import re


ROOTS = (
    "ListToolsResult", "CallToolResult", "GetPromptResult", "CompleteResult", "Tool",
    "ListResourcesResult", "ListResourceTemplatesResult", "ListPromptsResult", "ReadResourceResult",
)
CACHEABLE = {"ListToolsResult", "ListResourcesResult", "ListResourceTemplatesResult", "ListPromptsResult", "ReadResourceResult"}


def without_annotations(value):
    if isinstance(value, dict):
        # A property named description is a schema, not descriptive prose.
        return {key: without_annotations(item) for key, item in value.items()
                if key not in {"examples", "default"}
                and not (key == "description" and isinstance(item, str))}
    if isinstance(value, list):
        return [without_annotations(item) for item in value]
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schema", type=Path, required=True)
    parser.add_argument("--source", type=Path,
                        default=Path(__file__).resolve().parents[1] / "src/core_payload_schemas.blood")
    args = parser.parse_args()
    source = json.loads(args.schema.read_text())["$defs"]
    literal = re.search(r'priv const CORE_PAYLOAD_SCHEMAS: str = r###"(.*?)"###',
                        args.source.read_text(), re.S)
    if literal is None:
        raise SystemExit("Bundled core payload schema literal not found")
    actual = json.loads(literal.group(1))
    expected = {}

    def add(name):
        if name in expected:
            return
        definition = without_annotations(copy.deepcopy(source[name]))
        expected[name] = definition
        if name in ROOTS and name != "Tool":
            # Common envelope checks retain the absent legacy discriminator rule.
            for key in ("_meta", "resultType"):
                definition["properties"].pop(key, None)
            definition["required"] = [key for key in definition["required"]
                                      if key not in {"_meta", "resultType"}]
        if name in CACHEABLE:
            definition["properties"]["ttlMs"]["type"] = "number"
        if name == "CompleteResult":
            definition["properties"]["completion"]["properties"]["total"]["type"] = "number"
        if name in {"Resource", "ResourceLink"}:
            definition["properties"]["size"]["type"] = "number"

        def references(value):
            if isinstance(value, dict):
                if "$ref" in value:
                    reference = value["$ref"]
                    if not reference.startswith("#/$defs/"):
                        raise SystemExit(f"Nonlocal schema reference: {reference}")
                    add(reference.removeprefix("#/$defs/"))
                for item in value.values():
                    references(item)
            elif isinstance(value, list):
                for item in value:
                    references(item)

        references(definition)

    for root in ROOTS:
        add(root)
    differences = sorted(name for name in actual.keys() | expected.keys()
                         if actual.get(name) != expected.get(name))
    if differences:
        raise SystemExit("Payload schema mismatch: " + ", ".join(differences))
    print(f"Payload schema provenance passed: {len(actual)} transitive definitions; "
          "documented common-envelope separation and TypeScript numeric corrections only")


if __name__ == "__main__":
    main()
