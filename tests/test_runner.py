"""Starting a tool exactly as if it was typed in a terminal."""

import os
import sys

import pytest

from mixon import runner
from mixon.process import run_foreground, was_interrupted

posix_only = pytest.mark.skipif(sys.platform == "win32", reason="POSIX behaviour")


@posix_only
def test_tool_gets_its_plain_name_as_argv0():
    cmd, exe = runner.tool_argv({}, "/usr/bin/nmap", ["-sV"])
    assert cmd == ["nmap", "-sV"]
    assert exe == "/usr/bin/nmap"


@posix_only
def test_root_tool_uses_sudo_when_not_root(monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    monkeypatch.setattr(runner.shutil, "which", lambda name: "/usr/bin/sudo")
    cmd, exe = runner.tool_argv({"root": True}, "/usr/bin/masscan", ["-p80"])
    assert cmd == ["sudo", "/usr/bin/masscan", "-p80"]
    assert exe is None


@posix_only
def test_argv0_really_reaches_the_program(capfd):
    # ls prints its own argv[0] in error messages: it must say "ls", not "/bin/ls"
    rc = run_foreground(["ls", "--definitely-not-an-option"], executable="/bin/ls")
    err = capfd.readouterr().err
    assert rc != 0
    assert err.startswith("ls:"), err


@posix_only
def test_ctrl_c_exit_codes_are_recognised():
    assert was_interrupted(-2) and was_interrupted(130)
    assert not was_interrupted(0) and not was_interrupted(1)


def test_repo_line_is_one_line(capsys):
    runner.repo_line()
    out = capsys.readouterr().out
    assert out.count("\n") == 1
    assert "https://github.com/mixonek/mixontool" in out


@posix_only
def test_run_starts_the_tool_at_once_without_arguments(monkeypatch, make_exe):
    exe = make_exe("nmap")
    started = []
    monkeypatch.setattr(runner, "run_foreground", lambda argv, **k: started.append((argv, k)) or 0)
    monkeypatch.setattr(runner, "wait_for_quit", lambda **k: None)
    monkeypatch.setattr(runner, "wipe_terminal", lambda: None)
    monkeypatch.setattr("builtins.input", lambda *a: pytest.fail("no question may be asked before the tool"))
    runner._tool_session("05", {"name": "nmap", "label": "Nmap"}, str(exe))
    assert started == [(["nmap"], {"cwd": started[0][1]["cwd"], "executable": str(exe)})]
