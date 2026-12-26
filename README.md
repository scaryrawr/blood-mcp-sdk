# Blood MCP SDK

Native Blood SDK for **[MCP 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28)**,
including the official **events, skills, and tasks extensions**. Uses Blood's `jsonrpc`
and `yaml` packages, with Blood JSON Schema validation, bounded ECMAScript regex
evaluation, stdlib SHA-256, and concurrent stdio input reading. No SDK C/C++ sources,
OpenSSL installation, or dependency FFI grants are required.

**Pre-alpha; not security-audited.** A first, JSON-response HTTP server is available;
long-lived SSE and HTTP authorization remain in progress. This is a
modern-protocol implementation, not a line-for-line Rust SDK port or a claim of independent
protocol certification. There is no legacy `initialize` handshake or `ping`.
See the [non-HTTP surface audit](docs/non-http-audit.md) for the method inventory,
validation boundaries, and remaining gaps; the feature table is not a completeness claim.

## Features

| Area | Implemented |
| --- | --- |
| Core | Stateless per-request metadata, `server/discover`, capability negotiation, standard version/capability errors |
| Tools | Input/output JSON Schema validation, structured results, text/image/audio/resource content, execution errors |
| Resources | Concrete and URI-template discovery, typed text/blob reads, binary byte helpers, application-defined template reads |
| Prompts | Discovery, typed arguments and messages |
| Utilities | Pagination, completions, monotonic opt-in progress, bounded origin/auth-context-isolated cache |
| MRTR | Server continuations and retry fields; client input callbacks, exact opaque-state replay, bounded automatic retry loop |
| Subscriptions | Acknowledgment-first delivery, filters, multiple IDs, resource/list/task notifications, cancellation, graceful closure |
| Events | Negotiated discovery, validated schemas/payloads, poll, replay, retention gaps, max-age, filtered push, heartbeats, deduplication/cursors |
| Skills | List/get, complete manifests, YAML frontmatter, directory reads, text/binary files, SHA-256 and origin-bound client verification |
| Tasks | Owner-isolated lifecycle, polling, input/update, terminal-state invariants, cancellation, notifications, TTL, transactional persistence/reload |
| Client | Typed replies, notification demultiplexing, extension opt-in, subprocess transport, request deadlines and cancellation |
| Server I/O | Basic/native stdio runners; optional loopback JSON-response HTTP adapter (not yet long-lived SSE) |

## Build and run

Requires **Blood 0.0.23** and its normal Clang 16+ build toolchain.
The concurrent reader is implemented for **Linux/macOS**; other platforms can use
the basic stdio runner. The SDK has no C++ or OpenSSL build/link requirements and
does not vendor a C regexp engine.

### HTTP server: first working increment

```sh
blood build mcp.http_example.main -o build/http-echo
./build/http-echo 8080
```

In another terminal:

```sh
curl -sS http://127.0.0.1:8080/mcp \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -H 'MCP-Protocol-Version: 2026-07-28' \
  -H 'Mcp-Method: tools/call' -H 'Mcp-Name: echo' \
  --data '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"echo","arguments":{"text":"hello HTTP"},"_meta":{"io.modelcontextprotocol/protocolVersion":"2026-07-28","io.modelcontextprotocol/clientCapabilities":{}}}}'
```

The example reuses the ordinary Echo handler. `mcp.HttpServer` supplies the checked,
transport-neutral HTTP request/response boundary; `transports/http` is a separate
`mcp_http` package integrating Blood's HTTP reactor. See
[`examples/http/main.blood`](examples/http/main.blood) for the concrete Endpoint
layer and persistent handler ownership, and [the HTTP checklist](docs/http-remaining.md)
for the remaining work. Stdio-only consumers need no direct HTTP dependency.

**Current scope:** POST with JSON responses, core tools/resources/prompts/completion
and ordinary MRTR through existing handlers. Origin is checked before body buffering;
present origins are denied unless explicitly allowlisted. Required mirrored headers,
strict Base64 name encoding and schema-declared `Mcp-Param-*` headers are validated
before callback dispatch. Batches, client responses, stdio cancellation notifications,
GET/DELETE streams and protocol sessions are not supported.

`HttpOptions.max_body_bytes` bounds incoming JSON (1 MiB default);
`max_response_bytes` separately bounds encoded replies (64 MiB default), including
Base64/envelope overhead. A 12 MiB binary-resource regression exercises replies above
JSON-RPC's default parser limit. Replies are still buffered, not streamed; choose
response and connection budgets appropriate to the host's memory capacity.

This is **not yet full Streamable HTTP**: the JSON adapter refuses subscription/event
streaming configurations rather than advertising unsupported delivery. Long-lived SSE,
stream-disconnect cancellation, CORS/preflight and HTTP authorization are not done.
The sample is loopback-only and unauthenticated. Do not expose it directly to the
Internet. Blood's HTTP/TLS dependencies are pre-alpha and unaudited; this runner
does not enable their TLS stack. Remote deployment needs established HTTPS termination
and application authentication/authorization, not self-reported MCP metadata.

### Stdio examples

```sh
blood test
mkdir -p build
blood build mcp.example.main -o build/echo
blood build mcp.demo.main -o build/full
```

`build/echo` is a small server with an `echo` tool, text `memory://hello`, binary
`memory://bytes`, and a `greet` prompt.
`build/full` demonstrates effectful handlers, all three extensions, live progress/cancellation,
and durable background task handles. It stores task state at `MCP_DEMO_TASKS` or
`build/demo-tasks.json`. The example principal is the configured local user, **not**
self-reported client metadata. It is an example, not a multi-user authorization service.
Its `emit` tool accepts an optional RFC 3339 `occurredAt` field to demonstrate delayed
upstream ingestion and occurrence-time replay limits.
Its `input-task` tool accepts `{"handleOnly":true}` to return a base-only creation
handle while retaining the complete pending-input details for `tasks/get`.

Every request is one compact JSON line with metadata, even the first request:

```json
{"jsonrpc":"2.0","id":1,"method":"server/discover","params":{"_meta":{"io.modelcontextprotocol/protocolVersion":"2026-07-28","io.modelcontextprotocol/clientCapabilities":{},"io.modelcontextprotocol/clientInfo":{"name":"example-client","version":"1"}}}}
```

Discovery is optional for core requests. Extensions require the server to advertise the
extension and the client to opt in on **each** relevant request:

```json
{"jsonrpc":"2.0","id":2,"method":"events/list","params":{"_meta":{"io.modelcontextprotocol/protocolVersion":"2026-07-28","io.modelcontextprotocol/clientCapabilities":{"extensions":{"io.modelcontextprotocol/events":{}}}}}}
```

## Server APIs

Implement `mcp.Handler` for catalogs and simple pure callbacks. Default methods cover
optional templates, completion, notifications, and extension routing. Enable only the
features you implement in `mcp.Features`.

