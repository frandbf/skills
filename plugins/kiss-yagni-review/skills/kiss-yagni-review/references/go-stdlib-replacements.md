# Go: code the standard library already wrote

Use this during the reuse pass (SKILL.md step 4). Each row is a pattern that shows up hand-rolled in reviews, the standard library call that deletes it, the Go version that introduced the call, and the `go fix` analyzer that finds it mechanically when one exists. "Version" is the minimum `go` directive in `go.mod`; `go vet`'s `stdversion` check (run by `go test` since Go 1.27) fails on a symbol newer than that directive, so check the directive before proposing a row.

Verify every row before proposing it: `go doc <pkg>.<Symbol>` confirms the API exists at the module's version, and the edge cases in the last column must match the hand-rolled code or be covered by a test you add.

## Mechanical sweep first

```bash
go fix -diff ./...     # Go 1.26+: prints the modernizer rewrites as a unified diff, changes nothing; exits 1 when the diff is not empty
go tool fix help       # analyzers in the installed toolchain
go fix -diff -slicescontains -minmax ./...   # one or two analyzers only
```

Analyzers in Go 1.26: `any`, `fmtappendf`, `forvar`, `mapsloop`, `minmax`, `newexpr`, `omitzero`, `rangeint`, `reflecttypefor`, `slicescontains`, `slicessort`, `stditerators`, `stringsbuilder`, `stringscut`, `stringscutprefix`, `stringsseq`, `testingcontext`, `waitgroup` (renamed `waitgroupgo` in 1.27, which also adds `atomictypes`, `embedlit`, `slicesbackward` and drops `fmtappendf`). Each rewrite is a finding with evidence already attached; still read the diff, because `stringsseq` and `mapsloop` change allocation and ordering, not only shape.

A repository's golangci-lint config may already run `exptostd`, `usetesting`, `intrange`, `copyloopvar`, `mirror`, `errorlint`, and `testifylint`; their findings belong in the same section of the report.

## Slices, maps, comparison

| Hand-rolled | Standard library | Version | Analyzer | Watch for |
| --- | --- | --- | --- | --- |
| `for` loop that returns true on `x == v` | `slices.Contains(s, v)` / `slices.ContainsFunc` | 1.21 | `slicescontains` | none |
| loop finding an index | `slices.Index`, `slices.IndexFunc` | 1.21 | | |
| `if a < b { m = a } else { m = b }` | `min(a, b)`, `max(a, b)` built-ins | 1.21 | `minmax` | NaN handling for floats |
| `for k := range m { delete(m, k) }` | `clear(m)` | 1.21 | | also zeroes slice elements |
| `sort.Slice(s, func(i, j int) bool { return s[i] < s[j] })` | `slices.Sort(s)`; `slices.SortFunc(s, cmp.Compare…)` | 1.21 | `slicessort` | `SortFunc` needs a `cmp`-style three-way function |
| `sort.Slice` that must keep equal elements in order | `slices.SortStableFunc` | 1.21 | | |
| manual binary search | `slices.BinarySearch`, `slices.BinarySearchFunc` | 1.21 | | input must be sorted |
| dedupe adjacent after sort | `slices.Compact`, `slices.CompactFunc` | 1.21 | | sort first |
| copy-then-modify of a slice | `slices.Clone`, `slices.Insert`, `slices.Delete`, `slices.Concat` (1.22) | 1.21 | | `Delete` zeroes the tail since 1.22 |
| element-wise equality loop | `slices.Equal`, `maps.Equal`, `bytes.Equal` | 1.21 | | |
| reverse loop with swap | `slices.Reverse` | 1.21 | | |
| collect map keys into a slice, then sort | `slices.Sorted(maps.Keys(m))` | 1.23 | `mapsloop` | iterators, not slices: `maps.Keys` returns `iter.Seq` |
| copy a map into another | `maps.Copy(dst, src)`, `maps.Clone` | 1.21 | `mapsloop` | |
| `for i := 0; i < n; i++` with no other use of `i` | `for i := range n` | 1.22 | `rangeint` | |
| `x := x` inside a loop body | delete it; loop variables are per-iteration | 1.22 | `forvar` | module's `go` directive must be ≥ 1.22 |
| hand-written comparator for strings/ints | `cmp.Compare`, `cmp.Or` for first non-zero | 1.21, `Or` 1.22 | | |
| hand-written generic `Ptr[T]` returning `&v` | `new(expr)` | 1.26 | `newexpr` | `k8s.io/utils/ptr` only when already a dependency |
| `interface{}` | `any` | 1.18 | `any` | |

