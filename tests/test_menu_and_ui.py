"""Main menu input, the quit command line and terminal sequences."""

import pytest

from mixon import config, term, ui
from mixon.screens import build_menu, normalize_cmd


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("5", "05"),
        (" 05 ", "05"),
        ("27", "27"),
        ("I", "i"),
        ("d", "d"),
        ("Q", "q"),
        ("quit", "q"),
        ("  QuIt ", "q"),
        ("0", None),
        ("28", None),
        ("", None),
        ("abc", None),
        ("٣", None),  # non-ASCII digit
    ],
)
def test_normalize_cmd(typed, expected):
    assert normalize_cmd(typed) == expected


def test_menu_shows_repo_link_and_counter():
    frame = build_menu("", True)
    assert config.REPO_URL in frame
    assert "Tools 0/27" in frame
    assert "Q / quit" in frame


def test_post_tool_reset_does_not_restore_the_cursor():
    # ESC[?1049l in the normal screen restores the cursor saved by ESC[?1049h in
    # Windows Terminal / xterm; that made the quit bar overwrite the tool output.
    assert "\033[?1049l" not in term.TERM_SANE


def test_wipe_clears_scrollback(capsys):
    term.wipe_terminal()
    out = capsys.readouterr().out
    assert "\033[3J" in out and "\033[2J" in out


def test_vis_len_ignores_colours():
    assert term.vis_len(f"{term.RED}abc{term.RESET}") == 3


def _feed(monkeypatch, answers):
    """Run command_line without a terminal: input() returns `answers` in order."""
    monkeypatch.setattr(ui.KeyReader, "start", lambda self: False)
    it = iter(answers)

    def fake_input(prompt=""):
        value = next(it)
        if isinstance(value, BaseException):
            raise value
        return value

    monkeypatch.setattr("builtins.input", fake_input)


def test_command_line_ignores_everything_but_quit(monkeypatch):
    _feed(monkeypatch, ["hello", "", "q", "exit", "  QUIT  "])
    assert ui.command_line("> ") == "quit"


def test_command_line_accepts_extra_commands(monkeypatch):
    _feed(monkeypatch, ["x", "R"])
    assert ui.command_line("> ", accept=lambda v: v in ("r", "i")) == "r"


@pytest.mark.parametrize("exc", [EOFError(), KeyboardInterrupt()])
def test_command_line_eof_and_ctrl_c_mean_quit(monkeypatch, exc):
    _feed(monkeypatch, [exc])
    assert ui.command_line("> ") == "quit"


def test_scroll_region_reset_keeps_the_cursor_in_place():
    # ESC[r moves the cursor to the top of the window in real terminals; it must be
    # wrapped in save / restore cursor, or the quit bar lands on the tool's output
    seq = term.TERM_SANE
    assert "\033[r" in seq
    assert seq.count("\033[r") == seq.count("\0337\033[r\0338")


def test_windows_exit_code_is_signed(monkeypatch):
    from mixon import process

    monkeypatch.setattr(process.sys, "platform", "win32")
    assert process.exit_code(4294967295) == -1
    assert process.exit_code(0) == 0


def test_files_live_next_to_the_exe_when_built(monkeypatch, tmp_path):
    from mixon import config

    exe = tmp_path / "MIXONTOOL" / "mixontool.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"")
    monkeypatch.setattr(config.sys, "frozen", True, raising=False)
    monkeypatch.setattr(config.sys, "executable", str(exe))
    assert config._root() == exe.parent
