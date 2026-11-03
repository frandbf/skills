---
name: versions-review
description: Find what every versions.yaml in a spin-stack checkout pins behind its upstream, and turn that into one proposal to answer at once, instead of one entry at a time. One row per bump, across repositories, with the version proposed, what the entry's note says to verify, and the drift between repositories that pin the same input (a kernel at 7.2 here and 7.3 there). Everything is proposed, the person names the exceptions, and the accepted bumps are applied as one PR per repository. Use whenever the user asks whether there are updates, what is behind, what to bump, to update pins or dependencies pinned in versions.yaml, or in Spanish (hay actualizaciones, qué está atrasado, actualizar versiones, subir pins, hacer bump).
license: MIT
metadata:
  version: "1.0.3"
  type: workflow
  requires: go,git,gh,task
---

# versions.yaml review

Every spin-stack repository pins what it takes from outside in one file, `versions.yaml`, read by
go-tools' `versions` command (`go tool versions`, pinned by each repository's go.mod). Its
`check` says what is behind one repository's upstreams, and `bump <name> [version]` moves one
entry. Nothing runs the check for anyone: nobody is told. And a bump builds nothing: each entry's
`note` says what to run afterwards, and pins to the same input drift between repositories because
each check sees one file.

This skill is the layer above the command: every repository at once, one proposal, one answer.

## What the command gives you

```
go tool versions check              # what is behind; exit 1 when anything is, 2 on an error
go tool versions bump <name> [ver]  # pin an entry at <ver>, the newest when not named
go tool versions newer <name> <ver> # <ver> when newer than the pin, nothing when not
```

`task versions` and `task bump NAME=<name> [VERSION=<ver>]` wrap these where a Taskfile has
them; not every repository does, and go-tools itself runs `go run ./cmd/versions`.

The check's rows:

- `behind`, a newer version: the ordinary bump.
- `behind X is now sha256:...`: the same tag, at another digest (a floating tag such as
  `trixie`, `latest`, `18-alpine`). The bump changes only the pin; what it costs is the rebuild
  of whatever the image feeds.
- `follows <name>: ...`: moved with another entry, never by itself. `bump` without a version
  refuses it; the note says which version it takes (the leader's version, the leader's commit,
  a bundled plugin's version) and bump with that version explicitly.
- `the series is over: the pin stays until a person names another` (track `kernel`): kernel.org
  lists no more of the pinned series. Propose the series to move to; a bump alone leaves the pin.
- `the branch moved; the file did not`: not behind.
- A bump refused for an entry with `archive`: its note says how it is moved by hand.

## Workflow

### 1. Find the repositories

The checkout is one directory per repository, side by side. Take the directory the user names,
else the parent of the current repository. Every `*/versions.yaml` under it is in scope, unless
the user asks about one repository. A directory that is a git worktree of another repository in
the checkout is not a repository: the script skips it and says so. Its pins differ from the
main checkout's because its branch is older, which is no finding, and a bump there would be a
PR of the other repository.

### 2. Run the check everywhere

```
bash "${CLAUDE_PLUGIN_ROOT}/skills/versions-review/scripts/check_all.sh" [ROOT]
```

It runs the check in every repository in parallel and prints each table under the
repository's name with its exit status. A checkout on a branch other than main (a peer's
work) is checked at origin/main's file and the output says so: the proposal is about what is
merged. A repository whose go.mod does not pin the tool is printed with its file's header and
exit 3: its pins are moved by what the header names (website's `task sources:bump`, run daily
by its sync.yml), not by this skill. It reads registries, GitHub releases, kernel.org and
mirrors: it needs the network, and it takes a minute. An exit other than 0 or 1 is an error in
that repository (a track it could not read, no go.mod): report it as such, never as "nothing
behind", and never guess the newest version for it.

### 3. Read every versions.yaml

For each entry the check reports, read its `kind`, `track` and `note` from the file: the note
is what to verify after the bump and, for a follows entry, which version it takes. Read the
file's header too: it names the gate that fails on a pin written elsewhere, and what the
Taskfile does with the pins.