## Strings and bytes

| Hand-rolled | Standard library | Version | Analyzer | Watch for |
| --- | --- | --- | --- | --- |
| `strings.Index` then two slicings | `strings.Cut(s, sep)` | 1.18 | `stringscut` | returns `found` |
| `HasPrefix` then `TrimPrefix` | `strings.CutPrefix`, `CutSuffix` | 1.20 | `stringscutprefix` | |
| `LastIndex` then slicing | `strings.CutLast`, `bytes.CutLast` | 1.27 | | |
| `for _, l := range strings.Split(s, "\n")` | `for l := range strings.Lines(s)`; `SplitSeq`, `FieldsSeq` | 1.24 | `stringsseq` | `Lines` keeps the trailing newline on each line |
| `s += piece` in a loop | `strings.Builder` | 1.10 | `stringsbuilder` | |
| `[]byte(fmt.Sprintf(...))` | `fmt.Appendf` | 1.19 | `fmtappendf` (1.26 only) | |
| manual line reader over `bufio.Reader.ReadString('\n')` with EOF juggling | `bufio.Scanner` and `sc.Err()` at the end | 1.1 | | 64 KiB default token limit: `sc.Buffer` |
| chain of `strings.Replace` | `strings.NewReplacer(...).Replace` | 1.0 | | |
| custom case-insensitive compare | `strings.EqualFold` | 1.0 | | |
| custom `Fields` on whitespace | `strings.Fields`, `strings.FieldsFunc` | 1.0 | | |
| byte-by-byte hex or base64 | `encoding/hex`, `encoding/base64` | 1.0 | | |
| custom `Repeat`, `Title`, trimming | `strings.Repeat`, `TrimSpace`, `TrimFunc`, `cases` from `x/text` for titles | | | `strings.Title` is deprecated |

## Errors

| Hand-rolled | Standard library | Version | Analyzer | Watch for |
| --- | --- | --- | --- | --- |
| `fmt.Errorf("...: %v", err)` or `errors.New(err.Error() + ...)` | `fmt.Errorf("...: %w", err)` | 1.13 | `errorlint` (golangci) | `%w` with a pointer type whose value type implements `error` breaks `errors.Is` (vet `printf` in 1.27) |
| `err == ErrX` or string matching on `err.Error()` | `errors.Is(err, ErrX)` | 1.13 | | |
| `if e, ok := err.(*PathError)` through wrapping layers | `errors.As`; `errors.AsType[*PathError](err)` | 1.13; `AsType` 1.26 | | |
| custom multi-error type | `errors.Join` | 1.20 | | `Is`/`As` traverse the joined errors |
| `github.com/pkg/errors` for `Wrap`/`Cause` | `%w`, `errors.Is`, `errors.As`, `errors.Unwrap` | 1.13 | | stack traces are the one thing lost; keep the dependency only if callers read them |
| error type with a single sentinel value and no fields | `var ErrX = errors.New(...)` | 1.0 | | |
| `if err != nil` after every `Write` in a sequence | a small `errWriter` that records the first error (Cheney, Practical Go 7.1.2) or `bufio.Writer` with one `Flush` check | | | |

## Concurrency and lifecycle