- `server.handle_bytes` / `handle_str`: one unframed request, optional encoded reply.
- `server.handle_with(payload, callback)`: effectful operation callbacks. The callback
  receives mutable application state and `mcp.RequestContext`; its caller can provide
  filesystem, clock, network, or other Blood effects. It returns a protocol error or a
  typed `mcp.OperationResult`, including MRTR, task, and stream results.
- `mcp.stdio.serve`: basic runner, compatible with Blood's captured/simulated stdio.
- `mcp.stdio.serve_native_with`: native reader thread processes cancellation while a
  callback is executing. A tick callback delivers upstream events and task updates even
  when the client sends no new messages. Application callback dispatch is serialized;
  external work can use tasks or application-managed workers.
- `context.is_cancelled` / `send_progress`: cooperative cancellation and live progress
  on the native runner. Progress requires the request's `progressToken` and must increase.
- `server.publish`, `cancel_subscription`, `close_subscriptions`: filtered change delivery.
- `server.set_page_size`: catalog pagination (default 100, maximum 1000).

Provide `mcp.schema.Native.Pure` at the root for schema validation. For the concurrent
runner, also provide `mcp.stdio.Native.System`, `std.sys.Threads.Live`, and the ordinary
Stdio/Poll/Fs services (supplied by `std.sys.Host`). Fs is used only to inspect stdin
when Linux epoll cannot register redirected files/devices. The `Native` names are retained
for source API continuity; these are now Blood services/layers, not FFI boundaries.
Fetched consumers must declare `.Stdio`, `.Fs`, `.Clock`, `.Process`, `.Net`, and
`.Scheduler` on their `mcp` dependency edge: Blood checks all exported SDK code,
including unused I/O and persistence helpers. Runtime service provision remains
explicit; pure schema/digest calls need only `mcp.schema.Native.Pure`. No `allow_ffi`
grant is required. See [`examples/full/main.blood`](examples/full/main.blood) and its
manifest for wiring.

Tools are validated before invocation; invalid tool inputs return `isError: true` so the
model can correct them. Unknown names and missing resources use protocol error `-32602`.
If an `outputSchema` is present, successful tool results must include valid
`structuredContent`. Application output/schema errors do not become successful results.

List catalogs should be deterministically ordered. Cursors are opaque and bound to their
method; clients must not interpret them. Cacheable results default to immediately stale
(`ttlMs: 0`) and private. `CacheInfo` permits an application to publish a different policy.

### Content-block annotations and metadata

Every `Content` variant retains optional `annotations` and `meta` (`_meta` on
the wire): Text, Image, Audio, Resource, and ResourceLink. Annotations use
`Option<Annotations>`; metadata stays `Option<Value>`. Unknown annotation hints,
opaque metadata and exact numeric spellings remain intact. None is omitted;
Some(Annotations.new()) emits an explicit empty annotation object.
Receipt/emission still validates annotation shapes/bounds and metadata keys before
these untrusted values are exposed. Metadata never grants capabilities or permissions.

Content variants now use named construction because they have multiple fields:
`Content.Text { text: "hello" }` replaces `Content.Text("hello")`, and
`Content.Resource { resource: value }` replaces `Content.Resource(value)`.
The optional fields default to None, and CallToolResult.text/error helpers are
unchanged. For explicit metadata, use e.g.
`Content.Text { text: "hello", annotations: .Some(annotations), meta: .Some(meta) }`.
The embedded resource's own `_meta` remains separate from the wrapper's `_meta`.

`Annotations` also serves Resource and ResourceTemplate. It models optional
`audience: Vec<Role>` (User/Assistant), `priority: JsonNumber` (exactly in [0,1]),
and `last_modified: str`. Timestamps are advisory strings, not parsed dates.
`ToolAnnotations` models optional `title` and boolean `read_only_hint`,
`destructive_hint`, `idempotent_hint`, and `open_world_hint`. Omitted hints do not
get defaults inserted; explicit false, empty role lists and empty titles survive.

Create with `Annotations.new()` / `ToolAnnotations.new()`, then assign public
typed fields. Use `Annotations.decode(value)` / `ToolAnnotations.decode(value)`
to migrate raw JSON. Both retain unknown fields privately; `extra(name)` reads
them and `set_extra(name, value)` validates an atomic replacement. Setters cannot
shadow known fields. Call `validate()` for locally constructed data before direct
encoding; protocol receipt/emission validates regardless of the chosen result DTO.
Standalone annotation profiles are depth 64 / 32768 nodes / 1 MiB, also subject
to enclosing message bounds. Tool hints remain untrusted advisory data, never
consent, authorization, or evidence that a tool is safe.

These fields survive direct codecs, tool/prompt receipt and emission, and typed
decoding of completed task results. Existing content identity/data fields and flat
MCP wire tags remain unchanged. Other future fields still have the raw JSON route.

`Content.ResourceLink` also preserves optional `title`, `icons`, `description`,
`mime_type` (`mimeType`) and `size`, alongside uri/name/annotations/meta. Display and
MIME strings use Option, so explicit empty values remain distinct from omission.
`size` uses `Option<JsonNumber>`, also available as `Resource.size`.
`JsonNumber.parse("0.125")?`, `from_u64`, and `from_i64` create syntax-checked numeric
tokens without float/integer conversion; `text()` returns the original spelling.
Fractions, signed values, large integers and exponent forms are not narrowed to u64
or rounded through f64. The pinned TypeScript defines size as number without an extra
minimum/integer constraint. JsonNumber is a wire representation, not an arithmetic
type; equality compares preserved spelling, and existing wire/schema-engine limits
still apply. Sizes and icon URLs remain untrusted hints, never fetch/allocation rules.

### Typed resource contents

`ReadResourceResult.contents` contains `ResourceContents.Text(TextResourceContents)`
or `.Blob(BlobResourceContents)`. Both encode directly as the standard MCP object
with `uri`, optional `mimeType` / `_meta`, and `text` or `blob`; there is no extra enum
tag or wrapper on the wire. Empty text and empty blobs remain distinguishable.

- `ResourceContents.from_text(uri, text, mime_type)` builds text contents.
- `ResourceContents.from_bytes(uri, bytes, mime_type)` builds standard base64 blob
  contents, even when those bytes happen to be valid UTF-8.
- `as_text()` / `as_blob()` return optional text / **encoded base64** strings;
  `bytes()` returns UTF-8 text bytes or decoded binary bytes.
- Match `.Text(value)` / `.Blob(value)` for direct access to the URI, MIME type,
  metadata, and representation-specific fields. `uri()` is a common accessor.

