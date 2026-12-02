# Design

## What stays put

- **A slot** has a numbered Workshop, its installed toolchain and build
  tools, and a window in a single host tmux session. Start with one slot
  and expand to four. Window `0: coordinator` runs a regular host shell;
  windows `1` through `4` are for Workshop slots. Reach the host over
  an existing private SSH route and attach to the same tmux session used
  locally.
- **A checkout** is standalone and named for a branch or a stack. Its host
  path remains a useful review cue: the controller swaps checkouts instead
  of switching an existing checkout to an unrelated task. Host worktrees
  remain useful for human work but are not the agent's Git store. Create
  standalone checkouts on demand, not for the whole backlog.
- **A task** has one record directory in the central planning repository.
  It keeps the same directory through pauses, reassignment, and handoff.
  There are no separate planning branches to reconcile.

Each Workshop gets a minimal runtime project root, separate from the
controller and from other slots. Workshop mounts its project root
read/write: do not use the outer repository, source checkout parent, central
planning checkout, or their common ancestor as that root. Keep the trusted
templates and assignment state outside it. Treat anything generated into
the runtime project root as guest-writable; the host must not execute it or
reuse changed definitions as trusted configuration.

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
  paths before changing mounts. Verify the mount sources through
  Workshop, then check the checkout inside the guest before launching
  Copilot. Use a host-set title such as `2: example/bootstrap-stack`;
  disable `allow-rename` and `automatic-rename` for slot windows. Use the
  controller's assignment record, not terminal output, when reviewing.
- **Release:** show guest-reported code status and whether a checkpoint
  proposal is pending. Require the agent to stop or ask for explicit
  confirmation before interrupting it. Stop the Workshop before releasing
  the reservation. Leave the checkout and central notes intact.

A host lock in the controller's private state directory serializes changes
to assignments. Persist the transition before changing Workshop state:
`free` → `assigning` → `ready` → `releasing` → `free`. An interrupted
assignment or release retains its reservation. Recovery checks the actual
Workshop state and mount sources, stops the guest if needed, and either
completes the intended transition or returns to a verified free state.
Never report `ready` or start Copilot after a partial mount swap.

On cross-task reassignment, restore the Workshop's trusted post-provisioning
baseline. `workshop restore` requires a ready Workshop and resets remounts
to their defaults, so restore **before** attaching the next task's mounts.
Use inactive defaults that do not expose another task, and stop the Workshop
before remounting an existing nonempty source. Reattach and verify the
mounts before starting Copilot again. Guest home state, Copilot sessions,
shell state, and temporary files should not cross that boundary. Do not
keep a writable cross-task cache in the pilot. Measure the complete path
before deciding whether further cache reuse is warranted.

## Related branches

Most assignments use a branch-named checkout. For a dependent stack, use
one stack-named standalone checkout with all of its local branch refs
and one notes directory. Branch names do not determine the mount paths;
there is no task registry. The agent can switch branches, restack,
resolve conflicts, and test inside that one slot without host involvement
between layers. A branch switch within the same checkout and task does not
trigger a restore. If a second agent needs the same stack, give it a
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

## GitHub and approval

Workshop sessions get no publishing token, host SSH agent, signing key,
or host GitHub login. Use a dedicated fine-grained credential with
Copilot Requests and no repository write permissions. Assume the guest
can read and copy any credential it receives. Verify public PR, review,
and inline-comment reads without write credentials; defer private reads
until the public pilot passes. Keep GitHub MCP read-only in development
sessions.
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