| Hand-rolled | Standard library | Version | Analyzer | Watch for |
| --- | --- | --- | --- | --- |
| `wg.Add(1); go func() { defer wg.Done(); ... }()` | `wg.Go(func() { ... })` | 1.25 | `waitgroup` / `waitgroupgo` | |
| goroutines plus an error channel and a first-error dance | `golang.org/x/sync/errgroup` (`Group.Go`, `Wait`, `SetLimit`) when the dependency is present | | | returns the first error, cancels the derived context |
| `sync.Mutex` + `bool` for "do once" | `sync.Once`; `sync.OnceValue`, `OnceFunc`, `OnceValues` | 1.0; 1.21 | | |
| `sync.Mutex` guarding one `int64` or `bool` | `atomic.Int64`, `atomic.Bool`, `atomic.Pointer[T]` | 1.19 | `atomictypes` (1.27) | multi-field invariants still need the mutex |
| `time.After` in a `select` loop | `time.NewTimer` + `Reset`, or `context.WithTimeout` | | | 1.23 made unreferenced timers collectable; the leak argument is gone, readability remains |
| `signal.Notify` + channel + cancel plumbing | `signal.NotifyContext(ctx, os.Interrupt)` | 1.16 | | 1.26 reports the signal via `context.Cause` |
| cancel-on-cleanup channels | `context.AfterFunc`, `context.WithCancelCause`, `context.WithoutCancel` | 1.21; 1.20; 1.21 | | |
| custom semaphore with a buffered channel | `golang.org/x/sync/semaphore` or `errgroup.SetLimit` when present; the channel is fine when nothing else from `x/sync` is used | | | |
| custom singleflight / request coalescing | `golang.org/x/sync/singleflight` | | | |
| token-bucket rate limiter | `golang.org/x/time/rate` | | | |
| custom pool of reusable buffers | `sync.Pool` | 1.3 | | |
| custom worker pool started inside a library function | delete it; let the caller decide concurrency (Cheney, Zen of Go 8) | | | preserve an existing asynchronous contract |

## Files, paths, I/O, OS

| Hand-rolled | Standard library | Version | Analyzer | Watch for |
| --- | --- | --- | --- | --- |
| `ioutil.ReadFile`, `WriteFile`, `ReadAll`, `TempDir`, `Discard`, `NopCloser` | `os.ReadFile`, `os.WriteFile`, `io.ReadAll`, `os.MkdirTemp`, `io.Discard`, `io.NopCloser` | 1.16 | | |
| `os.Open` + `defer Close` + `io.ReadAll` for a small file | `os.ReadFile` | 1.16 | | |
| `filepath.Walk` with `os.FileInfo` | `filepath.WalkDir` (`fs.DirEntry`, no stat per file) | 1.16 | | |
| string concatenation with `/` | `filepath.Join` (OS paths), `path.Join` (URLs, slash paths) | 1.0 | | `filepath.Clean` semantics |
| manual `..` escape checks on user paths | `os.OpenRoot(dir)` then `root.Open`, `root.ReadFile`, `root.MkdirAll`, `root.WriteFile` | 1.24; more methods 1.25 | | |
| reading `$HOME` | `os.UserHomeDir`, `os.UserConfigDir`, `os.UserCacheDir` | 1.12; 1.13; 1.11 | | |
| hand-rolled `Getenv` with default | `cmp.Or(os.Getenv("X"), "default")` | 1.22 | | an empty-but-set variable is treated as unset |
| byte counting around `io.Copy` | `io.Copy` returns the count; `io.CopyN`, `io.LimitReader`, `io.TeeReader`, `io.MultiWriter` | 1.0 | | |
| custom `exec` with manual kill on timeout | `exec.CommandContext`; `cmd.Cancel`, `cmd.WaitDelay` | 1.7; 1.20 | | |
| files shipped next to the binary | `embed` | 1.16 | | |
| custom in-memory FS for tests | `testing/fstest.MapFS`, `fstest.TestFS` | 1.16 | | |

## HTTP, URLs, networking