**Source API change:** replace the old `ResourceContents { uri, text, ... }` literal
with `from_text` (or `.Text(TextResourceContents { ... })`), and `.text` reads with
`as_text()` or a variant match. Existing text JSON—including empty text and embedded
NUL/Unicode—is unchanged. `skills.Catalog.read_typed` uses this same model; its existing
generic `read` API still returns a JSON value with the same served bytes.

Typed and generic `resources/read` server results are checked before emission, and
client results before exposure regardless of the requested decoder. The SDK requires
an unambiguous single text/blob representation, a nonempty URI, correctly typed
optional fields/object metadata, and strict standard RFC 4648 base64 for blobs.
Invalid content cannot leak a partially serialized batch. A malformed terminal reply
releases only its matched pending/progress route, preserving unrelated subscriptions.
The standalone JSON codec validates on decode; direct construction/encoding does not
replace `validate()` or the protocol-boundary checks.

## Typed display metadata

For overall progress beyond this metadata API, see the short
[remaining non-HTTP checklist](docs/non-http-remaining.md) and its linked detailed audit.

`Implementation` now preserves optional `title`, `icons`, `description`, and
`website_url` (`websiteUrl` on the wire). `Tool` preserves optional `title`, `icons`,
and `meta` (`_meta`), alongside its existing description, annotations, and schemas.
Existing name/version/tool constructors remain valid because the new fields default
to None. Explicit empty titles and icon arrays remain distinct from omitted fields.

`Resource`, `ResourceTemplate`, and `Prompt` also preserve optional `title` and
`icons`, while `PromptArgument` preserves optional `title` (the protocol does not
define argument icons). The same nested `Icon` type is reused. These fields survive
typed list receipt, server catalog emission and pagination, including nested prompt
arguments. They do not replace resource URIs, URI templates, prompt names or argument
names, and existing constructors continue to work with omitted display fields.

Icons use `Icon { src, mime_type, sizes, theme }`, with optional members represented
by Option and `IconTheme.Light` / `.Dark` encoded as `"light"` / `"dark"`. For example:

```blood
let icon = mcp.Icon { src: "custom:logo", mime_type: .Some("image/png"),
    sizes: .Some(["any"]), theme: .Some(.Light) }
let info = mcp.Implementation { name: "example", version: "1", title: .Some("Example"),
    icons: .Some([icon]) }
```

The same typed fields round-trip through clientInfo/serverInfo, discovery, tool lists,
catalog snapshots and saved tool-task contexts. Wire boundaries validate supplied
values before nullable DTO decoding can hide malformed null/type values. Raw results
continue preserving unknown future fields; typed records preserve the known fields
they represent. Display metadata is never fetched, rendered, used as a tool alias,
or treated as authority by the SDK. Hosts own URI trust, safe image rendering, and UI
fallback policy; schema/profile and request/task identity rules remain unchanged.

## Client APIs

### Optional per-request logging

The pinned optional/deprecated logging surface is now typed: `LoggingLevel` has the
eight syslog severities from Debug through Emergency, and `LoggingMessage` retains
level, opaque JSON data (including null), optional logger and metadata. Enable
`Features { logging: true, ... }` to advertise `capabilities.logging: {}`. Disabled
servers do not emit through the typed API. There is no `logging/setLevel` method.

Clients opt in separately on each request with
`request_with_log_level(method, params, .Some(.Warning))`; None removes a per-call
opt-in. Raw `_meta["io.modelcontextprotocol/logLevel"]` remains supported and checked.
`RequestContext.log(message)` constructs an allowed sans-I/O notification, while
`send_log(message)` sends through the stdio runtime. `Server.log(meta, message)` is
the stateless helper for application-managed delivery. Missing opt-in suppresses all
messages; severity thresholds are inclusive. Callback edits to public metadata cannot
enable logging or lower the private captured threshold. No connection-global level is
retained, and logging content does not grant capabilities or execute instructions.

`receive_notification` validates logging shape, metadata, duplicate/complexity bounds
and active opt-ins before exposure. Stream-stamped messages require a matching active
acknowledged opted-in stream. The pinned frame has no mandatory request ID for ordinary
logs, so generic multiplexed stdio receipt can only establish that an eligible active
request exists. Use `receive_log(payload, originating_id)` when the transport supplies
the actual request association; it validates against that exact request's snapshot.
Late logs are rejected after opt-ins finish. Data remains opaque JSON; root metadata
does not get merged into it. Limits are depth 64 / 32768 nodes / 1 MiB per log message,
subject to transport limits. Applications own log privacy and delivery lifetimes.

### Non-HTTP boundary coverage

The [pinned boundary review](docs/protocol-boundaries.md) records all 39 unique
method/notification names, with 37 implemented non-HTTP/MRTR surfaces and two
webhook methods deferred with HTTP. Generic extension backends use the same checked
payload boundaries; choosing raw JSON or Empty decoding does not disable them.
Malformed notifications are rejected before host exposure or watch mutation, and
the native concurrent cancellation path independently validates before acting.

This closes the bounded non-HTTP checklist, not exhaustive conformance or arbitrary
future-extension support. The review distinguishes protocol checks, bounded
numeric/size profiles, low-level raw APIs and application-owned policy. Hosts still
own authentication, consent, callback lifetimes, peer isolation and log privacy.

### Other client surfaces

Completion requests use typed `CompleteParams.context: Option<CompletionContext>`.
`CompletionContext.arguments` is `Option<Vec<CompletionArgument>>`: ordered string
name/value bindings that encode as the protocol's JSON object, not an array. This
avoids hashing untrusted keys while preserving empty strings and dictionary order.
For example, `CompletionContext { arguments: .Some([CompletionArgument {
name: "language", value: "en" }]) }` encodes as `{"arguments":{"language":"en"}}`.
Use `get_argument(name)` for lookup and `validate()` for standalone configuration.
Missing context, `{}`, and `{"arguments":{}}` remain distinct. The requested
`argument` stays separate from these previously resolved values.

Malformed/null contexts, nonstring binding values, duplicate names and excessive
complexity are rejected before client ID/pending allocation and before server handler
dispatch. The bounded profile is depth 64 / 32768 nodes / 1 MiB encoded context JSON,
subject to the whole-frame transport limit. Generic raw requests retain future context
fields; the typed DTO exposes the defined string dictionary. `Completion.total` now
uses `Option<JsonNumber>` rather than u64, preserving the pinned number domain exactly;
replace `total: .Some(1000)` with `.Some(JsonNumber.from_u64(1000))` where needed.

`events.EventType` also preserves optional `title` and `meta` (`_meta`) through typed
events/list results, client/router registries, journal discovery/snapshots and pinned
poll/stream descriptors. None is omitted, while explicit empty titles and metadata
objects remain present. Descriptor names—not display titles—remain event identities.
Local registration, remote discovery and journal restoration validate retained
metadata, including keys, duplicates and the shared bounded metadata profile; invalid
updates cannot replace active bindings. Metadata is never merged into occurrence data
or used to authorize delivery or alter capabilities.

