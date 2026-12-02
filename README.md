# Workbench Slots

Workbench Slots is a proposed host-side tool for managing parallel coding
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
updates. Signing keys and GitHub write credentials stay on the host. You
review and approve the specific push, PR edit, or reply before it goes out.

**Status:** single-slot pilot. Fresh launches and task mounts have been
tested; safe retirement of a guest-modified runtime is still an acceptance
check. There is no controller or publishing automation yet.

- [Design and decisions](docs/design.md)
- [Pilot and acceptance checks](docs/pilot.md)
- [Manual pilot setup](pilot/README.md)
- [Illustrative local configuration](config.example.toml)

This repository is for reusable tooling and documentation. Configure real
repositories, checkout paths, and planning paths locally. Keep live
assignments, runtime directories, reviews, credentials, and logs outside the
tracked project. No credential belongs in the configuration file.
