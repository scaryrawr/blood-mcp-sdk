# Specification snapshots used by the SDK

Protocol target: **2026-07-28**. Extension repositories evolve independently; these are
the exact snapshots inspected and used for independent schema checks.

| Component | Commit | Schema path |
| --- | --- | --- |
| `modelcontextprotocol/specification` | `2bbace557bbf2cb5d03d6f9b48905415cd7607b0` | `schema/2026-07-28/schema.json` |
| `modelcontextprotocol/ext-events` | `537c03d0815f422ce2b347651185164d53abbd32` | `schema/beta/schema.json` |
| `modelcontextprotocol/ext-skills` | `1556add740cef9fb4322ee084f6ecaa4574fdece` | `schema/beta/schema.json` |
| `modelcontextprotocol/ext-tasks` | `09781e83a0ff0367b7df591ceb21ad9562d0e229` | `schema/2026-07-28/schema.json` |

Download an inspected snapshot using:

```text
https://raw.githubusercontent.com/OWNER/REPOSITORY/COMMIT/SCHEMA_PATH
```

Supply local files to `tests/interop.py` and `tests/full_interop.py`. Their validators
reject external reference retrieval. The SDK does not download specification/schema
files at runtime.

HTTP work now follows the Streamable HTTP prose at
`docs/specification/2026-07-28/basic/transports/streamable-http.mdx` in the same
pinned core commit. The first implemented profile is JSON responses on POST,
Origin validation and required header/body mirrors (including schema-declared
parameter headers). It is not the earlier session/GET-stream transport. See
[http-remaining.md](http-remaining.md) for executable evidence and remaining SSE,
disconnect cancellation, browser and authorization work.

The final bounded non-HTTP method/notification review is recorded in
[protocol-boundaries.md](protocol-boundaries.md), with a machine-readable assignment
for all 39 unique pinned names in protocol-boundaries.json. Run
tests/protocol_inventory.py with the four local schemas to detect inventory drift;
its file-presence checks are separate from behavioral conformance.

Generic directory results reuse the Resource page validator. Discovery and Skills
cache policy, generic Events results, request-associated stream active/final frames,
and raw notification metadata/optional fields are checked independently of typed
decoders. Unknown notification data is not executed. Parameter trees are checked
before dispatch, and known extension wire fields are preflighted before backend
callbacks. Native cancellation also preflights raw duplicates/metadata/reason before
concurrently marking an operation cancelled. Skill now retains optional _meta.

Events advertises only `poll` and `push`; webhook mode is not required by the extension
and is excluded with the deferred HTTP work. Task wire results are the modern flat
`resultType: "task"` creation result and `tasks/get/update/cancel`, not the older
task-result/list API. Skill reads remain ordinary resources and do not imply activation.

The pinned Tasks `CreateTaskResult` composes the base `Task` fields with
`resultType: "task"`; it does **not** require the status-specific fields of
`DetailedTask`. `src/task_creation.blood` validates creation handles separately
from detailed get/persistence/notification data. Optional known details are still
validated when supplied. `src/task_details.blood` shares raw base-field checks,
but its detailed entry point continues requiring completed results, failed errors,
and outstanding input requests according to status.

## Typed implementation/tool display metadata

The pinned Implementation interface extends BaseMetadata and Icons and adds version,
description and websiteUrl. The DTO now preserves every defined optional field:
title/icons/description/website_url, with canonical camelCase wire names. Tool adds
typed title/icons and opaque object-valued _meta retention to its existing fields.
Its existing optional-description constructor behavior remains unchanged.

`src/icons.blood` provides Icon and IconTheme with the pinned src/mimeType/sizes/theme
shape and light/dark enum. Optional fields use Option, preserving None versus explicit
empty strings/arrays. Normal nested JSON derives carry these fields through request
metadata, result metadata, discovery, tool lists, immutable catalogs and task-context
persistence without hand-maintained duplicate codecs. They do not promise retention
of arbitrary unknown future fields outside represented opaque metadata; raw results
remain the lossless route for those fields.