`mcp.Client` builds requests with fresh protocol/client metadata and correlates typed replies.
Request-building APIs (including the core helpers and `extension_request`) and
`NotificationRouter.register` require `mcp.schema.Native`, so the generic request
path cannot bypass event argument/schema binding. Provide it at the application root.
Core MRTR input maps are shape-validated before server emission, client exposure, or
any retry callback. Malformed batches cannot trigger an earlier host callback or
allocate a retry ID. Empty maps and state-only continuations remain supported.
Each pending request retains the exact client capabilities sent in its metadata.
Incoming MRTR inputs, task creation/get inputs, and task notifications are checked
against that immutable request (or listen-request) snapshot before exposure,
including when using a raw JSON decoder. Later capability upgrades cannot authorize
earlier inputs; later downgrades do not invalidate inputs the request allowed.
Retry separately rechecks current capabilities before invoking host callbacks.
Standalone `NotificationRouter.register` callers must supply the actual transmitted
`_meta` declaration; peer notification metadata cannot upgrade it. Rejected matched
replies release pending/progress state, while rejected task notifications leave the
subscription and unrelated pending requests intact.
It starts with **no optional capabilities**. Call `set_capability` only for host handlers
you implement. After receiving discovery, call `enable_extension` explicitly; an extension
not advertised by the server cannot be enabled.
Capability declarations are checked before storage/emission and at request receipt.
Known core subsettings must have their schema-prescribed object/boolean types;
experimental and extension maps require object-valued entries. Extension identifiers
follow the core metadata-key grammar with a mandatory prefix. Events `listChanged`
and Skills `directoryRead` are booleans; Tasks settings must be empty. Skills
advertisements also require Resources support. Unknown core fields and open extension
settings remain supported. Ambiguous duplicate members are rejected, with validation
bounded to 64 nested levels, 65,536 nodes and 1 MiB of encoded capability JSON.
Invalid setters leave prior state intact, and invalid local requests consume no ID.
Discovery capabilities are checked even for raw result decoders and committed only
after the caller decoder succeeds; malformed refreshes preserve the previous catalog.
All successful client replies pass common result-envelope checks before variant
dispatch, typed/raw decoding, or catalog updates. Supplied `_meta` must be an object
with valid metadata keys; supplied `io.modelcontextprotocol/serverInfo` requires
string name/version and well-typed optional title/description/website/icons fields.
Omitted metadata and server identity remain valid, and self-reported identity never
grants trust. Duplicate result/metadata members are rejected. Metadata validation has
inclusive limits of depth 64, 65,536 nodes and 1 MiB encoded JSON; these limits apply
to `_meta`, not resource bytes or other result payloads. Matched invalid replies
release pending/progress state without disturbing unrelated subscriptions.

Server dispatcher results use the same common envelope validator before emission.
Generic extension backends must supply valid metadata and, if present, a complete
result discriminator; malformed supplied fields become `-32603` rather than being
silently repaired. Valid custom metadata is retained while SDK serverInfo is inserted.
Raw client results retain unknown fields unchanged; typed metadata breadth remains
limited to the fields represented by each DTO. Common envelope validation does not
replace method-specific payload checks, duration codecs, or notification validation.

`tools/list`, `prompts/get`, and `completion/complete` have shared method-level
payload checks before client exposure (including raw/`Empty` decoders) and server
emission. Tool pages check required cache/pagination fields, descriptor types,
object-root input schemas, object-valued output schemas and schema validity. The
server checks its entire tool catalog before pagination, not just the visible page.
Tool descriptions remain optional. Prompt replies check message roles and every
content variant, annotations, strict standard-base64 media and embedded resource
text/blob integrity. Completion replies require string values, at most 100 entries,
and well-typed optional fields. Nested duplicate members and invalid metadata keys
are rejected; whole-payload validation shares the schema engine's depth-64/32768-node
bounds. Raw future fields remain intact and annotations remain untrusted hints.
MRTR/task variants are handled separately and are not mistaken for completed payloads.
Malformed backend data yields `-32603`; matched malformed replies yield local
`InvalidResponse` after releasing only their pending/progress state. These checks
do not make the remaining typed APIs lossless or validate every other method body.

The same shared checks cover `resources/list`, `resources/templates/list`, and
`prompts/list`: required arrays/cache fields, optional cursors, descriptor field
types/icons/annotations/metadata, and prompt argument names/types/required flags.
Missing template arrays cannot silently become defaulted empty pages. The server
checks complete resource/template/prompt catalogs before pagination. Resource and
ResourceTemplate now retain optional `annotations` and `meta`, and Prompt retains
optional `meta`; these fields remain untrusted data. Valid empty pages, fractional
cache TTLs, unknown raw fields, and legacy absent result discriminators are supported.
URI/URI-template formats remain schema annotations, not network reads or expansion.

Completed `tools/call` replies now share the content-block checks used by prompt
results. `content` is required; optional `isError` must be boolean even for raw and
`Empty` decoders. `isError: true` remains a tool execution result, not a protocol
error, and never bypasses content/metadata/byte validation. `structuredContent` may
be **any JSON value**, not just an object: the shared duplicate/depth/node limits
apply without interpreting its application-owned keys. The built-in CallToolResult
codec preserves presence: `None` means omitted, while `Some(Value.Null)` means an
explicit JSON null, including after typed receipt and serialization. Valid empty
content and all structured JSON categories remain supported. Existing server-side
successful-output schema checks remain separate from the generic payload validator.

Valid `tools/list` replies now populate a client-owned tool catalog, committed only
after the whole page and the caller's decoder succeed. Pages upsert names and do not
remove tools absent from a partial/empty page. `Client.set_tools(descriptors)` provides
an explicit checked replacement/clear API for host-retained catalogs. Catalogs reject
ambiguous duplicate names and have inclusive bounds of 1024 descriptors / 4 MiB of
encoded retained descriptors. Structural checks are batched within the schema engine's
existing instance limits; invalid local replacement is atomic and consumes no RPC ID.

Each `tools/call` request captures its known descriptor before ID allocation. A
successful completed reply with a bound outputSchema must supply structuredContent
that satisfies that exact schema, independently of typed/raw/Empty decoding. Catalog
refresh, replacement or removal cannot weaken or strengthen a pending call's binding.
Explicit JSON null counts as a supplied value. Tool execution errors retain the same
policy as server emission: they may omit structured output, but all payload checks
still run. Failures are local InvalidResponse after matched pending/progress cleanup.

