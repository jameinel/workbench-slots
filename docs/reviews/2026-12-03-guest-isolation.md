# Guest isolation and controller feedback

> Archived review record; not updated. Items 1, 3, and 5 of the
> implementation plan have since landed, and open work moved to the
> [roadmap](../roadmap.md).

Review of the uncommitted controller changes on top of `a62fc41`, plus the
decisions reached on guest privileges, package installation, caching, and
the Copilot home. 2026-12-03. This replaces the earlier controller review;
its open items are carried over at the end.

## Decisions

1. **The agent has no root in the guest.** The `workshop` user loses
   passwordless sudo and its `sudo`, `lxd`, and `adm` group memberships.
2. **Software is installed only at setup time.** Packages come from the
   trusted template's `setup-base` hook or from store SDKs listed in the
   definition. The agent can't add system packages while it runs. A
   missing tool is recorded in `/notes/status.md`, added to the template,
   and picked up by the next fresh Workshop.
3. **An apt cache is optional, host-local configuration.** It's used only
   during `setup-base`, and its address comes from the local config, not
   the repository.
4. **Copilot follows `latest/stable` from the SDK and doesn't update
   itself while running.** New versions arrive with fresh Workshops.
5. **Each Workshop keeps its own Copilot home.** No host `~/.copilot`, and
   no home shared between slots (already in `docs/design.md`).

## Background checked during review

### Passwordless sudo is a Workshop default

- Cloud-init hardcodes it: `internal/workshop/lxd/cloudconfig.go:89`
  grants `workshop` `ALL=(ALL) NOPASSWD:ALL` and adds the user to the
  `sudo`, `lxd`, and `adm` groups. There is no option to turn it off.
- Workshop's `docs/security.md:87` ("Coding agents") describes it as
  intended behavior: everything runs as `workshop`, hooks run as root,
  an agent can break the workshop, and outbound network is open.
- Workshop doesn't need the user's sudo:
  - `workshop exec` sets the uid through LXD
    (`internal/workshop/lxd/lxd_backend.go:1115`).
  - Hooks run as uid 0 and use `sudo` only to drop privileges
    (`internal/overlord/hookstate/handlers.go:128-160`). The one
    exception is `setup-project`, which runs as `workshop`.
  - Actions (`workshop run`) run as the user through `sudo -u`
    (`internal/overlord/cmdstate/handlers.go:390`), so they can't
    install anything either.
- In the pilot guest, every SDK hook that calls `sudo` runs as root and
  calls only `sudo -u workshop`: go's `setup-base`, `check-health`,
  `save-state`, and `restore-state`, and copilot's `check-health`. Root
  doesn't need a sudoers entry for that. Copilot's `setup-project` doesn't
  call sudo. Removing the user's sudo therefore shouldn't break the
  current SDKs.

### Where installation can happen

- The workshop definition (`slot-1.yaml`) has no key for packages or setup
  scripts. Its keys are `name`, `base`, `runtime`, `cpus`, `memory`,
  `disk`, `sdks`, `connections`, and `actions`
  (`docs/reference/definition-files/workshop-definition.rst:49-111`).
- Customization goes through SDKs. A project SDK under `.workshop/` is
  what `workshop sketch-sdk --eject` produces, and its `setup-base` runs
  as root at launch.
- `setup-base` runs before the project is mounted and before plugs are
  connected (`docs/reference/sdks.rst:434`).
- SDKs install in this order: `system`, then the SDKs listed in the
  definition (the pilot SDK is first), then `sketch`.

### Proxies and caches

- Workshop has no proxy setting. The cloud-init `apt:` block contains only
  fixed options (`cloudconfig.go:131`).
- A tunnel is Workshop's mechanism for exposing a host service in a
  guest: a tunnel plug in an SDK, connected to a system SDK slot. It
  doesn't fit here:
  - A tunnel from guest to host is never connected automatically.
  - Connections are made after `setup-base`, which is when all the
    package installs happen.
  - It would only add something the agent can use while it runs.
- The host's apt-cacher-ng (`~/dev/lxd-testing-cache`,
  `10.12.45.98:3142` on `lxdbr0`) is reachable from the pilot guest on
  `workshopbr0`. A fetch from the archive through it returned 200.