Existing serverInfo/payload validators cover result and tool ingress/emission. Raw
clientInfo now uses the same Implementation validator before request DTO decoding,
including explicit null and malformed icon optional fields. This avoids nullable
Option fields silently normalizing malformed supplied values into omission. Icon
format annotations and sizes guidance are not rendering/fetching instructions; all
display fields remain unverified hints, not identity, capability or permission grants.
Cosmetic catalog changes cannot weaken an existing originating output contract.

Resource, ResourceTemplate and Prompt now also expose Option title/icons, reusing
Icon, and PromptArgument exposes Option title. The pinned PromptArgument schema has
no icons member, so no argument-icon wire surface is invented. Existing description,
MIME type, annotation, metadata and argument-required representations are unchanged.
Normal nested derives preserve display fields through direct DTO codecs, checked
typed list receipt, server emission and every pagination page. None versus explicit
empty title/icons values remains distinguishable. URI/template/name identity and
matching rules do not consult display labels or icon locations.

## Content annotations and metadata retention

All five Content variants retain optional annotations and _meta in their existing
flat tagged wire objects. Annotations now use Option<Annotations> on Content,
Resource and ResourceTemplate; Tool uses Option<ToolAnnotations>. Metadata remains
Option<Value>. Unknown annotation values and exact numeric spellings survive.
None and explicit empty objects remain distinct for valid inputs.

Named construction is required after adding the defaulted optional fields to enum
variants: Content.Text { text: ... } and Content.Resource { resource: ... } replace
their former single-field positional construction. Existing tool-result convenience
helpers are unchanged. Standard derived nested codecs propagate the fields through
CallToolResult, PromptMessage and task-result decoding without extra wire wrappers.

Existing common/method validators still run before receipt/emission, rejecting
malformed nullable objects, invalid audiences/priorities/metadata keys and invalid
embedded/media bytes. The wrapper's metadata is not merged with embedded resource
contents, structuredContent or transport metadata. Preserving hints does not execute
them, authorize an operation, render content or advertise a client capability.

Annotations models audience as an optional Vec<Role>, priority as an optional exact
JsonNumber, and lastModified as an optional string. Priorities are checked exactly in
[0,1], including subnormal/large-exponent spellings and values just outside the bounds.
Negative zero is valid and retained. The timestamp is an advisory string; no date-format
MUST is invented. ToolAnnotations models title and all four optional boolean hints;
defaults from prose are not materialized into absent fields. Both codecs reject wrong
known types and duplicates, retain unknown fields privately, and provide checked atomic
extension setters that cannot shadow typed fields. Bounds are depth 64, 32768 nodes and
1 MiB per annotation object, with enclosing payload limits still enforced. Direct
encoding is infallible like other DTOs; validate locally constructed data explicitly
or use the checked protocol emitter. Derived optional parent fields follow std.Json's
null-as-None behavior; raw protocol validators reject explicit null annotations before
typed exposure. Neither direct parent decoding nor advisory hints confer trust.

ResourceLink now also retains its pinned title/icons/description/mimeType/size fields.
Its optional display/MIME strings and arrays preserve omission versus explicit empty
values. `src/json_numbers.blood` supplies JsonNumber for link size and Resource.size,
matching normative TypeScript number rather than the generated integer narrowing.
The scalar validates JSON numeric syntax and retains the token without f64/u64
conversion or arithmetic. It supports signed/fractional/large/exponent forms; no
unstated positivity or byte-count range is invented. Numeric token equality is lexical,
not mathematical equivalence. General wire and schema-engine limits remain unchanged.
Known fields survive direct content/list codecs, tool/prompt receipt/emission and task
result decoding; unsupported future fields keep their raw JSON route.

## Skill manifest ingress

`src/skill_manifests.blood` enforces the pinned Skills entry/resource rules that the
generated schema leaves partly to prose: complete static manifest shape (including
its own SKILL.md), unique in-root file URIs, `sha256:` plus 64 lowercase hex digits,
nonnegative byte sizes, 512-file and 16-MiB inclusive limits, and root/frontmatter
name consistency. `"dynamic"` is valid discovery data, but cannot become a retained
content-bound Approval. Private approval state is created through a checked constructor,
and the full entry is revalidated on resolution/verification. Digest format validation
does not stand in for checking a file's actual digest/size on use.