Unknown tools and descriptors without an outputSchema remain callable; discovery is
not a mandatory handshake, and later discovery cannot retroactively constrain a call.
Each MRTR retry is a new RPC request and captures the catalog current at that request.
Task handles now retain an originating contract across the asynchronous lifetime as
described below. Keep catalogs scoped to one host-assigned peer/auth context and refresh them explicitly on list-change events;
tool names, annotations and self-reported identities do not grant trust or permissions.

Accepted asynchronous handles retain their originating method and request-time tool
descriptor, when known, by task ID and original `createdAt`. Known tool results in creation handles, `tasks/get`
replies, and task notifications must be completed CallToolResult payloads satisfying
the originating successful-output schema, even after catalog removal/replacement.
Any supplied result is checked, including on a nonterminal status. Base-only terminal
creation handles remain valid without an eager read; later detailed results are checked.
Unknown/schema-free origins are never assigned constraints from a later catalog.
Conflicting reuse of a task ID or changes to its original creation identity are rejected.

Resource and prompt tasks validate supplied results as completed `resources/read`
and `prompts/get` bodies respectively, using only the retained method—not fields or
metadata in the result. Resource checks cover cache fields, text/blob representation,
strict bytes and metadata; prompt checks cover messages, roles and every content
variant. Both get replies and notifications share these checks, including supplied
results on nonterminal statuses. The resource validator is pure rather than routing
large bodies through the schema engine's smaller instance-byte limit, so configured
large binary resource replies continue working for direct reads and task results.

Task contexts survive terminal observations and are never silently evicted. The client
retains at most 1024 origins / 8 MiB of encoded context data, including unknown origins;
new handles beyond those limits fail closed without losing older contexts. Use
`task_tool_context(task_id)` to save an owned `ToolTaskContext` alongside the handle in
trusted peer/auth-scoped storage, then `restore_task_tool_context(context)` on a fresh
client before resuming. Do not reconstruct an old context from today's tool catalog.
For resource/prompt tasks, save `task_method_context(task_id)` as a `MethodTaskContext`
and resume with `restore_task_method_context(context)`; only the two supported
originating methods are accepted and existing bindings cannot be changed.
`forget_task_origin(task_id)` explicitly ends local validation for a task the host will
no longer use; active task operations/listeners and potentially creating RPCs prevent
release. It does not cancel the remote task. Restore the original context before reuse;
without a retained/restored origin, the existing generic task checks apply. Contexts,
timestamps and task IDs are validation data, never ownership or authorization evidence.

Task durations and event replay ages accept equivalent integer numeric spellings
such as `1000`, `1000.0`, `1e3`, and negative zero, without floating-point rounding.
Tasks retain `0..9007199254740991` and nullable TTL; replay ages retain `u64` bounds.
True fractions in these integer-only fields remain invalid.

Cache TTLs and event scheduling intervals instead use exact `mcp.Milliseconds` values,
including fractions permitted by the pinned TypeScript definitions (their generated
JSON schemas incorrectly narrow these fields to integers). `CacheInfo.ttl_ms` and
`events.PollResult.next_poll_ms` now use this type; `CacheInfo` is no longer Copy.
Construct integer values with `Milliseconds.from_u64(1000)` or fractions with
`Milliseconds.parse("1.5")?`. `as_integer()` returns None rather than rounding a
fraction. All values remain bounded to `0..u64.MAX`; heartbeat grants/suggestions
require at least 1 ms, and local Streams grants remain at most 300000 ms.

Cache expiry and `events.Streams.open_with_interval(..., heartbeat)` use the retained
exact threshold. Existing integer `Streams.open` delegates to this fractional-capable
API. `Milliseconds.elapsed(elapsed_ms)` supports host scheduling with integer clock
ticks, without converting absolute timestamps or durations to floating point or
rounding the interval into u64. A 1.5-ms interval is not due at an elapsed tick of 1;
it is due at 2. Clock resolution still belongs to the host. Arbitrarily tiny positive
durations do not underflow to zero, and near-integer bounds are checked exactly.
Typed integer values serialize canonically; fractions retain their decimal/exponent
form, and raw received results remain unchanged. Extensions can use Milliseconds
fields with normal JSON derives; integer-only adapters can share `duration_integer`
and `read_duration_record`. These checks cover receipt/emission, flattened results, cache use,
stream scheduling and task reload without disrupting unrelated pending work.
Elicitation sub-capabilities are mode-specific: URL-only clients cannot be asked for
forms, and form-only clients cannot be asked to open URLs. For compatibility only an
empty `elicitation: {}` declaration implies form support; omitted request `mode` also
means form. The shared server/client validator checks the complete input-request batch
before any fulfillment callback or retry-ID allocation, and requires object-valued mode settings.
Sampling requests that provide either `tools` or `toolChoice` require an explicit
`sampling: {"tools": {}}` capability. Presence is decisive: empty tool arrays,
default/empty choices, and `mode: "none"` still require it. Plain `sampling: {}`
supports requests without those fields; null, boolean, string, numeric, or array
subsettings are rejected as malformed declarations (`-32602` on server receipt or
local `InvalidParams` during configuration), not treated as missing support. The shared validator enforces support before
MRTR/task-input emission and before any SDK retry fulfillment callback. Missing
support yields `-32021` with `requiredCapabilities: {"sampling":{"tools":{}}}`
on the server, or a local `InvalidResponse` before callback/ID allocation in retry.
Task delivery checks each listener's retained capabilities: only an incompatible
listener gets a terminal error; compatible and unrelated subscriptions continue.
Skills directory reads additionally require the server's current Skills settings to
contain the boolean `directoryRead: true`. Both `request` and `extension_request`
reject directory reads locally when this setting is absent or false, before allocating
a pending request; malformed advertisements are rejected during discovery itself.
Ordinary skill discovery and file reads remain available for valid settings.

- Core helpers: `discover`, `list_tools`, `call_tool`, `list_resources`, `read_resource`,
  `list_prompts`, `get_prompt`; `request` covers completion, pagination, and custom methods.
- `extension_request` covers events/skills/tasks with negotiation checks.
- `receive<T>` returns `Received.Complete`, `.InputRequired`, or negotiated `.Task`.
  Unknown result types are rejected; an omitted legacy result type is treated as complete.
- `retry` gathers MRTR input only through an explicit host callback and validates every
  fulfilled response with the same method-specific validator used by task updates.
  Sampling/roots result shapes and accepted form schemas are checked; declined, cancelled,
  and URL-mode elicitation cannot include form content. Invalid callback results are rejected
  locally before allocating a retry ID. Valid retries echo exact opaque state under a fresh ID.
- `run` performs this retry loop with a configurable **1–64 round** ceiling.
  A failed exchange or response-processing round removes only its owned pending RPC
  and notification route, preserves the original error, and leaves the client reusable.
  Cleanup does not retry a broken transport or try to send a cancellation on it.
