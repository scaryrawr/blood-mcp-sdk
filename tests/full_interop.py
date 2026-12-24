#!/usr/bin/env python3
"""Independent stdio tests: skills, event replay/push, durable tasks, MRTR and live cancellation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import select
import subprocess
import tempfile
import time

PREFIX = "io.modelcontextprotocol/"


class Peer:
    def __init__(self, server, state, schemas):
        self.process = subprocess.Popen([str(server.resolve())], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, bufsize=0,
                                        env={**os.environ, "MCP_DEMO_TASKS": str(state)})
        self.buffer = bytearray()
        self.next_id = 0
        self.notes = []
        self.schemas = schemas

    def validate(self, extension, name, value):
        if extension not in self.schemas:
            return
        from jsonschema import Draft202012Validator
        from referencing import Registry
        from referencing.exceptions import NoSuchResource

        def refuse(uri):
            raise NoSuchResource(ref=uri)

        Draft202012Validator({**self.schemas[extension], "$ref": f"#/$defs/{name}"},
                             registry=Registry(retrieve=refuse)).validate(value)

    def send(self, method, params=None, *, capabilities=True, progress=None, elicitation=None, log_level=None):
        self.next_id += 1
        meta = {PREFIX + "protocolVersion": "2026-07-28", PREFIX + "clientInfo": {"name": "independent-test", "version": "1"},
                PREFIX + "clientCapabilities": ({"extensions": {PREFIX + x: {} for x in ("events", "skills", "tasks")},
                                                 "elicitation": {"form": {}} if elicitation is None else elicitation} if capabilities else {})}
        if progress is not None:
            meta["progressToken"] = progress
        if log_level is not None:
            meta[PREFIX + "logLevel"] = log_level
        self.write({"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": {**(params or {}), "_meta": meta}})
        return self.next_id

    def write(self, message):
        self.process.stdin.write(json.dumps(message, ensure_ascii=False).encode() + b"\n")

    def read(self, timeout=10):
        end = time.monotonic() + timeout
        while b"\n" not in self.buffer:
            remaining = end - time.monotonic()
            if remaining <= 0 or not select.select([self.process.stdout], [], [], max(remaining, 0))[0]:
                raise AssertionError("Timeout waiting for server message")
            part = self.process.stdout.read(4096)
            if not part:
                raise AssertionError(f"Premature exit: {self.process.stderr.read()!r}")
            self.buffer.extend(part)
        line, _, rest = self.buffer.partition(b"\n")
        self.buffer[:] = rest
        return json.loads(line)

    def response(self, request_id):
        while True:
            message = self.read()
            if "method" in message:
                self.notes.append(message)
                continue
            assert message["id"] == request_id, message
            return message

    def call(self, method, params=None, **kwargs):
        return self.response(self.send(method, params, **kwargs))

    def notification(self, method, subscription=None):
        end = time.monotonic() + 10
        while True:
            for i, note in enumerate(self.notes):
                if note["method"] == method and (subscription is None or note["params"]["_meta"][PREFIX + "subscriptionId"] == subscription):
                    return self.notes.pop(i)
            assert time.monotonic() < end, f"Notification not received: {method}"
            message = self.read(end - time.monotonic())
            assert "method" in message, message
            self.notes.append(message)

    def cancel(self, request_id):
        self.write({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": request_id}})

    def close(self):
        self.process.stdin.close()
        assert self.process.wait(timeout=10) == 0
        assert not self.process.stderr.read()

    def kill(self):
        if self.process.poll() is None:
            self.process.kill()
            self.process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", type=Path, default=Path("build/full"))
    for extension in ("events", "skills", "tasks"):
        parser.add_argument(f"--{extension}-schema", type=Path)
    args = parser.parse_args()
    schemas = {extension: json.loads(getattr(args, extension + "_schema").read_text())
               for extension in ("events", "skills", "tasks") if getattr(args, extension + "_schema")}
    with tempfile.TemporaryDirectory(prefix="blood-mcp-", dir="/tmp/opencode" if Path("/tmp/opencode").is_dir() else None) as temp:
        state = Path(temp) / "tasks.json"
        peer = Peer(args.server, state, schemas)
        try:
            discover = peer.call("server/discover")["result"]
            assert discover["capabilities"]["logging"] == {}
            tools = peer.call("tools/list")["result"]["tools"]
            echo = next(tool for tool in tools if tool["name"] == "echo")
            assert echo["annotations"] == {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False}
            echoed = peer.call("tools/call", {"name": "echo", "arguments": {"text": "no logging"}})
            assert echoed["result"]["content"][0]["annotations"] == {"audience": ["user", "assistant"], "priority": 1}
            assert not any(note["method"] == "notifications/message" for note in peer.notes)
            peer.call("tools/call", {"name": "echo", "arguments": {"text": "filtered logging"}}, log_level="warning")
            assert not any(note["method"] == "notifications/message" for note in peer.notes)
            peer.call("tools/call", {"name": "echo", "arguments": {"text": "opted logging"}}, log_level="info")
            logged = peer.notification("notifications/message")
            assert logged["params"] == {"level": "info", "data": "echo request", "logger": "demo"}
            peer.call("tools/call", {"name": "echo", "arguments": {"text": "not sticky"}})
            assert not any(note["method"] == "notifications/message" for note in peer.notes)
            assert set(discover["capabilities"]["extensions"]) == {PREFIX + x for x in ("events", "skills", "tasks")}
            assert peer.call("events/list", capabilities=False)["error"]["code"] == -32021
            listing = peer.call("events/list")
            peer.validate("events", "ListEventsResultResponse", listing)
            assert listing["result"]["events"][0]["delivery"] == ["poll", "push"]

            skills = peer.call("skills/list")
            peer.validate("skills", "ListSkillsResultResponse", skills)
            entry = skills["result"]["skills"][0]
            skill = peer.call("skills/get", {"uri": entry["uri"]})
            peer.validate("skills", "GetSkillResultResponse", skill)
            assert skill["result"]["skill"] == entry
            read = peer.call("resources/read", {"uri": entry["uri"]})
            peer.validate("skills", "ReadResourceResultResponse", read)
            content = read["result"]["contents"][0]["text"].encode()
            manifest = next(file for file in entry["resources"] if file["uri"] == entry["uri"])
            assert manifest["size"] == len(content)
            assert manifest["digest"] == "sha256:" + hashlib.sha256(content).hexdigest()
            directory = peer.call("resources/directory/read", {"uri": "skill://review"})
            peer.validate("skills", "ReadResourceDirectoryResultResponse", directory)
            assert len(directory["result"]["resources"]) == 2
            assert peer.call("resources/read", {"uri": "skill://review/../secret"})["error"]["code"] == -32602

            initial = peer.call("events/poll", {"name": "demo.changed", "cursor": None})
            peer.validate("events", "PollEventsResultResponse", initial)
            cursor = initial["result"]["cursor"]
            stream_id = peer.send("events/stream", {"name": "demo.changed", "cursor": None})
            active = peer.notification("notifications/events/active", stream_id)
            peer.validate("events", "EventsActiveNotification", active)
            heartbeat = peer.notification("notifications/events/heartbeat", stream_id)
            peer.validate("events", "EventsHeartbeatNotification", heartbeat)
            assert heartbeat["params"]["cursor"] == active["params"]["cursor"]
            peer.call("tools/call", {"name": "emit", "arguments": {"message": "hello"}})
            event = peer.notification("notifications/events/event", stream_id)
            peer.validate("events", "EventNotification", event)
            assert event["params"]["data"] == {"message": "hello"}
            replay = peer.call("events/poll", {"name": "demo.changed", "cursor": cursor})
            peer.validate("events", "PollEventsResultResponse", replay)
            assert replay["result"]["events"][0]["eventId"] == event["params"]["eventId"]
            peer.cancel(stream_id)

            # Delayed ingestion must not make an old occurrence fresh for replay.
            age_start = peer.call("events/poll", {"name": "demo.changed", "cursor": None})["result"]["cursor"]
            peer.call("tools/call", {"name": "emit", "arguments": {"message": "old-delayed", "occurredAt": "2000-01-01T00:00:00Z"}})
            peer.call("tools/call", {"name": "emit", "arguments": {"message": "fresh"}})
            age_replay = peer.call("events/poll", {"name": "demo.changed", "cursor": age_start, "maxAgeMs": 60000.0})
            peer.validate("events", "PollEventsResultResponse", age_replay)
            assert age_replay["result"]["truncated"] is True
            assert [item["data"]["message"] for item in age_replay["result"]["events"]] == ["fresh"]
            age_stream = peer.send("events/stream", {"name": "demo.changed", "cursor": age_start, "maxAgeMs": 60000.0, "heartbeatMs": 1.5})
            age_active = peer.notification("notifications/events/active", age_stream)
            peer.validate("events", "EventsActiveNotification", age_active)
            assert age_active["params"]["truncated"] is True
            age_event = peer.notification("notifications/events/event", age_stream)
            peer.validate("events", "EventNotification", age_event)
            assert age_event["params"]["data"]["message"] == "fresh"
            malformed = peer.call("tools/call", {"name": "emit", "arguments": {"message": "invalid", "occurredAt": "not-a-date"}})
            assert malformed["error"]["code"] == -32602
            after_bad = peer.call("events/poll", {"name": "demo.changed", "cursor": age_replay["result"]["cursor"], "maxAgeMs": 60000})
            assert after_bad["result"]["events"] == []
            assert after_bad["result"]["cursor"] == age_replay["result"]["cursor"]
            assert after_bad["result"]["truncated"] is False
            assert not any(note["method"] == "notifications/events/event" and
                           note["params"]["_meta"][PREFIX + "subscriptionId"] == age_stream for note in peer.notes)
            peer.cancel(age_stream)

            created = peer.call("tools/call", {"name": "deferred"})
            peer.validate("tasks", "CreateTaskResult", created["result"])
            task_id = created["result"]["taskId"]
            assert state.exists(), "Task handle was sent before persistence"
            task_stream = peer.send("subscriptions/listen", {"notifications": {"taskIds": [task_id]}})
            peer.notification("notifications/subscriptions/acknowledged", task_stream)
            update = peer.notification("notifications/tasks", task_stream)
            peer.validate("tasks", "TaskStatusNotification", update)
            assert update["params"]["status"] == "completed"
            task = peer.call("tasks/get", {"taskId": task_id})
            peer.validate("tasks", "GetTaskResult", task["result"])
            assert task["result"]["status"] == "completed"
            assert task["result"]["result"]["content"][0]["text"] == "job complete"
            peer.call("tasks/cancel", {"taskId": task_id})
            assert peer.call("tasks/get", {"taskId": task_id})["result"]["status"] == "completed"
            peer.cancel(task_stream)

            # A creation handle need not inline status-specific details, even for
            # input_required. The detailed task must still be durably available.
            handle = peer.call("tools/call", {"name": "input-task", "arguments": {"handleOnly": True}},
                               elicitation={"url": {}})["result"]
            peer.validate("tasks", "CreateTaskResult", handle)
            assert handle["resultType"] == "task" and handle["status"] == "input_required"
            assert "inputRequests" not in handle
            blocked = peer.call("tasks/get", {"taskId": handle["taskId"]}, elicitation={"url": {}})
            assert blocked["error"]["code"] == -32021
            assert blocked["error"]["data"]["requiredCapabilities"] == {"elicitation": {"form": {}}}
            detail = peer.call("tasks/get", {"taskId": handle["taskId"]})["result"]
            peer.validate("tasks", "GetTaskResult", detail)
            assert detail["status"] == "input_required" and "confirmation" in detail["inputRequests"]
            peer.call("tasks/cancel", {"taskId": handle["taskId"]})

            # Capabilities belong to each listen request. URL-only subscribers must
            # get a scoped terminal error, while a form-capable peer keeps receiving.
            pending_task = peer.call("tools/call", {"name": "input-task"})["result"]
            input_task_id = pending_task["taskId"]
            good_stream = peer.send("subscriptions/listen", {"notifications": {"taskIds": [input_task_id]}})
            peer.notification("notifications/subscriptions/acknowledged", good_stream)
            for _ in range(256):
                bad_stream = peer.send("subscriptions/listen", {"notifications": {"taskIds": [input_task_id]}}, elicitation={"url": {}})
                peer.notification("notifications/subscriptions/acknowledged", bad_stream)
                peer.call("tools/call", {"name": "notify-task", "arguments": {"taskId": input_task_id}})
                rejected = peer.response(bad_stream)
                assert rejected["error"]["code"] == -32021
                assert rejected["error"]["data"]["requiredCapabilities"] == {"elicitation": {"form": {}}}
                assert input_task_id not in json.dumps(rejected)
                assert "inputRequests" not in json.dumps(rejected)
                update = peer.notification("notifications/tasks", good_stream)
                peer.validate("tasks", "TaskStatusNotification", update)
                assert update["params"]["status"] == "input_required"
                assert update["params"]["inputRequests"]["confirmation"]["params"]["mode"] == "form"
            peer.cancel(good_stream)
            # Lifetime request bindings and answers must be persisted privately,
            # not exposed as task wire fields or forgotten when pending inputs clear.
            original_request = pending_task["inputRequests"]["confirmation"]
            answer = {"action": "accept", "content": {"approved": True}}
            assert "error" not in peer.call("tasks/update", {"taskId": input_task_id,
                                                            "inputResponses": {"confirmation": answer}})
            answered = peer.call("tasks/get", {"taskId": input_task_id})["result"]
            assert answered["status"] == "working" and "inputRequests" not in answered
            assert "input_history" not in answered
            record = next(record for record in json.loads(state.read_text())["records"]
                          if record["task"]["taskId"] == input_task_id)
            assert record["input_history"] == {"confirmation": original_request}
            assert record["inputs"] == {"confirmation": answer}
            peer.call("tasks/cancel", {"taskId": input_task_id})
            # Leave a different task pending across a real process restart.
            pending_restart = peer.call("tools/call", {"name": "input-task"})["result"]

            confirmation = peer.call("tools/call", {"name": "confirm"})["result"]
            assert confirmation["resultType"] == "input_required"
            confirmed = peer.call("tools/call", {"name": "confirm", "requestState": confirmation["requestState"],
                                                  "inputResponses": {"confirmation": {"action": "accept", "content": {"approved": True}}}})
            assert confirmed["result"]["content"][0]["text"] == "confirmed"

            wait_id = peer.send("tools/call", {"name": "wait"}, progress="long-call")
            progress = peer.notification("notifications/progress")
            assert progress["params"]["progressToken"] == "long-call"
            # The native reader observes cancellation concurrently with the callback.
            # Invalid frames must not cancel work before Blood ingress can check them.
            for params in ({"requestId": wait_id, "reason": False}, {"requestId": wait_id, "reason": None},
                           {"requestId": wait_id, "_meta": {"bad key": True}}):
                peer.write({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": params})
            peer.process.stdin.write((f'{{"jsonrpc":"2.0","method":"notifications/cancelled","params":{{"requestId":{wait_id},"requestId":{wait_id}}}}}\n').encode())
            while progress["params"]["progress"] < 10:
                progress = peer.notification("notifications/progress")
                assert progress["params"]["progressToken"] == "long-call"
            start = time.monotonic()
            peer.cancel(wait_id)
            assert peer.call("tools/call", {"name": "echo", "arguments": {"text": "after cancel"}})["result"]["content"][0]["text"] == "after cancel"
            assert time.monotonic() - start < 1.5, "Cancellation was not read during the running callback"
            peer.close()
        finally:
            peer.kill()

        # A new process must serve the previously issued durable task ID.
        restored = Peer(args.server, state, schemas)
        try:
            task = restored.call("tasks/get", {"taskId": task_id})
            assert task["result"]["status"] == "completed"
            assert restored.call("tasks/get", {"taskId": input_task_id})["result"]["status"] == "cancelled"
            pending = restored.call("tasks/get", {"taskId": pending_restart["taskId"]})["result"]
            assert pending["inputRequests"] == pending_restart["inputRequests"]
            assert "error" not in restored.call("tasks/update", {"taskId": pending_restart["taskId"],
                                                                "inputResponses": {"confirmation": answer}})
            record = next(record for record in json.loads(state.read_text())["records"]
                          if record["task"]["taskId"] == pending_restart["taskId"])
            assert record["input_history"] == {"confirmation": original_request}
            assert record["inputs"] == {"confirmation": answer}
            restored.close()
        finally:
            restored.kill()
    print("Full interop passed: skills manifests/directories/SHA256, events poll/replay/push/heartbeat/occurrence-age, durable tasks/creation-handles/input-history/update/restart/notifications/subscriber-modes/256-stream-reuse, typed annotations, request-scoped logging, MRTR, live progress/cancellation"
          + (f"; {len(schemas)} published extension schemas enabled" if schemas else ""))


if __name__ == "__main__":
    main()
