#!/usr/bin/env python3
"""Independent TCP checks for the JSON-response HTTP server example (no downloads)."""
import argparse
import base64
import http.client
import json
from pathlib import Path
import socket
import subprocess
import time

VERSION = "2026-07-28"
PREFIX = "io.modelcontextprotocol/"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", type=Path, default=Path("build/http-echo"))
    args = parser.parse_args()
    with socket.socket() as reserve:
        reserve.bind(("127.0.0.1", 0))
        port = reserve.getsockname()[1]
    process = subprocess.Popen([str(args.server.resolve()), str(port)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    count = 0
    checks = 0

    def request(method, params=None, *, version=VERSION):
        nonlocal count
        count += 1
        body = {"jsonrpc": "2.0", "id": count, "method": method, "params": {
            **(params or {}), "_meta": {PREFIX + "protocolVersion": version, PREFIX + "clientCapabilities": {}}}}
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                   "MCP-Protocol-Version": version, "Mcp-Method": method}
        if method in {"tools/call", "prompts/get", "resources/read"}:
            headers["Mcp-Name"] = (params or {}).get("uri" if method == "resources/read" else "name", "")
        return body, headers

    def send(body, headers, method="POST", path="/mcp", chunked=False):
        nonlocal checks
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        wire = json.dumps(body, ensure_ascii=False).encode() if not isinstance(body, bytes) else body
        try:
            chunks = (wire[i:i + 7] for i in range(0, len(wire), 7)) if chunked else wire
            connection.request(method, path, body=chunks, headers=headers, encode_chunked=chunked)
            response = connection.getresponse()
            payload = response.read()
            received_headers = dict((k.lower(), v) for k, v in response.getheaders())
            assert "mcp-session-id" not in received_headers and "set-cookie" not in received_headers
            checks += 1
            return response.status, received_headers, json.loads(payload) if payload else None
        finally:
            connection.close()

    try:
        end = time.monotonic() + 10
        while True:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=.2):
                    break
            except OSError:
                assert process.poll() is None, process.stderr.read().decode()
                if time.monotonic() >= end:
                    raise AssertionError("HTTP server did not start")
                time.sleep(.02)
        body, headers = request("server/discover")
        status, _, reply = send(body, {**headers, "X-Client-Label": "caf\u00e9"})
        assert status == 200 and reply["result"]["supportedVersions"] == [VERSION]
        assert send(body, {**headers, "Origin": "caf\u00e9"})[0] == 403
        body, headers = request("server/discover")
        status, response_headers, reply = send(body, headers)
        assert status == 200 and response_headers["content-type"] == "application/json"
        assert reply["id"] == body["id"] and reply["result"]["supportedVersions"] == [VERSION]
        assert not reply["result"]["capabilities"]["tools"].get("listChanged", False)
        for method, params, field in [("tools/list", {}, "tools"), ("resources/list", {}, "resources"),
                                      ("prompts/list", {}, "prompts"), ("resources/read", {"uri": "memory://hello"}, "contents"),
                                      ("prompts/get", {"name": "greet", "arguments": {"name": "HTTP"}}, "messages")]:
            body, headers = request(method, params)
            status, _, reply = send(body, headers)
            assert status == 200 and field in reply["result"], reply
        body, headers = request("tools/call", {"name": "echo", "arguments": {"text": "hello 世界"}})
        headers["Mcp-Name"] = "=?base64?" + base64.b64encode(b"echo").decode() + "?="
        status, _, reply = send(body, headers, chunked=True)
        assert status == 200 and reply["result"]["content"][0]["text"] == "hello 世界"
        headers["Mcp-Name"] = "different"
        status, _, reply = send(body, headers)
        assert status == 400 and reply["error"]["code"] == -32020 and reply["id"] == body["id"]
        status, _, reply = send(body, {**headers, "Mcp-Name": "\u00ff"})
        assert status == 400 and reply is not None and reply["error"]["code"] == -32020 and reply["id"] == body["id"]
        body, headers = request("server/discover")
        for name in ("MCP-Protocol-Version", "Mcp-Method"):
            changed = {k: v for k, v in headers.items() if k != name}
            status, _, reply = send(body, changed)
            assert status == 400 and reply["error"]["code"] == -32020
        assert send(body, {**headers, "Origin": "https://evil.example"})[0] == 403
        assert send(body, {**headers, "Accept": "application/json"})[0] == 406
        assert send(body, {**headers, "Content-Type": "text/plain"})[0] == 415
        for verb in ("GET", "DELETE"):
            status, received_headers, _ = send(b"", {}, method=verb)
            assert status == 405 and received_headers["allow"] == "POST"
        assert send(body, headers, path="/wrong-path")[0] == 404
        for wire in (b"[]", b"{bad", b'{"jsonrpc":"2.0","id":1,"result":{}}'):
            assert send(wire, headers)[0] == 400
        status, _, reply = send(b'{"jsonrpc":"2.0","id":1,"method":"server/discover","params":{"label":"\xff"}}', headers)
        assert status == 400 and reply is not None and reply["error"]["code"] == -32700 and "id" not in reply
        body, headers = request("server/discover", version="1900-01-01")
        status, _, reply = send(body, headers)
        assert status == 400 and reply["error"]["code"] == -32022
        for method in ("subscriptions/listen", "events/stream"):
            body, headers = request(method, {"notifications": {}, "name": "changed"}, version="1900-01-01")
            status, _, reply = send(body, headers)
            assert status == 400 and reply["error"]["code"] == -32022 and reply["error"]["data"]["supported"] == [VERSION]
        body, headers = request("not/a/method")
        status, _, reply = send(body, headers)
        assert status == 404 and reply["error"]["code"] == -32601
        body, headers = request("subscriptions/listen", {"notifications": {"toolsListChanged": True}})
        assert send(body, headers)[0] == 404
        body, headers = request("server/discover")
        status, _, reply = send({"jsonrpc": "2.0", "method": "notifications/example"}, headers)
        assert status == 202 and reply is None
        assert send({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 1}}, headers)[0] == 400
        # A refused Origin must get a final response before any body/100-continue.
        with socket.create_connection(("127.0.0.1", port), timeout=5) as connection:
            connection.sendall(b"POST /mcp HTTP/1.1\r\nHost: localhost\r\nOrigin: https://evil.example\r\nContent-Type: application/json\r\nAccept: application/json, text/event-stream\r\nContent-Length: 100\r\nExpect: 100-continue\r\n\r\n")
            assert connection.recv(4096).startswith(b"HTTP/1.1 403"), "Origin not rejected at the head gate"
            checks += 1
        assert process.poll() is None
        print(f"HTTP JSON interop passed: {checks} real TCP checks including chunked UTF-8, mirrored headers, origin-before-body and no sessions")
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


if __name__ == "__main__":
    main()
