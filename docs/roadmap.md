# Roadmap

Open work, in priority order within each phase. Phases are roughly
sequential: each one makes the next safer to attempt. When an item is
done, remove it and record the outcome as described in
[AGENTS.md](../AGENTS.md#where-information-goes).

Each item says why it matters and what counts as done. Background for
many items is in the
[guest isolation review](reviews/2026-12-03-guest-isolation.md).

## Phase 1: make one slot dependable for daily use

1. **Validate an authenticated session in the restricted guest.**
   Run a real Copilot session through the keyring-backed plug in a
   guest without root sudo. Confirm the dedicated token cannot write to
   a repository.
   *Done when* both results are recorded in `pilot.md`.

2. **Back the Copilot home with a host directory.** Create
   `<assignment>/copilot-home` with mode 0700 and remount
   `copilot:copilot-config` to it during `mounting`, like `/workspace`.
   The internal guest mount is the likely cause of the stopped-Workshop
   removal failure on 0.9.9.
   *Done when* a pilot shows whether `stop` then `remove` now succeeds,
   and if it doesn't, the same test has been run on `go:mod-cache`. If
   removal works, update the recovery limitations in `design.md`. The
   home is removed on release.

3. **Add `slots respawn <n>`.** Restart Copilot or a shell in the same
   running Workshop, through the clean project path, without restarting
   the guest.
   *Done when* respawn works after Copilot exits, refuses unless the
   slot is `ready`, and has tests. Remove the "release and assign again"
   workaround from `workflow.md`.

4. **Flag idle slots.** Set tmux `monitor-silence` on slot windows so
   a session waiting at its AI-credit limit is noticed.
   *Done when* the option is set by `assign` and `respawn` and
   documented in `workflow.md`.

5. **Record usage reports.** Pass `--usage-output-file` into
   `/notes/.usage/` and keep those files out of planning commits.
   *Done when* a report appears after a session and is treated as
   untrusted, guest-reported data.

6. **Provide personal instructions without replacing the SDK's.** Point
   `COPILOT_CUSTOM_INSTRUCTIONS_DIRS` at a read-only location that the
   agent can't edit (not `/var/lib/workshop/sdk/pilot`).
   *Done when* the pilot confirms which file names Copilot reads there
   and that the SDK's Workshop instructions still apply.

## Phase 2: host-side review and handoff

1. **Notes review command.** Review a `/notes/.checkpoint.md` proposal
   against a host-owned snapshot. Commit only the selected regular
   files and the reviewed bytes, never the whole planning index. Reject
   symlinks, path escapes, nested `.git`, Git control files, and files
   not owned by the operator.
   *Done when* the rejection fixtures from pilot step 6 fail, a clean
   proposal commits only its paths, and the proposal file stays out of
   Git.

2. **Code bundle import helper.** Copy a guest bundle to private host
   storage, check that it is a regular file, import only the proposed
   refs into a trusted checkout, and list the old and new tip per
   branch.
   *Done when* a stack bundle imports without touching the agent
   checkout, and signing plus signature verification of a linear series
   is scripted or documented step by step.

3. **Return signed history.** Hand the signed series back as a separate
   ref, which the guest adopts only if its checkout is clean and its head
   still matches the reviewed head.
   *Done when* both the adopt and the refuse paths are exercised in a
   pilot.

4. **Git-config canary.** Prove that `assign`, `list`, `release`, and
   import never run host Git in an agent checkout.
   *Done when* a harmless canary in the checkout's `.git/config` never
   fires during a full cycle.

## Phase 3: four slots

1. **Run four simultaneous assignments.** Check duplicate checkout and
   notes rejection, cache reuse, resource use, and that releasing one
   slot leaves the others untouched.
2. **Measure disk use under a representative build.** Pick a disk
   budget for active slots.
3. **Test keyring access after a reboot and over SSH without an unlocked
   desktop session.** Test what a host reboot does to assigned slots.

*Done when* results for each are recorded in `pilot.md`, and the README
no longer says to start with one slot.

## Phase 4: templates and caches

1. **Copy every SDK directory in `prepare()`.** It copies only
   `pilot/` today. Then consider moving the guest lockdown into its own
   small project SDK listed last in `sdks:`.
2. **Move templates out of `pilot/`** once the controller is the
   supported route. Update `TEMPLATE` in `slots` and the docs that
   link to them.
3. **Optional apt proxy for setup only.** Add a local `apt_proxy`
   setting that `setup-base` uses and then removes before the lockdown.
   Decide between failing the launch and falling back to direct
   downloads when the cache is down. Deferred until fresh-launch time
   matters.
4. **Shared dependency and build caches.** These are disposable and easy
   to clear, and use the same remount mechanism as item 1.2. Never share
   `~/.cache/copilot` or anything else that holds executables run by
   other slots.

## Decisions needed

- **Network egress.** The guest has open outbound network access, so
  user-level installs are still possible. Decide whether to restrict it,
  for example to GitHub, the Copilot API, and module proxies, and how.

## Upstream (Workshop)

- Removing a stopped instance fails when internal SDK mounts can't be
  disconnected (bug filed).
- A Workshop-level apt proxy setting feeding cloud-init's `apt:` block.
- A supported way to replace the automatic `/project` mount, or to
  launch without passwordless sudo. Retest the workarounds if either
  ships.
