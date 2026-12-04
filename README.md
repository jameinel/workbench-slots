# Workbench Slots

Workbench Slots is a host-side tool for managing parallel coding
agents across a backlog of Git branches. If you have 40 branches in flight
but only want four agents running, you use four numbered slots. Assign a
checkout and its notes to a free slot, then release the slot without losing
either. A checkout can hold one branch or a stack of related branches that
need to move together.

In the first design, one host tmux session has a **coordinator window**
and up to four **slot windows**. From the coordinator's host shell, you
assign a standalone checkout and its existing task directory in a central
planning repo. Each slot runs Copilot CLI inside its own Canonical Workshop.
You can attach to the same session locally or over SSH. The slot number
stays put, but a new task gets a fresh Workshop and runtime directory.
Workshop can reuse cached images and SDKs without inheriting the previous
task's guest state.

The agent can edit, build, test, and prepare local checkpoints or PR
updates. It cannot use sudo to become guest root; system packages are
installed during setup, though user-level installs and network access
remain possible. Signing keys and GitHub write credentials stay on the
host. You review and approve the specific push, PR edit, or reply before
it goes out.

**Status:** the host controller supports assignment and release. Start
with one slot and disposable data. Publishing remains manual.

- [Design and decisions](docs/design.md)
- [Using Workbench Slots: start, work on, review, pause, and finish tasks](docs/workflow.md)
- [Pilot and acceptance checks](docs/pilot.md)
- [Roadmap: open work in priority order](docs/roadmap.md)
- [Manual pilot setup](pilot/README.md)
- [Illustrative local configuration](config.example.toml)

This repository is for reusable tooling and documentation. Configure real
repositories, checkout paths, and planning paths locally. Keep live
assignments, runtime directories, reviews, credentials, and logs outside the
tracked project. No credential belongs in the configuration file.

## Run a slot

On the Linux host, install Workshop, tmux, Python 3.11+ with PyYAML
(`python3-yaml` on Ubuntu), and GNU `mv` with `--exchange`. For keyring
setup, use `secret-tool` on the host. Copy `config.example.toml` to
`config.local.toml` and set your checkout root, planning root, and a
separate directory containing only the shared planning files to snapshot.
Use a private runtime root outside the repo and outside those directories.
If you want automatic Copilot launch, configure the lookup attributes of
your [dedicated Copilot token](docs/workflow.md#create-or-rotate-a-copilot-token)
in the host keyring.

```sh
./slots list
./slots assign 1 ~/example/agent-checkouts/example/bootstrap-stack ~/example/planning/upstream/bootstrap
tmux attach -t workbench
./slots release 1
```

Use `assign ... --shell` to test without connecting a credential or to
enter a token manually. Copilot launched by the controller starts with
a soft limit of 300 AI credits unless overridden in the project config.
`list` shows the latest saved controller state without waiting for an
assignment or release to finish. It does not check live guest health. `release`
asks before interrupting an active assignment; use `--yes` for explicit
noninteractive confirmation. It leaves the checkout and notes intact.
If assignment or release is interrupted, retry `release` before assigning
the slot again. If a stopped Workshop cannot be removed, the reservation
remains held; do not restart it or run Workshop manually against an
agent-used runtime directory. After verified removal, undeletable runtime
leftovers are moved to a private quarantine and reported for manual
cleanup. Checkout and notes files are never removed by release.
