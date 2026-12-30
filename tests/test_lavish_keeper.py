#!/usr/bin/env python3
"""Tests for lavish-keeper. Everything runs against temporary folders and a fake process table; no Lavish server,
no real pgrep or kill. Run: python3 tests/test_lavish_keeper.py -v"""
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from importlib.machinery import SourceFileLoader
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="lk-test-")
os.environ["LAVISH_KEEPER_STATE_DIR"] = os.path.join(TMP, "state")
os.environ["LAVISH_AXI_STATE_DIR"] = os.path.join(TMP, "lavish")
_spec = importlib.util.spec_from_loader("lavish_keeper", SourceFileLoader("lavish_keeper", os.path.join(ROOT, "bin", "lavish-keeper")))
LK = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(LK)

PAGE = os.path.realpath(os.path.join(TMP, "page.html"))
PAGE2 = os.path.realpath(os.path.join(TMP, "other.html"))
for p in (PAGE, PAGE2):
    open(p, "w").write("<html></html>")


def write_lavish(sessions):
    os.makedirs(os.environ["LAVISH_AXI_STATE_DIR"], exist_ok=True)
    with open(os.path.join(os.environ["LAVISH_AXI_STATE_DIR"], "state.json"), "w") as fh:
        json.dump({"sessions": sessions}, fh)


def lav(file, status="open", pending=0):
    return {"key": "k" + str(abs(hash(file)))[:6], "file": file, "status": status, "pending_prompts": pending, "prompts": []}


def run(fn, payload):
    out = io.StringIO()
    with mock.patch("sys.stdin", io.StringIO(json.dumps(payload))), redirect_stdout(out):
        rc = fn()
    return rc, out.getvalue()


def ctx_of(out):
    return json.loads(out)["hookSpecificOutput"]["additionalContext"]


def track(sid, command, cwd=TMP):
    return run(LK.cmd_track, {"session_id": sid, "cwd": cwd, "tool_name": "Bash", "tool_input": {"command": command}})


class Base(unittest.TestCase):
    def setUp(self):
        import shutil
        shutil.rmtree(os.environ["LAVISH_KEEPER_STATE_DIR"], ignore_errors=True)
        write_lavish({"a": lav(PAGE), "b": lav(PAGE2)})
        self.pids = {}
        self.killed = []
        self.table = []
        self._p1 = mock.patch.object(LK, "poll_pids", lambda f: list(self.pids.get(f, [])))
        self._p2 = mock.patch.object(LK.os, "kill", lambda pid, sig: self.killed.append((pid, sig)))
        self._p3 = mock.patch.object(LK, "process_table", lambda: self.table)
        self._p3.start()
        self.addCleanup(self._p3.stop)
        self._p1.start()
        self._p2.start()
        self.addCleanup(self._p1.stop)
        self.addCleanup(self._p2.stop)


