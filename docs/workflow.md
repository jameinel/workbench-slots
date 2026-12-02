# Operator workflow

Run the host commands from the Workbench Slots repository or its tmux
coordinator window. Inside a slot, `/workspace` is the code checkout,
`/notes` is the task's live record, and `/planning` is the read-only shared
snapshot. The slot is disposable; the checkout and notes are how you pick
up where you left off.

## Create or rotate a Copilot token

1. In your browser, open [New fine-grained personal access token](https://github.com/settings/personal-access-tokens/new).
   Give it a name such as **Workbench Slots Copilot**, set an expiration,
   and choose your **personal account** as the resource owner.
2. Under **Repository access**, choose **Public repositories** for this
   workflow. Leave repository permissions unset. Under **Permissions →
   Account**, add **Copilot Requests**. Generate the token and copy it.
   Do not use a classic PAT, your regular GitHub CLI login, or a token
   with repository write permissions.
3. On the **host**, install `libsecret-tools` if `secret-tool` is missing,
   then store the token. Paste it only at the password prompt:

   ```sh
   secret-tool store --label="Workbench Slots Copilot" \
     service workbench-copilot account pilot
   ```

4. Uncomment the matching section in `config.local.toml`:

   ```toml
   [workbench.secret_attributes]
   service = "workbench-copilot"
   account = "pilot"
   ```

   The attributes locate the item; they aren't the token. The controller
   connects the secret before starting Copilot. Send a short prompt in
   the slot to verify authentication; printing the version doesn't test
   it. If lookup fails over SSH, check that the host keyring is unlocked.
   The pilot did not test lookup after a reboot without a desktop login.

To rotate, generate a replacement with the same permissions and run the
same `secret-tool store` command. Start a fresh Copilot process to use it
and revoke the old token on GitHub once the replacement works. Guest
processes can read the token while the plug is connected; revoking the
token is what invalidates copies already retrieved.

If the keyring is unavailable, assign with `--shell` and use the following
in the **guest Bash shell**. Paste the token only when prompted. This
example uses the default 300-credit soft limit and doesn't save a login.

```bash
(
  read -rs -p 'Copilot-only token: ' token
  printf '\n'
  test -n "$token" && COPILOT_GITHUB_TOKEN="$token" copilot --max-ai-credits 300
)
```

## Break out a new branch

Choose the task, its exact base branch or commit, and one existing or new
task directory in the central planning repo. Keep shared plans in the
separate `planning_snapshot` source configured on the host. Include only
the shared documents you want the agent to read; the controller copies
them to a dated snapshot on assignment.

1. Create a standalone checkout from a trusted source. For example, on
   the host, create a new branch from public `main`:

   ```sh
   checkout="$HOME/example/agent-checkouts/example/fix-bootstrap"
   notes="$HOME/example/planning/upstream/fix-bootstrap"
   git clone --branch main https://github.com/OWNER/REPO.git "$checkout"
   git -C "$checkout" switch -c fix-bootstrap
   mkdir -p "$notes"
   ```

   Substitute your configured paths, repository, and base. Use the same
   checkout for a stack of related branches if one agent must update them
   together. Don't use a linked worktree as the agent checkout. Once the
   checkout has been mounted for the agent, run Git against it **only
   inside a Workshop**, even after release.
2. Write `status.md` in the task directory with the goal, base, expected
   validation, and any dependencies or PR links. Then assign a free slot:

   ```sh
   ./slots list
   ./slots assign 1 "$checkout" "$notes"
   tmux attach -t workbench
   ```

3. In the slot window, point Copilot at `/notes/status.md` and the relevant
   documents under `/planning`. Have it keep the live record current:
   current branch and commit, tests run and results, blockers, drafts,
   and the next action. Prepare PR updates in the notes; publish them
   separately on the host after review.

## Pause and resume

Before removing a slot, let the agent finish the current operation and
update `status.md` with the exact current commit, any uncommitted changes,
and where to pick up. From the host, run `./slots release 1`. It removes
the Workshop but leaves the checkout and notes intact. If you only need
to step away while it works, detach tmux instead.

To resume later, run `./slots list`, then `./slots assign` with any free
slot number and the **same checkout and notes paths**. Copilot starts a
new session; tell it to read `/notes/status.md` and check the actual
checkout before continuing. Update the shared planning snapshot source
before assigning if the surrounding context changed. If the branch was
updated elsewhere, compare the tips before bringing in the new history;
do not reset over unpublished commits or uncommitted changes.

If you signed or rebased the branch on the host while it was paused, the
agent checkout still has the old commit IDs. Bring the reviewed history
back into the guest as a separate ref. Move the branch to that ref only
if the guest checkout is clean and its tip is still the exact unsigned
tip you reviewed. If either check fails, keep both histories and reconcile
them inside the guest.

## Close out a completed branch

1. Record the final commit, validation, PR outcome, and any follow-ups in
   `status.md`. If work still needs to leave the slot, export it **before**
   release. For example, inside the guest, bundle the completed branch:

   ```sh
   cd /workspace
   git bundle create /notes/.handoff.bundle refs/heads/fix-bootstrap
   ```

   Include every needed ref for a stack. Keep the bundle out of planning
   commits. It contains commits, not uncommitted files: keep the checkout
   or preserve those files separately if they matter.
2. Release the slot once the export finishes. On the host, check that
   the export is a regular file, not a symlink, and copy it to a
   host-owned location outside the task mounts. Verify and import the
   copy into a **trusted checkout**, not the agent checkout. Review the
   series, sign as required, and verify the outgoing commits. Approve
   each push, PR update, or reply separately before publishing. See
   [the design](design.md#local-changes-and-planning-commits) for signing
   and planning-review boundaries.
3. Keep the completed task notes in the central planning repo and
   commit the reviewed notes on the host. Retire the disposable checkout
   only after confirming that all work you want to keep is in trusted
   history or separately backed up. `slots release` never deletes the
   checkout or notes for you.