The SDK retains a conservative literal URI/path profile: no encoded aliases,
dot-segment traversal, backslashes, query/fragment or control/whitespace forms are
normalized into an approved root. Other schemes and hierarchical prefixes remain
supported without DNS resolution. Names may collide at different URIs. Completeness
of an unknown remote filesystem cannot be proven from an entry alone; unlisted reads
remain forbidden and consent/registry isolation remain host-owned. Common result
envelope validation is a separate boundary, not implied by skill-body validation.

## Resource contents

`src/resource_contents.blood` models the pinned `TextResourceContents` /
`BlobResourceContents` shapes as an untagged typed union. Its hand-written `std.Json`
adapter emits plain MCP objects, delegates field encoding to typed records, and
retains the enclosing JSON depth budget while decoding. URI, MIME type, and optional
per-content `_meta` are preserved. `bytes()` uses the established strict RFC 4648
standard-base64 decoder; no binary/text reinterpretation is implicit.

The SDK uses an unambiguous one-representation profile: neither or both known content
fields are rejected rather than selecting an arm by decoder order. This is stricter
than the generated schema's permissive `anyOf` for objects with both representations.
Method-level resource-body checks also protect generic JSON reads and raw backend
emission, independently of the common result-envelope checks below. The echo example's
binary URI is checked by Python interop against the pinned core response schema.

## Capability declaration/settings validation

`src/capability_declarations.blood` implements the pinned ClientCapabilities and
ServerCapabilities structural rules without closing their unknown-field sets.
Known sampling/elicitation subsettings are objects; server listChanged/subscribe
flags are booleans; experimental/extension entries are objects. Extension keys use
the normative MetaObject grammar with a required prefix (reverse DNS is a SHOULD,
and an empty name is permitted). Events listChanged and Skills directoryRead are
typed boolean settings; Skills depends on Resources. TasksExtensionCapability has
closed empty settings as required by its extension schema. Events/Skills unknown
settings remain open; no network or authority trust is inferred from identifiers.
Opaque JSON values follow normative TypeScript JSONValue, including null and fractional
numbers; the generated core schema narrows those cases, so the schema-validated Python
interop request uses values in their shared subset. Blood tests cover the broader values.

Declarations/settings reject duplicate members and use a local bounded-validation
profile of depth 64, 65,536 JSON nodes and 1,048,576 encoded bytes, inclusive. Checks
protect configuration, request emission/receipt, standalone route registration and
discovery receipt/emission. Discovery catalog updates are atomic with the caller's
decoder. Common-envelope checking is described below; other result-body checks remain
method-specific.

## Common result envelopes

`src/result_envelopes.blood` validates the pinned `Result`, `ResultMetaObject`,
`Implementation` and `Icon` structures before client variant dispatch or result
exposure, independently of the result decoder. Result objects and metadata reject
duplicate members. Optional `_meta` must be an object and its keys follow the normative
MetaObject grammar (the prefix is optional here, and empty names remain permitted).
Optional serverInfo requires string name/version; supplied title, description,
websiteUrl, icons, icon src/mimeType/sizes and theme are checked against their declared
types/enum. Empty name/version strings remain schema-valid. Icon sizes' WxH form is
advisory; URI format annotations are not used to resolve/fetch or assign trust to URLs.
Unknown metadata values remain opaque, including null/fractional values. Self-reported
server identity remains display/debug information rather than an authorization input.

Incoming absent resultType remains the required legacy complete fallback. The SDK
dispatcher continues accepting only its supported complete/input_required/task
variants and method combinations. Outgoing server dispatcher results require an
explicit discriminator. Generic extension backends may omit it for SDK insertion,
but supplied non-complete/malformed discriminators or metadata are rejected before
normalization. Valid custom metadata is retained alongside SDK-owned serverInfo.

Metadata uses an inclusive local validation profile of depth 64, 65,536 JSON nodes
and 1,048,576 encoded bytes. This budget does not constrain non-metadata payloads;
the configured transport reply limit still governs entire replies. Checks happen
after matched RPC cleanup and before discovery/event-catalog commits. Wrong IDs
consume no pending state; malformed matched replies release their own route only.
These are common-envelope checks, not universal method-result validation, duration
interoperability, error-envelope checks, or a replacement for notification validators.

## Selected core method result payloads

