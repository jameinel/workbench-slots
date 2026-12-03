# Single-slot pilot

This is an acceptance checklist for the first implementation, not a
provisioning recipe. Do not test publishing on a live PR without separate
approval for the exact action.

1. Provision one numbered Workshop with the build toolchain and Copilot
   CLI. Prepare two disposable standalone checkouts and two task records.
   Give one checkout two related local branches. Use a public repository
   for PR-read checks.
2. From the host coordinator window, assign the first checkout and notes
   by path. Verify the slot title, assignment paths, guest Git branch,
   assigned notes directory, and successful build smoke test. Attach from
   another machine over private SSH; confirm disconnecting does not end
   the session and both clients can reach the same host and guest windows.
   Check that guest terminal title changes cannot rename the slot window.
3. Verify that writes to the assigned code and notes persist on the host,
   shared plans are read-only, and neither the other task's notes nor the
   central planning Git metadata are exposed. Check that the guest has
   no host signing key, SSH agent, GitHub write credential, or host
   management socket. Read a public PR, its reviews, and inline comments.
4. Leave a code checkpoint, an uncommitted edit, and a notes proposal.
   Verify that release warns before interrupting an active session. Release
   and confirm all three survive. Leave harmless markers in guest home and
   temporary state before release. Restore and assign the second checkout;
   verify that the markers and prior Copilot session are absent, the
   provisioned tools still work, and only the new checkout and writable
   notes are mounted. Switch between its two local branches without
   reassigning the slot, then reassign the first checkout and resume there.
5. Time reassignment from stopping the first assignment to a usable prompt
   in the second. Record stop, restore, remount, and start/verification
   separately. The observed 26 seconds is acceptable for occasional
   swaps. Don't trade away task isolation to reach the original
   10-second target.
6. Exercise both handoffs on the host without publishing: review the task
   note proposal and commit only its intended paths in disposable planning
   data. Reject fixtures containing symlinks, nested Git metadata, or Git
   control files. Check that assign, list, release, and import never run
   host Git in the agent checkout, using a harmless Git-config canary.
   Separately import a guest bundle, review and sign a linear code series
   in a trusted checkout, and verify every outgoing signature. Return the
   signed ref and check that it can replace the reviewed unsigned head
   only when the guest checkout is clean and its head has not moved.
7. Interrupt or fail an assignment midway. Verify that the controller does
   not start Copilot against a half-swapped task, keeps its reservation,
   and can recover to a verified state without discarding either
   checkout or its notes.

After one slot passes, exercise four simultaneous assignments in the same
tmux session. Check duplicate task and checkout rejection, compare cache
reuse and resource use, and verify that releasing one slot does not affect
the others.

## Working directory experiment

Tested on Workshop 0.9.9 with two disposable Ubuntu 26.04 LXD Workshops.
Each had a `mount` plug called `checkout`; only its `workshop-target`
differed. Two nonempty host directories had distinct `identity` files
to show which source was visible.

| Checkout target | Observed behavior |
| --- | --- |
| `/project` | Workshop accepted the target and launched, but `findmnt` showed two mounts at the same path. At launch the plug's empty default source was visible. After stop, remount to a nonempty checkout, and start, the automatic runtime project mount hid the checkout. This happened with both checkout sources, even though `workshop remount` reported success. The default working directory exposed `.workshop` rather than the assigned files. |
| `/workshop` | With `workshop exec -w /workshop`, the assigned files were visible and writes reached the assigned host directory. Restore, stop, remount, and start switched to the second source without carrying over the first checkout's marker. The separate automatic `/project` mount stayed writable, and a marker written there survived restore. |

**Decision:** Use an explicit checkout mount and working directory.
Keep `/workspace`, the existing pilot path; `/workshop` also works but
has no demonstrated advantage. Do not mount the checkout at `/project`
in a reusable slot on the tested version. If Workshop adds a supported
way to replace its automatic mount, retest before adopting the default
path. The writable runtime mount still needs to be isolated or cleared
before reusing a slot across trust boundaries.

## Runtime project replacement

Tested on Workshop 0.9.9 with a disposable slot outside the controller
repository and the same Go and Copilot SDKs as the first pilot.

