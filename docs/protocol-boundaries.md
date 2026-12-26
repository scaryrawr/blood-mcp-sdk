# Pinned non-HTTP boundary review

Native/sanitizer results below describe the original 2026-12-24 implementation.
The current Blood reader reuses the same cancellation preflight; its direct safety
cases run through `tests/io_cancellation_safety.py` and the existing compiled
lifecycle/interop tests, without a C++ harness or sanitizer flag.

Reviewed against the four commits in [specifications.md](specifications.md), on
2026-12-24. The machine-readable inventory is [protocol-boundaries.json](protocol-boundaries.json).
It links each pinned method/notification group to ingress, egress and regression files.

The snapshots contain **21 core / 12 Events / 7 Skills / 7 Tasks names**, with
overlap: **39 unique names**. Of these, **37 are implemented non-HTTP surfaces or
MRTR input methods**. `events/subscribe` and `events/unsubscribe` are deferred with
HTTP/webhook delivery. Legacy initialize/ping, task list/result and logging/setLevel
are not missing methods in this target.

## Review results

| Surface | Checked ingress and emission |
| --- | --- |
| Discovery | Required cache policy, supported-version array, capabilities and optional instructions; atomic client capability installation |
| Eight core list/call/read/get/completion results | Shared method shapes, content/descriptor metadata and annotations, exact numeric checks, strict media/resource codecs; request-bound tool schemas and retained asynchronous task contracts |
| Subscriptions | Raw filter types before authorization/registration; unambiguous acknowledgment and accepted subset before watch mutation; scoped changes; exact final subscription identity |
| Progress/cancellation | Required IDs/numbers and optional-field types, metadata grammar, duplicates and bounds before host exposure or watch mutation; monotonic progress and any supplied stream identity; silent malformed cancellation |
| Native concurrent cancellation | Independent preflight before marking a running request cancelled; duplicate/escaped duplicate detection before normalizing DOM use, reason/metadata checks and bounded work |
| Logging | Per-request opt-in and inclusive severity snapshots, checked payload/metadata, subscription association and documented unscoped stdio attribution limit |
| Events | Checked descriptors and schema definitions, poll shape/occurrences and requested event name; valid request-associated active frames; controls/occurrences validated before cursor, acknowledgment, deduplication or termination mutation |
| Skills/directory | Required cache policy, complete manifest checks and metadata; directory uses the Resource page validator and requires advertised directoryRead before a backend callback; typed Skill metadata retention |
| Tasks | Detailed/creation separation, exact IDs/durations and status-dependent payload checks, owner isolation, durable input-key bindings, whole-batch input validation and request/task-lifetime output contracts; update/cancel complete results have no further required payload fields |
| sampling/createMessage, elicitation/create, roots/list | Method-specific input request/response checks inside MRTR/task input maps, explicit host callbacks and capability snapshots; never unsolicited server-request execution |

All ordinary requests now have unambiguous bounded parameter trees and checked
protocol metadata before dispatch. Pinned extension parameter shapes are checked
before backend effects: names/URIs/task IDs, cursor/arguments types, required task
input maps, and exact event limits. Unknown extension fields remain data.

Generic extension backends are not exempt from method result validation. Discovery,
directory, Events and Skills checks run independently of typed/raw/Empty caller
decoders and before emission. A backend stream acknowledgment must be an actual
`notifications/events/active` frame for the originating request, not just any
JSON-RPC notification. Final stream results require the exact subscription ID.

## Reproductions and evidence

`src/boundary_review_tests.blood` adds **15 tests**. The first eight all failed
before fixes. Follow-up regressions reproduced unchecked extension parameters,
directoryRead dispatch, Skills cache/metadata, and forged progress stream identity.
Controls exercise valid generic directory/event results, fractional timing, unknown
fields, stream closure, and 256 rejected notifications alongside live progress and
subscriptions. Matched invalid RPC results release only their own pending state;
invalid notifications do not mutate unrelated watches.

The compiled full interop test also failed before the native fix: malformed
cancellation stopped a running callback, so its subsequent progress never arrived.
It now checks continued progress after invalid reason/metadata/duplicate frames,
then prompt cancellation by a valid frame. `tests/io_cancellation_safety.py
--sanitize` additionally checks the exact shipped reader in 33 native cases under
AddressSanitizer and UndefinedBehaviorSanitizer.

An independent pre-publication review found a second cancellation path: the Blood
runner released a live native ID even when the handler rejected the cancellation.
The runner now uses the shared raw cancellation preflight before cleanup.
`tests/native_stdio_lifecycle.py` reproduced the collision before the fix and now
passes seven retained-live-ID cases (including exact-budget overruns) plus valid
cancellation/reuse. The native fast path also enforces the same params-rooted
depth-64 / 32768-node limits as Blood, including exact-edge sanitizer tests.

`tests/protocol_inventory.py` compares all four local schemas with the JSON inventory
and verifies that review evidence files exist. It rejects missing/new/duplicate
inventory entries; it is **not** a behavioral conformance test or a substitute for
the regressions, interop, provenance, engine and safety gates.

## Final verification

Final verification after the fixes:

| Gate | Result |
| --- | --- |
| blood test --all-reaching | 553 passed, 0 failed/refused |
| blood test --release --all-reaching | 553 passed, 0 failed/refused |
| blood check / blood lint | Passed / 0 findings |
| Echo and full example builds | Both passed |
| Core compiled interop with pinned schema | 25 request/reply checks plus notifications/malformed input/EOF passed |
| Full compiled interop with three extension schemas | Passed, including valid/invalid concurrent cancellation, logging and annotations |
| Payload schema provenance | 27 definitions passed |
| Selected offline upstream schema conformance | 270 passed; 21 external-fixture groups and 13 other-dialect groups excluded |
| Sanitized regexp/native cancellation safety | 10 / 33 checks passed |
| Native-reader + Blood-runner lifecycle | 7 retained live-ID rejection cases and valid cancel/reuse passed |
| Four-schema inventory guard | All 39 names assigned; review evidence files present |

## Deliberate limits, not missing protocol engines

- This closes the bounded inventory/source review and its reproduced gaps. It is
  not certification, exhaustive adversarial testing, or a claim that arbitrary
  future extension methods have built-in validators.
- Applications still own authentication, task/skill/event owner isolation across
  peers, consent, log privacy, UI policy, transport delivery and callback lifetimes.
  Self-reported identities, annotations, resource instructions and metadata grant
  no authority. Unknown methods/notifications stay explicit host-managed data.
- Generic event backend emission checks shape and event name, not a payload schema
  the dispatcher was never given. Use the checked Journal for source schema
  enforcement; clients independently validate against request-bound descriptors.
  The raw Client.request API remains a low-level encoding API, not a universal
  outgoing method-schema validator; the server still preflights known wire fields.
- Existing bounded profiles remain: depth 64 / 32768 nodes for protocol payload
  trees, 1 MiB native schema instances and metadata, finite f64 progress numbers,
  exact bounded Milliseconds, integer task/replay durations, unsigned Skills sizes
  and conservative literal Skill URIs. Configured large resource bodies retain
  the separate pure validator. The concurrent cancellation envelope preflight is
  additionally bounded at 68 container levels / 32772 nodes, while cancellation
  params use the same depth-64 / 32768-node budget as Blood; transport limits apply.
- Typed DTOs retain their represented fields; raw JSON remains the route for other
  future fields. Protocol validators check raw values before lossy optional decoding
  or callback exposure. Direct infallible DTO encoding is not the checked emitter.
- Streamable HTTP, HTTP authorization and webhook delivery remain deferred.