class ParseTests(unittest.TestCase):
    def test_forms(self):
        self.assertEqual(LK.parse_lavish_commands("npx -y lavish-axi /a/b.html"), [("open", "/a/b.html")])
        self.assertEqual(LK.parse_lavish_commands("npx -y lavish-axi@0.1.99 poll '/a b/c.html' --owner x --takeover"), [("poll", "/a b/c.html")])
        self.assertEqual(LK.parse_lavish_commands("cd x && npx -y lavish-axi reply r.html --agent-reply 'hi there'"), [("reply", "r.html")])
        self.assertEqual(LK.parse_lavish_commands("lavish-axi end r.html"), [("end", "r.html")])
        self.assertEqual(LK.parse_lavish_commands("npx -y lavish-axi --help"), [])
        self.assertEqual(LK.parse_lavish_commands("npx -y lavish-axi stop"), [])
        self.assertEqual(LK.parse_lavish_commands("npx -y lavish-axi playbook plan"), [])
        self.assertEqual(LK.parse_lavish_commands("echo 'unterminated"), [])
        self.assertEqual(LK.parse_lavish_commands("ls"), [])

    def test_only_command_position(self):
        f = LK.parse_lavish_commands
        self.assertEqual(f("gh pr view 521 -R kunchenguid/lavish-axi --json number,state"), [])
        self.assertEqual(f("gh issue list --repo kunchenguid/lavish-axi"), [])
        self.assertEqual(f("FOO=1 npx -y lavish-axi a.html"), [("open", "a.html")])
        self.assertEqual(f("pnpm dlx lavish-axi a.html"), [("open", "a.html")])
        self.assertEqual(f("timeout 30 npx --yes lavish-axi poll a.html"), [("poll", "a.html")])
        self.assertEqual(f("/x/bin/lavish-axi a.html"), [("open", "a.html")])
        self.assertEqual(f("./node_modules/.bin/lavish-axi poll a.html"), [("poll", "a.html")])

    def test_redirects_are_skipped(self):
        f = LK.parse_lavish_commands
        self.assertEqual(f("npx -y lavish-axi a.html 2>&1"), [("open", "a.html")])
        self.assertEqual(f("npx -y lavish-axi 2>&1"), [])
        self.assertEqual(f("npx -y lavish-axi poll a.html > /tmp/out.log 2>&1"), [("poll", "a.html")])
        self.assertEqual(f("npx -y lavish-axi poll a.html &> out.log"), [("poll", "a.html")])
        self.assertEqual(f("cd Pessoal/JBEI/2 >/dev/null 2>&1 && npx -y lavish-axi a.html"), [("open", "a.html")])
        self.assertEqual(f("echo hi 2>&1"), [])

    def test_heredoc(self):
        f = LK.parse_lavish_commands
        self.assertEqual(f("cat > r.html <<'EOF'\n<p>hi</p>\nEOF"), [])
        self.assertEqual(f("cat > r.html <<EOF\n<p>hi</p>\nEOF\nnpx -y lavish-axi r.html"), [("open", "r.html")])
        self.assertEqual(f("npx -y lavish-axi reply r.html --agent-reply \"$(cat <<'EOF'\nlavish-axi x\nEOF\n)\""), [("reply", "r.html")])

    def test_two_calls(self):
        got = LK.parse_lavish_commands("npx -y lavish-axi a.html; npx -y lavish-axi b.html")
        self.assertEqual(got, [("open", "a.html"), ("open", "b.html")])


class TrackTests(Base):
    def test_records_and_ends(self):
        track("s1", "npx -y lavish-axi page.html")
        rec = LK.load_record("s1")
        self.assertEqual([p["file"] for p in rec["pages"]], [PAGE])
        track("s1", "npx -y lavish-axi poll page.html")
        self.assertEqual(len(LK.load_record("s1")["pages"]), 1)
        track("s1", "npx -y lavish-axi end page.html")
        self.assertEqual(LK.load_record("s1")["pages"], [])

    def test_ignores_other_tools_and_commands(self):
        run(LK.cmd_track, {"session_id": "s1", "tool_name": "Read", "tool_input": {"file_path": "x"}})
        track("s1", "ls -la")
        self.assertIsNone(LK.load_record("s1"))

    def test_bad_stdin_is_harmless(self):
        with mock.patch("sys.stdin", io.StringIO("not json")):
            self.assertEqual(LK.cmd_track(), 0)

    def test_state_file_private(self):
        track("s1", "npx -y lavish-axi page.html")
        if os.name == "posix":
            self.assertEqual(os.stat(LK.record_path("s1")).st_mode & 0o777, 0o600)