1. Before assigning task A, saved the registered project ID outside
   `/project`. Prepared a sibling directory on the same filesystem with
   trusted templates and a lock file copied from that saved ID.
2. From task A, added harmless markers to `/project` and guest home,
   changed the runtime definition and setup hook, replaced the lock file
   contents, and set `go env -w GOFLAGS=-trimpath`.
3. Atomically exchanged the runtime directory and its clean sibling
   with `mv --exchange --no-copy --no-target-directory`. The running
   guest still saw the old directory through its existing bind mount.
   A write after the exchange reached only the old directory. The host
   found the clean templates and saved ID at the original runtime path
   without reading the guest-modified lock.
4. Ran `workshop restore` against the original path. It recognized the
   same project, mounted the clean directory, and cleared the runtime
   and guest home markers. Then stopped, remounted the task B checkout,
   notes, and read-only planning view, and started again. Copilot
   reported its version and `go test ./...` passed. Restore took about
   17 seconds; restore through the task B smoke test took about 29.

**Result:** Replacing `/project` retained the Workshop without carrying
over its guest-edited runtime files or trusting its lock file. The
exchange happened while the guest was still ready because restore
requires that state. It did not restart the old guest against the clean
directory.

**Cross-task reuse still does not pass.** Task B inherited `GOFLAGS`.
Workshop's restore runs SDK save-state and restore-state hooks; keeping the
Go module cache inside the guest did not prevent that separate state
transfer. Before relying on restore for isolation, test a toolchain
configuration that does not carry guest-written SDK state forward, or
recreate the Workshop for each assignment. Do not treat successful
runtime replacement alone as a clean handoff.

## Fresh Workshop comparison

With the same definition in a new project and the base image and SDKs
already cached on this host, Workshop 0.9.9 launched in about **10 seconds**.
Launch, mounting the task, starting, and passing the Go smoke test took
**22 seconds** total. Removal took another **8 seconds**. The fresh guest
had the expected Go and Copilot tool versions and did not inherit
`GOFLAGS` from the earlier task.

These are single-run, warm-cache timings. Creating the next Workshop
after removing the old one would take about **30 seconds** at those
timings, comparable to the 29-second restore handoff. Prefer retaining a
Workshop for an active task and creating a fresh one when the numbered
slot changes tasks, rather than relying on SDK restore for isolation.

## Teardown after guest edits

On Workshop 0.9.9, a disposable guest edited its definition and setup
hook and replaced its `.workshop.lock` with the valid ID of another
disposable project that had a Workshop with the same name.
The host exchanged the runtime directory with a clean sibling containing
trusted templates and the retiring project's original, host-saved ID.
A guest write after the exchange still went to the moved-aside
directory, not the clean replacement.

Calling `workshop remove` directly against the clean path removed the
intended Workshop. The task log showed mount disconnections, stop, and
removal, with no setup hooks. The unrelated Workshop still responded,
and the remounted task notes survived. In a separate attempt,
`stop` followed by `remove` failed: the internal Copilot config mount
could not be disconnected because the instance was not running.
Let `remove` handle the stop on this version; a failed teardown is
not a reason to restart an untrusted guest against the clean runtime.

### What a restart rebinds

On Workshop 0.9.9, a running probe retained its old `/project` bind
mount after the host exchanged the runtime directories. Both `workshop
info` and `workshop exec` worked against the clean host path, and a
guest write reached only the old directory.

After an explicit `workshop stop` and `workshop start`, the guest saw
the clean directory at `/project`; the old marker disappeared, and a
new guest write landed in the clean directory. A second exchange from
pristine templates allowed direct removal. No host reboot was tested.

An exchange protects the host path only while the original bind mount
stays in place. Do not treat a previously exchanged runtime as trusted
after a guest restart or an uncertain lifecycle transition. Respawning
only Copilot in a continuously running Workshop is a separate case.

### Controller recovery findings

- **Early runtime exchange:** a disposable detached checkout assigned
  successfully with the exchange immediately after the final start. Mount
  verification and the guest Go smoke test passed; a guest write to
  `/project` appeared only in the moved-aside runtime. Release removed
  the Workshop and freed the slot.
