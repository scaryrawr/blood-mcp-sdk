#!/usr/bin/env python3
"""Exercise the compiled Blood server independently, optionally against the MCP schema.

No Python dependencies are required unless --schema is used (pip install jsonschema).
The schema is local and never auto-downloaded or allowed to resolve remote references.
"""

import argparse
import base64
import json
from pathlib import Path
import select
import subprocess
import time

VERSION = "2026-07-28"
PREFIX = "io.modelcontextprotocol/"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", type=Path, default=Path("build/echo"))
    parser.add_argument("--schema", type=Path)
    args = parser.parse_args()
    validate = lambda _name, _instance: None
    if args.schema:
        from jsonschema import Draft202012Validator
        from referencing import Registry
        from referencing.exceptions import NoSuchResource

        schema = json.loads(args.schema.read_text())

        def no_remote(uri):
            raise NoSuchResource(ref=uri)

        def validate(name, instance):
            target = {**schema, "$ref": f"#/$defs/{name}"}
            Draft202012Validator(target, registry=Registry(retrieve=no_remote)).validate(instance)

    process = subprocess.Popen(
        [str(args.server.resolve())], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, bufsize=0,
    )
    counter = 0
    checks = 0
    output_buffer = bytearray()

    def send(message, fragmented=False):
        wire = json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"
        if fragmented:
            for byte in wire:
                process.stdin.write(bytes([byte]))
        else:
            process.stdin.write(wire)

    def receive():
        # A deadline catches accidental buffering until EOF as well as a hung server.
        end = time.monotonic() + 10
        while b"\n" not in output_buffer:
            remaining = end - time.monotonic()
            if remaining <= 0 or not select.select([process.stdout], [], [], max(0, remaining))[0]:
                raise AssertionError("Timed out waiting for a newline-delimited response")
            chunk = process.stdout.read(4096)
            if not chunk:
                raise AssertionError("Server exited before replying")
            output_buffer.extend(chunk)
        line, _, rest = output_buffer.partition(b"\n")
        output_buffer[:] = rest
        return json.loads(line)

    def call(method, params=None, *, version=VERSION, capabilities=None, request_schema=None, response_schema=None):
        nonlocal counter, checks
        counter += 1
        params = dict(params or {})
        params["_meta"] = {
            PREFIX + "protocolVersion": version,
            PREFIX + "clientCapabilities": capabilities if capabilities is not None else {},
            PREFIX + "clientInfo": {"name": "python-interop", "version": "1"},
        }
        request = {"jsonrpc": "2.0", "id": counter, "method": method, "params": params}
        if request_schema:
            validate(request_schema, request)
        send(request, fragmented=method == "tools/call")
        response = receive()
        assert response["jsonrpc"] == "2.0" and response["id"] == counter, response
        if response_schema:
            validate(response_schema, response)
        checks += 1
        if "result" in response:
            result = response["result"]
            assert result["resultType"] == "complete", result
            assert result["_meta"][PREFIX + "serverInfo"]["name"] == "blood-echo", result
            if method in {"server/discover", "tools/list", "resources/list", "resources/read",
                          "resources/templates/list", "prompts/list"}:
                assert result["ttlMs"] >= 0 and result["cacheScope"] == "private", result
        return response

    try:
        # First call deliberately skips discovery: no hidden handshake is allowed.
        tools = call("tools/list", request_schema="ListToolsRequest", response_schema="ListToolsResultResponse")
        assert tools["result"]["tools"][0]["name"] == "echo"
        discover = call("server/discover", request_schema="DiscoverRequest", response_schema="DiscoverResultResponse")
        assert discover["result"]["supportedVersions"] == [VERSION]
        echo = call("tools/call", {"name": "echo", "arguments": {"text": "hi\n世界"}},
                    request_schema="CallToolRequest", response_schema="CallToolResultResponse")
        assert echo["result"]["content"] == [{"type": "text", "text": "hi\n世界"}]
        failure = call("tools/call", {"name": "echo", "arguments": {}}, response_schema="CallToolResultResponse")
        assert failure["result"]["isError"] is True
        call("resources/list", request_schema="ListResourcesRequest", response_schema="ListResourcesResultResponse")
        call("resources/templates/list", request_schema="ListResourceTemplatesRequest",
             response_schema="ListResourceTemplatesResultResponse")
        resource = call("resources/read", {"uri": "memory://hello"}, request_schema="ReadResourceRequest",
                        response_schema="ReadResourceResultResponse")
        assert resource["result"]["contents"][0]["text"] == "Hello from Blood!"
        binary = call("resources/read", {"uri": "memory://bytes"}, request_schema="ReadResourceRequest",
                      response_schema="ReadResourceResultResponse")
        content = binary["result"]["contents"][0]
        assert "text" not in content and content["mimeType"] == "application/octet-stream"
        assert base64.b64decode(content["blob"], validate=True) == bytes([0, 255, 128, 10])
        call("prompts/list", request_schema="ListPromptsRequest", response_schema="ListPromptsResultResponse")
        prompt = call("prompts/get", {"name": "greet", "arguments": {"name": "Ada"}},
                      request_schema="GetPromptRequest", response_schema="GetPromptResultResponse")
        assert prompt["result"]["messages"][0]["role"] == "user"
        mismatch = call("server/discover", version="1900-01-01", response_schema="UnsupportedProtocolVersionError")
        assert mismatch["error"]["code"] == -32022
        assert mismatch["error"]["data"] == {"supported": [VERSION], "requested": "1900-01-01"}
        missing = call("resources/read", {"uri": "memory://missing"}, response_schema="JSONRPCErrorResponse")
        assert missing["error"]["code"] == -32602
        removed = call("ping", response_schema="JSONRPCErrorResponse")
        assert removed["error"]["code"] == -32601
        send({"jsonrpc": "2.0", "id": "no-meta", "method": "tools/list", "params": {}})
        error = receive()
        validate("JSONRPCErrorResponse", error)
        assert error["id"] == "no-meta" and error["error"]["code"] == -32602
        for capabilities in [
            {"roots": None}, {"sampling": {"tools": False}},
            {"sampling": {"context": []}}, {"elicitation": {"form": None}},
            {"elicitation": {"url": "yes"}}, {"experimental": {"future": 1}},
            {"extensions": []}, {"extensions": {"example.test/future": False}},
            {"extensions": {"unprefixed": {}}},
            {"extensions": {PREFIX + "tasks": {"unexpected": True}}},
        ]:
            error = call("tools/list", capabilities=capabilities, response_schema="JSONRPCErrorResponse")
            assert error["error"]["code"] == -32602 and "result" not in error
        call("tools/list", capabilities={
            "sampling": {"tools": {"future": True}}, "elicitation": {},
            "future": 42, "extensions": {"example.test/future": {"flag": [True, "future", 1]}},
        }, request_schema="ListToolsRequest", response_schema="ListToolsResultResponse")
        send({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 999}})
        # If the server responds to the notification, it will corrupt the following reply.
        call("server/discover", response_schema="DiscoverResultResponse")
        process.stdin.write(b"{\n")
        error = receive()
        validate("JSONRPCErrorResponse", error)
        assert "id" not in error and error["error"]["code"] == -32700
        process.stdin.close()
        assert process.wait(timeout=10) == 0
        assert not output_buffer and not process.stdout.read()
        assert not process.stderr.read()
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        for stream in (process.stdin, process.stdout, process.stderr):
            stream.close()

    # A complete JSON value without its newline must not be executed on EOF.
    truncated = subprocess.run(
        [str(args.server.resolve())], input=b'{"jsonrpc":"2.0","id":1,"method":"server/discover"}',
        capture_output=True, timeout=10,
    )
    assert truncated.returncode != 0 and not truncated.stdout
    print(f"Interop passed: {checks} request/reply checks, notifications, malformed input, and EOF handling"
          + ("; published MCP schema validation enabled" if args.schema else ""))


if __name__ == "__main__":
    main()