- The guest's apt sources are plain HTTP (`archive.ubuntu.com` and
  `security.ubuntu.com`), so apt-cacher-ng can cache them.
- Workshop keeps a separate apt cache in each Workshop and deletes it on
  removal (`docs/reference/workshops.rst:217`). Every fresh Workshop
  downloads its packages again, so the cache saves real time.
- `~/.cache/copilot`, where Copilot keeps the versions it downloads, is
  inside the guest and is deleted with the Workshop.
  - The downloads are HTTPS, which apt-cacher-ng doesn't cache.
  - Sharing a writable copy between slots is unsafe: it holds the Copilot
    program itself, so one agent could plant a modified copy that other
    slots run.

### Copilot SDK and home

- `slot-1.yaml` lists `copilot` without a channel, so each fresh Workshop
  installs the current `latest/stable`. That was 1.0.119 on the day the
  CLI released 1.0.119.
- `copilot:copilot-config` targets `/home/workshop/.copilot`. The pilot
  connects it to `pilot:copilot-config`, a source directory inside the
  guest (`/home/workshop/.workbench-pilot/copilot-config`).
- If that connection isn't declared, the plug connects to `system:mount`
  instead. That is a host directory managed by Workshop, which keeps
  credentials across Workshop updates.
- `COPILOT_CUSTOM_INSTRUCTIONS_DIRS` adds directories that Copilot searches
  for instruction files. `COPILOT_AUTO_UPDATE=false` stops Copilot
  downloading newer versions at startup, and it then runs the version the
  SDK installed.

## Implementation plan

### 1. Lock down the guest in `setup-base`

At the end of the trusted `setup-base`, after all package installs:

```bash
rm -f /etc/sudoers.d/90-cloud-init-users
gpasswd -d workshop sudo || true
gpasswd -d workshop lxd  || true
gpasswd -d workshop adm  || true
```

- Confirm the name of the cloud-init sudoers file in the pilot guest
  before relying on it. Use `grep -rl workshop /etc/sudoers.d` to locate
  it.
- Consider moving this into its own small project SDK, for example
  `.workshop/lockdown/`, listed last in `sdks:`. That keeps the security
  step separate from the package list and easy to review.
  - `prepare()` currently copies only `TEMPLATE / "pilot"`. It would need
    to copy every SDK directory in the template.
- After the final `start` and the exchange, and before starting a pane,
  the controller runs `workshop exec <slot> -- sudo -n true`. It refuses
  to continue if that succeeds.
- Pilot check:
  - `go test` and the Copilot session work.
  - `apt-get install` and `sudo` fail as `workshop`.
  - Release removes everything, with no files owned by uid 1000000 in
    `/workspace`, `/notes`, or `/project`.

What this changes:

- The guest-root leftovers that caused the quarantine path can't be
  created any more. Keep the quarantine as a fallback.
- The agent can't change the guest system or break the Workshop.
- Update `docs/design.md` (Recovery limitations), `docs/workflow.md`, and
  the README rule about files owned by another user.

### 2. Configure apt only during setup

- Add an optional setting to the local config, for example
  `apt_proxy = "http://10.12.45.98:3142"`.
- `prepare()` writes it to a file in the generated project SDK, such as
  `.workshop/pilot/apt-proxy`.
- `setup-base` stays generic:
  - If `$SDK/apt-proxy` exists, it writes an `Acquire::http::Proxy` file
    under `/etc/apt/apt.conf.d/`.
  - It then installs the package list.
  - Before the lockdown, it deletes that apt file.
- The pilot SDK is listed first, so the go and copilot `setup-base` hooks
  that run after it use the cache too.
- Decide what happens when the cache is down:
  - fail the launch, which is simple and visible; or
  - use `Acquire::http::Proxy-Auto-Detect` with a short reachability
    check, to fall back to direct downloads.
- The cache address is a DHCP lease on `lxdbr0`. Reserve it, or expect to
  update the config.
- Upstream: a Workshop-level proxy setting feeding cloud-init's
  `apt: http_proxy` would be the proper fix. It fits next to the existing
  `apt: conf:` block.

### 3. Copilot launch environment

- Add `COPILOT_AUTO_UPDATE=false` to the pane's `env` command.
- Don't share `~/.cache/copilot` between slots.

