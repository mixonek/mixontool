"""End-to-end: the real program in a real pseudo-terminal (Linux / macOS).

menu -> tool screen -> run -> tool output under the repo link -> quit bar
-> junk is ignored -> quit -> clean menu -> quit in the menu exits at once.
"""

import os
import re
import select
import shutil
import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="needs a POSIX pty")

ROOT = Path(__file__).resolve().parent.parent
ANSI = re.compile(rb"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[()][0-9A-B]|\x1b[=>]")


class Term:
    """Minimal pty driver: send keys, wait for text in the output."""

    def __init__(self, argv, env):
        import fcntl
        import pty
        import struct
        import termios

        self.pid, self.fd = pty.fork()
        if self.pid == 0:  # child
            os.environ.clear()
            os.environ.update(env)
            os.execvp(argv[0], argv)
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 50, 140, 0, 0))
        self.out = b""

    def read(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            r, _, _ = select.select([self.fd], [], [], 0.05)
            if r:
                try:
                    data = os.read(self.fd, 65536)
                except OSError:
                    return
                if not data:
                    return
                self.out += data

    def wait_for(self, text: bytes, after: int = 0, timeout: float = 20) -> int:
        end = time.time() + timeout
        while time.time() < end:
            i = ANSI.sub(b"", self.out[after:]).find(text)
            if i >= 0:
                return len(self.out)
            self.read(0.1)
        raise AssertionError(f"{text!r} not shown; last output: {ANSI.sub(b'', self.out[-600:])!r}")

    def send(self, keys: bytes):
        os.write(self.fd, keys)

    def exit_code(self, timeout=10):
        end = time.time() + timeout
        while time.time() < end:
            self.read(0.1)
            pid, status = os.waitpid(self.pid, os.WNOHANG)
            if pid:
                return os.waitstatus_to_exitcode(status)
        raise AssertionError("program did not exit")


@pytest.fixture
def app(tmp_path):
    """A copy of the program plus a fake nmap that prints a banner and waits for input."""
    work = tmp_path / "app"
    shutil.copytree(ROOT / "mixon", work / "mixon")
    shutil.copy(ROOT / "mixontool.py", work / "mixontool.py")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "nmap"
    fake.write_text(
        "#!/bin/sh\n"
        'case "$1" in --version) echo "Nmap version 7.94"; exit 0;; esac\n'
        "printf '\\033[1;31mFAKE-NMAP BANNER\\033[0m\\n'\n"
        'i=1; while [ $i -le 80 ]; do echo "help line $i"; i=$((i+1)); done\n'
        'printf "fake> "; read -r answer; echo "typed: $answer"\n'
    )
    fake.chmod(0o755)
    env = {
        "PATH": f"{bin_dir}:/usr/bin:/bin",
        "HOME": str(tmp_path),
        "TERM": "xterm-256color",
        "LANG": "C.UTF-8",
    }
    t = Term([sys.executable, str(work / "mixontool.py")], env)
    yield t
    try:
        os.kill(t.pid, 9)
        os.waitpid(t.pid, 0)
    except (ProcessLookupError, ChildProcessError):
        pass


def test_run_quit_and_exit(app):
    app.wait_for(b"type 1-27, I, D or Q / quit", timeout=30)  # menu after the intro

    mark = len(app.out)
    app.send(b"5\r")
    app.wait_for(b"Run? [R]", after=mark)
    mark = len(app.out)
    app.send(b"r\r")  # run: the tool starts at once, no arguments prompt
    app.wait_for(b"fake>", after=mark)
    tool_page = app.out[mark:]
    plain = ANSI.sub(b"", tool_page)
    assert b"\x1b[3J" in tool_page  # screen + scrollback wiped before the tool
    assert plain.index(b"https://github.com/mixonek/mixontool") < plain.index(b"FAKE-NMAP BANNER")
    assert b"\x1b[1;31mFAKE-NMAP BANNER" in tool_page  # the tool's own colours, unchanged
    assert b"example" not in plain
    assert b"Arguments" not in plain
    # pinned header: link on row 1, quit bar on row 2, line on row 3, the tool scrolls from row 4
    assert b"\x1b[1;1H\x1b[2K" in tool_page and b"\x1b[2;1H\x1b[2K" in tool_page
    assert b"\x1b[4;50r\x1b[4;1H" in tool_page

    tool_end = len(app.out)
    app.send(b"hi\r")
    app.wait_for(b"type quit to return to the menu", after=tool_end)
    app.wait_for(b"nmap \xc2\xb7 exit 0", after=tool_end)
    assert b"\x1b[2;1H" in app.out[tool_end:]  # the quit input is on the header row
    # regression: nothing between the tool and the bar may move the cursor back up
    after_tool = app.out[tool_end:]
    assert b"\x1b[?1049l" not in after_tool
    assert after_tool.count(b"\x1b[r") == after_tool.count(b"\x1b7\x1b[r\x1b8")
    assert b"Press Enter" not in app.out

    mark = len(app.out)
    app.send(b"junk\r")
    app.read(0.5)
    assert b"type 1-27" not in ANSI.sub(b"", app.out[mark:])  # junk keeps waiting
    app.send(b"  QUIT \r")
    app.wait_for(b"type 1-27, I, D or Q / quit", after=mark)
    assert b"\x1b[3J" in app.out[mark:]  # back to the menu on a wiped terminal

    app.send(b"quit\r")
    assert app.exit_code() == 0
    assert b"Traceback" not in app.out


def test_ctrl_c_in_menu_exits_cleanly(app):
    app.wait_for(b"Tools", timeout=30)
    app.send(b"\x03")
    assert app.exit_code() == 0
    assert b"Traceback" not in app.out