`src/core_payload_schemas.blood` bundles twenty-seven transitive definitions for
ListToolsResult, CallToolResult, Tool, GetPromptResult, CompleteResult, ListResourcesResult,
ListResourceTemplatesResult, ListPromptsResult, ReadResourceResult and their descriptors/content from the
pinned core snapshot. Non-validation descriptions/examples are omitted; resultType
and top-level _meta are checked by the common envelope dispatcher instead. Normative
TypeScript number is restored for cache ttlMs, completion total and resource/resource-link
size, where the generated JSON schema uses a narrower integer type. Structural
validation does not discard unknown fields. Tool.description is optional as specified.

`src/core_payloads.blood` checks these complete payloads on typed/raw/Empty client
receipt and server emission. Tool inputSchema requires root type object; both input
and supplied output schemas must be object-valued schemas accepted by the bounded
schema engine. Full catalogs are checked before pagination; tool descriptors are
also checked before invocation. Prompt roles and all five content variants, optional annotations,
icons, metadata and embedded contents are checked. Image/audio strings use strict
standard RFC 4648 base64; embedded contents reuse the SDK's one-representation
text/blob profile and strict byte decoder. Annotation priority bounds are checked
exactly rather than allowing a near-boundary decimal to round into [0,1]. Icon/URI
format annotations do not trigger fetching, normalization, rendering or trust.

CallToolResult requires a content array and boolean isError if supplied. Its content
uses the same content-block validator and strict byte/annotation/metadata checks as
prompt results, regardless of isError. Tool execution errors remain successful MCP
results; protocol errors retain their separate RPC classification. structuredContent
is unconstrained JSON in the pinned definition, not an object-only shape. Its unknown
keys are not reinterpreted as content blocks or protocol metadata, but ambiguous
duplicates and shared depth/node limits still apply throughout the value.

`src/tool_result_codec.blood` preserves absent versus explicit-null structured values:
CallToolResult.structured_content stays Option<Value>, with None for absence and
Some(Null) for an explicit JSON null. It delegates normal field decoding/encoding to
a typed wire record and checks the raw enclosing depth before isolated decoding.
Raw receipt retains the original result, while typed receipt/serialization no longer
collapses null into omission. Existing server checks against a declared outputSchema
for successful operations remain. Client tool-specific checks now use the validated
request-bound descriptor context described below, not a mutable live catalog lookup.

`src/client_tools.blood` retains Tool descriptors from successful checked tools/list
pages or Client.set_tools. Page updates are atomic with the caller's decoder, upsert
by exact name and do not imply completeness/removal of unseen tools. Explicit local
replacement/clearing is checked before mutation. Ambiguous duplicate names are
rejected for binding, with inclusive 1024-entry/4194304-byte retained catalog limits.
Large local catalogs are structurally validated in batches honoring the native
1-MiB/32768-node/depth-64 instance profile and individual schema limits.

Pending tools/call watches retain an owned snapshot selected from the request's tool
name before RPC allocation. Client receipt captures that snapshot before matched RPC
cleanup; successful completed results require a present structuredContent matching
its outputSchema when defined. Null is a present value. Schema errors/mismatches are
local InvalidResponse regardless of the caller's decoder. Unknown tools, or tools
known without outputSchema at transmission, gain no later schema retroactively.
Tool execution errors retain the existing success-only output-schema policy, after
mandatory payload validation. Catalogs are validation context, not authorization.

Each actual MRTR retry request captures fresh descriptor/capability snapshots. Task
creation handles retain the originating contract across subsequent observations as
described below. Host peer/auth isolation, list-change refresh policy and application
consent remain explicit responsibilities. No discovery handshake or eager reads are
introduced by this sans-I/O client.

`src/client_task_outputs.blood` associates accepted creation handles with the method,
tool name, original createdAt string and immutable request-time descriptor (including
known absence of a descriptor/outputSchema). Catalog changes cannot rebind that task.
Repeated handles must retain the same creation identity and originating output
contract; schema equivalence is not inferred by normalization or catalog lookup.
tasks/get replies are also correlated against the requested taskId when supplied.

