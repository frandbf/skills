# Dave Cheney review criteria

Adapted from [The Zen of Go](https://dave.cheney.net/2020/02/23/the-zen-of-go).
These are review criteria, not automatic violations. Applying them outside Go is this skill's adaptation.

## Across languages

- Prefer understandable code over clever compression; maintainability matters more than line count.
- Give modules a clear purpose and names that communicate it.
- Make dependencies and mutable state explicit; check whether hidden state prevents isolation.
- Handle realistic failures explicitly. Error handling is part of the design.
- Keep the successful path easy to follow; early returns can reduce nesting.
- Require measurements for performance claims before adding complexity.
- Preserve tests of observable API behavior through refactoring.
- Use language features in moderation when a simpler approach suffices.

## When reviewing Go

- Prefer dependencies held by a type over mutable package globals when ownership is otherwise unclear.
- For each goroutine, identify its exit condition, who triggers it, and how completion is observed.
- Prefer letting callers control concurrency. Existing asynchronous APIs may require internal workers; preserve their contracts and verify lifecycle ownership.

Report a concrete location, consequence, and remedy. A principle alone is insufficient evidence for a finding.
