"""Installer: real commands, honest results, Windows chain."""

import pytest

from mixon import installer, tools
from mixon.tools import TOOLS_27


@pytest.fixture
def quiet(monkeypatch):
    """No admin prompt checks and no real version probes in these tests."""
    monkeypatch.setattr(installer, "is_admin", lambda: True)


def _run(monkeypatch, codes, probe_result):
    calls = []
    it = iter(codes)
    monkeypatch.setattr(installer, "run_foreground", lambda argv, **k: calls.append(argv) or next(it))
    monkeypatch.setattr(installer, "probe_tool", lambda code, item, **k: probe_result)
    return calls


def test_install_steps_split_without_a_shell():
    steps = installer.install_steps("(pipx install --force x || pip install --upgrade x)")
    assert steps == [["pipx", "install", "--force", "x"], ["pip", "install", "--upgrade", "x"]]


def test_failed_command_with_old_copy_is_not_success(monkeypatch, quiet):
    _run(monkeypatch, [100], {"installed": True, "working": True, "version": "7.94"})
    assert installer.run_install_single("05", TOOLS_27["05"], "pipx install nmap-example", "pipx") is False


def test_installed_but_broken_is_not_success(monkeypatch, quiet):
    _run(monkeypatch, [0], {"installed": True, "working": False, "version": "err(exit=127)"})
    assert installer.run_install_single("05", TOOLS_27["05"], "pipx install nmap-example", "pipx") is False


def test_success_needs_exit_0_and_a_working_tool(monkeypatch, quiet):
    _run(monkeypatch, [0], {"installed": True, "working": True, "version": "7.94"})
    assert installer.run_install_single("05", TOOLS_27["05"], "pipx install nmap-example", "pipx") is True


def test_fallback_chain_stops_at_first_success(monkeypatch, quiet):
    calls = _run(monkeypatch, [1, 0], {"installed": True, "working": True, "version": "1.0"})
    cmd = "(pipx install --force x || pip install --upgrade x || pip install x)"
    assert installer.run_install_single("10", TOOLS_27["10"], cmd, "apt")
    assert len(calls) == 2


def test_manual_note_is_not_run(monkeypatch, quiet):
    calls = _run(monkeypatch, [], {"installed": False, "working": False, "version": ""})
    note = "Not available on Windows: SET supports Linux only."
    assert installer.run_install_single("20", TOOLS_27["20"], note, "winget") is False
    assert calls == []


def test_one_crashing_tool_does_not_stop_the_batch(monkeypatch, quiet):
    done = []

    def fake_single(code, item, cmd, mgr):
        if code == "05":
            raise RuntimeError("boom")
        done.append(code)
        return True

    monkeypatch.setattr(installer, "run_install_single", fake_single)
    monkeypatch.setattr(installer, "probe_tool", lambda c, i, **k: {"installed": False, "working": False})
    monkeypatch.setattr(installer, "refresh_installed", frozenset)
    monkeypatch.setattr(installer, "wait_for_quit", lambda *a, **k: None)
    targets = [(c, TOOLS_27[c], "x") for c in ("05", "10", "12")]
    installer.install_selected_tools(targets)
    assert done == ["10", "12"]


def test_already_installed_tool_is_skipped(monkeypatch, quiet):
    ran = []
    monkeypatch.setattr(installer, "run_install_single", lambda *a: ran.append(a) or True)
    monkeypatch.setattr(
        installer, "probe_tool", lambda c, i, **k: {"installed": True, "working": True, "version": "1"}
    )
    monkeypatch.setattr(installer, "refresh_installed", frozenset)
    monkeypatch.setattr(installer, "wait_for_quit", lambda *a, **k: None)
    installer.install_selected_tools([("05", TOOLS_27["05"], "x")])
    assert ran == []
    installer.install_selected_tools([("05", TOOLS_27["05"], "x")], force=True)
    assert len(ran) == 1


# --- Windows --------------------------------------------------------------------


@pytest.fixture
def windows(monkeypatch):
    """Pretend to be on Windows with the given package managers installed."""
    present = {}

    def which(name, *a, **k):
        return present.get(name)

    for mod in (tools, installer):
        monkeypatch.setattr(mod, "IS_NT", True)
    monkeypatch.setattr(tools.shutil, "which", which)
    monkeypatch.setattr(installer.shutil, "which", which)
    return present


def test_every_tool_has_a_windows_rule():
    python_tools = {c for c, it in TOOLS_27.items() if it.get("pipx") or it.get("pip")}
    assert set(tools.WINDOWS) | python_tools == set(TOOLS_27)


def test_windows_prefers_winget_then_scoop(windows):
    windows.update(winget=r"C:\winget.exe", scoop=r"C:\scoop\shims\scoop.cmd")
    hint = tools.install_hint(TOOLS_27["05"], "05")
    assert hint.startswith("(winget install --id Insecure.Nmap --exact")
    assert "|| scoop install nmap)" in hint


def test_windows_without_managers_says_how_to_get_one(windows):
    assert "winget" in tools.install_hint(TOOLS_27["05"], "05")
    assert tools.install_hint(TOOLS_27["05"], "05").startswith("No package manager")


def test_windows_linux_only_tool_gets_a_note(windows):
    windows.update(winget=r"C:\winget.exe")
    assert tools.install_hint(TOOLS_27["24"], "24").startswith("Not available on Windows")


def test_linux_commands_never_run_on_windows(windows):
    assert installer.wrong_os(["sudo", "apt", "install", "-y", "nmap"])
    assert not installer.wrong_os(["winget", "install"])


def test_winget_already_installed_code_is_not_an_error(monkeypatch, windows):
    windows.update(winget=r"C:\winget.exe")
    monkeypatch.setattr(installer, "is_admin", lambda: False)
    _run(monkeypatch, [0x8A150061], {"installed": True, "working": True, "version": "7.97"})
    cmd = tools.install_hint(TOOLS_27["05"], "05")
    assert installer.run_install_single("05", TOOLS_27["05"], cmd, "winget") is True


def test_scoop_extras_bucket_is_added_first(monkeypatch, windows):
    windows.update(scoop=r"C:\scoop\shims\scoop.cmd", git=r"C:\git.exe")
    calls = _run(monkeypatch, [0, 0], {"installed": True, "working": True, "version": "4.6"})
    cmd = tools.install_hint(TOOLS_27["08"], "08")
    assert installer.run_install_single("08", TOOLS_27["08"], cmd, "scoop") is True
    assert calls[0][1:] == ["bucket", "add", "extras"]
    assert calls[1][1:] == ["install", "extras/wireshark"]


def test_python_tools_install_from_their_real_sources():
    assert TOOLS_27["01"]["pipx"] == "git+https://github.com/laramies/theHarvester"
    assert TOOLS_27["18"]["pipx"] == "git+https://github.com/Pennyw0rth/NetExec"