For a known tool origin, any supplied task.result is validated as a complete tool
result: common metadata/discriminator checks, complete content/structured JSON/error
flags, and the original successful-output schema. This applies before creation-handle
exposure, typed/raw/Empty get exposure and accepted notification delivery, including
provided results on other statuses. A base-only terminal creation handle still need
not include DetailedTask fields; completed get/notifications retain their stricter
requirements. Logical tool execution errors retain the same output-schema exemption
as direct calls, without bypassing payload validation. Unknown task origins and
unknown tool descriptors keep generic task checks and are not retroactively matched
to a live catalog. Resource/prompt origins instead have known method result shapes.

Retained resources/read and prompts/get origins validate any supplied result against
the corresponding completed method, across creation/get/notifications and every
caller decoder. A result cannot choose its method through a method/type/metadata
field, nor rebind a task ID across operation families. Common metadata/discriminator,
duration/cache, duplicate/depth/node, content and byte checks precede exposure. Failed
or cancelled tasks without a supplied result retain their separate task-error policy;
including a result cannot bypass validation on another status.

ReadResourceResult's pinned structure is also in the provenance bundle, but runtime
validation uses pure structural/scalar/content checks rather than the native engine
for the entire resource instance. This enforces required ttlMs/cacheScope/contents,
valid cache scope, exact nonnegative fractional TTLs, metadata keys and strict resource
representations while preserving configured resource replies above the native 1-MiB
instance limit. Shared depth-64/32768-node checks remain, and the transport limit still
governs the complete frame. Prompt bodies continue using the bundled native schema
plus content checks. Direct resource reads and asynchronous resource results now use
the same validator rather than duplicating content parsing.

Origins survive terminal reads/notifications. Retention is bounded to 1024 records
and 8388608 encoded bytes, inclusive, without automatic eviction. Updates/capacity
checks are staged before mutation, and encoded-array accounting avoids repeatedly
serializing the whole registry. The original task identity is compared literally;
no alternate timestamp normalization or task-ID trust is inferred.

ToolTaskContext export/checked restoration supports trusted host persistence across
client restart. Restoration validates descriptor schemas and task identity, rejects
conflicting existing bindings, and grants no remote authorization. Explicit local
forget_task_origin releases abandoned/expired/finished contexts only when no active
task operation/listener or potentially creating RPC can reference them. It is not a
remote cancellation or a permanent tombstone: host-declared release ends the local
validation guarantee, so later reuse requires restoring the original context. Other
subscriptions remain untouched. Host storage authenticity, peer/auth scoping and
intentional context retirement are application responsibilities.

MethodTaskContext export/restore supplies the corresponding trusted host persistence
path for resources/read and prompts/get. The method is explicitly checked against
those two values; identity validation, conflict refusal, bounded retention and release
guards are shared with tool contexts. A current catalog or a method claimed by a peer
cannot reconstruct an originating method. Raw operation fields and optional metadata
remain unchanged after validation, including fractional resource TTLs and binary data.

Resource/template/prompt list pages require their arrays and modern cache fields;
optional nextCursor must be a string when present. Descriptor names, uri/uriTemplate,
optional descriptions/titles/MIME types/icons/annotations/metadata, numeric resource
size, and prompt argument name/description/title/required fields follow their pinned
definitions. Explicit null is not treated as omission. Templates cannot disappear
into a default empty array on receipt. Annotation priority and metadata key rules
share the earlier exact checks. URI/URI-template formats stay schema annotations;
no network lookup or template expansion is performed. Resource and ResourceTemplate
DTOs retain optional annotations/meta and Prompt retains meta; other typed descriptor
breadth remains separate from raw shape validation.

Completion requires values to be strings and caps their array at 100. Optional total
and hasMore are checked when present, including explicit null. No unstated total >=
values-length or uniqueness requirement is invented. Raw number-valued total and
resource-link size follow TypeScript; typed DTO numeric/metadata breadth is separate.
Missing resultType still follows the common legacy fallback, while missing modern
list cache fields are not silently repaired. MRTR/task variants bypass only the
completed-payload validator, not their existing variant-specific checks.

Duplicate-member checks and validation share the schema engine's inclusive depth-64
and 32768-node instance bounds. Unknown future fields count toward those budgets;
text/blob byte lengths still follow the configured transport payload limit and schema
engine resource limits. Malformed results fail before client exposure/catalog commit
or server serialization, not after a partial page or batch is exposed. Host callback
side effects are not rolled back; SDK subscriptions and unrelated pending state are
preserved. These selected validators are not a universal MCP method validator.

