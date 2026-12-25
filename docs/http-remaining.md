# Active goal: write MCP HTTP servers

Protocol target remains **2026-07-28**, at the core commit in specifications.md.
Normative transport source:
`docs/specification/2026-07-28/basic/transports/streamable-http.mdx` in that snapshot.
This revision uses one POST endpoint, per-request metadata and MRTR. It removes
legacy GET streams, protocol sessions and Last-Event-ID resumption. Do not import
older transport assumptions into this implementation.

## First runnable increment: implemented

- `mcp.HttpServer` wraps an existing checked Server/Handler as a transport-neutral
  JSON-response endpoint. The core package adds no HTTP/network dependency.
- `transports/http` supplies the optional `mcp_http.Endpoint` service and a
  loopback-only Blood HTTP reactor runner. The application provides the concrete
  Endpoint layer at its root, including its schema provider and owned persistent
  handler state; the transport does not hide native authority in an effect-free trait.
- `examples/http` serves the existing echo/tools/resources/prompts handler on
  `127.0.0.1:8080/mcp` (or a supplied port). JSON replies support ordinary method
  results and MRTR; unknown methods and unsupported versions use the pinned HTTP
  status/RPC error mapping.
- Pre-body Origin/path/method/media gates, bounded body reads, required metadata
  mirrors and strict Base64 sentinel decoding run before operation callbacks.
  Default Origin policy permits absent Origin but rejects every present Origin;
  allowlists are explicit serialized HTTP(S) origins, never wildcards or credentials.
- `x-mcp-header` annotations are checked for primitive types, token names, case-
  insensitive uniqueness and static properties-only paths. Runtime headers must
  match the exact instance path; safe integers compare without floating-point
  rounding. Null/missing parameter values require omission of their headers.
  Literal JSON application data is not mistaken for schema annotations.
- Accepted application notifications return bodyless 202. Client responses,
  batches and notifications/cancelled are rejected. No session IDs are minted or
  echoed; GET/DELETE are 405. Unknown old session/resumption headers are ignored.
- The JSON-only constructor refuses subscriptions and Events configurations,
  and stream methods are rejected before creating long-lived state. This is an
  explicit limited profile, not simulated SSE or a claim of full HTTP completeness.

## Remaining increments

1. **Request-scoped SSE and long-lived streams.** Add streaming response ownership,
   flush/backpressure/keep-alive behavior, subscriptions/listen and Events push.
   Progress/logging must stay on the originating call's stream, never the listen
   stream. JSON-RPC server requests remain embedded MRTR data, not independent SSE
   requests. End each ordinary stream after its final response.
2. **Disconnect cancellation and isolation.** Wire HTTP lifecycle callbacks to
   cooperative operation cancellation and stream cleanup. Key transport state by
   a bounded exchange identity plus peer/auth scope, not globally by JSON-RPC ID;
   different HTTP requests may reuse the same RPC ID. Do not invent protocol sessions.
   Test concurrent peers, slow readers, disconnects, retained-ID reuse and cleanup.
3. **Remote deployment/security integration.** Provide explicit host authorization
   hooks/identity flow before callbacks, HTTPS reverse-proxy guidance, browser
   CORS/preflight policy and the relevant pinned HTTP authorization challenge and
   discovery integration. Do not claim production safety for unaudited Blood TLS.
4. **Broader HTTP interoperability.** Exercise real streaming clients and mixed
   JSON/SSE replies, lifecycle/error mapping and resource limits. A server-only
   increment does not implement a general MCP HTTP client or webhook delivery.

OAuth server implementation, application permission policy, external job execution
and Events webhook delivery are not silently included by adding a POST server.

## Verification for the first increment

- Eighteen tests in src/http_tests.blood; the initial seven failed before implementation.
- 571 development and 571 release tests passed; blood check passed.
- Owned-source lint is clean. Whole-workspace lint also reports advisory findings
  in the fetched, pinned HTTP/TLS packages; those dependencies were not modified.
- HTTP example build passed. `tests/http_interop.py --server build/http-echo`
  passed **31 real TCP checks**, including chunked UTF-8 input, actual JSON method
  calls, encoded name mirrors, error mapping, Origin rejection before body/100-
  continue, no sessions, and notification mechanics. The test shuts down its server.

### PR review follow-up

The HTTP PR reviewer identified five concrete issues. Regressions reproduced
unsupported-version/disabled-method precedence and disabled-tool catalog preflight
failures, plus real-TCP rejection of legal opaque unrelated headers. Corrections
use checked metadata validation before HTTP catalog work, guard preflight by the
tools feature, project only boundary-owned headers, and pass raw body bytes to
the JSON-RPC parser so malformed UTF-8 returns a parse-error envelope. Any malformed
Origin remains fail-closed. TCP cases cover both invalid UTF-8 bodies and Origin.

Argument mirror selection now traverses borrowed views rather than copying complete
arguments and nested subtrees once per mirror. A max_heap_allocs: 0 helper guard and
256 selections beside a large unrelated payload cover this lookup path. This does
not claim all HTTP validation is allocation-free. Remaining SSE/security scope is
unchanged; current-head reviewer sign-off is still a separate publication gate.

A second review confirmed the original five fixes and identified two follow-ups.
The HTTP catalog preflight now performs only pure bounded annotation work; it no
longer calls full native schema validation ahead of the checked dispatcher. Tests
exercise HTTP-specific preflight without a schema.Native provider. Invalid UTF-8
in recognized routing headers is retained explicitly by HttpHeader.valid_utf8 and
rejected as structured HeaderMismatch after parsing the body; it does not become
an absent/empty valid header or bodyless 400. Malformed Origin remains an early 403.
The real-TCP suite verifies a Latin-1 Mcp-Name returns 400/-32020 with the request ID.

A third review confirmed all seven threaded issues resolved but raised a large-
resource concern in its body. A regression reproduced a 12 MiB binary read returning
HTTP 500 after Base64/envelope overhead crossed JSON-RPC's default parse limit.
HttpOptions.max_response_bytes now independently bounds encoded responses (64 MiB
default, configurable up to the parser's safe bound), and envelope inspection uses
a borrowed ResponseView with that explicit limit. The regression now returns 200
and verifies decoded bytes; a separate test checks explicit configured-limit errors.
This does not make response construction streaming: buffered output and a slow
client can still consume memory up to the chosen response/connection budgets.

Useful commands:

```sh
blood test --all-reaching
blood test --release --all-reaching
blood check
blood lint src examples transports/http/src
blood build mcp.http_example.main -o build/http-echo
python3 tests/http_interop.py --server build/http-echo
```