| Hand-rolled | Standard library | Version | Analyzer | Watch for |
| --- | --- | --- | --- | --- |
| method switch and path splitting inside a handler | `http.ServeMux` patterns: `mux.HandleFunc("GET /items/{id}", h)`, `r.PathValue("id")` | 1.22 | | a router used only for this is a dependency to drop |
| string concatenation into a URL | `net/url`: `url.Parse`, `URL.JoinPath`, `url.Values.Encode` | `JoinPath` 1.19 | | |
| `host + ":" + port` | `net.JoinHostPort` | 1.0 | `hostport` | IPv6 |
| string IP parsing and comparing | `net/netip.ParseAddr`, `Prefix.Contains`, `Prefix.Compare` (1.26) | 1.18 | | |
| reading a response body without a limit | `http.MaxBytesReader`, `io.LimitReader` | 1.0 | | |
| custom test HTTP server | `net/http/httptest.NewServer`, `NewRecorder`; `NewTestServer` (1.27) | | | |
| hand-rolled CSRF origin check | `http.CrossOriginProtection` | 1.25 | | |
| cookie, header, status helpers | `http.SetCookie`, `http.StatusText`, `http.Error`, `http.TimeoutHandler` | 1.0 | | |

## Encoding, time, logging, flags, randomness

| Hand-rolled | Standard library | Version | Analyzer | Watch for |
| --- | --- | --- | --- | --- |
| `omitempty` plus `IsZero` checks for `time.Time` | `json:",omitzero"` | 1.24 | `omitzero` | |
| custom JSON tokenizer or stricter decoding | `encoding/json/v2`, `encoding/json/jsontext` | 1.27 | | stricter defaults: rejects duplicate names and invalid UTF-8 |
| `reflect.TypeOf((*T)(nil)).Elem()` | `reflect.TypeFor[T]()` | 1.22 | `reflecttypefor` | |
| custom duration parsing or printing | `time.ParseDuration`, `Duration.String`, `Duration.Round` | 1.0 | | |
| custom date layouts for RFC formats | `time.RFC3339`, `time.DateOnly`, `time.DateTime`, `time.Kitchen` | `DateOnly` 1.20 | | |
| custom logger with levels and key/value pairs | `log/slog`; `slog.DiscardHandler` (1.24), `slog.NewMultiHandler` (1.26) | 1.21 | | an entrenched `zap`/`logrus` is local style; do not churn it for one file |
| custom flag parsing | `flag`; `spf13/cobra` + `pflag` when already a dependency | 1.0 | | |
| `math/rand` with manual seeding | `math/rand/v2` (auto-seeded, `rand.N`, `rand.IntN`) | 1.22 | | |
| random token from `crypto/rand` bytes + base32 | `crypto/rand.Text()` | 1.24 | | |
| `golang.org/x/crypto/sha3`, `hkdf`, `pbkdf2` | `crypto/sha3`, `crypto/hkdf`, `crypto/pbkdf2` | 1.24 | | |
| hand-rolled column alignment | `text/tabwriter` | 1.0 | | |
| custom CSV splitting | `encoding/csv` | 1.0 | | quoting |
| custom constant-time compare | `crypto/subtle.ConstantTimeCompare` | 1.0 | | |

## Tests

| Hand-rolled | Standard library | Version | Analyzer | Watch for |
| --- | --- | --- | --- | --- |
| `os.MkdirTemp` + `defer os.RemoveAll` | `t.TempDir()` | 1.15 | `usetesting` (golangci) | |
| save/restore of env vars | `t.Setenv` | 1.17 | `usetesting` | not with `t.Parallel` |
| `os.Chdir` with a restore | `t.Chdir` | 1.24 | `usetesting` | |
| `context.WithCancel(context.Background())` + `defer cancel()` | `t.Context()` | 1.24 | `testingcontext` | canceled before `t.Cleanup` runs |
| `defer` teardown in test bodies | `t.Cleanup` | 1.14 | | |
| `b.ResetTimer` + `for i := 0; i < b.N; i++` | `for b.Loop()` | 1.24 | | |
| sleeps and polling to test timers and goroutines | `testing/synctest.Test`, `synctest.Wait`; `synctest.Sleep` (1.27) | 1.25 | | |
| hand-written deep equality for structs | `reflect.DeepEqual`; `github.com/google/go-cmp/cmp.Diff` for readable diffs when present | | | `cmp` on unexported fields needs options |
| hand-rolled `assertEqual` helpers | `testify/require` when the repo already uses it; otherwise `t.Fatalf` with `got`/`want` | | `testifylint` | match local style, do not introduce testify for one file |