`python3 tests/core_payload_provenance.py --schema PATH/TO/core-schema.json` checks
all bundled transitive definitions against a local pinned snapshot, permitting only
the documented annotation removal, envelope separation and numeric corrections.

## Optional/deprecated logging

The pinned RequestMetaObject uses io.modelcontextprotocol/logLevel as an optional
per-request LoggingLevel. Absence means the server MUST NOT emit notifications/message
for that request; it replaces the former logging/setLevel RPC. LoggingMessage contains
required level/data, optional string logger, and optional notification metadata. Data
is any JSON value, including explicit null; no accidental generated JSONValue integer
restriction is applied. Severity enum spellings match all eight pinned syslog levels.

`src/logging.blood` provides the DTOs/codecs, metadata validation, feature advertisement,
request helpers, sans-I/O/stdio emission and checked receipt. Features.logging is
default false; explicit true advertises the core object capability. Typed emission
also requires the originating request's opt-in and inclusive threshold. RequestContext
keeps private enabled/level snapshots so public callback metadata edits cannot weaken
them. The stateless Server.log helper uses the supplied original RequestMeta. Invalid
log levels fail before client allocation and server callbacks. No legacy setter RPC,
sticky connection level or top-level client logging capability is invented.

Message codecs check presence independently of nullable decoding, preserve null data
and explicit empty logger/metadata, reject duplicate members and validate generic
metadata/subscription IDs. Bounds are depth 64, 32768 nodes and 1048576 encoded bytes.
Unknown raw fields remain intact and data keys stay opaque. Stream-stamped delivery
requires an acknowledged active opted-in matching stream, independent of list filters.

Ordinary notifications/message has no mandatory originating request ID. Generic
unscoped stdio receipt therefore checks for at least one active request whose captured
level permits the severity; it cannot prove exact attribution among concurrent RPCs.
Client.receive_log accepts transport-associated request identity for that stronger
check. Completed/cancelled request watches lose their logging opt-in, not unrelated
subscriptions or pending state. Host delivery lifetime, attribution and log privacy
remain explicit responsibilities rather than assumptions from connection history.

## Typed completion context and totals

The pinned CompleteRequestParams.context has one optional known field: arguments,
an object whose values are strings. CompletionContext now represents that field as
optional ordered CompletionArgument bindings, with a custom object codec rather
than an unseeded string hash map. Optionality preserves absent context, an empty
context object, and an explicitly present empty arguments object. String names and
values are not interpreted as metadata/capabilities or used to override ref/argument.

`src/completion_context.blood` validates raw context before either CompleteParams
Option decoding or typed binding construction. Explicit null, wrong types, duplicate
members/names and nonstring binding values cannot disappear into omitted/defaulted
fields. Validation runs before local request allocation and server callback dispatch,
and the custom codecs retain the enclosing JSON depth budget. Context validation
uses inclusive depth 64 / 32768 nodes / 1048576 encoded bytes; whole-message limits
still apply. Unknown future fields remain untouched on the generic raw request path
and in RequestContext.params, while the DTO exposes defined fields only.

Completion.total now uses JsonNumber, following normative TypeScript number without
unsigned-integer narrowing or numeric rounding. Its schema has no added minimum or
integrality assertion. Existing string-values/100-item/hasMore result checks remain.
The generic structural definition already restores this number type, so no pinned
schema data change or provenance exception is added by the DTO update.

## Duration numeric interoperability

The pinned definitions differ by duration field:

| Field | Pinned definition | Current SDK profile |
| --- | --- | --- |
| Tasks ttlMs / pollIntervalMs | TypeScript explicitly specifies integer milliseconds; generated schema bounds integers to the JavaScript safe range, with nullable ttlMs | Nonnegative exact integers up to 9007199254740991; nullable ttlMs |
| Events maxAgeMs | TypeScript number with minimum 0; normative prose explicitly specifies integer milliseconds; generated schema is integer | Nonnegative exact integers fitting u64 |
| Core/Skills cache ttlMs | TypeScript number with minimum 0; generated schema narrows to integer | Exact Milliseconds in 0..u64.MAX, including fractions |
| Events nextPollMs / heartbeatMs | TypeScript number with minimum 0 / 1; generated schema narrows to integer | Exact Milliseconds, minimum 0 / 1; local heartbeat grants have an additional 300000-ms upper bound |

