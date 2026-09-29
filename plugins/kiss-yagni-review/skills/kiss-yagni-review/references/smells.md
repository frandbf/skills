# KISS and YAGNI smell catalog

Use this list during the KISS and YAGNI passes. These are investigation prompts, not automatic findings. Flag only an evidenced maintenance cost with a simpler design that preserves current requirements and public contracts.

## KISS smells

| Smell | What it looks like | Compact move |
| --- | --- | --- |
| Deep nesting | Nesting that obscures the main path | Guard clauses, early return, or one named helper |
| God function | Function that does parse + validate + persist + notify | Split by job; keep a short orchestrator |
| Clever compression | Dense one-liner, bit-twiddling, puzzle regex | Boring explicit steps with clear names |
| Indirection theater | Wrapper that only delegates, factory of one class, pass-through adapter | Inline the real call |
| Hidden control flow | Magic middleware, implicit conversions, global flags steering logic | Make the path visible at the call site |
| Stringly typed logic | Raw strings for modes, states, or error codes that are a closed set | Enum, constant, or discriminated union already used in the repo |
| Comment-as-code | Comments that restate what the next line does | Rename when helpful; preserve API contracts and useful explanations |
| Mini-framework | Custom pipeline/DI/plugin host for one feature | A function plus a struct |
| File sprawl | One file absorbing unrelated concerns after the change | Extract the new concern, do not keep growing the blob |

## YAGNI smells

| Smell | What it looks like | Compact move |
| --- | --- | --- |
| Speculative parameter | Extra arg/config that only ever receives the default | Delete the parameter |
| Single-implementation interface | Interface adds indirection without a useful consumer or dependency contract | Use the concrete function or type |
| Future plugin host | Registry, event bus, or strategy table with one subscriber | Direct call |
| Dead path | Feature flag, unused export, commented fallback, `if False` branch | Delete |
| Premature generalization | "Supports any backend" when only one backend exists | Write the one backend |
| Config for constants | Settings file or env vars that cannot change in production | Constants in code |
| Tomorrow's schema | Fields, columns, or types reserved for an unscheduled feature | Remove until a caller exists |
| Abstracted after one use | Helper extracted to "reuse later" with a single call site and no second variant | Inline only if naming or isolation provides no current benefit |

## Not smells

Do not flag these as KISS/YAGNI violations just because they add lines:

- Validation of untrusted input
- Handling of failure modes that already happen (timeouts, missing files, constraint errors)
- Explicit module boundaries that match the domain
- A standard library or well-known repo helper that replaces custom code
- Tests that pin current behavior before a compact rewrite
- Complexity required by the domain (money rounding, DST, permission matrices)

## Duplication and abstraction

Usage count is a heuristic. Extract when a stable shared concept reduces maintenance cost; a single-use helper can earn its keep through naming or isolation. Do not require extraction at the third occurrence.

If the two copies already differ in a way that a shared helper would need flags, they are not the same shape. Leave them separate.

## Quick net-reduction test

Possible benefits include reducing:

- Branches or modes the reader must track
- Types / interfaces / files that exist only for ceremony
- Parameters or options with a single live value
- Layers between the caller and the actual work

A rename can be worthwhile when it resolves demonstrated ambiguity. Formatting alone is usually a nit. State the benefit even when line counts grow.