- `receive_notification` validates stream acknowledgment order, filters, active progress
  tokens, and IDs. Event occurrences are deduplicated within a bounded 1024-ID window per
  stream; `event_cursor` exposes the latest position for host persistence.
  A validated `notifications/events/terminated` is delivered to the host and releases
  both that stream's pending RPC and notification watch. Late frames are rejected;
  recoverable `notifications/events/error` does not end a stream. Persist cursors as
  events arrive, since terminal cleanup removes the active watch's cursor state.
- `cancel` forgets an active request and encodes a stdio cancellation notification.
- `stdio.ProcessConnection` launches/reaps a subprocess with stderr kept separate, bounds
  frame buffering, demultiplexes notifications, and sends cancellation on request deadline.
  Its sequential exchange API does not silently consume an unrelated response; applications
  implementing parallel exchanges can use `send`/`read` with the sans-I/O client/router.

The default client reply limit is 1 MiB and the pending limit is 128. Use
`Client.with_max_reply_bytes` and an appropriate framing limit for large skill files.
Allow for base64 expansion (roughly 4/3) plus the JSON envelope for binary data. The
initial response peek uses that configured limit rather than JSON-RPC's default
16 MiB ceiling, and rejects oversized frames before copying data or removing routes.
`ProcessConnection` is linear: close it with a grace period or abort it on all exit paths.
See [`src/process_client_tests.blood`](src/process_client_tests.blood) for working examples.

`jsonrpc.Error.kind == .RemoteError` identifies a peer protocol error. Local transport,
deadline, parsing, and validation failures are distinct; they are not invented peer error codes.

## Extension backends

Enable an extension using `server.enable_extension(id, settings)` **after wiring its backend**.
Route extension calls through an effectful operation callback or `Handler.extension`.

### Events — `io.modelcontextprotocol/events`

`events.Journal` registers event types, validates arguments and payloads, retains stable
upstream event IDs, and provides bounded cursor replay. `Journal.handle` implements
`events/list` and `events/poll`. `events.Streams` implements `events/stream`: active-first
delivery, occurrence notifications, retention-gap signaling, heartbeat cursors, and closure.
An application-supplied predicate filters/re-authorizes events at delivery.

Clients load descriptors by receiving `events/list` replies (use `events.ListResult`
for typed pages), or explicitly call `Client.set_event_types` /
`NotificationRouter.set_event_types` with descriptors from a host-retained catalog.
All descriptors and both schemas are validated before installation. Lists upsert each
valid page atomically, without treating an empty/partial page as removal of other
types; explicit `set_event_types` replaces the registry atomically. Duplicate names
within a page/update and registries over 1024 types are rejected. Registry updates
commit only after page validation and the caller's result decoder succeed.

Every `events/stream` and `events/poll` request must name a registered descriptor,
support the selected delivery mode, and supply arguments satisfying its `inputSchema`.
Failures occur before allocating a request ID. Each request captures its descriptor:
later catalog updates or removal cannot weaken/rebind an existing stream or pending
poll. Occurrence `data` is validated against that captured `payloadSchema` before
duplicate suppression, ring/cursor changes, or exposure of a complete poll result.
Failures leave the stream active and its ID available for a corrected occurrence.
Transport `_meta` cannot satisfy properties required inside `data`; schema-local
references retain their original scope. No event stream can silently fall back to an
unchecked schema. Remote descriptors may advertise webhook, but selecting unsupported
poll/push modes fails locally; this adds no webhook/HTTP transport implementation.
Descriptor validation is not authorization. Keep a client/catalog scoped to one
host-assigned peer and authorization context, not self-reported server metadata.

Incoming active, heartbeat, and recoverable-error frames are completely checked
before changing a stream's acknowledgment or cursor. Required fields, metadata/ID
shape, duplicate control/metadata/error members, nullable string cursors, boolean
`truncated`, positive integer heartbeat grants, and error bodies are validated first.
Malformed frames leave acknowledgment, cursors, deduplication, pending RPCs, and
unrelated subscriptions unchanged. Explicit null cursors and valid repeated active
frames (including gap resets) remain supported. Recoverable errors neither move the
cursor nor close the stream. Heartbeat grants and error codes are checked as exact
JSON integers, including equivalent decimal/exponent spellings, without floating-point
rounding or narrowing the server's grant to a local timer representation.
Event error `data`, when present, must be an object per the pinned Events prose;
this is not a restriction on arbitrary JSON error data in the Tasks extension.
Terminal errors share these metadata/error checks before removing their stream.

Incoming push occurrences likewise validate required fields, unambiguous routing
metadata, the RFC 3339 timestamp, and any supplied cursor before duplicate suppression
or deduplication/cursor mutation. Invalid occurrences—including malformed repeats of
already-seen IDs—return `InvalidResponse` without reserving or evicting an ID, rotating
the bounded deduplication ring, moving a cursor, or affecting another stream. A later
valid occurrence with the same previously rejected ID is still delivered. Stream-name
and acknowledgment checks also precede ID reservation. Nullable/opaque string cursors
and omitted cursors remain supported; omission and null retain the existing no-resume
cursor (`None`) behavior. Timestamp validation uses the same bounded
`std.time.parse_rfc3339` parser as journal ingestion, and the original timestamp,
payload, metadata, and extension fields are forwarded unchanged to the host.

Occurrence timestamps are validated as RFC 3339 before insertion, and again when
restoring snapshots. Replay `maxAgeMs` uses the timestamp's UTC instant, not ingestion
time; equality at the age boundary is retained. Journal polling takes Unix epoch
milliseconds. Push replay fixes the age floor and backlog positions at stream open,
so later pumping does not age out an already-selected replay or impose a rolling
ceiling on live arrivals. A null cursor ignores `maxAgeMs`, as specified.

Only **poll and push** are advertised. Webhook delivery is optional in the extension and
is excluded with HTTP. Persist `Journal.snapshot()` using application storage when replay
must survive process restarts. `Journal.restore` requires `mcp.schema.Native` and
returns a journal only after checking descriptor schemas/delivery, occurrence types,
payload schemas and timestamps, unique descriptor names and retained event identities,
limits, and sequence/counter consistency. Nonempty entries must be a contiguous,
positive retained suffix ending at `next_sequence - 1`; a removed prefix is permitted,
but interior gaps, reordering, duplicates, and invented trailing positions are not.
An empty journal must have `next_sequence: 1`. An exhausted `u64` counter is valid
stored state but rejects fresh appends without overflow. Timestamp/arrival order need
not be monotonic. Invalid snapshots are rejected without sorting or renumbering them,
so saved replay cursors are not silently rebound. Root state fields and each descriptor's
`delivery` must be explicit rather than filled in from constructor defaults.
Registration and restoration share the same descriptor guards: delivery is a unique
nonempty poll/push subset, and EventType input/payload schemas are objects as required
by the pinned extension (the general JSON Schema evaluator still supports booleans).
Clients own/persist subscription
configuration and cursors. Event payloads are **untrusted data**, never executable instructions.

