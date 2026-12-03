# Using Workbench Slots

You keep a backlog of tasks. Each task has a standalone checkout and a
notes directory in the central planning repo. A few **slots** run Copilot
on those tasks at once, each inside its own disposable Workshop. You start
a task in a free slot and check in on it from tmux. Its work is reviewed
and published from the host, and you release the slot when you switch
tasks or finish. The checkout and notes hold the task's state; the slot
holds nothing you need to keep.

| Term | What it is |
| --- | --- |
| Task | A piece of work: one branch, or a stack of related branches |
| Checkout | The task's standalone Git clone on the host, mounted at `/workspace` |
| Notes | The task's directory in the planning repo, mounted at `/notes`; the agent's live record |
| Shared plans | A dated, read-only copy of selected planning documents, mounted at `/planning` |
| Slot | A numbered tmux window running Copilot in a fresh Workshop |
| Coordinator | tmux window 0, a host shell where you run `slots` and review work |

A task usually goes through these stages:

1. **Start**: create the checkout and notes, then assign a slot.
2. **Work**: the agent edits, builds, and tests; you steer it in its
   window.
3. **Review and publish**: you review checkpoints on the host and
   approve each push, PR update, or reply.
4. **Pause and resume**: release the slot and assign it again later,
   in any free slot.
5. **Finish**: bring the final work into trusted history and close the
   notes.