## Dependencies the standard library has replaced

Running the pass in reverse. A direct dependency whose remaining uses fit the left column is deletable with `go mod tidy`:

| Dependency | Standard library since | Note |
| --- | --- | --- |
| `github.com/pkg/errors` | 1.13 | unless stack traces are read |
| `golang.org/x/exp/slices`, `maps`, `constraints` | 1.21 (`slices`, `maps`, `cmp.Ordered`) | `exptostd` finds these |
| `golang.org/x/net/context` | 1.7 | |
| `golang.org/x/crypto/ed25519`, `sha3`, `hkdf`, `pbkdf2` | 1.13; 1.24 | |
| `github.com/mitchellh/go-homedir` | 1.12 | `os.UserHomeDir` |
| `gorilla/mux`, `chi`, `httprouter` used only for method + path params | 1.22 | middleware chains and sub-routers are still a reason to keep them |
| `golang.org/x/sync/errgroup` with no error and no limit | 1.25 | `sync.WaitGroup.Go`; keep errgroup when errors or `SetLimit` are used |
| `github.com/satori/go.uuid`, forks | | `github.com/google/uuid` when a UUID format is required; `crypto/rand.Text` for an opaque token |
| `golang.org/x/exp/rand` | 1.22 | `math/rand/v2` |
| `github.com/golang/protobuf` | | `google.golang.org/protobuf` |

## Well-known libraries worth a dependency

Level 2 of the ladder is whatever `go.mod` already lists. Level 3, a new dependency, is justified only when it replaces non-trivial, error-prone code and the library is maintained, widely used, and small in API. These qualify when the standard library has no equivalent:

- `golang.org/x/sync` (`errgroup`, `singleflight`, `semaphore`), `golang.org/x/time/rate`, `golang.org/x/crypto` (`ssh`, `bcrypt`, `argon2`, `acme`), `golang.org/x/net` (`http2`, `proxy`, `websocket` alternatives), `golang.org/x/term`, `golang.org/x/sys/unix`, `golang.org/x/mod/semver`, `golang.org/x/text`. `golang.org/x/exp` is not in this list: it is unstable, and most of what people import from it has graduated.
- `github.com/google/go-cmp` for test diffs; `github.com/stretchr/testify` when the repository already asserts with it.
- `github.com/spf13/cobra` and `pflag` for a CLI with subcommands; `flag` for one command.
- `github.com/google/uuid`, `github.com/cenkalti/backoff/v5` for retry with jitter and budgets, `k8s.io/apimachinery/pkg/util/wait` and `k8s.io/utils` in a Kubernetes codebase that already depends on them.
- `gopkg.in/yaml.v3` or `sigs.k8s.io/yaml`: the standard library has no YAML.
- `github.com/prometheus/client_golang` for metrics exposition.

Do not add a dependency for: a contains loop, a retry of three attempts with a fixed sleep, a `Ptr` helper, a set type over `map[T]struct{}`, string padding, or a one-field config loader. The copy is the smaller surface.

## Other languages

Apply the same question with that language's standard library before judging shape. Python: `pathlib`, `itertools`, `functools.cache`, `dataclasses`, `enum`, `collections.Counter`/`defaultdict`, `contextlib`, `statistics`, `shutil`, `subprocess.run`, `argparse`, `logging`, `json`, `tomllib` (3.11). TypeScript and JavaScript: `Array` and `Object` methods including `Object.groupBy`, `structuredClone`, `URL` and `URLSearchParams`, `AbortController`, `Intl`, `fetch`, `node:fs/promises`, `node:path`, `node:util.parseArgs`, `node:test`. Shell: `getopts`, parameter expansion, `mapfile`, `printf` before `sed`/`awk` pipelines for simple field handling.