### 4. Copilot home: test a host-backed directory

The internal mount is the likely cause of the stopped-Workshop
limitation. On 0.9.9, after `stop`, both `remove` and
`disconnect copilot:copilot-config` failed with `Instance is not running`.
`go:mod-cache` uses the same kind of internal mount.

Proposal:

- Create `<assignment>/copilot-home` with mode 0700, and `remount`
  `copilot:copilot-config` to it during the `mounting` phase, like
  `/workspace`.
- Pilot check: does `stop` followed by `remove` now succeed?
  - If it does, the stopped-Workshop recovery gap closes. That gap
    currently covers host reboots.
  - If it doesn't, apply the same test to `go:mod-cache` before
    concluding.

Benefits:

- The home can be inspected until release.
- Cleanup and quarantine already remove the assignment directory.
- The shared-cache goal needs the same remount mechanism anyway.

Costs:

- Files written by the guest land on the host.
- A manual `/login` with `--shell` stores a token there. Keep the
  directory at mode 0700 and remove it on release.

Related:

- **Instructions:** add your own instructions through
  `COPILOT_CUSTOM_INSTRUCTIONS_DIRS` pointing at a read-only location,
  such as a file in `/planning` or a dedicated read-only plug.
  - This leaves the instructions that the Copilot SDK writes untouched.
  - Don't use `/var/lib/workshop/sdk/pilot`: it's owned by `workshop`, so
    the agent can edit it.
  - Check in the pilot which instruction file names Copilot reads from
    those directories.
- **Session record:** the session history and usage are lost on release
  today. If you want them afterward, keep the host-backed home until
  release, or pass `--usage-output-file`. Treat the result as untrusted
  data.

### 5. Housekeeping

- `pilot/project/.workshop.lock` is untracked, probably from running
  Workshop directly against the template. Delete it, or add it to
  `.gitignore`. `prepare()` copies only `.workshop/pilot`, so it never
  reaches a slot.

## Review of the current changes

All 11 tests in `tests/test_slots.py` pass. These changes look correct:

- **Sealing:** `sealing` is persisted before `start`, and the exchange
  runs immediately after it. `release` treats `sealing` as exposed.
  `test_seals_before_checkout_inspection_and_ignores_guest_lock` covers
  the order.
- **Quarantine:**
  - removal is relative to an open directory and never follows symlinks;
  - the quarantine path is checked against the record;
  - the move is fsynced, and the reservation is cleared only afterward;
  - interruption and move-failure tests exist.
- **Detached HEAD:** the guest output is strictly checked (a 40- or
  64-character hash, then a branch line or `detached`), and `list` shows
  both.
- **Stopped removal:** gives a clear error, keeps the reservation, and
  warns against restarting the guest.
- **`list`:** reads without the lock, which is safe because
  `assignments.json` is replaced atomically.

## Still open from the previous review

- **Stopped Workshop:** removal of an exposed, stopped Workshop is still
  unrecoverable. See plan item 4. Host reboot behavior is untested.
- **`slots respawn <n>`:** restart Copilot or a shell in the same running
  Workshop, through the clean project path.
- **Notes review:** reject or flag files not owned by the operator,
  symlinks, and Git control files. With sudo removed, files owned by
  another user should no longer appear, but keep the check.
- **Usage reports:** the design mentions `/notes/.usage/`, but the
  controller doesn't pass `--usage-output-file`.
- **`monitor-silence`:** set it on slot windows, so a session waiting at
  its AI-credit limit is noticed.
- **Templates:** move them out of `pilot/` once the controller is the
  supported route.
- **Network egress is unfiltered.** Removing root doesn't stop user-level
  installs (`pip install --user`, `npm`, `go install`, downloaded
  binaries), and the agent can still reach the apt cache directly.
  "Nothing is added while the agent runs" is a convention for user-level
  software until egress is restricted, for example by allowing only
  GitHub, the Copilot API, and the module proxies.

## Still untested

- A keyring lookup after a reboot, or over SSH without an unlocked desktop
  keyring.
- That the Copilot token can't write to repositories.
- Four slots at once.
- Disk growth during a representative build.
- The host-side steps for notes review and signing a code series.