class StartEndTests(Base):
    def start(self, sid, source="resume", cwd=TMP):
        return run(LK.cmd_start, {"session_id": sid, "source": source, "cwd": cwd, "hook_event_name": "SessionStart"})

    def test_end_kills_poll_and_start_asks_for_restart(self):
        track("s1", "npx -y lavish-axi page.html")
        self.pids[PAGE] = [111, 222]
        run(LK.cmd_end, {"session_id": "s1", "reason": "prompt_input_exit"})
        self.assertEqual(sorted(p for p, _ in self.killed), [111, 222])
        self.pids.clear()
        rc, out = self.start("s1")
        ctx = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(ctx["hookEventName"], "SessionStart")
        self.assertIn("poll " + LK.shlex.quote(PAGE), ctx["additionalContext"])
        self.assertIn("--takeover", ctx["additionalContext"])
        self.assertIn("run_in_background", ctx["additionalContext"])
        self.assertIsNone(LK.load_record("s1")["ended_at"])

    def test_pending_notes_are_announced(self):
        write_lavish({"a": lav(PAGE, pending=3)})
        track("s1", "npx -y lavish-axi page.html")
        _, out = self.start("s1")
        self.assertIn("3 note(s) already queued", out)

    def test_ended_or_missing_pages_are_dropped(self):
        track("s1", "npx -y lavish-axi page.html")
        track("s1", "npx -y lavish-axi other.html")
        write_lavish({"a": lav(PAGE, status="ended"), "b": lav(PAGE2)})
        _, out = self.start("s1")
        ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        self.assertNotIn("poll " + LK.shlex.quote(PAGE), ctx)
        self.assertIn(LK.shlex.quote(PAGE2), ctx)
        self.assertEqual([p["file"] for p in LK.load_record("s1")["pages"]], [PAGE2])
        write_lavish({"b": lav(PAGE2)})
        os.remove(PAGE2)
        try:
            _, out = self.start("s1")
            self.assertEqual(out, "")
            self.assertIsNone(LK.load_record("s1"))
        finally:
            open(PAGE2, "w").write("<html></html>")

    def test_unknown_session_prints_nothing(self):
        self.assertEqual(self.start("nobody"), (0, ""))

    def test_compact_keeps_a_live_poll(self):
        track("s1", "npx -y lavish-axi page.html")
        self.pids[PAGE] = [5]
        self.assertEqual(self.start("s1", source="compact")[1], "")
        self.assertIn("poll " + LK.shlex.quote(PAGE), ctx_of(self.start("s1", source="resume")[1]))

    def test_page_shared_with_other_live_session_is_not_stolen_or_killed(self):
        track("s1", "npx -y lavish-axi page.html")
        track("s2", "npx -y lavish-axi page.html")
        self.pids[PAGE] = [9]
        run(LK.cmd_end, {"session_id": "s1", "reason": "other"})
        self.assertEqual(self.killed, [])
        self.assertEqual(self.start("s1")[1], "")

    def test_clear_hands_pages_to_the_new_session(self):
        track("old", "npx -y lavish-axi page.html")
        self.pids[PAGE] = [7]
        run(LK.cmd_end, {"session_id": "old", "reason": "clear", "cwd": TMP})
        self.assertEqual(self.killed, [])
        _, out = self.start("new", source="clear")
        self.assertIn("poll " + LK.shlex.quote(PAGE), ctx_of(out))
        self.assertEqual(LK.load_record("old")["pages"], [])
        self.assertEqual([p["file"] for p in LK.load_record("new")["pages"]], [PAGE])

    def test_clear_in_another_folder_adopts_nothing(self):
        track("old", "npx -y lavish-axi page.html")
        run(LK.cmd_end, {"session_id": "old", "reason": "clear"})
        self.assertEqual(self.start("new", source="clear", cwd=os.path.join(TMP, "elsewhere"))[1], "")

    def test_found_by_transcript_when_id_differs(self):
        run(LK.cmd_track, {"session_id": "s1", "cwd": TMP, "transcript_path": "/t/x.jsonl", "tool_name": "Bash", "tool_input": {"command": "npx -y lavish-axi page.html"}})
        _, out = run(LK.cmd_start, {"session_id": "s9", "source": "resume", "cwd": TMP, "transcript_path": "/t/x.jsonl"})
        self.assertIn("poll " + LK.shlex.quote(PAGE), ctx_of(out))

    def test_old_records_are_pruned(self):
        track("s1", "npx -y lavish-axi page.html")
        run(LK.cmd_end, {"session_id": "s1", "reason": "other"})
        rec = LK.load_record("s1")
        rec["ended_at"] = time.time() - 40 * 86400
        LK.write_json(LK.record_path("s1"), rec)
        track("s2", "npx -y lavish-axi other.html")
        self.assertIsNone(LK.load_record("s1"))


