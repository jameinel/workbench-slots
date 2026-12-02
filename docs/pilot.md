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

## Open: use Workshop's default working directory

The pilot uses `/workspace` for the remountable checkout. Workshop defaults
to `/project`, but on the tested version that path is the fixed, writable
runtime project mount, and its contents survive restore. Prefer `/project`
as the agent's working directory if the next experiment can make it show
only the assigned checkout, with no guest-writable runtime definitions
or files left over from the previous task. Verify that property across
restore and reassignment before changing the default.