### Skills — `io.modelcontextprotocol/skills`

`skills.Catalog.register` takes the exact files the server will serve. It parses and preserves
frontmatter, checks the parent-directory/name relationship, rejects unsafe paths, and builds
a complete manifest from the bytes (up to 512 files / 16 MiB per skill). `Catalog.handle`
implements list/get/directory/read routing, including pagination and cache fields.

`skills.Approval` binds a retained entry to a **host-assigned server origin**. Its `resolve`
permits only manifest files; `verify` checks byte size, stdlib SHA-256, and field-by-field
frontmatter consistency on every use, including cache hits. Changed content requires entry
refresh and renewed host approval. Construct it with `Approval.new(origin, entry)`;
its retained origin/entry fields are private immutable snapshots, with `origin()` and
`skill_uri()` accessors. The host must acquire consent before constructing an
approval; reading `SKILL.md` never activates a skill, grants tools, or approves nested skills.
Dynamic remote skills are rejected by this manifest-verification path unless the host
implements separate per-read consent. Names alone are never identity or cache/approval keys.

`skills.decode(value)` and `skills.validate(entry)` check remote entries structurally;
`skills/get` and `skills/list` server emission/client receipt use the same validation,
including raw JSON decoders. Approval construction, resolution, and verification
validate the **whole** entry, not just the requested file. Static manifests require
exactly one top-level `SKILL.md` entry, unique in-root file URIs, `sha256:` plus 64
lowercase hex digits, unsigned-decimal byte sizes, at most 512 files, and at most
16 MiB total declared size (checked without overflow). Empty supporting files and
nested supporting `SKILL.md` files remain supported. Frontmatter name/description
and the final root-directory name must agree; names alone are not unique skill IDs.
The literal-path profile rejects dot traversal, encoded aliases, backslashes,
query/fragment/control/whitespace URI forms, and root-prefix lookalikes rather than
normalizing them across an approval boundary. Other URI schemes are allowed without
resolving their authority or assigning them trust.

Structural validation does not fetch files, verify their bytes, prove that a remote
server listed every file, obtain consent, or activate a skill. The held manifest is
authoritative for permitted file reads; byte/digest/frontmatter checks still run on
every actual use. `"dynamic"` remains valid discovery data, but cannot create a
content-bound approval through this API.

### Tasks — `io.modelcontextprotocol/tasks`

`tasks.Store` implements owner-checked get/update/cancel, outstanding input-response matching,
TTL expiry, and immutable terminal states. `Store.handle` routes the three task methods.
There is deliberately no obsolete `tasks/result` or `tasks/list` method.
Detailed completed tasks require an object-valued `result` (including an empty object); null,
scalars, arrays, and missing results are invalid. The same validator protects restored
snapshots, `tasks/get`, notification publication, and incoming task notifications.
Invalid publication fails before any subscription is changed.
An `input_required` detailed task must contain a nonempty object of at most 32 supported input
requests. Restoration and receipt validate each request's method, parameters, sampling
messages/content, elicitation fields and requested schema, and roots parameter shape.
String/array maps, malformed entries and unknown input methods are rejected before use.
`tasks/get` backend results and client replies are checked as detailed tasks before
serialization or exposure, even when the caller receives raw JSON or `Empty`.
`tasks.decode_detailed(value)` exposes the same check for custom adapters. It checks
required/base fields, raw optional-field types, duplicate top-level fields, and all
status-dependent result/error/input requirements. Task durations use the SDK's
unsigned-decimal integer codec and must be within `0..9007199254740991`; `ttlMs`
is required and may be null, while a present `pollIntervalMs` cannot be null.
Malformed backend task data yields `-32603`; malformed client replies yield
`InvalidResponse` after releasing the matched pending RPC and progress route.
Unrelated requests and subscriptions are preserved. Arbitrary object-valued completed
results, the pinned Tasks schema's arbitrary JSON error `data`, and extension fields
remain supported.

**Creation handles are not detailed tasks.** Server `OperationResult.Task` emission
and client `Received.Task` receipt use `tasks.validate_creation` /
`tasks.decode_creation`, respectively. Any status—including `completed`, `failed`,
or `input_required`—may omit `result`, `error`, and `inputRequests` from the handle.
Fetch `tasks/get` for the detailed state. Supplied optional details still undergo
shape validation; omitted fields are not equivalent to explicit null or malformed
values. Supplied input requests still require their corresponding client capabilities
before server serialization. `tasks.creation_result` now validates before encoding
and requires `mcp.schema.Native`. The shared `tasks.Task` struct and existing
`OperationResult.Task` / `Received.Task` variants are unchanged. Detailed validation
for get, persistence, publication, and notifications remains strict.

`Store.request_input` preserves an immutable, per-task history of up to 4096 lifetime
input keys (at most 32 may be pending at once). Only an unchanged, still-pending
request may repeat its key. Answered or withdrawn keys cannot be reused, even for
the same request, and pending keys cannot be rebound to different requests. Request
comparison ignores object-member order and equivalent decimal spellings without
rounding numbers through floating point; comparisons are depth/work bounded, and
out-of-range exponent normalization fails closed for non-identical spellings.
An invalid batch leaves history, pending inputs, answers, status, and timestamp unchanged.

`tasks.validate`, creation validation/encoding, `Store.load`, `request_input`, `update`, and `handle` require
`mcp.schema.Native`. So do `Client.receive`, `Client.receive_notification`, and
`NotificationRouter.receive`: wire receipt validates task data, not just envelopes.
Provide this service at the application/test root. Every matched
response is validated against its method's result shape (elicitation, sampling, or
roots). Accepted form content must also satisfy the original `requestedSchema`;
declined/cancelled forms and URL results cannot smuggle form content. All known
responses in a batch are checked **before any mutation**. A malformed response leaves
the pending set, collected inputs, status, timestamp, and persisted transaction unchanged.
Unknown and already-satisfied keys remain ignored as required by the task extension.
Task-creation dispatch also validates any pending `inputRequests` against the current
request's client capabilities before serializing a task handle. The same elicitation
mode checks apply as for ordinary MRTR and `tasks/get`; unsupported modes return
`-32021` with the required mode instead of exposing a task/result payload.
Task subscriptions retain the capabilities declared on their own `subscriptions/listen`
request. `Server.publish` validates pending task inputs separately for each matching
subscriber. An incompatible subscriber receives a terminal `-32021` RPC error for its
listen ID, without task inputs/handle data; only that subscription closes. Compatible
and unrelated subscribers continue. Later requests cannot change an existing subscription's
capabilities. Malformed server-side task input data fails the entire publication before
any subscription closures are committed.

