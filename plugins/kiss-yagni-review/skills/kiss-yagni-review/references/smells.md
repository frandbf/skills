# KISS and YAGNI smell catalog

Use this list during the reuse, KISS, and YAGNI passes. These are investigation prompts, not automatic findings. Flag only an evidenced maintenance cost with a simpler design that preserves current requirements and public contracts.

## Reinvented-wheel smells

Check these before the KISS smells: a block the standard library replaces is deleted, not restructured. The Go catalog with versions and analyzers is [go-stdlib-replacements.md](go-stdlib-replacements.md).

| Smell | What it looks like | Compact move |
| --- | --- | --- |
| Hand-rolled search or sort | Loop that returns on match, index-finding loop, `sort.Slice` with a `<` closure | `slices.Contains`, `slices.Index`, `slices.Sort`, `slices.SortFunc` |
| Hand-rolled min/max/clear | `if a < b` ladders, delete-every-key loops | `min`, `max`, `clear` built-ins |
| Manual string surgery | `Index` plus two slicings, `HasPrefix` then `TrimPrefix`, `+=` in a loop, `Split` then range | `strings.Cut`, `CutPrefix`, `strings.Builder`, `strings.Lines`, `SplitSeq` |
| Home-made set or ordered keys | `map[T]bool` plus key-collection loop and a sort | `map[T]struct{}` plus `slices.Sorted(maps.Keys(m))` |
| Custom error plumbing | String matching on `err.Error()`, custom multi-error, `pkg/errors` for wrapping | `errors.Is`, `errors.As`, `errors.Join`, `%w` |
| Repeated error checks around writes | `if err != nil` after every `Fprintf` in a sequence | an `errWriter` that records the first failure, or `bufio.Writer` with one `Flush` check |
| Concurrency boilerplate | `wg.Add(1)`/`go`/`defer wg.Done()`, mutex around a counter, mutex plus `bool` for once, error channel plus first-error dance | `wg.Go`, `atomic.Int64`, `sync.OnceValue`, `errgroup` when present |
| Manual process lifecycle | Signal channel plus cancel plumbing, `exec` with a hand-rolled kill timer | `signal.NotifyContext`, `exec.CommandContext` |
| Path and file ceremony | `ioutil`, `Open`+`ReadAll` for a small file, string paths joined with `/`, manual `..` checks | `os.ReadFile`, `filepath.Join`, `os.OpenRoot` |
| Hand-rolled router | Method `switch` and path splitting inside a handler, or a router dependency used only for that | `http.ServeMux` patterns and `r.PathValue` (1.22) |
| Test scaffolding | `MkdirTemp` plus `RemoveAll`, env save/restore, `WithCancel` plus `defer cancel()`, sleeps to wait for goroutines | `t.TempDir`, `t.Setenv`, `t.Context`, `testing/synctest` |
| Stale dependency | A direct dependency whose remaining uses the standard library now covers | delete it and `go mod tidy` |
| Dependency for a few lines | A new module for a contains loop, three retries, a `Ptr` helper, or padding | keep the copy; "a little copying is better than a little dependency" |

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
- A standard library call or an already-present dependency that replaces custom code, even when the call site gains a line
- A new well-known dependency that replaces non-trivial, error-prone code (a parser, retry budgets, rate limiting, a protocol), with the trade-off stated
- Tests that pin current behavior before a compact rewrite
- Complexity required by the domain (money rounding, DST, permission matrices)

## Duplication and abstraction

Usage count is a heuristic. Extract when a stable shared concept reduces maintenance cost; a single-use helper can earn its keep through naming or isolation. Do not require extraction at the third occurrence.

If the two copies already differ in a way that a shared helper would need flags, they are not the same shape. Leave them separate.

## Quick net-reduction test

Every finding carries its net line delta (removed minus added) and whatever it deletes besides lines. Possible benefits include reducing:

- Branches or modes the reader must track
- Types / interfaces / files that exist only for ceremony
- Parameters or options with a single live value
- Layers between the caller and the actual work
- Direct dependencies, and the supply-chain and upgrade cost that comes with each

A rename can be worthwhile when it resolves demonstrated ambiguity. Formatting alone is usually a nit. State the benefit even when line counts grow.
