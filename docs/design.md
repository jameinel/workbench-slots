# Design

## What stays put

- **A slot** is a numbered window in a single host tmux session. The
  Workshop lives for one assignment, not for the lifetime of the slot.
  Start with one slot and expand to four. Window `0: coordinator` runs
  a regular host shell; windows `1` through `4` are for Workshop slots.
  Reach the host over an existing private SSH route and attach to the
  same tmux session used locally.
- **A checkout** is standalone and named for a branch or a stack. Its host
  path remains a useful review cue: the controller swaps checkouts instead
  of switching an existing checkout to an unrelated task. Host worktrees
  remain useful for human work but are not the agent's Git store. Create
  standalone checkouts on demand, not for the whole backlog.
- **A task** has one record directory in the central planning repository.
  It keeps the same directory through pauses, reassignment, and handoff.
  There are no separate planning branches to reconcile.

Each Workshop has one assigned checkout and task notes directory, plus its
own Copilot home. The checkout normally represents one branch, but can
contain a related stack or be in a detached state. The checkout and notes
outlive the Workshop; its Copilot home belongs to that Workshop and is
not the authoritative task record.

Generate a new, minimal runtime project from trusted templates for each
assignment, outside the controller repository and separate from the
checkouts, planning repo, and other slots. Workshop mounts that directory
read/write at `/project`; treat everything in it as guest-writable once
the Workshop starts. Always pass an explicit `-p` to Workshop. Do not
launch or refresh from a directory a guest has used. Keep trusted
templates, the assigned Workshop name, and the original project ID in
host-only storage.

| Guest path | Access | Source |
| --- | --- | --- |
| `/workspace` | Read/write | Assigned standalone checkout, with independent Git metadata in checkpoint mode |
| `/planning` | Read-only | Dated host snapshot of selected shared plans and references, without Git metadata |
| `/notes` | Read/write | Only the assigned task's existing directory in the central planning checkout |

Use `/planning` for shared context and `/notes` as the authoritative live
copy of the assigned record. The coordinator can include intentional
uncommitted edits when preparing a snapshot; other tasks' working changes
are not synced live. The coordinator owns shared plans and reservations.
Enforce one active writer per notes directory and per code checkout.
Agents working in other slots should have neither a writable mount of those
notes nor a mount of the central planning Git metadata.
Host listing, release checks, and snapshot preparation must not follow
symlinks out of guest-writable mounts.

## Host controller

The host-only interface is `slots list`,
`slots assign <slot> <checkout-path> <notes-path>`, and
`slots release <slot>`. Run it from the coordinator window or any host
shell. There is no coordinator daemon or extra agent with host privileges.
The coordinator window is also where the human reviews and signs changes,
updates shared plans, and approves publication. Do not mount the host
tmux or controller sockets into a Workshop.

- **List:** show Workshop state, assigned host paths, and tmux target.
  Label any guest-reported branch, commit, or dirty status as such; a
  stale report is not verification of the assignment.
- **Assign:** resolve the two existing paths under the allowed checkout
  and planning roots. Reject overlapping reservations and reserve both
  paths before launch. Use the slot name, such as `slot-2`, in a fresh
  project, and record its new project ID before giving the agent access.
  Launch with harmless default mounts, stop, remount the checkout, notes
  and planning snapshot, then start. Verify the mount sources through Workshop and
  check the checkout inside the guest before launching Copilot. Use a
  host-set title such as `2: example/bootstrap-stack`; disable
  `allow-rename` and `automatic-rename`. Use the host assignment record,
  not terminal output, when reviewing.
- **Release:** show guest-reported code status and whether a checkpoint
  proposal is pending. Require the agent to stop or ask for explicit
  confirmation before interrupting it. Leave the checkout and central
  notes intact. If retiring the checkout as well, export unpublished
  commits from within the guest before teardown and preserve uncommitted
  files separately; a Git bundle does not contain them.

A host lock in the controller's private state directory serializes changes
to assignments. Persist each transition before acting:
`free` → `launching` → `mounting` → `sealing` → `starting` → `ready`
→ `releasing` → `removing` → `cleanup` → `free`. An interrupted launch or mount retains
its reservation. Retry `release` to retire the partial assignment after
any pending Workshop change finishes; the controller does not resume a
partial assignment. A failed removal retains the reservation until it can
verify that the Workshop is gone, even if it is reported stopped.

