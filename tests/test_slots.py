import contextlib
import importlib.machinery
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader("slots_controller", str(ROOT / "slots"))
spec = importlib.util.spec_from_loader(loader.name, loader)
slots = importlib.util.module_from_spec(spec)
loader.exec_module(slots)


class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.runtime = root / "runtime"
        self.runtime.mkdir(mode=0o700)
        self.code_root = root / "code"
        self.code_root.mkdir()
        self.checkout = self.code_root / "checkout"
        self.checkout.mkdir()
        (self.checkout / ".git").mkdir()
        self.notes_root = root / "notes"
        self.notes_root.mkdir()
        self.notes = self.notes_root / "task"
        self.notes.mkdir()
        self.planning = root / "planning"
        self.planning.mkdir()
        (self.planning / "plan").write_text("plan")
        self.config = {
            "workbench": {"slots": 2, "tmux_session": "test"},
            "projects": {"test": {
                "checkout_root": str(self.code_root),
                "planning_root": str(self.notes_root),
                "planning_snapshot": str(self.planning),
            }},
        }
        self.controller = slots.Controller(self.config, self.runtime, {})
        self.state = "off"
        self.failure = None
        self.calls = []
        self.pane_args = None
        self.head = "a" * 40 + "\ndetached\n"
        self.original_run = subprocess.run
        self.start_patch("workshop", self.workshop)
        self.start_patch("status", lambda project, name: self.state)
        self.start_patch("verify_mounts", self.verify_mounts)
        self.start_patch("tmux_session", lambda name: "$1")
        self.start_patch("call", self.call)
        patcher = mock.patch.object(slots.subprocess, "run", side_effect=self.run_command)
        patcher.start()
        self.addCleanup(patcher.stop)

    def start_patch(self, name, replacement):
        patcher = mock.patch.object(slots, name, side_effect=replacement)
        patcher.start()
        self.addCleanup(patcher.stop)

    def step(self, name):
        self.calls.append(name)
        if self.failure == name:
            self.failure = None
            raise subprocess.CalledProcessError(1, name)

    def call(self, *args, **kwargs):
        if args[0] == "mv":
            self.step("exchange")
            return self.original_run(args, check=True, text=True, capture_output=True).stdout
        command = args[1]
        self.step("tmux-" + command)
        if command == "list-windows":
            return "0\n"
        if command == "new-window":
            return "@1\n"
        if command == "respawn-pane":
            self.pane_args = args
        return ""

    def run_command(self, args, **kwargs):
        if args[:2] == ["tmux", "list-windows"]:
            return subprocess.CompletedProcess(args, 1, "", "no server running")
        return self.original_run(args, **kwargs)

    def workshop(self, project, *args, **kwargs):
        command = args[0]
        self.step(command)
        if command == "launch":
            (project / ".workshop.lock").write_text("1234abcd")
            self.state = "ready"
        elif command == "stop":
            self.state = "stopped"
        elif command == "start":
            self.state = "ready"
        elif command == "remove":
            self.state = "off"
        elif command == "exec":
            if "passwd -S workshop" in args[-1]:
                self.step("verify-sudo")
            elif 'groups=" $(id -nG) "' in args[-1]:
                self.step("verify-groups")
            return self.head
        return ""

    def verify_mounts(self, *args):
        self.step("verify")

    def assign(self):
        self.controller.assign(1, str(self.checkout), str(self.notes), True)

    def release(self):
        self.controller.release(1, True)

    def test_detached_and_attached_head_are_recorded_and_listed(self):
        for line, expected in (("detached", "detached"), ("branch topic", "'topic'")):
            with self.subTest(line=line):
                self.head = "a" * 40 + "\n" + line + "\n"
                self.assign()
                record = self.controller.records["1"]
                self.assertEqual(record["commit"], "a" * 40)
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.controller.list()
                self.assertIn(expected, out.getvalue())
                self.assertIn("a" * 40, out.getvalue())
                self.release()

    def test_assignment_failures_can_be_released(self):
        for step in ("launch", "stop", "remount", "start", "verify", "verify-sudo",
                     "verify-groups", "exec",
                     "tmux-new-window", "tmux-set-window-option", "tmux-respawn-pane"):
            with self.subTest(step=step):
                self.failure = step
                with self.assertRaises(subprocess.CalledProcessError):
                    self.assign()
                self.assertIn("1", slots.load_records(self.runtime))
                self.release()
                self.assertNotIn("1", slots.load_records(self.runtime))
                self.assertTrue(self.checkout.exists())
                self.assertTrue(self.notes.exists())

    def test_guest_restriction_failure_prevents_pane_start(self):
        for step in ("verify-sudo", "verify-groups"):
            with self.subTest(step=step):
                self.failure = step
                self.calls.clear()
                with self.assertRaises(subprocess.CalledProcessError):
                    self.assign()
                self.assertLess(self.calls.index("exchange"), self.calls.index(step))
                self.assertNotIn("tmux-respawn-pane", self.calls)
                self.assertIn("1", slots.load_records(self.runtime))
                self.release()

    def test_slot_panes_disable_copilot_auto_update(self):
        self.controller.secret = {"service": "test"}
        for shell in (True, False):
            with self.subTest(shell=shell):
                self.controller.assign(1, str(self.checkout), str(self.notes), shell)
                self.assertIn("COPILOT_AUTO_UPDATE=false", self.pane_args)
                self.assertIn("bash" if shell else "copilot", self.pane_args)
                self.release()

    def test_exchange_failure_and_retry_after_exchange(self):
        self.failure = "exchange"
        with self.assertRaises(subprocess.CalledProcessError):
            self.assign()
        self.assertEqual(self.controller.records["1"]["phase"], "sealing")
        self.failure = "remove"
        with self.assertRaises(subprocess.CalledProcessError):
            self.release()
        count = self.calls.count("exchange")
        self.release()
        self.assertEqual(self.calls.count("exchange"), count)

    def test_interruption_during_exchange_can_be_retried(self):
        original_call = self.call

        def interrupted_call(*args, **kwargs):
            result = original_call(*args, **kwargs)
            if args[0] == "mv":
                raise KeyboardInterrupt
            return result

        with mock.patch.object(slots, "call", side_effect=interrupted_call):
            with self.assertRaises(KeyboardInterrupt):
                self.assign()
        self.controller.records = slots.load_records(self.runtime)
        count = self.calls.count("exchange")
        self.release()
        self.assertEqual(self.calls.count("exchange"), count)

    def test_seals_before_checkout_inspection_and_ignores_guest_lock(self):
        self.failure = "exec"
        with self.assertRaises(subprocess.CalledProcessError):
            self.assign()
        record = self.controller.records["1"]
        self.assertEqual(record["phase"], "sealing")
        self.assertLess(self.calls.index("start"), self.calls.index("exchange"))
        self.assertLess(self.calls.index("exchange"), self.calls.index("verify"))
        self.assertLess(self.calls.index("verify"), self.calls.index("exec"))
        (Path(record["replacement"]) / ".workshop.lock").write_text("bad-lock")
        self.release()
        self.assertEqual(slots.load_records(self.runtime), {})

    def test_pending_and_failed_stopped_removal_retain_reservation(self):
        self.assign()
        self.state = "pending"
        with self.assertRaises(slots.SlotError):
            self.release()
        self.assertIn("1", slots.load_records(self.runtime))
        self.state = "stopped"
        self.failure = "remove"
        self.calls.clear()
        with self.assertRaisesRegex(slots.SlotError, "do not restart"):
            self.release()
        self.assertNotIn("start", self.calls)
        self.assertIn("1", slots.load_records(self.runtime))
        self.state = "off"
        self.release()

    def test_removal_must_be_verified(self):
        self.assign()
        with mock.patch.object(slots, "status", side_effect=["ready", "stopped"]):
            with self.assertRaisesRegex(slots.SlotError, "Could not verify"):
                self.release()
        self.assertIn("1", slots.load_records(self.runtime))
        self.release()

    def test_duplicate_and_overlapping_reservations_are_rejected(self):
        self.assign()
        with self.assertRaises(slots.SlotError):
            self.assign()
        with self.assertRaises(slots.SlotError):
            self.controller.assign(2, str(self.checkout), str(self.notes), True)
        self.release()

    def test_quarantine_survives_interruption_after_move(self):
        self.assign()
        (self.checkout / "keep").write_text("checkout")
        (self.notes / "keep").write_text("notes")
        assignment = Path(self.controller.records["1"]["project"]).parent
        (assignment / "leftover").write_text("leftover")
        original_rename = os.rename

        def interrupted_rename(source, target):
            original_rename(source, target)
            raise KeyboardInterrupt

        with mock.patch.object(slots.shutil, "rmtree", side_effect=PermissionError("blocked")):
            with mock.patch.object(slots.os, "rename", side_effect=interrupted_rename):
                with self.assertRaises(KeyboardInterrupt):
                    self.release()
        records = slots.load_records(self.runtime)
        self.assertEqual(records["1"]["phase"], "cleanup")
        self.controller.records = records
        target = Path(records["1"]["quarantine"])
        self.assertEqual((target / "leftover").read_text(), "leftover")
        self.release()
        self.assertEqual((self.checkout / "keep").read_text(), "checkout")
        self.assertEqual((self.notes / "keep").read_text(), "notes")
        self.assertEqual(slots.load_records(self.runtime), {})

    def test_quarantine_move_failure_keeps_reservation(self):
        self.assign()
        with mock.patch.object(slots.shutil, "rmtree", side_effect=PermissionError("blocked")):
            with mock.patch.object(slots.os, "rename", side_effect=OSError("move failed")):
                with self.assertRaises(OSError):
                    self.release()
        self.assertIn("1", slots.load_records(self.runtime))
        self.controller.records = slots.load_records(self.runtime)
        self.release()
        self.assertEqual(slots.load_records(self.runtime), {})

    def test_cleanup_does_not_follow_guest_symlinks(self):
        self.assign()
        outside = self.notes / "keep"
        outside.write_text("notes")
        project = Path(self.controller.records["1"]["project"])
        (project / "link").symlink_to(self.notes, target_is_directory=True)
        self.release()
        self.assertEqual(outside.read_text(), "notes")


if __name__ == "__main__":
    unittest.main()