`src/durations.blood` accepts mathematically integral decimal/exponent spellings,
including negative zero, without conversion through f64. It strips coefficient zeroes
and bounds the required decimal shifts before accumulation; exponent magnitude cannot
cause large allocations, loops or integer overflow. This distinguishes exact integer
values from near-integer fractions even at the safe-integer/u64 boundaries. Publicly
constructed Number.text is syntax-checked too. Output remains canonical integer JSON.

Custom integer adapters cover Task and event PollParams. Real-valued Milliseconds
fields use the scalar's codec through normal derives, including flattened cacheable
results and PollResult. This replaces the earlier temporary cache-container adapters
(flattened derives expand fields rather than calling a nested CacheInfo codec).
Enclosing JSON depth and duplicate checks remain enforced. Raw results are checked
but not rewritten. Checks protect local event request allocation, server event
dispatch, generic backend cache/poll emission, client receipt and task reload.

`src/milliseconds.blood` covers the broader TypeScript fractional scheduling domain.
Milliseconds retains the numeric token and exact integer/fractional classification,
with a checked integer component for comparisons. It neither converts through f64 nor
materializes zeros proportional to exponent magnitude. Nonzero negative values and
values above u64.MAX are rejected exactly, including values infinitesimally beyond
the bound; tiny positive values stay positive. Mathematical integers serialize
canonically and fractions preserve their numeric spelling. The enclosing depth and
duplicate-member guards continue to apply through the container adapters.

Cache expiry and stream heartbeat scheduling compare retained exact durations to
integer elapsed clock readings. They subtract integer timestamps before comparison,
avoid absolute floating-point timestamps/deadline overflow, and do not round the
stored duration into u64. Sub-millisecond precision of observations depends on the
host clock: e.g. 1.5 ms is not due at integer elapsed 1, but is due at 2. Poll intervals
are exposed as the same scalar for application-owned scheduling. Legacy integer
Streams.open delegates to open_with_interval. No native timer thread or automatic
polling is introduced by this sans-I/O SDK.

Tests follow normative TypeScript for fractions; published-schema interoperability
continues checking the shared integer subset on emitted demo frames. Fractional
heartbeat request suggestions are exercised independently without modifying pinned
schemas. The nonnegative retention profile remains narrower than the Tasks generator's
signed integer range. HTTP/webhook-only duration fields remain deferred.

## Task input-response schemas

Client receipt validates MRTR and task input requests against the exact client
capabilities transmitted with the originating request. Task notifications use the
originating listen request's declaration; task results also require its Tasks opt-in.
This context is retained independently of mutable client settings and peer metadata.
Retry validates current capabilities again before fulfillment. These authorization
checks are separate from the declaration/settings validation described above.

`src/input_response_schemas.blood` contains the transitive `ElicitResult`,
`CreateMessageResult`, and `ListRootsResult` definitions from the core snapshot above,
with non-validation descriptions/examples omitted. `ElicitResult.content` accepts
fractional JSON numbers as prescribed by normative `schema.ts`; the generated JSON
snapshot accidentally narrows that particular scalar to integer. Mode/action rules,
the original requested form schema, and the `file://` root restriction are checked
in addition to these structural definitions.

`src/input_request_schemas.blood` adds the transitive `InputRequest` definitions for
elicitation, sampling messages/tools/preferences, and roots. `JSONValue` includes null
and fractional numbers and `maxTokens` follows normative TypeScript `number`, instead
of the generator's narrower integer defaults. The request validator also validates
form `requestedSchema` as a schema. Pending task maps use these definitions both on
initial registration and on untrusted restoration/receipt; method names alone are
not treated as proof that an input request is well-formed.

`src/sampling_capabilities.blood` enforces the pinned core `schema.ts`
`CreateMessageRequestParams.tools` / `toolChoice` MUST rule: providing either field
requires `ClientCapabilities.sampling.tools`, including empty arrays/default choices
and `mode: "none"`. Capability support is an object-valued declaration, not a truthy
flag or an inference from base sampling support. The shared input validator applies
it on MRTR/task emission and SDK retry fulfillment. Deprecated `includeContext`
preferences have different SHOULD/MAY language and are not this mandatory tools gate.