Use `Store.transact(path, callback)` for creation **before sending a handle**, and subsequent
mutations. It persists a private copy through a 0600 atomic file plus durable commit before
publishing the in-memory change. `load` resumes access by task ID after process restart.
Snapshots include required `input_history` in every record. Loading checks history
shapes, unique keys, pending request bindings, and collected responses. **Legacy
records without history are rejected**, not silently upgraded: their prior answered
or withdrawn request bindings cannot be safely reconstructed. Keep the old snapshot
and explicitly reconcile/retire those tasks at the application level before switching
to a fresh store; the SDK never deletes or rewrites a rejected snapshot.
The repository is **single-writer**, not a distributed job queue. The host resumes/reconciles
actual external work; serializing an arbitrary running closure is not possible.

Supply a trusted principal on every store operation, never `clientInfo`. Task subscriptions
require `Handler.authorize_subscription`; the default rejects them. Applications must enforce
authorization on subscription and delivery. A task or event notification conveys data, not
permission to take a follow-up action.

## JSON Schema validation

`mcp.schema` validates schemas and instances in Blood. Draft **2020-12** is the
default; explicit 2019-09 and draft-07 are also supported.
There is **no network or filesystem reference retriever**.

The validator has an explicit, fail-closed resource profile:

- Schema ≤256 KiB / 4096 JSON nodes; instance ≤1 MiB / 32768 nodes; depth ≤64.
- JSON Pointers, `$anchor`/`$dynamicAnchor`, `$ref`/`$dynamicRef`, recursive schemas,
  and nested `$id` resources are resolved with the correct resource/dynamic scope.
  Absolute URI identifiers for embedded resources work without fetching them.
  Mixed supported dialects are checked using each resource's declared dialect.
- Schema evaluation and regex execution share 1,000,000 deterministic work units.
  Evaluation/equality depth is capped at 192, compilation at 256, and regex execution
  at 512. Valid recursive schemas can be compiled and used; non-progressing reference
  loops fail on budget exhaustion, not by banning cycles. These work/depth budgets
  replace the native implementation's wall-clock deadline; there is no two-second
  elapsed-time guarantee.
- `pattern` and `patternProperties` use ECMA-262 Unicode (`u`) semantics, including
  capturing/noncapturing/named groups, backreferences, lookarounds, repeated quantifiers,
  Unicode properties, astral characters, and embedded NUL. They are searches, not
  implicitly anchored matches. There are no blanket regex-feature bans or separate
  256-byte pattern / 4096-byte subject / 1024-repeat cutoffs.
- Estimated compiled-schema/regex storage budgets are 64 MB / 32 MB. Regex matching
  is limited to 64 MB of estimated state storage and 300,000 cumulative states.
  These are deterministic engine budgets, not allocator-level heap caps.
  Exhausted work, depth, or storage budgets return an explicit evaluation error,
  never a false ordinary mismatch.
- Unsupported dialects, unresolved references, malformed schemas, and exhausted budgets
  produce an explicit schema error, distinct from an instance validation mismatch.

This is a bounded validation profile, **not** a claim that every possible JSON Schema
can be evaluated. `format` and content keywords are annotations, not opt-in format
assertions; unsupported required vocabularies fail explicitly. No JavaScript evaluator
is linked.

## Verification

```sh
blood test
blood test --release
blood check
blood lint
blood build mcp.example.main -o build/echo
blood build mcp.demo.main -o build/full
python3 tests/interop.py --server build/echo
python3 tests/full_interop.py --server build/full
python3 tests/native_stdio_lifecycle.py --server build/full
python3 tests/io_cancellation_safety.py
blood build mcp.http_example.main -o build/http-echo
python3 tests/http_interop.py --server build/http-echo
```

The independent Python tests use compiled subprocesses and the standard library. Optional
`jsonschema` validation accepts **local** schema files and never fetches references:

```sh
python3 tests/interop.py --server build/echo --schema PATH/TO/core-schema.json
python3 tests/core_payload_provenance.py --schema PATH/TO/core-schema.json
python3 tests/full_interop.py --server build/full \
  --events-schema PATH/TO/events-schema.json \
  --skills-schema PATH/TO/skills-schema.json \
  --tasks-schema PATH/TO/tasks-schema.json
```

Pinned schema sources used for verification are recorded in [`docs/specifications.md`](docs/specifications.md).
The full test checks manifest digests, directories, event replay/push, a task handle across
process restart, task notifications, MRTR, and cancellation **during** a running callback.
The lifecycle test also checks that malformed cancellation cannot release a still-live
subscription ID, with a valid cancellation/reuse control and redirected-file/EOF cases.
Blood tests check the cancellation fast path and exact params-rooted depth/node
boundaries separately.

For upstream JSON Schema reference and regex conformance (using a local, pinned suite checkout):

```sh
python3 tests/build_schema_driver.py
python3 tests/schema_conformance.py --suite PATH/TO/JSON-Schema-Test-Suite
python3 tests/schema_regex_safety.py
```

The adapter calls the same Blood validator as SDK consumers. The harness selects offline 2020-12
cases from `anchor`, `ref`, `dynamicRef`, `defs` (when present), `id`, `pattern`,
`patternProperties`, and the optional ECMAScript/non-BMP regex files. It separately
reports external-retriever and other-dialect exclusions and never counts an evaluation
error as an ordinary invalid-instance result. Use `--all-keywords` to cover all ordinary
keyword files and `--dialect 7`, `--dialect 2019`, or `--dialect 2020` for the three
supported dialects. External-resource fixtures and opt-in format-assertion groups
are counted and excluded, not reported as passes. `tests/build_schema_driver.py --dev`
enables Blood development checks.

## Explicit exclusions

- Full streaming HTTP (SSE/lifecycle), OAuth, browser CORS and event webhooks remain
  deferred. The JSON HTTP increment above implements Origin and mirrored-header checks.
- Legacy initialization-based revisions and deprecated roots/sampling/logging integrations
  are not enabled automatically. Raw MRTR callbacks can handle declared legacy capabilities,
  but the SDK never executes them or opens a user-provided URL by itself.
- Authorization policy, consent UI, external job execution, durable cursor storage, and
  multi-process storage coordination belong to the embedding host. The SDK supplies the
  protocol machinery and bounded backends, not an implicit authorization policy.

Stdio is LF-delimited, with CRLF accepted; incomplete frames at EOF are never executed.
The native reader queues at most 128 frames and rejects duplicate live request IDs.
Cooperative cancellation cannot interrupt arbitrary blocking FFI/host calls that never check
the context. Treat all peer descriptions, skill instructions, and event payloads as untrusted.

## License

The SDK's own code is licensed under the [MIT License](LICENSE).
Vendored dependencies retain their original licenses and notices; see
[vendor/README.md](vendor/README.md).