class CheckTests(Base):
    def check(self, sid="s1", event="Stop", **extra):
        return run(LK.cmd_check, dict({"session_id": sid, "cwd": TMP, "hook_event_name": event}, **extra))[1]

    def setUp(self):
        super().setUp()
        self._env = mock.patch.dict(os.environ, {"CLAUDE_CODE_ENTRYPOINT": "cli"})
        self._env.start()
        self.addCleanup(self._env.stop)
        track("s1", "npx -y lavish-axi page.html")

    def test_queued_notes_without_listener(self):
        write_lavish({"a": lav(PAGE, status="ended", pending=2)})
        out = json.loads(self.check())
        self.assertEqual(out["decision"], "block")
        self.assertIn("2 note(s) queued", out["reason"])
        self.assertIn("do not reopen", out["reason"])
        self.assertEqual(self.check(), "", "same queue is not announced twice in a row on Stop")
        self.assertIn("2 note(s) queued", ctx_of(self.check(event="UserPromptSubmit")))
        write_lavish({"a": lav(PAGE, status="ended", pending=3)})
        self.assertIn("3 note(s) queued", self.check())

    def test_live_poll_keeps_it_silent(self):
        write_lavish({"a": lav(PAGE, pending=1)})
        self.table = ["node /x/lavish-axi poll page.html --owner c"]
        self.assertEqual(self.check(), "")
        self.assertEqual(self.check(event="UserPromptSubmit"), "")

    def test_only_real_listeners_count(self):
        for line in ("npm exec lavish-axi poll /x/page.html --owner c", "node /h/.npm/_npx/1/node_modules/.bin/lavish-axi poll page.html",
                     "/opt/bin/node /h/lavish-axi/dist/cli.mjs poll page.html", "/usr/local/bin/lavish-axi poll page.html"):
            self.assertTrue(LK.has_poll([line], PAGE), line)
        for line in ("claude -p check this: npx -y lavish-axi poll page.html", "/bin/zsh -c npx -y lavish-axi poll page.html",
                     "node /h/lavish-axi/server.mjs page.html", "npm exec lavish-axi poll other.html"):
            self.assertFalse(LK.has_poll([line], PAGE), line)
        self.assertTrue(LK.has_waiter(["/x/Python.app/Contents/MacOS/Python /p q/bin/lavish-keeper wait --session s1"], "s1"))
        self.assertFalse(LK.has_waiter(["claude -p run python3 /p/bin/lavish-keeper wait --session s1"], "s1"))
        self.assertFalse(LK.has_waiter(["python3 /p/bin/lavish-keeper wait --session s10"], "s1"))

    def test_dead_listener_asks_for_waiter_once(self):
        self.assertEqual(self.check(event="UserPromptSubmit"), "")
        self.assertIn("wait --session s1", json.loads(self.check())["reason"])
        self.assertEqual(self.check(), "")
        rec = LK.load_record("s1")
        rec["asked"]["waiter_at"] -= LK.REMIND_SECONDS + 1
        LK.save_record(rec)
        self.table = ["python3 /p/bin/lavish-keeper wait --session s1"]
        self.assertEqual(self.check(), "")
        self.table = []
        self.assertIn("wait --session s1", self.check())

    def test_same_tick_rewrite_is_seen(self):
        state = os.path.join(os.environ["LAVISH_AXI_STATE_DIR"], "state.json")
        now = time.time()
        for pending in (1, 0, 2):
            write_lavish({"a": lav(PAGE, pending=pending)})
            os.utime(state, (now, now))
            self.assertEqual(LK.pending_notes(LK.lavish_lookup(PAGE)), pending)
        os.utime(state, (now - 60, now - 60))
        self.assertIs(LK.lavish_sessions(), LK.lavish_sessions(), "a settled file is parsed once")

    def test_silent_cases(self):
        self.assertEqual(self.check(sid="nobody"), "")
        self.assertEqual(self.check(stop_hook_active=True), "")
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}):
            self.assertEqual(self.check(), "")
        self.table = None
        self.assertEqual(self.check(), "", "unknown process table: no guess about the listener")
        self.table = []
        write_lavish({"a": lav(PAGE, status="ended")})
        self.assertEqual(self.check(), "")

    def test_start_lists_an_ended_page_with_notes(self):
        write_lavish({"a": lav(PAGE, status="ended", pending=2)})
        ctx = ctx_of(run(LK.cmd_start, {"session_id": "s1", "source": "resume", "cwd": TMP})[1])
        self.assertIn("2 note(s) already queued", ctx)
        self.assertIn("do not reopen", ctx)

    def wait(self, steps):
        """Run cmd_wait with a fake clock: each sleep applies the next step."""
        steps = list(steps)
        out = io.StringIO()
        with mock.patch.object(LK.time, "sleep", lambda _: steps.pop(0)()), redirect_stdout(out):
            rc = LK.cmd_wait(["--session", "s1"])
        return rc, out.getvalue(), len(steps)

    def test_wait_wakes_on_a_note(self):
        note = lambda: write_lavish({"a": lav(PAGE, status="ended", pending=1)})
        rc, out, left = self.wait([lambda: None, note, lambda: None])
        self.assertEqual((rc, left), (0, 0))
        self.assertIn("1 note(s) queued", out)

    def test_new_waiter_is_asked_for_after_a_note(self):
        self.assertIn("wait --session s1", self.check())
        self.wait([lambda: write_lavish({"a": lav(PAGE, pending=1)}), lambda: None])
        write_lavish({"a": lav(PAGE)})
        self.assertIn("wait --session s1", self.check())

    def test_wait_leaves_the_note_to_a_live_poll(self):
        def note():
            self.table = ["lavish-axi poll page.html"]
            write_lavish({"a": lav(PAGE, pending=1)})
        gone = lambda: write_lavish({"a": lav(PAGE, status="ended")})
        rc, out, left = self.wait([note, lambda: None, gone])
        self.assertEqual((rc, left), (0, 0))
        self.assertIn("no open page left", out)

    def test_wait_stops_with_the_session(self):
        rc, out, _ = self.wait([lambda: run(LK.cmd_end, {"session_id": "s1", "reason": "clear"})])
        self.assertEqual(rc, 0)
        self.assertIn("session ended", out)
        self.assertEqual(LK.cmd_wait([]), 2)


