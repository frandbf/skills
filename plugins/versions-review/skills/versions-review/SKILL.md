---
name: versions-review
description: Find what every versions.yaml in a spin-stack checkout pins behind its upstream, and turn that into one proposal to answer at once, instead of one entry at a time. One row per bump, across repositories, with the version proposed, what the entry's note says to verify, and the drift between repositories that pin the same input (a kernel at 7.2 here and 7.3 there). Everything is proposed, the person names the exceptions, and the accepted bumps are applied as one PR per repository. Also the rollout of a go-tools change across those repositories: who has taken it, whose Dependabot PR is open, who has no scheduled refresh, which follows entries could be with. Use whenever the user asks whether there are updates, what is behind, what to bump, to update pins or dependencies pinned in versions.yaml, whether the repositories have taken go-tools' latest, or in Spanish (hay actualizaciones, qué está atrasado, actualizar versiones, subir pins, hacer bump, llevar go-tools a todos los repos).
license: MIT
metadata:
  version: "1.1.0"
  type: workflow
  requires: go,git,gh,task
---

# versions.yaml review

Every spin-stack repository pins what it takes from outside in one file, `versions.yaml`, read by
go-tools' `versions` command: the latest release, which each repository's `go tool task` puts on
its PATH. Its `check` says what is behind one repository's upstreams, `bump <name> [version]`
moves one entry and every entry tracked `with` it, and `refresh <name>...` moves several, a
commit each, and with `-propose` opens them as one pull request.

What is mechanical runs in GitHub Actions, per repository, and needs nobody: a scheduled
`versions refresh -propose` proposes what is behind and the repository's CI checks it, and
Dependabot moves go-tools itself in go.mod (each release is tagged `v0.<YYYYMMDD>.<N>`, a module
version). What is left is judgment, and that is this skill: every repository at once, the drift
nothing declared, the decisions (a major, a series that ended, a `follows` only a person can
read), the verification a CI cannot run (a boot, a build as root), and the rollout of a go-tools
change to every repository.

## What the command gives you

```
versions check                       # what is behind; exit 1 when anything is
versions bump <name> [ver]           # pin an entry at <ver>, the newest when not named, and
                                     # every entry with it in the same file
versions refresh [-propose] <name>.. # bump each, a commit each; -propose opens the pull request
versions newer <name> <ver>          # <ver> when newer than the pin, nothing when not
```

From anywhere, without a repository's go.mod: `go run
github.com/spin-stack/go-tools/cmd/versions@latest <command>`, which is what the scripts run.

`task versions` and `task bump NAME=<name> [VERSION=<ver>]` wrap these where a Taskfile has
them; not every repository does, and go-tools itself runs `go run ./cmd/versions`.

The check's rows:

- `behind`, a newer version: the ordinary bump.
- `behind X is now sha256:...`: the same tag, at another digest (a floating tag such as
  `trixie`, `latest`, `18-alpine`). The bump changes only the pin; what it costs is the rebuild
  of whatever the image feeds.
- An entry tracked `with <name>` (or `with <name> pin`) is at that entry's version (or pin):
  `check` says it is behind the other as the file has it, a bump of the other moves both in one
  commit, and the repository's gate fails while they differ. It is never a row of its own: it
  rides with its leader.
- `with <owner/repo> <name>`: the same, of another repository's versions.yaml at its default
  branch (spin-ami's grafana is spin's). `check` says it is behind the day the other moves; the
  bump takes what the other has. Needs GITHUB_TOKEN or GH_TOKEN for a private repository.
- `follows <...>: ...`: a relation the file cannot compute (a bundled plugin's version, a web
  page, another repository not yet declared `with`). `bump` without a version refuses it; the
  note says which version it takes, and bump with that version explicitly.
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
merged. A repository whose go.mod has no go-tools is printed with its file's header and exit 3.
A file whose header says a workflow of its own moves it (website's `task sources:bump`, run
daily by its sync.yml) is checked like the others, and its rows say that workflow will move
them: they are not this skill's to apply. It reads registries, GitHub releases, kernel.org and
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
- **Followers ride with their leader.** A `with` entry is a sub-row of its leader's block, moved
  by the leader's bump. A `follows <name>` entry is a sub-row too, with the explicit version it
  takes and how that version was found (the bundled plugin's `plugin.json`, the leader's tag's
  commit from `gh api repos/<owner>/<repo>/git/ref/tags/<tag>`). Its verification is the
  leader's. A `follows` whose version the file could compute (the leader's own version or pin,
  or another repository's entry) is also a rollout row: propose turning it into `with`.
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
2. `versions refresh <name>...` with the accepted rows that move to their newest: a commit each,
   `with` entries in their leader's commit, and what it could not move listed with the command's
   message. A row at another version than the newest is `versions bump <name> <version>`, then
   its own commit (`versions: <name> <version>`); a `follows` row is bumped with its explicit
   version. A refused bump is reported with the command's message, not retried with a guess.
3. Run each row's verification where it is a command, before the gate, and commit what it
   changes: a note that says `task generate` after a bump means the generated code is part of
   the bump, and the gate diffs it (spin's buf bump failed its lane on one regenerated line,
   found after the push). A verification that needs hardware or hours (a kernel build, a boot
   lane) runs in that repository's CI: say so in the PR. A note that says a second file
   follows the bump (a Dockerfile's cache revision, an apk lock to regenerate, a config to
   rename) is part of the same commit.
4. One commit per entry (AGENTS.md: each is checked before the next), one PR per repository.
   Never push to main. The PR body lists the rows, each with its verification and whether it
   ran here or runs in CI.

Nothing in this skill cuts a release, and a bump is never applied before the person answered
step 4's question.

## Rollout of a go-tools change

When go-tools changed something every repository should take - a track, a gate, the refresh
command - or the person asks whether the repositories are current:

```
bash "${CLAUDE_PLUGIN_ROOT}/skills/versions-review/scripts/rollout.sh" [ROOT]
```

Per repository it prints the go-tools its go.mod pins against the latest module version, the
open Dependabot pull request that moves it, whether a workflow refreshes its pins, and each
`follows` entry. Propose, as one table answered once like step 4:

- **go.mod behind** with a Dependabot pull request open: its CI is the check; say whether it
  passes (`gh pr checks`), and that merging it is the person's. With none open: Dependabot's
  cooldown (seven days in these repositories) may not have reached the release yet; propose `go
  get github.com/spin-stack/go-tools@latest`, `go mod tidy` and the repository's gate as a PR of
  its own only when the change is needed sooner.
- **no refresh**: propose the two files the versions page of go-tools shows - a `refresh` task
  that is `versions refresh -propose <entries>` and a weekly workflow that runs it - with the
  entries a CI build checks (the rest stay a person's, as each note says). A repository whose
  checks must run on the pull request opens it as its GitHub App, as spin-ami's refresh does.
- **a refresh in shell** (`refresh:move`, `refresh:kernel`): propose replacing what
  `versions refresh -propose` does - bump, commit, branch, PR, superseding - and keeping what is
  the repository's own (spin-ami's lock, scan and module lists).
- **a computable `follows`**: propose its `with` form, the leader moving first when the two
  differ today, since the gate fails while they do.

Each accepted row is a branch and a PR of its repository, checked as its AGENTS.md says; a change
to a workflow is checked by its next run, which the PR says.

## Output

- Step 4: the proposal table and the question, nothing else.
- Step 5: per repository, the branch, the moves, what verification ran and its result, the PR
  link; and every row that could not be applied, with the command's message.
- Rollout: the table and the question; then per repository the PR link and its checks.
