# Vendored schema and regexp dependencies

`jsoncons/` contains the headers and license from jsoncons **v1.10.0**,
commit `9e57e421285422d7aeeb5aa7dc839f6a19121ee6`:
https://github.com/danielaparker/jsoncons/tree/v1.10.0

License: Boost Software License 1.0 (see `jsoncons/LICENSE`).
Blood protocol/runtime code calls the small exception-safe C ABI in `native/schema.cpp`.
No HTTP/file schema retriever is installed. C++17 and its standard library are build requirements.

Local patches (covered by the reference conformance harness and regression tests):

- `include/jsoncons_ext/jsonschema/common/validator.hpp` has an optional
`JSONCONS_SCHEMA_EVALUATION_GUARD` hook immediately before validator dispatch. The
SDK defines it in `native/schema.cpp` to install a thread-local RAII depth/work/time
budget on actual evaluation (including recursive/dynamic references). Without that
macro, dispatch behavior is unchanged.
- `common/schema_validator.hpp`, `common/schema_validator_factory_base.hpp`, and
  `common/eval_context.hpp` associate compiled validators with their resource roots.
  Dynamic scope must include a resource even when a reference enters below its root;
  otherwise sibling dynamic anchors can be omitted from scope.
- `include/jsoncons/utility/uri.hpp` resolves scheme-less `//authority/path`
  references against the base scheme, not against the base authority/path.
- `common/regex.hpp` provides an opt-in regexp adapter used by the keyword factories,
  keyword validators and regex-format checker. The SDK selects its bounded QuickJS-ng
  bridge instead of `std::regex`, and passes complete string views (including NUL).

URI, anchor, embedded resource and dynamic-reference resolution are still performed
by jsoncons. The SDK no longer performs a competing pointer-only reference walk.

## QuickJS-ng regexp/Unicode engine

`quickjs-regexp/` contains only the regexp engine, Unicode tables/support, utility
header and license from **QuickJS-ng v0.19.0**, commit
`1be9d97be830a174ac53ff64fa3d819d264c62df`:
https://github.com/quickjs-ng/quickjs/tree/v0.19.0

License: MIT (see `quickjs-regexp/LICENSE` and the retained individual file notices).
No JavaScript parser, evaluator, module loader or host-binding runtime is linked.

Local patches in `libregexp.h`/`libregexp.c` expose a 256-instruction polling quantum,
poll at every VM opcode (not just selected backtracking/loop opcodes), and poll at
each compiler term. They do not change regexp matching semantics. `native/ecma_regex.cpp`
supplies stack, allocator and interruption hooks, with failures translated outside
the C engine. `native/schema_budget.hpp` shares operation budgets with jsoncons.
UTF-8 input is converted to UTF-16 for ECMA-262 Unicode mode; searches use explicit
lengths and immutable compiled bytecode. The unicode-sets (`v`) flag is not selected.