## Event descriptor metadata

The pinned Events EventType interface defines optional title and _meta in addition
to its required name/description/delivery/schemas. The DTO now retains both, using
Option<string> and Option<Value>. Derived codecs preserve absence versus explicit
empty values through list results, registries and journals. Request bindings retain
the complete original descriptor, including display metadata, independently of later
catalog refreshes and removals. Event names remain exact identity keys.

Generic metadata validation is shared with result metadata: an object with normative
keys, no duplicate members, inclusive depth 64 / 65536 nodes / 1048576 encoded bytes.
Local EventType registration checks it before storage; remote list receipt checks
supplied title/meta before nullable decoding and validates the retained descriptor
before atomic installation. Journal restoration similarly checks raw supplied optional
fields before DTO decoding can turn null into omission. Reserved field values remain
opaque unless their specific context defines a type. No metadata is fetched, executed,
merged into payload data or promoted into trust/capabilities.

## Event control frames

`src/event_control_frames.blood` checks the pinned Events active/heartbeat/error
notification shapes and required stream metadata before the router mutates a watch.
The Events prose's "Subscription Termination" section defines recoverable and
terminal errors identically as `{code: integer, message: string, data?: object}`.
The generated shared `Error` schema is broader about `data`; event controls retain
the prose's object restriction, without imposing it on task errors. Active grants
and error codes use exact JSON-integer checks (including decimal/exponent spellings),
not lossy floating-point conversion. Unknown additional fields remain host-visible;
ambiguous duplicate control, metadata, or error fields are rejected.

`src/event_occurrences.blood` preflights the pinned `EventNotificationParams` shape
before incoming event IDs can enter the router's deduplication cache. Push metadata
is required even though the shared non-push `EventOccurrence` type makes `_meta`
optional. Cursor omission and null remain valid; other supplied cursor types are
invalid. Timestamps use Blood's bounded RFC 3339 parser, as journal insertion does.
Frame/header validation is shared with controls; payload data is required to be an
object but is not treated as metadata or instructions. `src/client_events.blood`
retains validated descriptors from `events/list` or an explicit host-provided catalog,
and binds push/poll requests to immutable descriptor copies. It checks subscription
arguments against inputSchema and occurrence data against payloadSchema before state
mutation or poll-result exposure. Root transport metadata is not merged into data.
Published descriptors accept all three pinned delivery modes; the local journal
still implements only poll/push. Page installation is atomic and does not infer a
complete catalog from a partial response. Raw required `delivery`, optional title/
metadata types, duplicate names, schema validity, and registry limits are checked.

## Event journal snapshots

The journal snapshot is an internal SDK state format, not a published MCP result
schema. `src/event_journal_restore.blood` requires explicit persisted fields and
checks a positive contiguous retained sequence suffix ending at `next_sequence - 1`,
unique type names, and unique `(event name, eventId)` pairs. Leading retention loss
is allowed; interior gaps or silently repaired/renumbered state are not. Empty and
exhausted-counter states have explicit checks, with overflow-safe range arithmetic.
`src/event_validation.blood` shares descriptor/schema and occurrence/payload checks
between fresh registration/append and restoration. Per the pinned EventType schema,
inputSchema/payloadSchema must be objects and delivery a nonempty supported subset.
The internal u64 sequence counters are not protocol wire numbers; replay exposes
opaque string cursors. Restoring validated snapshots now requires `mcp.schema.Native`.

## JSON Schema reference conformance

Test suite: `json-schema-org/JSON-Schema-Test-Suite`, commit
`5010d028b8ad1ae1cce4ee85e495730cd38f374a`.

The unified suite lives under `validation/tests`. The harness selects 2020-compatible
offline cases from the anchor/reference/dynamic-reference/resource-ID files plus
`pattern`, `patternProperties`, `optional/ecmascript-regex` and `optional/non-bmp-regex`.
At this snapshot that is **270 cases** (138 reference and 132 regex cases);
21 groups require an external-resource fixture resolver
and 13 target other/future dialects, so both categories are explicitly excluded and
reported. Production network/filesystem reference retrieval remains disabled.
