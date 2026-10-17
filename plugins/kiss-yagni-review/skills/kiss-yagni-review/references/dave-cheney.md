# Dave Cheney review criteria

Adapted from [The Zen of Go](https://dave.cheney.net/2020/02/23/the-zen-of-go) (2020) and
[Practical Go: Real world advice for writing maintainable Go programs](https://dave.cheney.net/practical-go/presentations/qcon-china.html) (2019).
These are review criteria, not automatic violations. Applying the general ones outside Go is this skill's adaptation. A principle alone is not a finding: report a concrete location, the consequence, and the remedy, and name the criterion.

Cheney's framing matters for this skill: Go "is not a language which optimises for the least number of lines in a program". The goal is code the next reader can maintain. Line count is this skill's measurement of surface, not its definition of good. Most of his criteria delete code anyway, and the third column below says how.

## The Zen of Go, as review questions

| Principle | Ask | Deletes |
| --- | --- | --- |
| Each package fulfils a single purpose | Does the package name say what it provides? Is anything in it there only because it had nowhere else to go? | `util`, `common`, `base`, `helpers` packages; re-exports |
| Handle errors explicitly | Is every error either handled or returned, and never ignored with `_`? | nothing; this is a correctness gate |
| Return early rather than nesting deeply | Is the success path at the left margin? Are preconditions guard clauses? | `else` branches, nested `if` ladders |
| Leave concurrency to the caller | Does a library function start goroutines the caller cannot see, stop, or wait for? | internal worker pools, done channels, result channels |
| Before you launch a goroutine, know when it will stop | For each `go`, what is the exit condition, who triggers it, how is completion observed? | goroutines with no exit; sometimes the goroutine itself |
| Avoid package level state | Does a package-level `var` couple distant code or prevent parallel tests? | `init()` functions, `sync.Once` init guards, global registries |
| Simplicity matters | Would a new teammate understand it without the author? Is a clever construct hiding a plain one? | clever compression |
| Write tests to lock in the behaviour of your package's API | Do tests exercise the public API, so a compact rewrite is safe to check? | nothing; it is what makes deletion safe |
| If you think it's slow, first prove it with a benchmark | Is complexity justified by a measurement, or by a hunch? | caches, pools, and fast paths without a benchmark |
| Moderation is a virtue | Are goroutines, channels, embedding, generics, and reflection used because they were needed? | channels where a mutex or a return value does; interfaces of one |
| Maintainability counts | Is the code written for the reader, not the writer? | commentary that restates code |

## Practical Go, the parts that remove code

**Identifiers and comments** (sections 2 and 3)

- Choose identifiers for clarity, not brevity; let the distance between declaration and use set the length. Do not name variables for their types.
- Comments on variables and constants describe their contents, not their purpose. Document every public symbol. "Don't comment bad code, rewrite it." A commented block of code is a function waiting for a name.

**Package design** (section 4)

- A good package starts with its name. Avoid `base`, `common`, `util`: they collect what has no home.
- Return early rather than nesting deeply: guard clauses first, the success return last, the happy path visible by line of sight.
- Make the zero value useful, as `sync.Mutex`, `bytes.Buffer`, and a nil slice are. A type with a useful zero value needs no constructor and no nil checks at its call sites.
- Avoid package level state: "Mutable global state introduces tight coupling between independent parts of your program." Give a type its dependencies as fields.

**Project structure** (section 5)

- Consider fewer, larger packages: "Your default position should be to not create a new package." Go has only exported and unexported, so a new package exports what it needed to share. Arrange files by import statement, prefer internal tests, and use `internal/` to shrink the public surface.
- Keep `package main` as small as possible: parse flags, open connections, hand off. Logic in `main` is logic without tests.

**API design** (section 6)

- Design APIs that are hard to misuse. Be wary of several parameters of the same type; a `bool` parameter is two functions in one.
- Design for the default use case. Discourage `nil` as a parameter: "Don't mix nil and non nil-able parameters in the same function signature." Prefer variadic parameters to `[]T` when callers usually pass one or a few values; a required first parameter plus `...T` forbids the empty call.
- Let functions define the behaviour they require: accept `io.Writer`, not `*os.File`. The narrowest interface is the easiest to test and the most reusable, and it is usually already in the standard library (`io.Reader`, `io.Writer`, `fs.FS`, `http.Handler`, `slog.Handler`).

**Error handling** (section 7)

- Eliminate error handling by eliminating errors: "change your code so you do not have errors to handle." His examples are the standard library doing the work: a `bufio.Scanner` loop with one `sc.Err()` check replaces a `bufio.Reader` loop that checks every read and still gets the last line wrong, and an `errWriter` that records the first failure turns a sequence of checked writes into unchecked calls and one return. "When you find yourself faced with overbearing error handling, try to extract some of the operations into a helper type." This is the principle behind the reuse pass.
- Only handle an error once. Logging and returning is handling it twice: duplicate log lines, and a forgotten `return` after a log passes bad data onward. Add context when returning (`fmt.Errorf("...: %w", err)`), and let the top of the program decide what to log.

**Concurrency** (section 8)

- Keep yourself busy or do the work yourself: if a goroutine's result is needed before anything else can happen, call the function. `select {}` and spin loops hide the problem.
- Leave concurrency to the caller: a synchronous function or a callback is easier to compose than one that starts goroutines internally. A function that returns a channel decides buffering, cancellation, and error reporting for every caller at once.
- Never start a goroutine without knowing when it will stop, and how its error gets back to whoever started it. If a critical goroutine stops, the program should stop.

## The Go checklist this skill reports

For Go code in scope, the report states the outcome of each of these, even when the outcome is "none found":

1. Package-level mutable state and `init()` in the scope
2. Every `go` statement: exit condition, trigger, and how completion or error is observed
3. Errors handled exactly once; no log-and-return; wrapping with `%w` where context is added
4. Types whose zero value could be made useful instead of a constructor or nil checks
5. Nesting the success path cannot be read through
6. Signatures easy to misuse: same-typed adjacent parameters, `bool` modes, `nil` as a default
7. Hand-rolled code the standard library already provides (the reuse pass, with [go-stdlib-replacements.md](go-stdlib-replacements.md))

## Across languages

- Prefer understandable code over clever compression; maintainability matters more than line count.
- Give modules a clear purpose and names that communicate it. Avoid `utils`.
- Make dependencies and mutable state explicit; check whether hidden state prevents isolation.
- Handle realistic failures explicitly, once. Error handling is part of the design, and the standard library often has the type that removes the repetition.
- Keep the successful path easy to follow; early returns reduce nesting.
- Require measurements for performance claims before adding complexity.
- Preserve tests of observable API behavior through refactoring.
- Use language features in moderation when a simpler approach suffices.
- Accept the narrowest interface a function needs, and prefer the one the standard library already defines.