After the final start, and before inspecting the checkout or starting
an agent, use the atomic directory exchange tested in [the pilot](pilot.md):
replace the guest-used runtime at the same path with a clean directory
containing trusted templates and the host-saved project ID. Persist the
`sealing` phase before starting, since even an interrupted start may have
exposed the mounted checkout. The running guest's bind mount stays on the
moved-aside directory. On release, verify the clean directory and issue
`workshop remove` against it while the Workshop is still running; let it
disconnect mounts and stop the guest.
On Workshop 0.9.9, explicitly stopping first broke removal with the
pilot's internal SDK mounts. Do not restart a potentially dirty guest
against the clean path: the restart probe showed that `/project` rebinds
to that path and becomes guest-writable again. Never read the old lock
or definitions.

The pilot SDK installs system packages during setup, removes the
`workshop` user's cloud-init root sudo rule and membership in the `sudo`,
`lxd`, and `adm` groups, and locks its password. Workshop uses sudo to
run project hooks and guest commands as `workshop`, so the user retains
sudo permission only to that same user and group. Before starting a pane,
the controller checks the sudo policy, account lock, and effective groups.
A failed check retains the reservation. System-level SDK hooks still run
as root. If a system package is missing, record it in the task notes and
add it to the trusted template for a fresh Workshop; user-level installs
and outbound network access remain possible.

### Recovery limitations

- **Stopped Workshop:** keep the reservation if removal cannot be
  verified. Workshop 0.9.9 fails to disconnect internal SDK mounts from
  a stopped instance, including through `workshop disconnect`; no safe,
  supported recovery has been established. Do not restart the old guest
  against the clean project or force-delete its LXD instance. Reassignment
  remains blocked until removal can be verified. Host reboot behavior has
  not been tested.
- **Guest-root leftovers:** once Workshop removal is verified, an
  undeletable assignment directory is moved to private host-managed
  quarantine without following symlinks. The path is reported for
  operator cleanup and the reservation is cleared only after the move
  succeeds. Release never invokes host `sudo` or alters task mounts.
  Host notes review is not yet implemented; it must flag and reject
  files or directories not owned by the operator, alongside symlinks
  and Git control files.
- **Detached HEAD:** assignment records the guest-reported commit ID
  and `slots list` reports `detached`. The controller does not switch
  refs or change an in-progress rebase or bisect.

Do not use `workshop restore` to hand a slot to another task: the pilot
observed SDK state surviving restore. A fresh Workshop can reuse cached
images and SDKs. Dedicated dependency and build caches may also be shared
between Workshops; they are disposable and should be easy to clear when
stale or corrupt. Shared build caches are a design goal, not yet
implemented by the pilot. Keep launch and teardown sequential initially.
The pilot saw no growth at the pool's displayed precision after 12 warm
launch/remove cycles. Measure disk use under a representative build
separately.

## Related branches

Most assignments use a branch-named checkout. For a dependent stack, use
one stack-named standalone checkout with all of its local branch refs
and one notes directory. Branch names do not determine the mount paths;
there is no task registry. The agent can switch branches, restack,
resolve conflicts, and test inside that one slot without host involvement
between layers. A branch switch within the same checkout and task does not
replace the Workshop. If a second agent needs the same stack, give it a
read-only snapshot rather than a second writable mount.

For review, the guest can produce one bundle containing the proposed
stack refs and list the old and new tip per branch. The host checks the
refs and reviews the stack in its trusted checkout. Stack-aware push and
PR orchestration are outside the pilot.

## Local changes and planning commits

Choose a code commit policy per project:

- **Unsigned checkpoints:** the agent can create local commits in the
  standalone checkout. Have the guest export a bundle and import only the
  reviewed refs into a trusted host checkout. Review the series and
  recreate it with the host's signing key if signatures are required.
  Compare the series before and after signing and verify every outgoing
  commit. Return the signed history as a separate ref. Move the agent's
  branch to it inside the guest only if the checkout is clean and its
  current head still matches the reviewed unsigned head; otherwise
  preserve both histories for manual reconciliation.
- **Host-reviewed commits:** the agent proposes diffs; the host creates
  the commits after review. If the policy must prevent guest-created
  commits rather than merely disregard them, keep Git metadata out of the
  writable mount.