- **Detached HEAD:** a disposable detached checkout assigned successfully;
  `list` showed `detached` and the guest-reported commit. A guest Go
  smoke test passed.
- **Guest-root files:** the guest created a root-owned mode-0700 directory
  in `/project` and root-owned markers in `/workspace` and `/notes`.
  Release removed the Workshop, quarantined the undeletable runtime
  remainder, freed the slot, and left both task markers intact. Notes
  review and its ownership checks are not yet implemented.
- **Stopped instances:** on a separate, never-exposed disposable Workshop,
  both `disconnect` of `copilot:copilot-config` and `remove` failed with
  `Instance is not running` after `stop`. The trusted probe was restarted
  only for cleanup, then removed and verified off. That is not a recovery
  procedure for an exposed guest. Fault-injection tests verify that
  failed or uncertain removal retains the reservation. See
  [recovery limitations](design.md#recovery-limitations).
- **Guest privileges:** a fresh disposable assignment on Workshop 0.9.9
  launched with sudo restricted to the `workshop` user and group. Removing
  sudo entirely broke the Copilot `setup-project` hook because Workshop
  itself invokes it through sudo. With the self-only rule, the guest had
  no `sudo`, `lxd`, or `adm` membership, root sudo and an apt install
  failed, and its writes to `/workspace`, `/notes`, and `/project` were
  owned by uid 1000 in the guest. The Go smoke test and `copilot --version`
  passed; an authenticated Copilot session was not tested. Release
  removed the Workshop without quarantine.

### Next steps

- Test an authenticated Copilot session with the restricted guest and
  confirm the dedicated token cannot write to repositories.
- Provide selected personal instructions to each Workshop without
  replacing the SDK's Workshop instructions. Decide how to retain or
  inspect the per-Workshop Copilot home before release.
- Add slot respawn, usage reports, and silence monitoring; implement
  host-side notes review and test the review and signing handoff.
- Test four simultaneous slots and measure disk use during a
  representative build. Test keyring access after reboot or over SSH
  without an unlocked desktop session.
- Shared dependency and build caches remain a design goal. An apt cache
  is deferred. Keep the existing stopped-Workshop workaround; a cleanup
  bug has been filed.

## Disk footprint

On the pilot host, LXD's ZFS `workshop` pool reported 1.88 GiB used
with one idle slot and 2.26 GiB with four. After removing the three
new slots it still reported 2.25 GiB. Most of the growth persisted
in the pool rather than scaling with the idle containers. These
measurements include cached images, SDKs, and snapshots, but not a
real project's build caches or databases, or the host checkouts
mounted into the guests. The pool capacity was 28.58 GiB.

In a separate 12-cycle warm-cache run, each launch used a new project
directory and ID with the same `slot-1` Workshop name. Each Workshop
responded to `go version` before removal. Launch took 10–11 seconds and
removal took 8 seconds each time (rounded). Pool usage read 2.26 GiB
while each probe was ready and returned to 2.25 GiB after every removal,
with no cumulative growth at the displayed precision. These were idle
probes, not repeated builds.

For comparison, a local repository with 43 registered worktrees used
6.9 GiB for its worktree directory and about 0.56 GiB for shared Git
objects. Giving 30 standalone checkouts independent copies of a
similarly sized object store would add roughly 17 GiB for Git objects
alone, before checked-out files. This is an estimate, not a measured
clone size. Keep only active agent checkouts by default; preserve
any unpublished commits and uncommitted changes before retiring a
checkout. Measure pool growth during a representative build before
choosing a disk budget for active slots.

## SSH and keyring authentication

The operator confirmed SSH access from a laptop and attachment to the
host tmux session. In a disposable Workshop, a dummy item was retrieved
through `copilot:github-token` from an SSH shell. A separate Copilot
launch authenticated with the dedicated fine-grained token passed only
to that process.

The operator then stored the token in the host keyring with `secret-tool`.
Copilot authenticated through the connected Workshop plug without a
manually supplied token. After disconnecting the plug, a fresh Copilot
process prompted for `/login` rather than falling back to a saved login.
This tests delivery and withdrawal of lookup access, not repository write
permissions or token revocation. A reboot or SSH login without an unlocked
desktop keyring was not tested.