class CliTests(Base):
    def test_list_forget_and_help(self):
        track("s1", "npx -y lavish-axi page.html")
        script = os.path.join(ROOT, "bin", "lavish-keeper")
        env = dict(os.environ)
        out = subprocess.run([sys.executable, script, "list"], capture_output=True, text=True, env=env).stdout
        self.assertIn("s1", out)
        self.assertIn(PAGE, out)
        self.assertEqual(subprocess.run([sys.executable, script, "forget", "s1"], env=env).returncode, 0)
        self.assertIsNone(LK.load_record("s1"))
        self.assertEqual(subprocess.run([sys.executable, script], capture_output=True, env=env).returncode, 0)
        self.assertEqual(subprocess.run([sys.executable, script, "nope"], capture_output=True, env=env).returncode, 2)

    def test_hook_end_to_end_via_subprocess(self):
        script = os.path.join(ROOT, "bin", "lavish-keeper")
        env = dict(os.environ)
        payload = json.dumps({"session_id": "e2e", "cwd": TMP, "tool_name": "Bash", "tool_input": {"command": "npx -y lavish-axi page.html"}})
        self.assertEqual(subprocess.run([sys.executable, script, "track"], input=payload, text=True, env=env).returncode, 0)
        out = subprocess.run([sys.executable, script, "start"], input=json.dumps({"session_id": "e2e", "source": "resume", "cwd": TMP}), capture_output=True, text=True, env=env).stdout
        self.assertIn("additionalContext", out)


if __name__ == "__main__":
    unittest.main()
