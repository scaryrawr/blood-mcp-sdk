# Non-HTTP implementation status

This is the short implementation checklist. Detailed reproductions and historical
verification live in [non-http-audit.md](non-http-audit.md). Passing a targeted test
suite is evidence for that change, not a claim that the checklist is finished.

## Main functionality already implemented

- Stateless core tools/resources/prompts/completion and stdio client/server flows.
- Progress, cancellation, multi-round-trip input requests, and subscriptions.
- Events discovery, polling, push delivery, replay and journal restoration.
- Skills catalogs, manifests, reads, integrity checks and origin-bound approvals.
- Owner-isolated tasks, durable storage, lifecycle/input history, and retained
  originating result validation across task get replies and notifications.
- Shared result validation, request-time capability/tool snapshots, fractional
  scheduling values, and the checked descriptor display fields recorded in the audit.
- Typed request-scoped logging and content/resource/tool annotation models, including
  exact numeric priorities and checked retention of unknown annotation fields.

The sections below record the closed increments, review evidence and deferred scope.

## Typed API increments

The previously listed logging and annotation/numeric DTO increments are implemented.
Resource/ResourceLink sizes, Completion.total and annotation priorities use exact
JsonNumber; fractional durations retain the existing exact Milliseconds model.
This closes that bounded typed-field checklist, not every possible future DTO.

Known display fields on Implementation, Tool, Resource, ResourceTemplate, Prompt and
PromptArgument are now covered. Other unknown future fields still have a raw JSON
route; that is distinct from claiming a fully lossless typed DTO surface.

## Final bounded boundary review: implemented

[The review](protocol-boundaries.md) and its [machine-readable inventory](protocol-boundaries.json)
cover every name in the four pinned snapshots: 39 unique names, 37 non-HTTP/MRTR
surfaces and two explicitly deferred webhook methods. Fifteen regressions reproduce
and fix the remaining generic result, notification ingress, parameter and stream
identity gaps. Concurrent cancellation has direct Blood safety tests and compiled
interop/lifecycle regressions. Historical native sanitizer counts below are retained
as evidence of the earlier implementation, not current build requirements.

There is no remaining known implementation item from this bounded checklist.
This is not a claim of exhaustive conformance, support for arbitrary future
extensions, or implementation of application policy. The review documents the
remaining numeric/size profiles, raw/typed API distinction, host responsibilities
and transport exclusions. Test counts alone do not establish this inventory.

Final verification: 553 development and 553 release tests passed; check/lint and
both example builds passed; core/extension compiled interop, 27-definition payload
provenance, 270 selected offline schema cases, 10 sanitized regexp checks, 33
sanitized native cancellation checks, seven retained-live-ID rejection cases plus
valid cancellation/reuse, and the four-schema inventory guard passed. The lifecycle
checks cover the additional runner cleanup bug found and fixed in independent review.

## Deferred transport scope

Subsequent HTTP work has started: [the HTTP checklist](http-remaining.md) records a
runnable JSON-response server and the still-open SSE/lifecycle/security work. Full
Streamable HTTP, its authorization integration and webhooks are not complete.
Icon fetching/rendering, host UI policy and application authorization are
not SDK protocol engines to add as part of this work.
