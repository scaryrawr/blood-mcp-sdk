#!/usr/bin/env python3
"""Exercise native-reader + Blood-runner live-ID cleanup with a compiled server."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

from full_interop import Peer, PREFIX


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", type=Path, default=Path("build/full"))
    args = parser.parse_args()
    cases = [None, '{"requestId":ID,"reason":false}', '{"requestId":ID,"reason":null}',
             '{"requestId":ID,"_meta":{"bad key":true}}', '{"requestId":ID,"requestId":ID}',
             '{"requestId":ID,"future":' + '[' * 64 + 'null' + ']' * 64 + '}',
             '{"requestId":ID,"future":[' + ','.join(['null'] * 32766) + ']}']
    with tempfile.TemporaryDirectory(prefix="mcp-lifecycle-", dir="/tmp/opencode" if Path("/tmp/opencode").is_dir() else None) as temp:
        for index, cancellation in enumerate(cases):
            peer = Peer(args.server, Path(temp) / f"tasks-{index}.json", {})
            try:
                listen = peer.send("subscriptions/listen", {"notifications": {"toolsListChanged": True}})
                peer.notification("notifications/subscriptions/acknowledged", listen)
                if cancellation is not None:
                    raw = '{"jsonrpc":"2.0","method":"notifications/cancelled","params":' + cancellation.replace("ID", str(listen)) + '}\n'
                    peer.process.stdin.write(raw.encode())
                # Ensure the serialized Blood runner has processed cancellation.
                assert peer.call("tools/call", {"name": "echo", "arguments": {"text": "barrier"}})["result"]["content"][0]["text"] == "barrier"
                peer.write({"jsonrpc": "2.0", "id": listen, "method": "tools/call", "params": {
                    "name": "echo", "arguments": {"text": "duplicate must not run"},
                    "_meta": {PREFIX + "protocolVersion": "2026-07-28", PREFIX + "clientCapabilities": {}}}})
                peer.process.stdin.close()
                code = peer.process.wait(timeout=10)
                output = peer.process.stdout.read()
                assert code != 0, f"Case {index}: live ID reused after malformed cancellation: {output!r}"
                assert not output, f"Case {index}: duplicate request emitted output: {output!r}"
            finally:
                peer.kill()
        # A genuinely valid cancellation must release the ID, not merely reject all reuse.
        peer = Peer(args.server, Path(temp) / "valid.json", {})
        try:
            listen = peer.send("subscriptions/listen", {"notifications": {"toolsListChanged": True}})
            peer.notification("notifications/subscriptions/acknowledged", listen)
            peer.cancel(listen)
            peer.call("tools/call", {"name": "echo", "arguments": {"text": "barrier"}})
            peer.write({"jsonrpc": "2.0", "id": listen, "method": "tools/call", "params": {
                "name": "echo", "arguments": {"text": "valid reuse"},
                "_meta": {PREFIX + "protocolVersion": "2026-07-28", PREFIX + "clientCapabilities": {}}}})
            assert peer.response(listen)["result"]["content"][0]["text"] == "valid reuse"
            peer.close()
        finally:
            peer.kill()
        request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "echo", "arguments": {"text": "redirected input"}, "_meta": {
                PREFIX + "protocolVersion": "2026-07-28", PREFIX + "clientCapabilities": {}}}}
        regular_input = Path(temp) / "input.jsonl"
        regular_input.write_text(json.dumps(request) + "\n")
        for source in (Path("/dev/null"), regular_input):
            with source.open("rb") as stream:
                result = subprocess.run([str(args.server.resolve())], stdin=stream, capture_output=True,
                    env={**os.environ, "MCP_DEMO_TASKS": str(Path(temp) / "redirected-tasks.json")}, timeout=10)
            assert result.returncode == 0, (source, result.returncode, result.stderr)
            assert not result.stderr, (source, result.stderr)
            if source == regular_input:
                response = json.loads(result.stdout)
                assert response["id"] == 1 and response["result"]["content"][0]["text"] == "redirected input", response
            else:
                assert not result.stdout, result.stdout
    print(f"Concurrent stdio lifecycle passed: {len(cases)} retained live-ID rejection cases, valid cancellation/reuse, and redirected stdin")


if __name__ == "__main__":
    main()