Never run host Git against an agent-writable code checkout, even for
status or import. Run inspection inside the guest. The host imports an
artifact, not a Git repository path, and must not use agent-writable Git
configuration, hooks, or checkout contents as host instructions.

Task records are edited in place, so the central planning checkout can
contain uncommitted changes from several slots. Workers can record progress
continuously and leave an untracked `/notes/.checkpoint.md` proposal when
there is a meaningful milestone. The proposal is not executable and does not
authorize a commit. Its draft format is:

```text
Subject: docs(planning): record refresh validation

Record which code commit was tested and what remains unresolved.

Files: status.md, reply-review.md
```

The host reviews the actual diff, including new files, and the proposed
message. Only explicitly selected regular files within the assigned
directory are eligible. Reject symlinks, path escapes, nested `.git`,
and Git control files such as `.gitignore` and `.gitattributes`; do not
let ignore rules hide files from the review. Serialize host commits,
review a host-owned snapshot, and commit only those reviewed bytes and
paths, never the whole planning index. The proposal itself stays out of
Git. Where the planning workflow ties a checkpoint to approved
publication, leave the notes uncommitted until that step completes.

## Copilot usage

Give each Workshop its own Copilot home instead of mounting the host's
personal `~/.copilot` or sharing one writable Copilot home across slots.
Seed it with selected personal instructions when needed, preserving the
Workshop instructions supplied by the Copilot SDK. Use the separate
restricted token described below. Session history and settings in this
home are per Workshop; a new assignment starts with a new home. The
pilot currently uses a guest-local home via an internal mount; seeding
instructions and the eventual storage and cleanup mechanism still need
implementation and verification.

Use the Copilot version supplied by the SDK's `latest/stable` channel.
Slot panes set `COPILOT_AUTO_UPDATE=false`, including shell sessions, so
Copilot does not update itself at startup. A fresh Workshop can pick up
a newer SDK version.

The controller defaults to `--max-ai-credits 300`. The per-project
`max_ai_credits` override must be at least 30 credits. This
is a soft session cap shared by subagents, not an account or task budget:
one response can overshoot, and `/clear` resets usage while keeping the
limit. The operator can raise the limit from the slot window. A fresh
guest resumes from the checkout and notes, not an earlier Copilot session.

Record reported usage in `/notes/status.md` alongside test results. If
raw session reports are kept under `/notes/.usage/`, exclude them from
planning commits. Mark a missing report as missing, not zero. Treat
these numbers as guest-reported; use GitHub billing for an enforced
spending limit.

## GitHub and approval

Workshop sessions get no publishing token, host SSH agent, signing key,
or host GitHub login. Use a dedicated fine-grained credential with
Copilot Requests and no repository write permissions. Assume the guest
can read and copy any credential it receives. Verify public PR, review,
and inline-comment reads without write credentials; defer private reads
until the public pilot passes. Keep GitHub MCP read-only in development
sessions.

Prefer Workshop's secret interface for delivery. Store the dedicated
token in the host keyring. Generate a `system` secret slot from trusted
host configuration containing only lookup attributes for that one item,
never its value. Explicitly connect `copilot:github-token` after launch
and before starting the agent. Do not use guest-edited definitions to
choose a secret or mount the host keyring socket. If the keyring is
unavailable, the operator can supply the token to one guest Copilot
process without saving a login. Disconnecting the plug blocks future
lookups; it does not revoke the token or erase copies already retrieved.

Per-tool MCP permissions or narrow Git shell rules can reduce prompts, but
neither replaces credential isolation. Do not expose host management sockets
or a publishing service to the guest.

Use a separate host-side action for each push, PR creation or edit, and
review reply. Show the action, destination, exact text, and old/new commit
IDs where applicable. Approval applies only to that reviewed action and
payload. For a refresh, verify any required signatures and stop if the
remote branch no longer matches the reviewed head. Local commits, pushes,
and subsequent PR edits are distinct operations.

The first version uses manual host review and publication. Later
automation can execute a reviewed operation without granting general write
access to an agent. Workshop isolation and withholding write credentials
do not block all outbound network traffic or prevent code from being sent
to a service; any stricter egress policy is a separate decision.
