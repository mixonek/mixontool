"""Shared fixtures: keep every test away from the real mixontoolfiles/ folder."""

import pytest

from mixon import discovery


@pytest.fixture(autouse=True)
def isolated_state(tmp_path, monkeypatch):
    """Remembered paths go to a temporary file; the installed set starts empty."""
    monkeypatch.setattr(discovery, "PATHS_FILE", tmp_path / "tool_paths.json")
    monkeypatch.setattr(discovery, "_KNOWN", None)
    discovery.set_installed(())
    yield
    discovery.set_installed(())


@pytest.fixture
def make_exe(tmp_path):
    """Create an executable shell script and return its path."""

    def _make(name: str, body: str = "echo ok", folder: str = "bin", mode: int = 0o755):
        d = tmp_path / folder
        d.mkdir(parents=True, exist_ok=True)
        p = d / name
        p.write_text(f"#!/bin/sh\n{body}\n")
        p.chmod(mode)
        return p

    return _make