This guide follows one example task, `fix-bootstrap`, through each stage.
If you haven't set up the host yet, start with the [README](../README.md)
and [create a Copilot token](#create-or-rotate-a-copilot-token).

## Start a task

Create a standalone checkout from a trusted source, and a notes directory
for the task. For example, to branch from `main`:

```sh
checkout=~/src/agent-checkouts/example/fix-bootstrap
notes=~/src/planning/upstream/fix-bootstrap
git clone --branch main https://github.com/example-org/example-project.git "$checkout"
git -C "$checkout" switch -c fix-bootstrap
mkdir -p "$notes"
```

Use paths under the `checkout_root` and `planning_root` in your
`config.local.toml`. For a stack of related branches, put all of them in
one checkout so one agent can update them together. Use a clone, not a
linked worktree.

Write `$notes/status.md` with the goal, the base, how to validate the
work, and any related PRs or dependencies. This is the agent's starting
brief and where it records progress.

If the shared plans have changed, update your `planning_snapshot` source;
each assignment copies it. Then pick a free slot and assign the task:

```sh
./slots list
./slots assign 1 "$checkout" "$notes"
```

Assignment takes about half a minute. The controller launches a fresh
Workshop, mounts the checkout, notes, and shared plans, verifies them, and
starts Copilot in window `1: fix-bootstrap`.

## Work with a running slot

Attach to the session from the host, or from another machine over SSH:

```sh
tmux attach -t workbench
```

| Action | Keys or command |
| --- | --- |
| Switch to slot 1, or back to the coordinator | `Ctrl-b 1`, `Ctrl-b 0` |
| Next or previous window | `Ctrl-b n`, `Ctrl-b p` |
| Detach, leaving everything running | `Ctrl-b d` |
| See which slot has which task | `./slots list` in the coordinator |

Start the agent by pointing it at its brief, for example:

> Read `/notes/status.md` and the relevant plans under `/planning`. Keep
> `status.md` current as you go: branch and commit, tests run and their
> results, blockers, and the next step. Draft PR text and review replies
> in `/notes`; don't publish anything.

You can leave it working and detach. When you check in, read
`status.md` in the slot window or in the notes directory on the host.

**AI-credit limit.** Copilot starts with a soft limit (300 credits unless
the project config sets `max_ai_credits`). It warns at about 50%, 75%, and
90%. When it reaches the limit, the slot shows **Session limit
reached**. Choose **Add AI credits** to continue, or **Cancel** if the
session was going in circles. You can also raise the limit at any time
with `/limits set max-ai-credits <n>`.

**If Copilot exits,** its pane stays open but stops responding. There is
no restart command yet: release the slot and assign the task again (see
[Pause and resume](#pause-and-resume)).

## Review and publish

The agent prepares work; you publish it. It can create local commits and
draft PR text, but it has no write credentials, signing key, or SSH
agent. Each push, PR change, or review reply is a separate action you
review and run on the host.

**Notes checkpoints.** When the agent reaches a milestone, it can leave
`/notes/.checkpoint.md` with a proposed commit message and the files it
covers. In the coordinator, review the actual diff of those files in the
planning repo and commit only those paths. The proposal itself is never
committed. See [the design](design.md#local-changes-and-planning-commits)
for what to reject.

**Code.** Code reaches the host as a Git bundle, never by running Git in
the agent's checkout. Ask the agent to bundle the branch, or every branch
in a stack:

```sh
# In the slot
git bundle create /notes/.handoff.bundle refs/heads/fix-bootstrap
```

On the host, copy the bundle somewhere private, check that it's a
regular file, and import it into a **trusted checkout**. Review the
series there, sign it if required, and verify the outgoing commits. Then
push or update the PR after reviewing the exact action. Keep bundles out
of planning commits.

**After signing or rebasing on the host,** the agent's checkout still has
the old commits. Give it the reviewed history as a separate ref, for
example as a bundle in the notes directory. The agent should move its
branch to that ref only if its checkout is clean and its tip is still the
commit you reviewed. Otherwise it keeps both histories and reconciles
them.

## Pause and resume

To free a slot for something else, ask the agent to finish its current
step and update `status.md`, then release it:

```sh
./slots release 1
```

`release` shows the guest's branch, uncommitted changes, and whether a
checkpoint is pending, then asks before stopping anything. It removes the
Workshop and keeps the checkout and notes. If you only want to step away
while the agent works, detach instead.

To resume, assign the same checkout and notes to any free slot:

```sh
./slots assign 3 "$checkout" "$notes"
```

The new Copilot session has no memory of the old one. Tell it to read
`/notes/status.md` and check the actual state of `/workspace` before
continuing. A checkout left mid-rebase or on a detached commit can still
be assigned. If the branch moved upstream while it was paused, have the
agent compare the tips before bringing in the new history. Don't reset
over unpublished commits or uncommitted changes.

## Finish a task

1. Have the agent record the final commit, validation, PR outcome, and
   follow-ups in `status.md`, and bundle any work you haven't yet brought
   to the host (see [Review and publish](#review-and-publish)). A bundle
   holds commits only; deal with uncommitted files first.
2. Release the slot, and import and publish the final bundle on the host.
3. Commit the reviewed final notes in the planning repo.
4. Delete the checkout only after its work is in trusted history or
   backed up. `slots release` never deletes checkouts or notes.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| `assign` failed partway | Run `./slots release <n>` to clean up, then assign again. |
| `release` was interrupted or failed | Run it again; each step can be retried. |
| `release` says a stopped Workshop can't be removed | The slot stays reserved. Don't restart it or run `workshop` by hand against its runtime directory. Note the error and investigate. |
| `release` reports quarantined leftovers | The Workshop is gone, but some files could not be deleted. Inspect the reported directory and remove it when convenient. |
| A system package is missing | Record it in `/notes/status.md`; add it to the trusted SDK template and use a fresh Workshop. |
| Copilot asks for `/login`, or the token check fails | Unlock the host keyring (see [setup](#create-or-rotate-a-copilot-token)), release, and assign again. Or [enter the token by hand](#enter-a-token-by-hand). |
| Copilot exited | Release and assign the task again. |

## Ground rules

These rules are what make it safe to let an agent work with few
prompts.

- **Never run Git on the host in an agent checkout,** even after
  release. The agent controls `.git/config` and hooks, which can run
  commands. Inspect it inside a slot, and move work out as bundles.
- **Assume the agent can read its Copilot token.** Use a dedicated token
  that can only make Copilot requests, and revoke it if it leaks.
- **Don't run `workshop` by hand against a slot's runtime directory.**
  The guest can rewrite files there; the controller only uses a clean
  copy.
- **Review agent-written notes before committing.** The Workshop user
  cannot sudo to root and is removed from the `sudo`, `lxd`, and `adm`
  groups, but unexpected ownership and other unsafe files still need
  review. User-level software installation and network access remain
  possible.

## Set up a Copilot token

### Create or rotate a Copilot token

1. Open [New fine-grained personal access token](https://github.com/settings/personal-access-tokens/new).
   Name it, for example **Workbench Slots Copilot**, set an expiration,
   and choose your personal account as the resource owner.
2. Under **Repository access**, choose **Public repositories** and leave
   repository permissions unset. Under **Permissions → Account**, add
   **Copilot Requests**. Don't use a classic token, your GitHub CLI login,
   or anything with write access.
3. Store it in the host keyring (`secret-tool` is in `libsecret-tools`),
   pasting it at the prompt:

   ```sh
   secret-tool store --label="Workbench Slots Copilot" \
     service workbench-copilot account pilot
   ```

4. Point the controller at it in `config.local.toml`. These attributes
   locate the token; they aren't the token:

   ```toml
   [workbench.secret_attributes]
   service = "workbench-copilot"
   account = "pilot"
   ```

Assign a slot and send Copilot a short prompt to confirm it signs in;
`copilot --version` doesn't test this. When working over SSH, the host
keyring must be unlocked. Lookup after a reboot without a desktop login
hasn't been tested.

To rotate, create a replacement with the same permissions and run the
same `secret-tool store` command. Each new Copilot process looks up the
token again, so slots assigned after that use the replacement. Revoke the
old token on GitHub once the new one works.

### Enter a token by hand

If the keyring isn't available, assign with `--shell` to get a guest
shell without a connected token. Then start Copilot in the slot, pasting
the token at the prompt; it isn't saved:

```bash
(
  read -rs -p 'Copilot-only token: ' token
  printf '\n'
  test -n "$token" && COPILOT_GITHUB_TOKEN="$token" copilot --max-ai-credits 300
)
```
