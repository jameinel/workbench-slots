# Workshop pilot

This is a manual, one-slot experiment, not the `slots` controller. Run the
commands from the repository root. They use disposable data, install tools
inside the guest, and do not require host `sudo`.

## Provision

Copy the trusted definition into a separate runtime project. Workshop
automatically mounts that project read/write at `/project`; never point
Workshop at the controller repository itself.

```sh
project="$PWD/runtime/pilot"
mkdir -p "$project/.workshop/pilot/hooks"
install -m 0644 pilot/project/.workshop/slot-1.yaml "$project/.workshop/slot-1.yaml"
install -m 0644 pilot/project/.workshop/pilot/sdk.yaml "$project/.workshop/pilot/sdk.yaml"
install -m 0755 pilot/project/.workshop/pilot/hooks/setup-base \
    "$project/.workshop/pilot/hooks/setup-base"
workshop -p "$project" launch slot-1 --verbose
workshop -p "$project" connections slot-1
```

The definition uses the official `go` and `copilot` SDKs. Their module
cache and Copilot config are backed by directories **inside the guest**
under `/home/workshop/.workbench-pilot/`, not by host storage. Leave
`copilot:github-token` and any SSH agent plug disconnected. Do not copy
host Copilot or GitHub credentials into the runtime project.
The pilot SDK installs system packages at setup time and removes the
Workshop user's root sudo access and `sudo`, `lxd`, and `adm` group
memberships. Add missing system packages to the trusted setup hook and
launch a fresh Workshop.

## Prepare disposable assignments

Run this section once, before mounting either checkout:

```sh
data="$PWD/state/pilot"
for task in a b; do
    git init --initial-branch="pilot/$task" "$data/code-$task"
    install -m 0644 pilot/fixture/go.mod pilot/fixture/smoke_test.go "$data/code-$task"
    git -C "$data/code-$task" add -- go.mod smoke_test.go
    git -C "$data/code-$task" -c user.name='Workbench Pilot' \
        -c user.email=pilot@example.test -c core.hooksPath=/dev/null \
        commit --no-gpg-sign -m 'test: initialize disposable checkout'
    install -D -m 0644 "pilot/fixture/notes-$task/status.md" "$data/notes-$task/status.md"
done
git -C "$data/code-b" branch pilot/b-layer
install -D -m 0644 pilot/fixture/planning/PLAN.md "$data/planning/PLAN.md"
```

Once mounted, run Git only in the guest for these checkouts. Stop the
Workshop before mounting an existing nonempty source:

```sh
task=a
workshop -p "$project" stop slot-1
workshop -p "$project" remount slot-1/pilot:workspace "$data/code-$task"
workshop -p "$project" remount slot-1/pilot:notes "$data/notes-$task"
workshop -p "$project" remount slot-1/pilot:planning "$data/planning"
workshop -p "$project" start slot-1
workshop -p "$project" exec -w /workspace slot-1 -- go test ./...
```

## Attach and swap

Create one host tmux session with a coordinator window and one Workshop
window. The `workshop exec` command runs a guest shell in `/workspace`.
Use an unused session name if `workbench` already exists.

```sh
tmux new-session -d -s workbench -n coordinator
tmux new-window -d -t workbench:1 -n 'pilot/a' \
    workshop -p "$project" exec -i -w /workspace slot-1 -- bash -il
tmux set-window-option -t workbench:1 allow-rename off
tmux set-window-option -t workbench:1 automatic-rename off
tmux attach-session -t workbench
```

On the laptop, use `ssh -t <tailscale-host> 'tmux attach-session -t workbench'`.
Run Copilot from the guest window only after verifying the mounts and tool
versions. Supply a dedicated no-repository-write Copilot credential from
inside the guest; do not use the host's login. In the guest's Bash shell,
read the token without echoing or placing it in shell history:

```bash
read -rs -p 'Copilot-only token: ' COPILOT_GITHUB_TOKEN; printf '\n'
COPILOT_GITHUB_TOKEN="$COPILOT_GITHUB_TOKEN" copilot --max-ai-credits 300
unset COPILOT_GITHUB_TOKEN
```

The guest can read the credential while Copilot is running. A credential is
not needed for the mount and build smoke checks.

Before moving to task B, close the guest pane's active work. Restore while
the Workshop is ready, then repeat the stop/remount/start block with
`task=b`. Reopen the Workshop window with the new label. The restore
discards guest-local changes and clears remount overrides, not the files
you wrote in the host-backed checkout and notes mounts.

## Initial results

On Workshop 0.9.9, the guest ran Copilot CLI 1.0.117, Go 1.26.11,
and the Ubuntu C compiler. Both disposable tasks passed `go test ./...`.
Public PR, review, and inline-comment reads returned HTTP 200 without
credentials. The notes and checkout changes survived reassignment; markers
in guest home, Copilot config, temporary files, and the Go module cache
did not. The second checkout switched between its two local branches
without a remount. A host-only bundle import and signing trial produced
a verified signature and an identical code tree with a disposable key.

Two clean handoffs took about 26 seconds each, above the 10-second target.
One measured breakdown was 17 seconds to restore, 4 to stop, 2 to remount,
and 3 to start and check the branch (rounded).

**Isolation gap:** Workshop restore does not clear `/project`. A guest
write to that automatically mounted runtime directory survives restore.
The pilot therefore does not establish a safe handoff between unrelated
or differently trusted tasks. Before wider use, clear or isolate that
writable mount without trusting anything the guest left there, and repeat
the handoff test. See the [subsequent pilot findings](../docs/pilot.md)
for fresh-Workshop teardown and authenticated Copilot testing over SSH.
Controller recovery checks and remaining limitations are recorded in the
[pilot findings](../docs/pilot.md#controller-recovery-findings).
