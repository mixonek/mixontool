"""Finding tools, remembering paths and checking that a tool really runs."""

import subprocess
import sys

import pytest

from mixon import discovery, probe
from mixon.tools import TOOLS_27

posix_only = pytest.mark.skipif(sys.platform == "win32", reason="POSIX executables")


@posix_only
def test_deep_scan_finds_a_cloned_script(tmp_path, make_exe, monkeypatch):
    make_exe("sqlmap.py", folder="home/tools/sqlmap")
    monkeypatch.setattr(discovery, "_scan_roots", lambda: [tmp_path / "home"])
    hits = discovery.deep_scan(["sqlmap"], budget=5)
    assert hits["sqlmap"].endswith("sqlmap.py")


@posix_only
def test_deep_scan_skips_non_executable_and_ignored_folders(tmp_path, make_exe, monkeypatch):
    make_exe("nmap", folder="home/data", mode=0o644)
    make_exe("nmap", folder="home/.git/hooks")
    monkeypatch.setattr(discovery, "_scan_roots", lambda: [tmp_path / "home"])
    assert discovery.deep_scan(["nmap"], budget=5) == {}


@posix_only
def test_found_paths_are_remembered_and_dropped_when_gone(make_exe, monkeypatch):
    exe = make_exe("sherlock", folder="clone")
    monkeypatch.setattr(discovery.shutil, "which", lambda name: None)
    monkeypatch.setattr(discovery, "_common_bin_dirs", list)
    discovery.remember_paths({"sherlock": str(exe)})
    monkeypatch.setattr(discovery, "_KNOWN", None)  # as after a restart
    assert discovery.find_binary(["sherlock"]) == str(exe)
    exe.unlink()
    assert discovery.find_binary(["sherlock"]) is None
    assert "sherlock" not in discovery._known_paths()


def test_unrelated_file_is_not_accepted_as_a_tool(tmp_path):
    other = tmp_path / "notes.txt"
    other.write_text("x")
    assert not discovery._valid_known("nmap", str(other))


def test_installed_set_updates():
    discovery.set_installed({"01"})
    discovery.mark_installed("05", True)
    discovery.mark_installed("01", False)
    assert discovery.installed_codes() == frozenset({"05"})


@pytest.mark.parametrize(
    ("output", "line"),
    [
        ("Nmap version 7.94 ( https://nmap.org )\nPlatform: x", "Nmap version 7.94 ( https://nmap.org )"),
        ("\x1b[1mNikto Versions\x1b[0m\n----\nNikto main 2.5.0", "Nikto main 2.5.0"),
        ("Usage: tool [options]", "Usage: tool [options]"),
    ],
)
def test_version_line(output, line):
    assert probe.extract_version_line(output) == line


@posix_only
def test_probe_working_tool(make_exe):
    exe = make_exe("nmap", 'echo "Nmap version 7.94"')
    info = probe.probe_tool("05", TOOLS_27["05"], path=str(exe))
    assert info["working"] is True
    assert info["version"] == "Nmap version 7.94"


@posix_only
def test_probe_broken_tool_is_not_ok(make_exe):
    exe = make_exe("hydra", 'echo "error while loading shared libraries: libssh.so.4"; exit 127')
    info = probe.probe_tool("14", TOOLS_27["14"], path=str(exe))
    assert info["installed"] is True
    assert info["working"] is False


@posix_only
def test_probe_timeout_is_unverified_not_ok(make_exe, monkeypatch):
    exe = make_exe("hashcat")

    def slow(argv, timeout):
        raise subprocess.TimeoutExpired(argv, timeout)

    monkeypatch.setattr(probe, "capture", slow)
    info = probe.probe_tool("16", TOOLS_27["16"], path=str(exe))
    assert info["working"] is None


def test_gui_tool_is_found_but_not_launched(tmp_path):
    info = probe.probe_tool("13", TOOLS_27["13"], path=str(tmp_path / "burpsuite"))
    assert info["working"] is None
    assert "not launched" in info["version"]