### 4. Build the proposal

One row per (entry, repository), grouped by entry name so the same input across repositories
is one block. Every row carries a proposed version, a class, and what to verify. Rules:

- **Every behind entry is proposed at the newest the check reports.** Digest moves included.
  Nothing is left out for being small; the person strikes rows, the skill does not.
- **Drift is a finding in itself.** When several repositories pin the same name at different
  versions, propose one version for all of them: the highest among the pins and the newests.
  When the repositories' tracks disagree about what newest is (one follows a stable series,
  another a release candidate), say so in the row and propose the highest series, marked
  DECISION with the reason. A repository whose own check says "not behind" still gets a row
  when it is behind the family.
- **A decision is still a row.** A series that is over, a `follows` of a web page, an archive
  moved by hand: propose a concrete answer (the next series, the version the page lists today,
  the commit) with the reason and the step that resolves it, marked DECISION. Do not drop it
  into prose and do not leave the version blank.
- **Followers ride with their leader.** A `follows <name>` entry is a sub-row of its leader's
  block, with the explicit version it takes and how that version was found (the leader's tag's
  commit from `gh api repos/<owner>/<repo>/git/ref/tags/<tag>`, the bundled plugin's
  `plugin.json`, the leader's own version). Its verification is the leader's.
- **Pins to spin-stack's own releases** (`spin-machine` in spin and spin-lane, `spin` in
  spin-ami, and so on) are rows like any other, with the ordering stated: a bump to a release
  that does not exist yet waits for the humans who cut releases.
- **Class** is one of: `digest` (same tag, new pin), `patch`, `minor`, `major`, `rc`,
  `date` (a snapshot or archive date), `decision`. Read it off the versions, not off the
  changelog.
- **Verify** is the note's instruction, quoted short: the task to run, the test that holds a
  follower to its leader, the lane that boots the result. When the note names none, write
  "the repository's gate" (`task lint`, `task check`, whatever the Taskfile calls it).

Present the proposal as one table, every row's answer defaulting to **yes**, and ask one
question: which rows to leave out, or "all". Do not ask per row, per repository, or per class.

Proposal format:

```
## <entry name>  <class>  <leader's upstream>
| repo | pinned | proposed | class | verify after |
| spin-ami | 7.2.11 | 7.3.1 | decision | kernel/host.config asserted after olddefconfig |
| spin-machine | 7.3-rc5 | 7.3.1 | decision | rename kernel/config-<version>, task kernel:build, task boot:bench |
Why: 7.3.0 is released; the rc series is over on both. Same kernel for host and guest.
```

End with the count of rows, the repositories touched, and the one question.

### 5. Apply the accepted rows

Per repository, in dependency order (a repository whose pin is another's release goes after
that release exists):

1. `git fetch` and fast-forward main; branch `versions/<yyyymmdd>`.
2. `go tool versions bump <name> [version]` per accepted row, in the file's order, leaders
   before followers, followers with their explicit version. A refused bump is reported with
   the command's message, not retried with a guess.
3. Run each row's verification where it is a command, before the gate, and commit what it
   changes: a note that says `task generate` after a bump means the generated code is part of
   the bump, and the gate diffs it (spin's buf bump failed its lane on one regenerated line,
   found after the push). A verification that needs hardware or hours (a kernel build, a boot
   lane) runs in that repository's CI: say so in the PR. A note that says a second file
   follows the bump (a Dockerfile's cache revision, an apk lock to regenerate, a config to
   rename) is part of the same commit.
4. One commit per repository, its message one line per move (`name: old -> new`), one PR per
   repository. Never push to main. The PR body lists the rows, each with its verification and
   whether it ran here or runs in CI.

Nothing in this skill cuts a release, and a bump is never applied before the person answered
step 4's question.

## Output

- Step 4: the proposal table and the question, nothing else.
- Step 5: per repository, the branch, the moves, what verification ran and its result, the PR
  link; and every row that could not be applied, with the command's message.
