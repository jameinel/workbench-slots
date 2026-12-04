# Agent instructions

These instructions are for coding agents working on this repository: the
`slots` controller, its Workshop templates, and its documentation. They
are not instructions for the Copilot sessions that run inside slots on
other projects.

This file holds stable conventions only. Open work and its order live in
[docs/roadmap.md](docs/roadmap.md); do not record task status here.

## What this project is

Workbench Slots is a host-side controller that runs up to four Copilot CLI
agents in parallel, each in a fresh Canonical Workshop inside a numbered
tmux window. A slot is assigned a standalone Git checkout and a task notes
directory from a central planning repository; releasing the slot removes
the Workshop and keeps both. The agent edits, builds, and tests, but has
no guest root, signing key, or GitHub write credential. The human reviews
and publishes from the host.

## Layout

| Path | Contents |
| --- | --- |
| `slots` | The controller: a single Python 3.11+ script (stdlib plus PyYAML) |
| `tests/test_slots.py` | Unit tests that fake `workshop`, `tmux`, and guest commands |
| `pilot/project/.workshop/` | Trusted Workshop templates; `prepare()` copies them into each fresh runtime project |
| `pilot/README.md`, `pilot/fixture/` | The manual one-slot pilot and its disposable fixtures |
| `config.example.toml` | Illustrative configuration; real config goes in untracked `config.local.toml` |
| `docs/` | Design, operator workflow, pilot findings, roadmap, and archived reviews |
| `state/`, `runtime/` | Untracked local pilot data; never commit or rely on their contents |

## Where information goes

| Document | Audience and scope |
| --- | --- |
| `README.md` | Operators: what it is, prerequisites, quick start, current one-line status, links. Keep it short. |
| `docs/workflow.md` | Operators: how to start, work on, review, pause, and finish a task. |
| `docs/design.md` | The current design, decisions, and safety invariants. Update it in the same change as any behavior change. |
| `docs/pilot.md` | Evidence: the acceptance checklist and dated experiment findings, with the Workshop version tested. Add findings; don't rewrite past results. |
| `docs/roadmap.md` | Open work in priority order. The only place for "what's next". |
| `docs/reviews/` | Dated, frozen review records. Don't edit them except to fix links. |
| `AGENTS.md` | Stable conventions for contributors. No progress or status. |

When a roadmap item is done, remove it from the roadmap and record the
outcome where it belongs: behavior in `design.md` and `workflow.md`,
test evidence in `pilot.md`, and the README status line if it changes
what an operator can do. Things that are designed but not implemented
must be labeled as such.

## Commands

```sh
python3 -m unittest discover -s tests
```

The tests need no Workshop, tmux server, or credentials. There is no
linter or build step. `./slots assign` and `./slots release` launch and
remove real Workshops; don't run them, or `workshop` itself, unless the
user asks for a pilot run with disposable data.

## Safety invariants

Changes must preserve these. If a change seems to require breaking one,
stop and ask.

- **Never run host Git in an agent-writable checkout,** even for status.
  Inspect inside the guest; move code to the host as a bundle.
- **Never run `workshop` against a guest-used runtime directory.** Always
  pass an explicit `-p`. The controller exchanges in a clean directory
  from trusted templates and the host-saved project ID; never read the
  guest's `.workshop.lock` or definitions.
- **Persist each lifecycle phase before acting on it** (see the phase
  list in `design.md`). Retain the reservation whenever the outcome is
  uncertain. Release must be safely retryable after any interruption.
- **Don't follow symlinks** out of guest-writable mounts when listing,
  cleaning up, quarantining, or snapshotting.
- **Never delete checkouts or notes.** Release removes only the
  Workshop and its runtime directory.
- **No guest root.** The trusted `setup-base` removes root sudo and the
  `sudo`, `lxd`, and `adm` groups, and the controller verifies this
  before starting a pane. System packages are installed only at setup.
- **No credentials in the repository, configuration, or runtime
  project.** Config holds keyring lookup attributes only. The guest gets
  a Copilot-only token and nothing that can publish.
- **No host sockets in guests.** Don't mount tmux, controller, SSH agent,
  or keyring sockets.
- **Publishing stays manual.** Don't add a path that lets a guest push,
  edit a PR, or post a reply.

## Code conventions

- Keep `slots` a single, dependency-light script unless the roadmap says
  otherwise.
- Route external commands through `call()` and `workshop()`, and guest
  checks through module-level helpers, so tests can patch them.
- Report expected failures with `require()` or `SlotError`; `main()`
  turns them into a one-line error and exit status 1.
- For each new lifecycle step, add tests for failure and for interruption,
  and check that `release` can recover afterward. The existing
  fault-injection tests show the pattern.
- Treat anything the guest wrote as untrusted input: validate its format
  strictly, as `assign` does with the reported commit and branch.
- Template files under `pilot/project/.workshop/` are trusted and run as
  root at setup; review changes there as security-sensitive.

## Writing conventions

- Use American English. Wrap Markdown prose at about 72 columns.
- Say which Workshop version a finding was tested on, and keep tested,
  untested, and designed-but-unimplemented separate.
- Use conventional commit subjects (`feat:`, `fix:`, `docs:`, `test:`,
  `chore:`).

## Local-only files

Keep these untracked: `config.local.toml`, `state/`, `runtime/`, logs,
and anything containing real repository paths, assignments, reviews, or
credentials. The controller's `runtime_root` must be outside this
repository.
