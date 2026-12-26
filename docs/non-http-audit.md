# Non-HTTP protocol surface audit

The native-engine and sanitizer results below are historical evidence from
2026-12-24. The SDK now uses Blood 0.0.23 with pure Blood schema/regex validation,
stdlib SHA-256, and a Blood concurrent reader; see the current [verification commands](../README.md#verification).

Audit date: 2026-12-24. Sources are the exact core/events/skills/tasks snapshots in
[`specifications.md`](specifications.md), including extension prose, not just the
JSON Schema test suite. This is a source review and targeted regression inventory,
**not** a claim of full protocol conformance or exhaustive adversarial testing.

## Method inventory

Recursively inspecting `properties.method.const` (including definitions under
`allOf`) gives 21 core names, 12 events names, 7 skills names, and 7 tasks names.
Extension schemas repeat some core names; these counts are not additive.

| Surface | Pinned methods | Implementation / status |
| --- | --- | --- |
| Discovery | `server/discover` | `src/server.blood`; per-request metadata/version checks and feature-derived capability advertisement |
| Tools | `tools/list`, `tools/call` | Checked catalog and immutable request/task-lifetime client output schemas, server input/output-schema checks, shared receipt/emission checks and structured JSON/null presence |
| Resources | `resources/list`, `resources/templates/list`, `resources/read` | Full-catalog/list checks, typed bytes and pure read-result/cache validation, including retained-method asynchronous task results and configured large replies |
| Prompts | `prompts/list`, `prompts/get` | List descriptor/argument/cache checks; get validates roles/content/media/metadata, including retained-method asynchronous task results |
| Completion | `completion/complete` | Typed reference/argument; result shape, optional field types and 100-value bound checked independently of decoder |
| Subscriptions | `subscriptions/listen`, `notifications/subscriptions/acknowledged` | `src/subscriptions.blood`, `src/notifications.blood`; acknowledgment-first filtered routing, authorization hook, cancellation/closure |
| Core change notifications | `notifications/tools/list_changed`, `notifications/prompts/list_changed`, `notifications/resources/list_changed`, `notifications/resources/updated` | Server publication and client accepted-filter checks |
| Core utilities | `notifications/progress`, `notifications/cancelled` | Progress opt-in/monotonic checks, request/stream cancellation; application owns cooperative work cancellation |
| Logging | `notifications/message` | Typed levels/message DTOs, explicit feature advertisement, per-request opt-in/threshold snapshots, checked emission and receipt; no legacy setter RPC |
| Client input requests | `elicitation/create`, `sampling/createMessage`, `roots/list` | `src/inputs.blood`, `src/client.blood`; data inside MRTR/task input maps, explicit host callbacks, method-specific response validation; no unsolicited server request execution |
| Events discovery/poll | `events/list`, `events/poll` | `src/events.blood`; descriptors, schema checks, bounded journal, filtering, cursor/replay/age/retention handling |
| Events push | `events/stream`, `notifications/events/active`, `notifications/events/event`, `notifications/events/heartbeat`, `notifications/events/error`, `notifications/events/terminated` | Streams/pump plus descriptor-bound notification router; pre-mutation shape/payload validation, replay, heartbeats, cancellation and termination |
| Event type changes | `notifications/events/list_changed` | Negotiated `subscriptions/listen` filter and publication |
| Events webhook | `events/subscribe`, `events/unsubscribe` | Deferred with HTTP; never advertised by the journal's event descriptors |
| Skills | `skills/list`, `skills/get`, `resources/directory/read` (also core `resources/read`) | `src/skills.blood`; catalog, manifests, frontmatter, files/directories, origin-bound verification |
| Tasks | `tasks/get`, `tasks/update`, `tasks/cancel`, `notifications/tasks` | `src/tasks.blood`, subscription/router integration; owner checks, lifecycle, input updates, durable transactions, TTL, status notifications |

Legacy `initialize`, `ping`, `tasks/list`, and `tasks/result` are not in the pinned
modern method surface and are not missing implementations for this target.

## Capabilities and validation boundaries

| Boundary | What is enforced | Remaining caveat |
| --- | --- | --- |
| Core feature advertisement/dispatch | Features control dispatch, including explicit logging; descriptor/content/event/completion and annotation data have typed retention | Experimental capabilities remain available through raw declarations; hints never establish trust |
| Extension negotiation | Core declarations/settings checked before storage/emission and receipt; client requires checked discovery and explicit opt-in; Tasks settings closed empty, Events/Skills flags typed, extension identifiers checked | Unknown extension settings remain opaque; declarations cannot prove a host implements an advertised handler |
| Elicitation | Form/URL sub-capabilities enforced at server emission, receipt against immutable originating-request capabilities, and before retry callbacks against current capabilities; empty legacy object is form-only | Host fulfillment and consent remain application-owned |
| Sampling/roots | Top-level capabilities and supported shapes checked; tools/toolChoice presence requires object-valued sampling.tools at emission, request-bound receipt, and retry, including task fan-out | Deprecated sampling context preferences remain host-policy SHOULD/MAY choices |
| Core MRTR request maps | **Fixed in this audit:** all request shapes, duplicate IDs and count bounds checked before emission, client exposure, or any retry callback | Core permits empty maps and state-only continuations; task-required input maps intentionally remain nonempty |
| Task snapshots/notifications/get | `tasks.validate` protects completed object results, pending input request shapes and safe duration bounds; malformed publication is atomic. `tasks.decode_detailed` checks raw `tasks/get` backend data and receipt independently of the caller's result type | General result-envelope metadata validation remains separate |
| Task creation | Separate `validate_creation` / `decode_creation` allow base-only handles in every status, retain base-field and supplied-detail checks, and preserve method/extension restrictions and server capability guards | The shared `Task` struct is a superset: callers must not mistake a creation handle for detailed state |
| Task input-key lifetime | Durable, bounded key-to-request history; answered/retired keys cannot be reused; pending bindings cannot change; full-batch validation before mutation | Legacy records without history cannot establish lifetime invariants and are rejected rather than silently migrated |
| Events ingress/replay | Journal append/restoration and client descriptor-bound stream/poll receipt validate payload schemas. Restoration checks explicit state, identities, limits and counters; controls and occurrences are checked before state changes | Host authorization/filtering and peer/auth-context isolation remain application-owned; this is not complete method-independent metadata validation |
| Skills reads | Client directoryRead gate; structural manifest ingress checks on list/get and approval creation/use; byte/digest/frontmatter/origin checks through private retained Approval state | Host consent/registry isolation and actual remote completeness remain application-owned; conservative literal URI and unsigned-size codec profiles apply |
| Generic core/extension results | Common envelope plus all supported pinned method payloads checked before exposure/emission; generic directory/event/skill backends cannot bypass raw validation | Unknown future method payloads and application-owned schema/policy still require explicit backend checks; see the final bounded review |

## First gap reproduced and fixed

Core MRTR previously accepted malformed sampling/roots/elicitation request bodies
that the task request validator already rejected. Retry validated a request only
after invoking its host callback, so a valid first request could trigger a host
action before a malformed later request was discovered.

`validate_input_required_shape` now preflights the complete map using the shared
input-request validator. Server malformed output produces an internal RPC error
without publishing the continuation; malformed incoming continuations produce
`InvalidResponse`. `Client.retry` performs this preflight before any callback/ID
allocation. Empty maps and state-only continuations remain legal core MRTR.

Evidence: `src/mrtr_request_validation_tests.blood` has five regressions spanning
the three MRTR-capable methods, malformed request shapes, duplicate IDs, bounded
counts, batch preflight, preservation of unrelated requests, 256 rejected replies
without slot leaks, and valid continuations. Before the fix: **4 failed, 1 passed**.
An existing form fixture was corrected to contain the required `properties` field,
and now parses with `?` instead of silently falling back to an empty request map.

## Task input-key lifetime follow-up: fixed

`Store.request_input` now retains every key/request binding until the task is
removed. Only the same still-pending request can repeat a key; answered/withdrawn
keys stay reserved. All checks precede mutation, and history is persisted by the
existing atomic `Store.transact` path. Reload validates historical request shapes,
duplicate keys, pending bindings, and collected responses against their original
requests. Legacy records missing history are rejected without rewriting the file.

History is capped at 4096 lifetime keys without eviction. Exact, bounded JSON
comparison avoids treating distinct decimal values as the same request through
floating-point rounding; object order and equivalent decimal spellings do not
change a binding. Exponents outside signed 64-bit normalization fail closed for
non-identical spellings.

Evidence: `src/task_input_history_tests.blood` covers answered-key reuse, pending-key
rebinding, atomic mixed-batch rejection, reload, failed persistence, task/owner
isolation, unchanged pending requests, malformed/legacy histories, lifetime bounds,
and exact numeric comparison. The initial six regressions gave **5 failed, 1 passed**
before implementation; a separate rounding regression also reproduced a collision
in schema-based equality and now exercises the exact comparator instead.

## Detailed tasks/get boundaries: fixed

`tasks.decode_detailed` checks raw required/optional fields before typed decoding
and reuses `tasks.validate` for status-dependent semantics. Both backend emission
and client receipt call it, including raw JSON / `Empty` client decoders. Missing
or invalid completed results, input requests, errors, task identity/timestamps,
required nullable TTL, optional field types, safe duration bounds, and duplicate
top-level fields no longer pass these boundaries. Server-side invalid data produces
`-32603`; client-side invalid data produces `InvalidResponse` only after the matched
terminal response has released its pending RPC and progress route. Existing server
elicitation capability checks still run before returning valid pending task data.

The SDK retains nonnegative JavaScript-safe task durations (`0..9007199254740991`),
now accepting exact decimal/exponent spellings as described below. The pinned Tasks schema permits arbitrary JSON in
error `data`; it is not restricted to an object. Unknown extension fields and
arbitrary object-valued completed results remain intact. Missing `resultType` still
uses the existing client compatibility rule; the server always emits `complete`.

Evidence: `src/task_get_validation_tests.blood` covers malformed emission/receipt,
all five valid task statuses, capability behavior, duplicate/late/wrong-ID replies,
unrelated requests/subscriptions, 256 rejected replies without slot leaks, and
duration boundaries. The initial six regressions gave **4 failed, 2 passed** before
implementation. This does not claim to validate every method's result envelope.

## Creation handles versus detailed tasks: fixed

The pinned `CreateTaskResult` is a base task handle, not a `DetailedTask`.
`tasks.validate_creation` and `tasks.decode_creation` now allow omitted results,
errors, and input requests in any status. Common raw/base validation is shared,
but detailed status requirements remain in `tasks.validate` / `decode_detailed`.
Supplied optional details are still checked, and server-side input capability
guards run before serialization. `creation_result` validates direct encoder calls
as well and now requires `mcp.schema.Native`. The public shared `Task` struct and
the operation/receipt variants remain unchanged.

Evidence: `src/task_creation_validation_tests.blood` covers all five bare statuses
on the three creation-eligible methods, strict detailed get/publication checks,
malformed base and supplied-detail fields, capability/extension/method restrictions,
independent subscription survival, direct encoding, and 256 rejected replies without
pending/progress leaks. Before the fix, the initial eight regressions produced
**5 failed, 3 passed**. Compiled interoperability also checks an `input_required`
handle without inputs followed by a separately capability-checked detailed get;
both replies are checked against the pinned Tasks schemas.

## Event control-frame preflight: fixed

Active, heartbeat, and recoverable-error notifications now produce a fully checked
`EventControl` update plan before any watch mutation. Control params and metadata
must be unambiguous objects with a non-null RPC subscription ID. Active requires a
nullable-string cursor, boolean `truncated`, and positive integer `heartbeatMs`;
heartbeat requires the cursor; recoverable error requires its complete error body.
Valid repeated active/gap frames and explicit null cursors remain supported.
Error frames never update a cursor, even when an unknown extra cursor field exists.
The commit block has no parsing or other fallible validation after mutation starts.

Recoverable and terminal errors share metadata/error validation, including the
object-valued optional `data` required by the pinned Events prose (the generated
shared Error schema is less restrictive). Exact integer checks accept equivalent
decimal/exponent representations without rounding or imposing the SDK server's
heartbeat-grant cap on incoming streams. Other additional fields remain visible
to the host. Unknown/non-stream IDs and unacknowledged heartbeat/error delivery
cannot change unrelated routes.

Evidence: `src/event_control_validation_tests.blood` covers malformed initial and
mid-stream controls, acknowledgment/cursor/dedup preservation, independent event
streams/list subscriptions/ordinary progress and replies, valid resets/extensions,
integer edge cases, 256 rejected active frames, and malformed terminal controls
remaining unable to close a pending stream. The initial seven tests gave **5 failed,
2 passed** before implementation. Compiled interoperability validates emitted active
and heartbeat messages against the pinned Events schemas.

## Incoming occurrence preflight: fixed

`decode_event_occurrence` validates push-frame metadata/IDs, unambiguous top-level
fields, required occurrence structure, RFC 3339 timestamps, and optional nullable
string cursors before mutable watch access or duplicate suppression. It shares the
stream-header checks with controls. A routed stream must still be acknowledged and
match the occurrence's name before ID reservation. Once deduplication/ring/cursor
commit begins, no fallible parsing or semantic validation remains.

Malformed repeated IDs are rejected, not silently discarded as duplicates; rejected
new IDs remain available for corrected occurrences. Invalid input cannot rotate a
full ring or evict a prior ID. Omitted/null cursors keep the existing no-resume-cursor
behavior. Valid offset/fractional/pre-epoch timestamps and metadata/extensions remain
host-visible without rewriting. Timestamp acceptance uses the same bounded Blood
RFC 3339 parser as journal ingestion. This phase checked object payload structure;
client payload-schema binding was added in the later section below.

Evidence: `src/event_occurrence_validation_tests.blood` covers timestamp/cursor and
metadata/field failures, valid same-ID repair, malformed already-seen IDs, stream
isolation, list subscriptions and ordinary progress/replies, a full 1024-entry ring,
256 repeated failures, route/acknowledgment/name checks, and valid timestamp/cursor
variants. The initial eight regressions produced **6 failed, 2 passed** before the
fix; malformed cursor cases were already rejected by typed decoding and remain
rejected under explicit preflight.

## Event journal restoration: fixed

`Journal.restore` now validates the complete local candidate before returning it,
using the same descriptor and occurrence validators as registration/append. It
requires `mcp.schema.Native` for schema/metaschema checks. All descriptors must have
valid object-valued input/payload schemas, distinct nonempty names, and a nonempty
unique poll/push delivery subset. Every retained occurrence must resolve to a known
type, have a nonempty ID/object payload/valid timestamp, and satisfy that payloadSchema.
Duplicate `(name, eventId)` pairs are rejected; the same upstream ID under different
event types is valid. Constructor defaults cannot hide missing persisted root state
or missing descriptor delivery fields.

Sequence state is a positive contiguous retained suffix ending at `next_sequence - 1`.
Leading retention loss is allowed; internal gaps, duplicate/reversed positions, missing
trailing positions, and impossible empty histories are rejected rather than repaired.
Empty journals require counter 1; valid exhausted u64 counters restore without
overflow and reject subsequent fresh appends normally. Arrival and occurrence times
need not be monotonic. Duplicate searches sort identity copies, not replay data, and
avoid quadratic per-entry duplicate scans or unseeded hash tables.

Evidence: `src/events_restore_tests.blood` covers malformed descriptors/payloads,
identity/position/counter failures, missing/defaulted fields, limits, shared live
registration guards, unchanged valid retention snapshots with poll/push/append resume,
cross-type identities, exhausted counters, and failed replacement preserving an
existing live push stream. The initial ten regressions gave **8 failed, 2 passed**.
These are internal snapshot invariants, not evidence that all non-HTTP SDK work is
complete. Client schema binding is covered separately below.

## Client event descriptor/payload binding: fixed

`Client.receive` validates `events/list` pages and prepares catalog updates before
committing anything. Full-page/schema validation and the caller's result decoder
must succeed; a malformed later descriptor cannot partially weaken an earlier name.
Pages upsert names without claiming completeness. Hosts and standalone routers can
atomically replace their typed catalog with `set_event_types`; the registry is bounded
to 1024 descriptors. `events.validate_type` accepts the published three-mode enum,
while the local journal retains its non-HTTP poll/push restriction.

Both stream and poll requests require a known descriptor and supported delivery
mode, validate arguments against inputSchema before RPC allocation, and capture an
immutable descriptor in their route. Refresh/removal affects future requests, not
active bindings. Payload mismatches and evaluation failures reject occurrences
before duplicate suppression/ring/cursor mutation, including already-seen IDs.
Corrected occurrences with rejected IDs remain deliverable. Complete poll batches
are checked against the descriptor captured before request cleanup, independent of
the requested response decoder. Input/metadata and payload schema scopes stay separate.

The public request/core helper APIs and router registration now require
`mcp.schema.Native`; no generic-request path may bypass binding. Unknown descriptors,
unsupported modes, ambiguous request fields and invalid arguments fail before an ID
is allocated. Explicitly registered unconstrained payload schemas remain valid, but
an absent descriptor is never interpreted as an unconstrained schema.

Evidence: `src/client_event_payload_tests.blood` covers mismatch/same-ID repair,
immutable refresh, atomic malformed-page and caller-decoder failure, independent
streams/list/progress routes, full-ring preservation, poll schemas/envelopes/batches,
partial catalogs/remote modes, local references and data/metadata separation, 256
consecutive rejected payloads, and real subprocess discovery/stream correction.
All initial **8 regressions failed** before implementation. This closes the client
payload-binding item, not the remaining capability, typed-resource, or envelope work.

## Sampling tools sub-capability: fixed

The shared `validate_input_required` preflight now requires `sampling.tools` whenever
a sampling request provides `tools` or `toolChoice`. This includes empty tools arrays,
empty/default choices, and mode none: the pinned core rule is based on field presence,
not whether the model is expected to call a tool. An empty base sampling declaration
does not imply tool support, and malformed/non-object subsettings do not grant it.
Plain requests without these fields retain base-sampling behavior; unrelated nested
metadata keys do not trigger the gate.

Server MRTR, inline task creation, detailed get, and task-notification publication all
use this preflight. Missing support produces `-32021` with precisely the nested tools
capability and no task/request payload leakage. Fan-out uses the capabilities retained
by each listen request and closes only incompatible listeners. Malformed task data
still aborts the whole staged publication without closing any subscription.
Client retry/run validates the full batch before any host fulfillment callback or
retry allocation, producing local `InvalidResponse` on rejection. These checks do not
claim to implement arbitrary application-owned task fulfillment. Originating-request
receipt-time capability snapshots are covered below. Deprecated sampling context preferences have
SHOULD/MAY semantics and are not treated as this MUST-level tool-use requirement.

Evidence: `src/sampling_capability_tests.blood` covers all three MRTR methods, task
creation/get, field-presence variants, malformed/missing declarations, explicit
support, plain requests, full-batch zero-callback rejection, request/fulfillment
rechecks, scoped subscriber errors, malformed-publication atomicity, and real
subprocess Client.run rejection before fulfillment or retry I/O. The initial eight
regressions produced **7 failed, 1 passed** before implementation.

## Typed text/blob resource reads: fixed

`ResourceContents` is now an explicit text/blob union with public typed records,
text/byte constructors, representation accessors, and decoded-byte access. Its custom
`std.Json` implementation emits the original plain-object wire forms, not externally
tagged enum JSON. Empty text/blob, UTF-8/NUL text, MIME types and per-content metadata
remain representable. `skills.Catalog.read_typed` reuses the same model, while generic
skill reads preserve their previous served content. Source users migrate old text
struct literals/access to `from_text` / `as_text` or explicit variant matching.

Typed `.Resource` and generic resource backend emission validate the full contents
batch before serialization. Client receipt does the same independently of the
chosen typed/raw result decoder, with matched pending/progress cleanup on failure.
The SDK rejects neither/both known representations, malformed optional fields,
non-object metadata, empty URIs and noncanonical standard base64. The one-arm profile
is stricter than the generated `anyOf` when both fields exist; it avoids decoder-order
ambiguity rather than claiming the generated schema forbids such an object.

The response pre-parser now uses the configured client reply limit with a borrowed
response view. This fixes valid configured large binary replies being rejected at
the underlying JSON-RPC default 16 MiB limit, and avoids dropping a route before a
smaller configured limit rejects the response. No URI is dereferenced or skill
approval inferred by content decoding.

Evidence: `src/resource_contents_tests.blood` covers blob/mixed/empty/text codecs,
typed server and client reads, generic malformed bodies, whole-batch atomicity,
metadata/bytes/constructor helpers, binary skills, JSON depth, 256 rejected replies,
unrelated subscriptions/progress, and a binary reply above the default JSON-RPC size
limit. All initial **8 regressions failed** before implementation. The compiled echo
example and pinned-schema Python interop include an independently decoded binary read.

## Remote skill manifests and approval ingress: fixed

`skills.validate` / `skills.decode` validate complete entries before list/get exposure
or emission, independent of the client response decoder. Static resources must be a
nonempty array with its own SKILL.md exactly once, unique safe in-root URIs, canonical
SHA-256 digest strings, and unsigned byte sizes within the inclusive 512-file/16-MiB
profile. Totals are bounded before addition. Frontmatter required fields, ambiguity
and nesting limits, scheme/root structure and name consistency are also checked.
Duplicate names at different skill URIs remain valid. Dynamic entries remain valid
discovery records, but this content-bound path declines their approval.

`Approval.new` validates before retaining an owned copy; origin/entry fields are now
private, with identity accessors. Resolve and verify revalidate the whole manifest
so an invalid unread entry cannot authorize even another otherwise-valid file.
Cross-root reads fail even if bytes match a claimed digest. Size mismatch fails
before hashing; valid reads retain existing origin/digest/frontmatter checks. No
validation step implies user consent, eager retrieval, activation, trusted scheme
authority, or a proof that a remote server listed every file.

The literal URI profile rejects encoded aliases, dot traversal, backslashes,
query/fragment/control/whitespace forms rather than rewriting the approval boundary.
Byte sizes retain the SDK unsigned-decimal codec; broad numeric/URI interoperability
outside supported profiles is not claimed. A raw generic Skill DTO decode alone is
not the checked approval constructor; callers use skills.decode/validate or new.

Evidence: `src/skill_manifest_ingress_tests.blood` covers duplicate/out-of-root URIs,
malformed digest/size fields (including unused entries), missing self/count/byte
limits, exact boundaries and empty/nested support files, immutable retained state,
dynamic policy, scheme/name identity, malformed client/server list/get bodies,
unrelated approval preservation and 256 invalid replies before a valid retry.
The initial eight regressions produced **7 failed, 1 passed** before implementation.

## Originating-request capability snapshots: fixed

Each request watch retains an owned copy of the exact capabilities transmitted in
its sanitized metadata. Client receipt captures this context before matched-response
cleanup; MRTR inputs, task creation/get inputs, and task subscription notifications
use the shared full-batch server capability validator before exposure, independently
of the caller's result decoder. Task results/notifications also require the Tasks
extension on that original request, not merely a later enablement. Concurrent
subscriptions retain distinct declarations; server-echoed capability metadata cannot
upgrade them. Standalone routers use the metadata supplied at registration.

Later upgrades cannot retroactively authorize unsupported inputs. Later downgrades
do not invalidate receipt of previously authorized inputs, but retry still checks
current support before any callback. Rejected matched replies release their pending
request, progress route and snapshot; wrong IDs consume none of them. Rejected task
notifications leave their listener usable and do not disrupt unrelated subscriptions
or progress. Capability declaration/settings validation is covered below.

Evidence: `src/client_capability_snapshot_tests.blood` adds twelve regressions covering
all three MRTR methods, form/URL isolation, roots and sampling.tools, task creation/get,
late Tasks enablement, sanitized metadata, standalone routers, forged peer metadata,
wrong IDs, subscription isolation, and repeated pending/progress cleanup. The initial
nine tests produced **6 failed, 3 passed** before implementation. Existing retry
fixtures now receive a supported response before narrowing current capabilities,
preserving their separate fulfillment-time rejection coverage.

## Capability declarations and extension settings: fixed

`src/capability_declarations.blood` validates the pinned core client/server declarations
and supported extension settings before configuration mutation, local request allocation,
remote server dispatch/route registration, and discovery publication/receipt. Known
core fields and subfields have schema-prescribed object/boolean types; experimental
and extension maps have object-valued entries. Extension identifiers follow the core
MetaObject grammar with a mandatory prefix, without turning reverse DNS SHOULD into
a MUST or forbidding the explicitly permitted empty name. Unknown core fields remain
open, including scalar values in remote declarations.

Tasks settings are empty as required by the pinned closed schema. Events listChanged
and Skills directoryRead are booleans, while unknown fields in those open settings
remain intact. Skills advertisements require Resources. Duplicate fields, including
raw _meta/clientCapabilities declarations before DTO decode, are refused. Local
validation is bounded to depth 64, 65,536 nodes and 1 MiB encoded JSON, inclusive.

Malformed declarations produce invalid-params errors rather than missing-capability
errors; absent valid support still yields the existing -32021 errors. Failed setters
leave prior declarations intact and rejected local requests consume no ID. Discovery
checks do not depend on the caller's decoder, and extension catalog updates commit
only after that decoder succeeds. Rejected refreshes and wrong IDs preserve the old
catalog, active listeners and unrelated progress; matched invalid replies clean up.
The public setters cannot attest that applications actually implement their claims.

Evidence: sixteen tests in `src/capability_declaration_tests.blood` cover malformed
core/extension values, raw/typed receipt, all dispatch routes, pre-allocation checks,
atomic state and subscription preservation, duplicate metadata, identifier grammar,
exact validation limits, open future fields, corrupted emission/opt-in and 256 rejected
refreshes followed by valid reuse. The initial nine tests produced **8 failed, 1 passed**;
the subsequent duplicate-metadata regression also failed before its fix. Existing
malformed-settings tests now assert earlier ingress rejection; intentionally corrupted
internal retry fixtures retain defense-in-depth callback checks. Python core interop
adds ten malformed declaration checks and one schema-valid open-field request.

## Common result-envelope metadata: fixed

`src/result_envelopes.blood` checks common result metadata before client result variant
dispatch, typed/raw exposure, or discovery/event-catalog commits. Supplied _meta must
be an object with normative MetaObject keys; supplied serverInfo requires string
name/version and well-typed optional title/description/websiteUrl/icons fields. Icon
src/mimeType/sizes/theme follow the pinned declared types/enum. No icon/network read,
trusted-origin assignment, identity-based authorization or URL normalization occurs.
Omitted metadata/serverInfo and empty name/version remain valid. Unknown metadata
values stay opaque; raw decoders retain them unchanged. Typed DTO breadth is separate.

Duplicate top-level result and nested metadata members are rejected. Metadata is
bounded to depth 64, 65,536 JSON nodes and 1 MiB encoded JSON, inclusive, without
applying that cap to unrelated resource/result payloads. Legacy absent resultType
remains complete on client receipt; supported variant/method restrictions remain.
Matched invalid replies release their own RPC/progress/watch state; wrong IDs consume
nothing, and unrelated subscriptions/progress continue. Remote errors keep their
existing separate classification and cleanup path.

Server dispatcher result emission uses the common validator. Generic extension
backends are checked before normalization: invalid metadata, duplicate envelope
fields or supplied non-complete discriminators become -32603. Valid custom metadata
is retained while SDK-owned serverInfo is inserted. Trusted subscription/event
terminal constructors remain fixed complete envelopes rather than arbitrary backend
result forwarding. This is not universal method-specific payload validation, a
duration-codec change, notification-metadata validation, or error-envelope expansion.

Evidence: sixteen tests in `src/result_envelope_tests.blood` cover malformed metadata
through typed/raw/Empty decoders, MRTR/task variants, discovery/event state protection,
duplicates, server emission and metadata preservation, core/extension/custom methods,
identity/icon types, discriminator handling, exact limits, legacy/absent/rich metadata,
wrong IDs/remote errors and 256 rejected replies while unrelated streams remain usable.
The initial nine regressions produced **8 failed, 1 passed** before implementation.

## Exact integer-duration numeric encodings: fixed

Comparison with the pinned definitions distinguishes true integer milliseconds from
broader TypeScript number fields: Tasks documents integer milliseconds and Events
prose does so for maxAgeMs. Core cache TTL and Events scheduling intervals are broader
number types in TypeScript, despite generated JSON schemas that narrow them to
integers. This first change closed the integer API's lexical gap. Fractional support
has subsequently been added below, without floating-point clock arithmetic.

`src/durations.blood` decodes exact integer-valued decimal/exponent spellings and
negative zero. No f64 conversion, truncation or rounding occurs; nonzero negatives,
true fractions in integer-only fields and values outside their profile are refused.
Tasks retain 0..9007199254740991 and nullable TTL; replay ages retain u64. Coefficient
zero stripping and bounded shifts make work linear in token length, independent of
exponent magnitude. Even caller-constructed Number.text is syntax checked.

The initial adapters covered Task/CacheInfo/PollParams/PollResult and cacheable
containers, whose flattened derives bypass nested codecs. After the scalar change
below, only Task/PollParams need integer adapters; real fields use normal derives.
They retain the enclosing depth budget and reject duplicate fields before rewriting
durations for DTO decoding. Raw received JSON retains its original numeric spelling.
Task creation/get/notifications/reload share the codec; matched invalid replies clean
up normally, invalid notifications leave subscriptions usable, and invalid local event
durations consume no ID. Server event requests fail before backend invocation; generic
cache/poll result durations fail before emission. Canonical serialization is unchanged.

Evidence: fifteen tests in `src/duration_interop_tests.blood` cover decimal/exponent
and negative-zero forms, exact safe-integer/u64 boundaries, near-integer fractions,
huge exponents and cancelling coefficients, malformed local Number.text, flattened
codecs and raw preservation, depth/duplicate guards, server/local preflight, durable
reload without disk rewrite, and 256 invalid notifications alongside unrelated state.
All initial **eight regressions failed** before implementation. Published-schema
extension interop now sends decimal-spelled maxAgeMs on poll and push replay.

## Fractional cache TTLs and event scheduling: fixed

`src/milliseconds.blood` introduces an exact nonnegative JSON-millisecond scalar for
the broader TypeScript CacheableResult ttlMs and Events nextPollMs/heartbeatMs fields.
The generated schemas' integer narrowing is not treated as a normative restriction
on these fields. CacheInfo.ttl_ms and events.PollResult.next_poll_ms now use
Milliseconds, and CacheInfo is no longer Copy. Integer factories and as_integer()
make migration explicit rather than silently truncating fractions; existing integer
Streams.open remains as a wrapper around open_with_interval.

Milliseconds retains the numeric spelling plus exact comparison information. It
never uses f64, exponent-sized allocations, or an integer-rounded interval. Bounds
remain 0..u64.MAX; heartbeat values require at least 1, and local stream grants retain
the 300000-ms bound. Tiny positive numbers cannot underflow to zero, near-integer
minimum/maximum violations cannot round into range, and negative zero remains zero.
Integer task durations/replay ages continue rejecting true fractions. Raw replies
retain their original numeric spelling; typed fractions serialize without rounding.

Cache freshness and stream heartbeat decisions compare exact durations to integer
elapsed clock ticks, subtracting integer timestamps first. Thus 1.5 ms is not reached
at elapsed 1 but is reached at 2, even near u64.MAX absolute timestamps. This respects
the host's clock/tick granularity without rounding the configured duration or adding
overflow-prone deadlines. Poll-result intervals use the same scalar; automatic host
polling or sub-millisecond timer facilities are not SDK-owned.

Typed/raw/Empty receipt, discovery/catalog staging, generic emission and local event
preflight share the real-duration validator. Invalid replies still release only their
matched pending/progress state; invalid active updates preserve acknowledged cursors,
and invalid local grants cannot reserve stream IDs or disrupt existing streams.

Evidence: sixteen tests in `src/fractional_duration_tests.blood` cover direct/flattened
codecs, exact decimal/exponent forms, tiny and near-boundary values, cache expiry at
large timestamps, fractional stream grants and scheduling isolation, real vs integer
field contracts, raw preservation, malformed Number.text, depth guards, server emission,
catalog updates and 256 rejected replies alongside live streams/progress. All initial
**eight regressions failed** before implementation. Published-schema extension interop
also sends a fractional heartbeat suggestion while retaining its normal integer grant.

## tools/list, prompts/get and completion/complete payloads: fixed

The initial eighteen transitive pinned definitions (now expanded below) and
the checks in `src/core_payloads.blood` protect these completed results before
typed/raw/Empty exposure and server emission. Common envelope fields retain their
separate validator and legacy discriminator fallback. Modern tools/list cache fields
are required; optional cursors, descriptor fields, annotations and icons are checked.
Input schemas require an object root; output schemas are object-valued schemas.
Both undergo semantic schema checks. Server catalogs are checked in full before
pagination, so an invalid unread descriptor cannot be hidden behind another page.
Tool descriptions are now correctly optional in the DTO.

Prompt messages require valid roles and content blocks. All five content variants,
metadata keys, annotation types/bounds, link metadata and embedded resources are
validated. Media uses strict standard base64; embedded resources share the existing
text/blob exclusivity and byte checks. Near-boundary annotation priorities are checked
exactly, without floating-point range rounding. No fetch, render, URI trust or
annotation-based authorization is implied. Unknown future fields stay intact in raw
results; optional typed metadata coverage remains incomplete.

Completion values must be strings and cannot exceed 100. Supplied total/hasMore/null
and duplicate members are checked. TypeScript number is preserved in raw completion
totals/resource-link sizes and cache TTLs rather than adopting the generated schema's
accidental integer narrowing; current typed DTO numeric profiles remain separate.
No additional uniqueness/total-versus-page-length requirement is invented.

All selected payloads share the schema engine's depth-64/32768-node instance profile
and reject duplicate members before structural validation. MRTR/task variants remain
separate from complete payloads. Invalid server data becomes -32603; invalid matched
client results become local InvalidResponse after their own pending/progress cleanup.
Unrelated streams, progress, subscriptions and request contexts remain intact.

Evidence: sixteen tests in `src/core_payload_validation_tests.blood` cover malformed
required/optional/schema/content/count fields via all decoders, full-catalog emission,
embedded byte failures, exact completion/node boundaries, open future fields, valid
content variants and composed schemas, legacy/minimal replies, wrong-ID correlation,
MRTR/task preservation, and 256 rejected replies alongside live subscriptions/progress.
The initial eight regressions produced **7 failed, 1 passed**. Bundled definitions
were compared to the pinned schema with the documented TypeScript/envelope adjustments.
Old control fixtures now use valid tools/list pages and object-root/object-valued tool
schemas rather than relying on malformed success data; their isolation assertions stay.

## Resource, template and prompt list payloads: fixed

The shared core validator now also protects resources/list, resources/templates/list
and prompts/list on typed/raw/Empty receipt and server emission. The bundle contains
twenty-five transitive pinned definitions. All three require their result arrays and
modern ttlMs/cacheScope fields; optional nextCursor cannot be null or another type.
Names, URI/template strings and optional descriptions/titles/MIME types/icons/
annotations/metadata are checked, along with resource size and prompt argument
name/description/title/required fields. Missing resourceTemplates can no longer be
hidden by its typed DTO's default. No extra name uniqueness/identity or argument-count
rules are invented. URI formats remain annotations, without lookup or expansion.

Metadata keys and exact annotation-priority bounds reuse the shared helpers. Unknown
raw fields remain intact; fractional cache TTLs and resource sizes follow normative
TypeScript rather than the generated integer narrowing. Empty pages and legacy absent
resultType remain supported, but missing modern cache fields are not repaired. The
same depth-64/32768-node profile applies, counting unknown fields too.

Server validation covers entire catalogs before pagination, not just emitted pages.
Invalid entries on later pages produce -32603 without publishing a partial page or
closing existing subscriptions. Resource/ResourceTemplate DTOs now retain optional
annotations/meta and Prompt retains optional meta, enabling safe server emission and
typed receipt of these fields without claiming fully lossless descriptor coverage.
Malformed matched client replies release only their own RPC/progress/watch state;
wrong IDs consume none, and unrelated subscriptions and progress continue.

Evidence: sixteen tests in `src/list_payload_validation_tests.blood` cover malformed
field/argument/cache/pagination shapes through all decoders, raw encoder refusal before
writing, actual server hidden-page failures, metadata/annotation round-trips, valid
pagination, empty versus missing arrays, exact node bounds, raw future/numeric fields,
wrong-ID routing and 256 rejected replies alongside live subscriptions/progress. The
initial eight regressions produced **7 failed, 1 passed**. The reproducible
`tests/core_payload_provenance.py` checks the bundled definitions (now 26) against the pinned
snapshot with only the documented common-envelope/numeric/annotation adjustments.

## tools/call content, structured values and error flags: fixed

The shared complete-result validator now includes CallToolResult, bringing the core
bundle to twenty-six transitive definitions. Required content, optional boolean
isError, and every content-block variant are checked before typed/raw/Empty exposure
or server emission. Media/base64, embedded-resource representation, annotation bounds,
metadata keys and ambiguity checks reuse the prompt-content path. isError true remains
a tool execution result rather than an RPC failure and cannot bypass shape validation.

The pinned structuredContent is any JSON value. Scalars, arrays, objects, booleans,
numbers and null are all valid without an output-schema restriction in the generic
shape validator; no object-only requirement is invented. Application-owned keys are
not treated as metadata/content, while duplicate fields and the shared depth-64/
32768-node profile still apply. The custom built-in CallToolResult codec preserves
None versus Some(Null) through direct decoding, client receipt and serialization,
and retains the enclosing JSON depth budget. Raw result JSON stays unchanged.

Server-side successful-output-schema checks remain intact, including nullable/scalar/
array outputs and the existing missing-structured-value rejection when a schema is
declared. The request-bound catalog follow-up below adds client outputSchema checks.
MRTR/task variants remain on their own checks. Malformed matched results
release only their RPC/progress/watch state; unrelated requests and subscriptions
continue. Invalid server data becomes -32603 before result bytes are emitted, without
promising rollback of application callback side effects.

Evidence: sixteen tests in `src/tool_call_payload_tests.blood` cover malformed content,
error flags and structured JSON via all decoders, direct/raw server refusal, all valid
content/structured-value categories, explicit null preservation, node/depth boundaries,
server output-schema/null behavior, protocol-versus-execution errors, wrong-ID routing,
MRTR/task preservation, and 256 rejected replies alongside live subscriptions/progress.
The initial eight regressions produced **7 failed, 1 passed**. Older successful mock
tools/call replies now contain valid content instead of {}, preserving their original
transport-failure/retry/progress assertions. Schema provenance includes CallToolResult.

## Request-bound client tool output schemas: fixed

`src/client_tools.blood` installs descriptors only from checked tools/list replies
whose caller decoder also succeeded, or through atomic Client.set_tools replacement.
Pages upsert exact names without deleting entries omitted from partial/empty pages.
Ambiguous duplicate names are rejected. The catalog is bounded to 1024 descriptors
and 4 MiB of encoded retained descriptor JSON, inclusive; schema/structural checks
run in native-budgeted batches rather than repeatedly compiling the full definition
bundle per descriptor. Invalid local replacements leave the prior owned catalog
intact and allocate no RPC ID. Malformed, ambiguous or failed-decoder remote pages
cannot partially update it.

Each tools/call RPC captures its known Tool descriptor before ID allocation, including
the presence or absence of outputSchema. A pending watch retains an owned copy.
Receipt captures that context before matched terminal cleanup, then validates every
successful completed structuredContent against the retained outputSchema before
typed/raw/Empty exposure. A declared schema requires supplied structuredContent;
explicit null counts as supplied and is checked normally. Schema errors/mismatches
become local InvalidResponse. Refreshes, weakening/removal, strengthening, caller
mutation and out-of-order concurrent responses cannot change the original binding.

Unknown tools remain callable without discovery; later discovery cannot retroactively
bind them. Known descriptors without outputSchema also stay unconstrained for that
request. Execution errors may omit structured output, matching the existing server
policy, while their complete payload shape is still checked. Remote errors keep
their existing classification. Each new MRTR retry captures the current catalog;
task creation/get/notifications now inherit the retained origin as described below.
Catalogs must stay peer/auth scoped and are not
identity, consent or authorization grants. Applications own list-change refresh policy.

Evidence: seventeen tests in `src/client_tool_output_tests.blood` cover typed/raw/Empty
schema rejection, missing versus explicit-null values, catalog changes after request
construction, concurrent/out-of-order and wrong-ID responses, atomic failed refreshes,
caller mutation, partial/empty pages, explicit clearing, error policy, schema references,
MRTR/task variants, exact count/byte boundaries and 256 invalid replies alongside live
subscriptions/progress. All initial **eight regressions failed** before implementation.
The 1024-descriptor test also exposed repeated schema-compilation overhead; bounded
batch validation now completes within the normal test timeout without weakening checks.

## Asynchronous task originating output contracts: fixed

`src/client_task_outputs.blood` retains accepted handles' originating method, tool
name, original creation identity and request-time descriptor, independently of live
catalogs. It freezes known absence too: unknown/schema-free tasks cannot acquire a
later catalog's schema or be rebound through another creation RPC. Duplicate task
IDs with conflicting identity/method/tool/output contracts are rejected without
changing the original context. Literal createdAt identity and requested tasks/get
taskId correlation prevent alternate task data from escaping the saved binding.

Known tool tasks validate any supplied result as a completed CallToolResult, including
common metadata/discriminator, content, structured JSON and error-flag checks plus
the original successful-output schema. Creation handles, typed/raw/Empty tasks/get
receipt and accepted task notifications share this validation before exposure.
Supplied results cannot bypass it through a nonterminal status. Bare terminal creation
handles remain legal without eager content reads, while later detailed results must
meet the existing DetailedTask requirements. Execution-error/failed/cancelled policies
remain distinct from successful structured output. Unknown origins retain generic
task checks, not inferred tool constraints or authorization.

Terminal observations do not delete the contract. The registry has inclusive bounds
of 1024 origins and 8 MiB encoded context data, with no silent eviction. Capacity and
conflict checks precede mutation; incremental byte accounting avoids full-registry
serialization per task. Explicit ToolTaskContext export/checked restore supports
trusted host persistence and fresh-client resumption without consulting changed
catalogs. Caller mutation or invalid restoration cannot weaken an existing binding.

forget_task_origin is an explicit host declaration that local validation for that
task is ended, not remote task cancellation or a permanent tombstone. Active matching
task operations/listeners and potentially creating RPCs block release. Reuse after
release requires restoring the original context; otherwise generic task validation
applies. Peer/auth-scoped trusted storage and deliberate retirement remain host-owned.
Malformed matched replies release their own RPC/progress/watch state; invalid task
notifications leave listeners and unrelated subscriptions/progress usable. Rejected
creations, failed gets and forged peer metadata cannot replace retained origins.

Evidence: seventeen tests in `src/async_tool_output_tests.blood` cover completed outputs
via all decoders, catalog changes before handle receipt and after completion, supplied
creation results/base-only terminal handles, wrong IDs/creation identity, conflicting
reuse, unknown/schema-free origins, nullable/array/error results, trusted restoration,
exact count/byte-accounting bounds, explicit release guards, cross-client isolation,
forged notification metadata and 256 invalid notifications before repaired delivery.
All initial **eight regressions failed** before implementation. Older codec/capability
fixtures now use distinct task IDs across origins and matching requested get IDs,
without weakening their original assertions.

## Resource and prompt asynchronous result methods: fixed

Retained task origins now validate resources/read and prompts/get results without
requiring a tool descriptor. The originating method selects the completed payload
shape, never task status, peer result fields or metadata. Common envelope checks,
method bodies and duration/cache rules run before creation-handle exposure, typed/
raw/Empty tasks/get exposure or accepted notification delivery. Any supplied result
is checked even on another status; failed/cancelled/working tasks without results and
base-only terminal creation handles retain their established distinctions.

ReadResourceResult adds the 27th transitive pinned definition. Runtime resource
validation uses pure structural/scalar/content checks, rather than passing the whole
instance through the native engine's 1-MiB cap. This preserves existing configured
large resource replies while enforcing required cache/contents fields, valid scope,
exact TTLs, strict text/blob bytes, metadata keys and shared depth/node bounds. Direct
reads and retained resource task results use this same path. Prompt results reuse
the checked roles/messages/content path. No new resource fetch, URI expansion or
authorization inference occurs.

MethodTaskContext export/checked restoration complements ToolTaskContext for trusted
host persistence of resource/prompt origins. Only the two supported method strings
are accepted; identity/conflict/retention/release rules are shared. Existing task IDs
cannot be reinterpreted across methods or operation families. Raw metadata and future
fields remain intact, and explicit local release still ends the host's validation
guarantee rather than creating a tombstone or cancelling remote work.

Evidence: sixteen tests in `src/async_method_output_tests.blood` cover malformed
resource/prompt task results through every get decoder and notifications, 256 rejected
deliveries before repair, invalid supplied creation/nonterminal results, base-only
terminal handles, wrong-method/metadata claims, retained terminal checks, saved-context
restoration, common envelope failures, binary/fractional/raw preservation, a resource
task reply above 1 MiB, direct resource receipt/emission parity, origin conflicts and
failed/cancelled/release behavior. All initial **eight regressions failed** before
implementation. Provenance checks include all 27 bundled definitions.

## Typed Implementation/Tool titles, icons and metadata: fixed

Implementation now retains all pinned optional fields: title, icons, description and
websiteUrl. Tool retains optional title/icons/_meta alongside existing description,
annotations and schema fields. Reusable Icon/IconTheme DTOs preserve src, optional
mimeType/sizes/theme, and the light/dark enum. None and explicitly empty titles,
MIME strings or icon/sizes arrays remain distinct on valid typed round-trips. Existing
constructors remain source-compatible through defaulted new fields.

Derived nested codecs carry these fields through clientInfo/serverInfo, discovery,
tool emission/receipt, local/remote catalogs, immutable call/task snapshots and saved
task contexts. Raw clientInfo validation now runs before request DTO decoding so
invalid supplied null/type/enum values cannot disappear into Option omission. Existing
tool/result validators continue protecting the corresponding receipt/emission paths.
Raw future fields remain untouched; known typed field coverage does not claim arbitrary
unknown-field retention. Tool descriptions retain their prior empty-string default.

No icon URI is fetched/rendered or assigned trust. Display titles never alias tool
names, advertise protocol capabilities, change authorization, or alter saved output
contracts. Hosts retain responsibility for safe rendering and display-name policy.

Evidence: sixteen tests in `src/display_metadata_tests.blood` cover direct/typed/raw
round-trips, absent versus explicit-empty values, both icon themes and optional fields,
request emission and typed server receipt, server discovery/ordinary/tool emission,
catalog/task persistence, invalid raw client/tool optionals, owned cosmetic snapshots,
and non-authoritative identity/capability behavior. All initial **eight regressions
failed** before implementation. Existing catalog/context byte bounds still count the
retained display data and continue passing their boundary tests.

## Resource/template/prompt/argument display metadata: fixed

Resource, ResourceTemplate and Prompt now preserve optional title/icons using the
shared typed Icon model. PromptArgument preserves optional title; its pinned schema
does not define icons, and the DTO does not invent them. Existing constructors remain
compatible through defaulted None fields. Empty titles and empty icon arrays stay
distinct from omission. Existing description/MIME/annotation/meta/required fields
keep their prior representations.

Derived nested codecs retain these fields through direct round-trips, checked typed
list receipt, full-catalog server emission and both pages of paginated results,
including nested prompt arguments. Existing raw validators still reject malformed
supplied null/type values before Option decoding could hide them; raw future fields
remain unchanged. Cosmetic changes are owned data and never change URI/template,
prompt or argument identity. No icon fetch/render or authority inference is added.

Evidence: twelve tests in `src/descriptor_display_tests.blood` cover each descriptor,
typed/raw receipt, actual server emission/pagination, absence versus explicit-empty
fields, typed constructors, owned copies, identity preservation and malformed nullable
optionals. All initial **eight regressions failed** before the DTO fields were added.

## Content-block annotations and _meta: fixed

Content.Text/Image/Audio/Resource/ResourceLink now retain defaulted optional annotations
and meta fields, encoded directly as annotations/_meta beside their existing type/data
fields. This initially used Option<Value> to preserve opaque hints, arbitrary valid
metadata values and exact numeric spellings; the typed annotation follow-up below
supersedes the annotation escape hatch without discarding unknown fields.
Missing fields remain omitted; explicit empty objects remain present. Embedded resource
metadata is not merged with wrapper metadata or transport/result fields.

The enum variants now require named construction for their formerly positional
single-field cases; affected call sites and the echo example were migrated. Existing
CallToolResult text/error helpers and all MCP wire tags remain unchanged. Normal
nested derives propagate retention through direct codecs, tool/prompt receipt and
emission, and completed task results decoded as typed content.

Existing wire-boundary validation remains authoritative: adding typed storage cannot
hide malformed metadata/annotations on emission, even for execution-error results.
Hints stay untrusted data, not capabilities, permissions or executable instructions.
At this stage this did not introduce a typed annotation submodel or preserve every remaining
resource-link display/numeric field.

Evidence: twelve tests in `src/content_metadata_tests.blood` cover all five variants,
direct/tool/prompt/task codecs, server emission, omission versus empty objects, nested
resource scope, named constructors, invalid typed metadata at emission, raw future
fields and non-authoritative capability behavior. All initial **eight regressions
failed** before the new fields were added.

## EventType title and metadata retention: fixed

EventType now includes optional title and meta fields with canonical title/_meta wire
names. Direct codecs, typed discovery, checked local/remote registry updates, journal
registration/discovery/restoration and immutable poll/stream snapshots preserve them.
Missing values remain omitted; explicit empty strings/objects remain present. Existing
constructors remain compatible through defaulted None fields.

Local validation checks retained metadata before storage, and raw discovery/restore
guards reject invalid supplied optionals before Option decoding could hide nulls.
Generic metadata-object validation shares the existing result profile: normative keys,
duplicate refusal, depth 64, 65536 nodes and 1 MiB encoded bytes, inclusive. Result
serverInfo still receives its additional context-specific value checks. Unknown event
metadata values stay opaque. Event titles do not alias names or authorize delivery,
and descriptor metadata never satisfies schemas inside occurrence data.

Existing requests retain metadata and payload schemas from transmission, while valid
refreshes affect only future bindings. Invalid setters, malformed/failed-decoder pages
and invalid journal snapshots leave the last valid registry/journal intact. Unrelated
progress and subscriptions continue normally.

Evidence: twelve tests in `src/event_metadata_tests.blood` cover direct/discovery/local
round-trips, poll/stream snapshots, actual journal emission/restoration, missing versus
empty fields, malformed optionals and duplicate metadata, rejected update isolation,
concurrent old/new payload schemas, owned caller data and non-aliasing display names.
All initial **eight regressions failed** before the new fields were added.

## Resource-link fields and exact size tokens: fixed

Content.ResourceLink now retains optional title/icons/description/mimeType/size along
with uri/name/annotations/_meta. Its display/MIME fields use Option, preserving explicit
empty values. Resource.size uses the same exact JsonNumber scalar as link size.
Normal nested derives carry these fields through direct content/list round-trips,
tool/prompt receipt/emission, and task-result decoding without extra wire wrappers.

JsonNumber syntax-checks numeric JSON and retains its token instead of converting
through f64 or u64. The pinned TypeScript size is number without an integer/minimum
constraint; signed/fractional/large/exponent values are therefore not narrowed by the
DTO. The scalar is representation, not arithmetic: equality compares token spelling.
Existing native schema and transport limits remain. Optional null/nonnumber values
are still rejected at the wire boundary before Option decoding could hide them, and
sizes/icons never trigger fetching, rendering or allocation from untrusted hints.

Evidence: twelve tests in `src/resource_link_fields_tests.blood` cover every new field,
direct/tool/prompt/task codecs, server emission, omission versus empty/zero, exact
numeric spellings beyond integer DTO ranges, typed constructors, malformed scalars,
nullable wire guards and Resource.size list emission/receipt. All initial **eight
regressions failed** before the new fields were added.

## Typed completion context and number-valued totals: fixed

CompleteParams.context now uses CompletionContext instead of raw Value. Its optional
arguments field is a vector of typed CompletionArgument string bindings with an
object-shaped codec, preserving order without unseeded hash-map insertion on peer
keys. None, empty context and explicitly empty dictionary remain distinct; empty and
Unicode string bindings survive. get_argument provides lookup without confusing
previously resolved variables with the current requested argument.

Raw validation precedes client allocation and server callbacks as well as direct
typed decoding. Invalid null/type values, duplicate names/members and nonstring
dictionary values cannot normalize into valid DTOs. Contexts use the shared inclusive
depth-64/32768-node profile and a 1-MiB encoded context limit, subject to transport
framing. Codecs retain the enclosing depth budget. Invalid local contexts consume
no ID or pending/progress route and leave existing subscriptions untouched. Generic
raw request/RequestContext.params retain future fields, while the DTO exposes known
fields only; context strings never supply capabilities or argument identity.

Completion.total now uses Option<JsonNumber>, removing the old unsigned integer
restriction without f64 rounding. The pinned TypeScript and existing structural
validator allow number-valued totals; no extra minimum/count relationship is invented.
This is a source-level DTO migration for context and explicit numeric constructors,
not an MCP wire-shape change. Existing ordinary Handler.complete dispatch uses the
typed context and preserves exact totals on emission.

Evidence: twelve tests in `src/completion_context_tests.blood` cover invalid direct
round-trips, client pre-allocation/server pre-callback refusal, valid omission/empty/
string dictionaries, standard handler integration, 256 rejected requests alongside
live subscriptions/progress, exact node/byte and enclosing-depth limits, duplicate
typed bindings, raw future data, non-authoritative context, and broad numeric totals.
The initial eight tests produced **6 failed, 2 passed** before implementation.

## Typed request-scoped logging: fixed

LoggingLevel and LoggingMessage now model the pinned optional/deprecated notification
surface, retaining all eight severities, arbitrary JSON data including null, optional
logger and metadata. Features.logging advertises the typed core capability only when
enabled. RequestMeta.log_level maps to the pinned per-request metadata key. Absence
suppresses emission; severity filtering is inclusive and never connection-global.
No logging/setLevel or unsupported client logging capability is added.

RequestContext.log/send_log use private request-time enabled/level snapshots rather
than public mutable callback metadata. Server.log supplies a stateless delivery helper.
Client.request_with_log_level explicitly opts in, overrides or removes per-call levels;
invalid raw levels fail before IDs/routes or server callbacks. Logging payloads use
strict required/optional/meta/subscription-ID and duplicate checks, with depth-64/
32768-node/1-MiB bounds. Data is opaque and cannot supply metadata/capabilities.

Generic notification receipt requires an active eligible logging opt-in; stamped
stream messages require an acknowledged matching stream. The pinned ordinary log
frame has no mandatory request ID, so exact attribution among multiplexed stdio RPCs
is not claimed. receive_log takes transport-associated request identity and checks its
specific snapshot, rejecting cross-request or late messages. Malformed logs do not
change request, progress, subscription or event state. Host transport association,
delivery lifetime and privacy remain application policy.

Evidence: seventeen tests in `src/logging_tests.blood` cover malformed metadata and
payload ingress, all enum/severity thresholds, null/opaque data, empty optionals,
explicit advertisement, legacy RPC refusal, server/context emission, typed per-call
override/removal, callback-mutation resistance, exact receive association, stream
metadata/acknowledgment, node/byte/depth bounds and 256 invalid notifications alongside
live subscriptions/progress. The initial eight tests produced **7 failed, 1 passed**.
The full example advertises logging and calls send_log; independent compiled stdio
interop checks absent opt-in, threshold suppression, delivery and non-sticky levels.

## Typed annotation models: fixed

Annotations now models optional audience (User/Assistant roles), exact JsonNumber
priority and advisory lastModified string. ToolAnnotations models optional title and
readOnlyHint/destructiveHint/idempotentHint/openWorldHint booleans. Content's five
variants and Resource/ResourceTemplate/Tool use these DTOs, not opaque annotation
fields. Optional false, empty arrays/strings/objects, omitted fields, negative zero,
long decimals and tiny exponent values retain their original meaning/spelling.
No hint defaults are injected and timestamp strings are not turned into stricter
date-format requirements. Hints do not authorize actions or confer trust.

Custom codecs reject invalid known types/ranges and duplicate fields, including
unknown nested values. Unknown annotation fields survive privately; extra/set_extra
provide owned access and atomic checked replacement, without shadowing typed fields.
Standalone profiles are depth 64 / 32768 nodes / 1 MiB plus enclosing limits.
Locally constructed priorities still need validation (direct encoding is infallible);
checked emission and receipt independently enforce the wire rules. Parent optional
codecs follow std.Json null-as-None behavior; protocol ingress checks raw annotations
and refuses explicit null before exposure, even for Empty/raw result decoders.

Evidence: twelve tests in src/annotation_models_tests.blood; the initial eight gave
**5 failures and 3 passing controls**. Tests cover invalid known types, exact range
boundaries, role lists, optional retention, duplicate ambiguity, future fields,
ownership/atomic setters, byte/node/depth limits and typed emission/receipt across
all content variants. Existing catalog/metadata regressions were migrated to typed
construction while retaining raw malformed-input and invalid-priority emission checks.

Verification after this increment: **538 development tests and 538 release tests
passed**, blood check passed, zero lint findings, both example builds passed, and
core/extension compiled stdio interoperability passed (the full example explicitly
checks typed tool hints/content annotations and request-scoped logging). Provenance
passed for all 27 bundled payload definitions; 270 selected offline upstream schema
cases and 10 sanitized regexp safety checks passed. These engine checks are separate
from the still-open final method/notification boundary review.

## Final bounded method/notification review: fixed

The [review](protocol-boundaries.md) compares all four pinned inventories against
dispatch, receipt and emission paths, including generic backends and native ingress.
The JSON inventory assigns all **39 unique names**: **37 non-HTTP/MRTR** surfaces,
and only events/subscribe/unsubscribe deferred with HTTP. The inventory guard checks
schema drift and evidence paths, not behavioral correctness by itself.

Fifteen tests in src/boundary_review_tests.blood cover the reproduced gaps; all of
the initial eight failed before fixes. Generic directory results now share Resource
page checks; discovery and Skills require complete cache policy; Skills metadata is
validated and retained in its DTO. Generic event list/poll results validate schemas,
shapes, timestamps/cursors and request event names. Initial stream frames must be
valid events/active for the request, and terminal stream metadata must name that
exact subscription. Optional fields, duplicates and metadata are checked before
progress/subscription acknowledgment/watch mutation. Any supplied progress stream
identity must match the request. Request parameter trees and extension-owned field
types are checked before callbacks, including directoryRead feature dispatch.

Malformed cancellation is silently dropped before host callbacks or subscription
closure. The native reader also needed a fix: it used to mark a callback cancelled
before Blood could reject invalid reason/metadata/duplicate fields. The compiled
interop regression reproduced that failure as missing subsequent progress. The
reader now preflights shape, metadata and duplicate/complexity bounds before the
out-of-band mutation; 33 native cases exercise the exact shipped source under
ASan/UBSan. Valid cancellation remains prompt and valid unknown fields remain data.

No known implementation item from the bounded non-HTTP checklist remains. This is
not a universal conformance claim or a guarantee about unknown future methods.
Generic backends still own application schemas the dispatcher was not given;
Journal/client descriptor checks, task ownership, host consent/authentication,
privacy and documented size/numeric profiles remain explicit. Streamable HTTP,
webhook delivery and HTTP authorization remain deferred. Schema engine tests do
not independently establish MCP method behavior; see the review's linked evidence.

Final verification: **553 development / 553 release tests passed**, blood check
passed, zero lint findings, both example builds and core/full compiled interop passed.
All 27 payload-definition provenance checks, 270 selected offline schema cases,
10 sanitized regexp checks, 33 sanitized native cancellation checks and the
four-schema 39-name inventory guard passed. At that audit checkpoint no commit or
push had been performed.

## Independent pre-publication review follow-up

The independent reviewer reproduced a remaining malformed-cancellation cleanup bug
in src/native_stdio.blood: the handler rejected the frame, but the runner still
called Native.finish and released a retained subscription's duplicate-ID record.
A later request could then reuse the live ID, yielding two results for one ID.
The runner now calls the same raw preflight through validate_cancellation before
releasing bookkeeping. The native fast path additionally enforces identical
params-rooted depth/node limits rather than only its enclosing envelope budget.

tests/native_stdio_lifecycle.py reproduced the failure against the old compiled
runner and passes with the fix: seven rejection cases preserve live-ID protection,
and a valid cancellation/reuse control succeeds. The native sanitizer suite adds
exact depth/node edge cases, increasing it from 29 to 33 checks. The user selected
MIT licensing for the SDK; vendored notices remain intact.

Independent re-review approved publication within the documented bounded non-HTTP
scope after rebuilding the full example and rerunning the 553 development tests,
33 sanitized cancellation checks, seven retained-ID cases plus valid reuse, and
three-schema full interop. The final publication gates also passed: 553 release
tests, check, zero lint findings, both example builds and core/full compiled interop.
