#!/usr/bin/env python3
"""MIXONTOOL - terminal security multitool. Created by mixon.

https://github.com/mixonek/mixontool
Written in Python.
"""

import colorsys
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

if os.name == "nt":
    os.system("")
    for _stream in (sys.stdout, sys.stdin):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except AttributeError:
            pass

HERE = Path(__file__).resolve().parent
# All files MIXONTOOL generates (logs, tool output files)
# go into this folder so the repo root stays clean.
FILES_DIR = HERE / "mixontoolfiles"
try:
    FILES_DIR.mkdir(exist_ok=True)
except OSError:
    pass
LOG_FILE = FILES_DIR / "mixontool_diag.log"

# ---------------------------------------------------------------------------
#  COLORS
# ---------------------------------------------------------------------------
RESET = "\033[0m"
BOLD = "\033[1m"
WHITE = "\033[97m"
GRAY = "\033[38;2;140;150;165m"
BLUE = "\033[38;2;90;170;255m"
BLUE_DIM = "\033[38;2;55;110;195m"
BLUE_SOFT = "\033[38;2;150;200;255m"
GREEN = "\033[38;2;60;220;120m"
YELLOW = "\033[38;2;245;205;70m"
RED = "\033[38;2;245;85;85m"


def rgb(r: int, g: int, b: int) -> str:
    return f"\033[38;2;{r};{g};{b}m"


_HSV_CACHE: dict[int, str] = {}


def hsv(h: float) -> str:
    # cache by 1-degree hue buckets -> keeps the flowing rainbow cheap
    k = int((h % 1.0) * 360) % 360
    c = _HSV_CACHE.get(k)
    if c is None:
        r, g, b = colorsys.hsv_to_rgb(k / 360.0, 0.85, 1.0)
        c = rgb(int(r * 255), int(g * 255), int(b * 255))
        _HSV_CACHE[k] = c
    return c


ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def vis_len(s: str) -> int:
    return len(ANSI_RE.sub("", s))


def term_size() -> tuple[int, int]:
    s = shutil.get_terminal_size((120, 34))
    return s.columns, s.lines


def clear_screen() -> None:
    sys.stdout.write("\033[2J\033[H")
    sys.stdout.flush()


def hide_cursor() -> None:
    sys.stdout.write("\033[?25l"); sys.stdout.flush()


def show_cursor() -> None:
    sys.stdout.write("\033[?25h"); sys.stdout.flush()


def enter_alt_screen() -> None:
    # separate screen buffer with no scrollback (like vim/htop/less)
    sys.stdout.write("\033[?1049h\033[2J\033[H"); sys.stdout.flush()


def leave_alt_screen() -> None:
    # restore the terminal exactly as it was before launch
    sys.stdout.write("\033[?1049l"); sys.stdout.flush()


def enable_fullscreen() -> None:
    """Best-effort make the terminal window go fullscreen on launch."""
    if os.name == "nt":
        try:
            import ctypes
            u32 = ctypes.windll.user32
            hwnd = ctypes.windll.kernel32.GetConsoleWindow()
            if hwnd:
                u32.ShowWindow(hwnd, 3)  # SW_MAXIMIZE
            # Windows Terminal / conhost toggle fullscreen with F11
            VK_F11 = 0x7A
            u32.keybd_event(VK_F11, 0, 0, 0)
            u32.keybd_event(VK_F11, 0, 2, 0)  # KEYEVENTF_KEYUP
        except Exception:
            pass
    else:
        done = False
        if shutil.which("wmctrl"):
            done = os.system("wmctrl -r :ACTIVE: -b add,fullscreen >/dev/null 2>&1") == 0
        if not done and shutil.which("xdotool"):
            os.system("xdotool getactivewindow key F11 >/dev/null 2>&1")
            done = True
        if not done:
            sys.stdout.write("\033[9;1t")  # xterm/VTE maximize request
            sys.stdout.flush()
    time.sleep(0.25)


def write_diag_log(event: str) -> None:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        with LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(f"[{ts}] {event}\n")
    except OSError:
        pass


def detect_pkg_manager() -> str:
    for mgr in ("apt", "dnf", "yum", "pacman", "apk", "brew", "choco"):
        if shutil.which(mgr):
            return mgr
    return "unknown"


# ---------------------------------------------------------------------------
#  RAINBOW HELPERS
# ---------------------------------------------------------------------------
RAIN_FREQ = 0.016  # hue step per column


def rainbow_run(chars: str, start_col: int, phase: float) -> str:
    out = []
    for i, ch in enumerate(chars):
        out.append(hsv((start_col + i) * RAIN_FREQ + phase) + ch)
    out.append(RESET)
    return "".join(out)


def rainbow_char(col: int, ch: str, phase: float) -> str:
    return hsv(col * RAIN_FREQ + phase) + ch + RESET


# ---------------------------------------------------------------------------
#  ASCII ART
#  LOADER_ART  -> shown while "loading" (the figlet banner)
#  MENU_ART    -> shown on the main menu (original big banner, white)
# ---------------------------------------------------------------------------
LOADER_ART = [
    '              _                     __              __    ',
    '   ____ ___  (_)  ______  ____     / /_____  ____  / /____',
    '  / __ `__ \\/ / |/_/ __ \\/ __ \\   / __/ __ \\/ __ \\/ / ___/',
    ' / / / / / / />  </ /_/ / / / /  / /_/ /_/ / /_/ / (__  ) ',
    '/_/ /_/ /_/_/_/|_|\\____/_/ /_/   \\__/\\____/\\____/_/____/  ',
]

MENU_ART = [
    '                       .                                                s                                  .. ',
    '                      @88>                                             :8                            x .d88"  ',
    '   ..    .     :      %8P      uL   ..          u.      u.    u.      .88           u.          u.    5888R   ',
    " .888: x888  x888.     .     .@88b  @88R  ...ue888b   x@88k u@88c.   :888ooo  ...ue888b   ...ue888b   '888R   ",
    '~`8888~\'888X`?888f`  .@88u  \'"Y888k/"*P   888R Y888r ^"8888""8888" -*8888888  888R Y888r  888R Y888r   888R   ',
    "  X888  888X '888>  ''888E`    Y888L      888R I888>   8888  888R    8888     888R I888>  888R I888>   888R   ",
    "  X888  888X '888>    888E      8888      888R I888>   8888  888R    8888     888R I888>  888R I888>   888R   ",
    "  X888  888X '888>    888E      `888N     888R I888>   8888  888R    8888     888R I888>  888R I888>   888R   ",
    '  X888  888X \'888>    888E   .u./"888&   u8888cJ888    8888  888R   .8888Lu= u8888cJ888  u8888cJ888    888R   ',
    ' "*88%""*88" \'888!`   888&  d888" Y888*"  "*888*P"    "*88*" 8888"  ^%888*    "*888*P"    "*888*P"    .888B . ',
    '   `~    "    `"`     R888" ` "Y   Y"       \'Y"         ""   \'Y"      \'Y"       \'Y"         \'Y"       ^*888%  ',
    '                       ""                                                                               "%    ',
]

SUBTITLE = "https://github.com/mixonek/mixontool"


# ---------------------------------------------------------------------------
#  BOOT ANIMATION  (reaper intro -> loader art)
# ---------------------------------------------------------------------------
REAPER_ART = [
    '                      ⣠⣤  ',
    '                    ⣠⠞⢿⣧  ',
    '          ⢀⣴⣶⣶⡀  ⢀⡴⠛⠁ ⠘⣿⡄ ',
    '         ⢀⣾⣿⣿⣿⣷⣤⡴⠋     ⢿⣇ ',
    '         ⠺⣿⣿⣿⣿⣿⣿⣿⡆     ⢸⣿ ',
    '          ⠈⢻⣿⣿⣿⣿⣿⣿     ⠈⣿⡀',
    '          ⣠⢏⣿⣿⣿⣿⣿⣿      ⣿⡇',
    '        ⢠⣾⣷⣾⣿⣿⣿⣿⣿⣿⡆     ⢿⡇',
    '       ⢀⡾⣿⣿⣿⣿⣿⣿⣿⣿⣿⠁     ⢸⡇',
    '      ⢠⡞⠁⢹⣿⣿⣿⣿⣿⣿⣿⣿⡆     ⢸ ',
    '     ⣠⠟  ⠈⣿⣿⣿⣿⣿⣿⣿⣿⣷     ⢸ ',
    '    ⣰⠏    ⢻⣿⣿⣿⣿⣿⣿⣿⣿       ',
    '   ⣴⠋     ⠈⣿⣿⣿⣿⣿⣿⣿⣿⡆      ',
    '  ⣼⠃       ⢻⣿⣿⣿⣿⣿⣿⣿⡇      ',
    '⢀⣼⠃        ⢸⣿⣿⣿⣿⣿⣿⣿⡇      ',
    '⡾⠁         ⢸⣿⣿⣿⣿⣿⣿⣿⣷      ',
    '           ⢸⣿⣿⣿⣿⣿⣿⣿⣿      ',
    '           ⣼⣿⣿⣿⣿⣿⣿⣿⣿⡄     ',
    '           ⣿⣿⣿⣿⣿⣿⣿⣿⣿⣷⡀    ',
    '          ⢀⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣧⡀   ',
    '          ⢸⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣦⣄ ',
    '          ⠸⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⡿⠿⠛⠃',
    '            ⠈⠉⠁           ',
]


def reaper_intro(duration: float = 3.0) -> None:
    """Opening screen: the reaper, white on black, centred, for `duration` seconds."""
    cols, rows = term_size()
    art = REAPER_ART
    w = max(len(l) for l in art)
    pad = max(0, (cols - w) // 2)
    base = max(1, (rows - len(art)) // 2 + 1)
    hide_cursor()
    sys.stdout.write("\033[2J")
    start = time.monotonic()
    reveal = 0.6                              # quick, smooth top-to-bottom reveal
    for i, line in enumerate(art):
        row = base + i
        if row > rows:                        # never draw past a small terminal
            break
        sys.stdout.write(f"\033[{row};{pad + 1}H{WHITE}{line.rstrip()}{RESET}")
        sys.stdout.flush()
        time.sleep(reveal / len(art))
    rest = duration - (time.monotonic() - start)
    if rest > 0:
        time.sleep(rest)
    sys.stdout.write("\033[2J\033[H")
    sys.stdout.flush()


def build_banner(duration: float = 2.0) -> None:
    """Draw the loader art column-by-column on a clean black screen (white)."""
    cols, rows = term_size()
    art = LOADER_ART
    w = max(len(r) for r in art)
    pad = max(0, (cols - w) // 2)
    base = max(2, (rows - len(art)) // 2)

    hide_cursor()
    sys.stdout.write("\033[2J")
    delay = duration / max(1, w)
    for c in range(w):
        out = []
        for ri, line in enumerate(art):
            if c < len(line) and line[c] != " ":
                out.append(f"\033[{base + ri};{pad + 1 + c}H{WHITE}{BOLD}{line[c]}{RESET}")
        if out:
            sys.stdout.write("".join(out))
            sys.stdout.flush()
        time.sleep(delay)
    # ensure a crisp solid-white final frame
    for ri, line in enumerate(art):
        sys.stdout.write(f"\033[{base + ri};{pad + 1}H{WHITE}{line}{RESET}")
    sys.stdout.flush()


def boot_animation() -> None:
    enable_fullscreen()
    clear_screen()
    reaper_intro(3.0)
    build_banner(2.0)
    refresh_installed()  # warm the cache silently so the menu animates smoothly
    time.sleep(0.8)      # brief clean hold on the clean banner
    show_cursor()
    write_diag_log(f"Session start | OS={os.name} | pkg_mgr={detect_pkg_manager()}")


# ---------------------------------------------------------------------------
#  TOOL DISCOVERY
# ---------------------------------------------------------------------------
def _common_bin_dirs() -> list[Path]:
    dirs: list[Path] = []
    if os.name == "nt":
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        for base in (pf, pf86):
            for sub in ("", "Nmap", "Wireshark", "Metasploit", "Burp Suite",
                        r"Git\usr\bin", r"Git\bin"):
                dirs.append(Path(base) / sub)
        la = os.environ.get("LOCALAPPDATA", "")
        if la:
            dirs.append(Path(la) / "Programs")
        dirs.append(Path.home() / "scoop" / "shims")
        dirs.append(Path(r"C:\ProgramData\chocolatey\bin"))
    else:
        dirs += [Path(p) for p in (
            "/usr/bin", "/usr/local/bin", "/bin", "/sbin", "/usr/sbin",
            "/usr/local/sbin", "/snap/bin", "/opt/metasploit-framework/bin")]
        dirs.append(Path.home() / ".local" / "bin")
        dirs.append(Path.home() / "go" / "bin")
        dirs.append(Path.home() / ".cargo" / "bin")
    return dirs


_DEEP_CACHE: dict[tuple, str | None] = {}


def _deep_find(names: list[str], budget: float = 2.0) -> str | None:
    """Last-resort: scan likely roots across the whole machine (time-bounded)."""
    key = tuple(names)
    if key in _DEEP_CACHE:
        return _DEEP_CACHE[key]
    ext = ".exe" if os.name == "nt" else ""
    wanted = {f"{n}{ext}" for n in names} | set(names)
    if os.name == "nt":
        roots = [Path(os.environ[v]) for v in ("ProgramFiles", "ProgramFiles(x86)",
                 "LOCALAPPDATA") if os.environ.get(v)] + [Path.home()]
    else:
        roots = [Path(r) for r in ("/usr", "/opt", "/snap", "/usr/local", str(Path.home()))]
    deadline = time.monotonic() + budget
    found = None
    for root in roots:
        if found or time.monotonic() > deadline:
            break
        stack = [(root, 0)]
        while stack and time.monotonic() < deadline:
            d, depth = stack.pop()
            try:
                with os.scandir(d) as it:
                    for e in it:
                        try:
                            if e.is_file() and e.name in wanted and os.access(e.path, os.X_OK):
                                found = e.path
                                break
                            if depth < 6 and e.is_dir(follow_symlinks=False):
                                stack.append((e.path, depth + 1))
                        except OSError:
                            continue
            except OSError:
                continue
            if found:
                break
    _DEEP_CACHE[key] = found
    return found


def deep_scan(names: list[str], budget: float = 6.0) -> dict[str, str]:
    """One filesystem walk that locates many binaries at once (time-bounded)."""
    ext = ".exe" if os.name == "nt" else ""
    targets = set(names) | {f"{n}{ext}" for n in names}
    if os.name == "nt":
        roots = [Path(os.environ[v]) for v in ("ProgramFiles", "ProgramFiles(x86)",
                 "LOCALAPPDATA") if os.environ.get(v)] + [Path.home()]
    else:
        roots = [Path(r) for r in ("/usr", "/opt", "/snap", "/usr/local", str(Path.home()))]
    found: dict[str, str] = {}
    deadline = time.monotonic() + budget
    for root in roots:
        if time.monotonic() > deadline or len(found) >= len(targets):
            break
        stack = [(root, 0)]
        while stack and time.monotonic() < deadline:
            d, depth = stack.pop()
            try:
                with os.scandir(d) as it:
                    for e in it:
                        try:
                            if e.is_file() and e.name in targets and e.name not in found \
                                    and os.access(e.path, os.X_OK):
                                found[e.name] = e.path
                            elif depth < 6 and e.is_dir(follow_symlinks=False):
                                stack.append((e.path, depth + 1))
                        except OSError:
                            continue
            except OSError:
                continue
    return found


def find_binary(candidates: list[str], deep: bool = False) -> str | None:
    ext = ".exe" if os.name == "nt" else ""
    # 1) PATH
    for name in candidates:
        found = shutil.which(name)
        if found:
            return found
    # 2) common install locations
    for d in _common_bin_dirs():
        for name in candidates:
            cand = d / f"{name}{ext}"
            try:
                if cand.is_file() and os.access(cand, os.X_OK):
                    return str(cand)
            except OSError:
                continue
    # 3) full-machine scan (only when explicitly requested)
    if deep:
        return _deep_find(candidates)
    return None


def _python_installer_cmd(pipx_pkg, pip_pkg) -> str:
    pkg = pipx_pkg or pip_pkg
    if not pkg:
        return ""
    if pipx_pkg:
        return (
            f"(pipx install --force {pipx_pkg} "
            f"|| pip install --upgrade --break-system-packages {pkg} "
            f"|| pip install --upgrade {pkg})"
        )
    return f"(pip install --upgrade --break-system-packages {pkg} || pip install --upgrade {pkg})"


def install_hint(item: dict) -> str:
    mgr = detect_pkg_manager()
    pkg_map = item.get("pkg", {})
    if mgr in pkg_map:
        return pkg_map[mgr]
    py_cmd = _python_installer_cmd(item.get("pipx"), item.get("pip"))
    if py_cmd:
        return py_cmd
    return pkg_map.get("default", f"Install latest '{item['bins'][0]}' via system package manager")


# ---------------------------------------------------------------------------
#  TOOL REGISTRY  -  OSINT/Recon | Web/Password | Exploit/System
# ---------------------------------------------------------------------------
TOOLS_27 = {
    # OSINT & RECON (01-09)
    "01": {"name": "theharvester", "label": "theHarvester", "bins": ["theHarvester", "theharvester"],
           "ver_args": ["--version"], "desc": "Passive OSINT: emails, subdomains, hosts.",
           "example": "-d example.com -b crtsh", "pipx": "theHarvester", "pip": "theHarvester",
           "pkg": {"apt": "sudo apt install -y theharvester",
                   "pacman": "sudo pacman -S --needed --noconfirm theharvester"}},
    "02": {"name": "amass", "label": "Amass", "bins": ["amass"], "ver_args": ["version"],
           "desc": "Attack surface mapping, subdomain enum.", "example": "enum -passive -d example.com",
           "pkg": {"apt": "sudo apt install -y amass",
                   "pacman": "sudo pacman -S --needed --noconfirm amass",
                   "default": "Install latest amass via package manager or official release"}},
    "03": {"name": "recon-ng", "label": "Recon-ng", "bins": ["recon-ng"], "ver_args": ["--version"],
           "desc": "Modular reconnaissance framework.", "example": "",
           "pkg": {"apt": "sudo apt install -y recon-ng",
                   "pacman": "sudo pacman -S --needed --noconfirm recon-ng",
                   "default": "Install latest recon-ng via OS package manager"}},
    "04": {"name": "sherlock", "label": "Sherlock OSINT", "bins": ["sherlock"], "ver_args": ["--version"],
           "desc": "Find social accounts by username.", "example": "--version",
           "pipx": "sherlock-project", "pip": "sherlock-project",
           "pkg": {"apt": "sudo apt install -y sherlock",
                   "pacman": "sudo pacman -S --needed --noconfirm sherlock"}},
    "05": {"name": "nmap", "label": "Nmap", "bins": ["nmap"], "ver_args": ["--version"],
           "desc": "Network discovery and service scan.", "example": "-sV -T4 scanme.nmap.org",
           "pkg": {"apt": "sudo apt install -y nmap",
                   "dnf": "sudo dnf install -y nmap", "pacman": "sudo pacman -S --needed --noconfirm nmap",
                   "default": "Install latest nmap via OS package manager"}},
    "06": {"name": "masscan", "label": "Masscan", "bins": ["masscan"], "ver_args": ["--version"], "root": True,
           "desc": "Fast TCP port and IP range scanner.", "example": "--version",
           "pkg": {"apt": "sudo apt install -y masscan",
                   "dnf": "sudo dnf install -y masscan", "pacman": "sudo pacman -S --needed --noconfirm masscan",
                   "default": "Install latest masscan via OS package manager"}},
    "07": {"name": "enum4linux", "label": "Enum4linux", "bins": ["enum4linux", "enum4linux-ng"],
           "ver_args": ["-h"], "desc": "SMB / Samba enumeration.", "example": "-h",
           "pkg": {"apt": "sudo apt install -y enum4linux",
                   "pacman": "sudo pacman -S --needed --noconfirm enum4linux",
                   "default": "Install latest enum4linux via OS package manager"}},
    "08": {"name": "wireshark", "label": "Wireshark / Tshark", "bins": ["tshark", "wireshark"],
           "ver_args": ["--version"], "desc": "Packet capture / protocol analyzer.", "example": "-D",
           "pkg": {"apt": "sudo apt install -y tshark wireshark",
                   "dnf": "sudo dnf install -y wireshark-cli wireshark",
                   "pacman": "sudo pacman -S --needed --noconfirm wireshark-cli wireshark-qt",
                   "default": "Install latest wireshark/tshark via OS package manager"}},
    "09": {"name": "tcpdump", "label": "tcpdump", "bins": ["tcpdump"], "ver_args": ["--version"],
           "desc": "CLI packet sniffer / traffic filter.", "example": "-D",
           "pkg": {"apt": "sudo apt install -y tcpdump",
                   "dnf": "sudo dnf install -y tcpdump", "pacman": "sudo pacman -S --needed --noconfirm tcpdump",
                   "default": "Install latest tcpdump via OS package manager"}},
    # WEB & PASSWORD (10-18)
    "10": {"name": "sqlmap", "label": "SQLmap", "bins": ["sqlmap"], "ver_args": ["--version"],
           "desc": "SQL injection detection and testing.", "example": "--version",
           "pipx": "sqlmap", "pip": "sqlmap",
           "pkg": {"apt": "sudo apt install -y sqlmap",
                   "dnf": "sudo dnf install -y sqlmap", "pacman": "sudo pacman -S --needed --noconfirm sqlmap"}},
    "11": {"name": "nikto", "label": "Nikto", "bins": ["nikto"], "ver_args": ["-Version"],
           "desc": "Web server configuration scanner.", "example": "-h http://example.com",
           "pkg": {"apt": "sudo apt install -y nikto",
                   "pacman": "sudo pacman -S --needed --noconfirm nikto",
                   "default": "Install latest nikto via OS package manager"}},
    "12": {"name": "gobuster", "label": "Gobuster", "bins": ["gobuster"], "ver_args": ["version"],
           "desc": "Directory / DNS brute-forcer.",
           "example": "dir -u http://example.com -w /usr/share/wordlists/dirb/common.txt",
           "pkg": {"apt": "sudo apt install -y gobuster",
                   "pacman": "sudo pacman -S --needed --noconfirm gobuster",
                   "default": "Install latest gobuster via OS package manager"}},
    "13": {"name": "burpsuite", "label": "Burp Suite", "bins": ["burpsuite"], "ver_args": None,
           "desc": "Web app security testing proxy.", "example": "",
           "pkg": {"apt": "sudo apt install -y burpsuite",
                   "pacman": "sudo pacman -S --needed --noconfirm burpsuite",
                   "default": "Install latest Burp Suite from official vendor package"}},
    "14": {"name": "hydra", "label": "THC Hydra", "bins": ["hydra"], "ver_args": ["-h"],
           "desc": "Network login testing (SSH/FTP/HTTP).", "example": "-h",
           "pkg": {"apt": "sudo apt install -y hydra",
                   "dnf": "sudo dnf install -y hydra", "pacman": "sudo pacman -S --needed --noconfirm hydra",
                   "default": "Install latest hydra via OS package manager"}},
    "15": {"name": "johntheripper", "label": "John the Ripper", "bins": ["john"],
           "ver_args": ["--list=build-info"], "desc": "Password auditing / hash cracker.",
           "example": "--test",
           "pkg": {"apt": "sudo apt install -y john",
                   "dnf": "sudo dnf install -y john", "pacman": "sudo pacman -S --needed --noconfirm john",
                   "default": "Install latest john via OS package manager"}},
    "16": {"name": "hashcat", "label": "Hashcat", "bins": ["hashcat"], "ver_args": ["--version"],
           "desc": "Password hash recovery / auditing.", "example": "--benchmark",
           "pkg": {"apt": "sudo apt install -y hashcat",
                   "dnf": "sudo dnf install -y hashcat", "pacman": "sudo pacman -S --needed --noconfirm hashcat",
                   "default": "Install latest hashcat via OS package manager"}},
    "17": {"name": "aircrack-ng", "label": "Aircrack-ng", "bins": ["aircrack-ng"], "ver_args": ["--help"],
           "desc": "802.11 wireless auditing suite.", "example": "--help",
           "pkg": {"apt": "sudo apt install -y aircrack-ng",
                   "dnf": "sudo dnf install -y aircrack-ng", "pacman": "sudo pacman -S --needed --noconfirm aircrack-ng",
                   "default": "Install latest aircrack-ng via OS package manager"}},
    "18": {"name": "crackmapexec", "label": "NetExec / CME", "bins": ["nxc", "crackmapexec"],
           "ver_args": ["--version"], "desc": "SMB / LDAP / WinRM auditing.", "example": "--help",
           "pipx": "netexec", "pip": "netexec",
           "pkg": {"apt": "sudo apt install -y netexec",
                   "pacman": "sudo pacman -S --needed --noconfirm netexec"}},
    # EXPLOIT & SYSTEM (19-27)
    "19": {"name": "metasploit", "label": "Metasploit", "bins": ["msfconsole"], "ver_args": None,
           "desc": "Exploitation / auxiliary framework.", "example": "-q",
           "pkg": {"apt": "sudo apt install -y metasploit-framework",
                   "pacman": "sudo pacman -S --needed --noconfirm metasploit",
                   "default": "Install latest metasploit-framework via official packages"}},
    "20": {"name": "setoolkit", "label": "SE Toolkit", "bins": ["setoolkit"], "ver_args": None, "root": True,
           "desc": "Social engineering testing framework.", "example": "",
           "pkg": {"apt": "sudo apt install -y set",
                   "default": "Install latest setoolkit via distribution package"}},
    "21": {"name": "thefatrat", "label": "TheFatRat", "bins": ["fatrat", "thefatrat"], "ver_args": None, "root": True,
           "desc": "Payload generation (authorized lab).", "example": "",
           "pkg": {"default": "Install latest from trusted upstream repo in isolated lab"}},
    "22": {"name": "radare2", "label": "Radare2", "bins": ["r2", "radare2"], "ver_args": ["-v"],
           "desc": "Reverse engineering / binary analysis.", "example": "-v",
           "pkg": {"apt": "sudo apt install -y radare2",
                   "dnf": "sudo dnf install -y radare2", "pacman": "sudo pacman -S --needed --noconfirm radare2",
                   "default": "Install latest radare2 via OS package manager"}},
    "23": {"name": "binwalk", "label": "Binwalk", "bins": ["binwalk"], "ver_args": ["-h"],
           "desc": "Firmware analysis / extraction.", "example": "-h",
           "pkg": {"apt": "sudo apt install -y binwalk",
                   "dnf": "sudo dnf install -y binwalk", "pacman": "sudo pacman -S --needed --noconfirm binwalk",
                   "default": "Install latest binwalk via OS package manager"}},
    "24": {"name": "journalctl", "label": "journalctl", "bins": ["journalctl"], "ver_args": ["--version"],
           "desc": "Systemd journal log viewer.", "example": "-n 20 --no-pager",
           "pkg": {"apt": "sudo apt install -y systemd",
                   "dnf": "sudo dnf install -y systemd", "pacman": "sudo pacman -S --needed --noconfirm systemd",
                   "default": "Available on systemd-based Linux"}},
    "25": {"name": "systemctl", "label": "systemctl", "bins": ["systemctl"], "ver_args": ["--version"],
           "desc": "Systemd service / unit manager.", "example": "--failed",
           "pkg": {"apt": "sudo apt install -y systemd",
                   "dnf": "sudo dnf install -y systemd", "pacman": "sudo pacman -S --needed --noconfirm systemd",
                   "default": "Available on systemd-based Linux"}},
    "26": {"name": "ss", "label": "ss", "bins": ["ss"], "ver_args": ["-V"],
           "desc": "Socket statistics / listening ports.", "example": "-tulnp",
           "pkg": {"apt": "sudo apt install -y iproute2",
                   "dnf": "sudo dnf install -y iproute", "pacman": "sudo pacman -S --needed --noconfirm iproute2",
                   "default": "Install latest iproute2"}},
    "27": {"name": "ip", "label": "ip", "bins": ["ip"], "ver_args": ["-V"],
           "desc": "Interfaces, addresses, routing.", "example": "addr show",
           "pkg": {"apt": "sudo apt install -y iproute2",
                   "dnf": "sudo dnf install -y iproute", "pacman": "sudo pacman -S --needed --noconfirm iproute2",
                   "default": "Install latest iproute2"}},
}

COL_1_KEYS = ["01", "02", "03", "04", "05", "06", "07", "08", "09"]
COL_2_KEYS = ["10", "11", "12", "13", "14", "15", "16", "17", "18"]
COL_3_KEYS = ["19", "20", "21", "22", "23", "24", "25", "26", "27"]
CAT_TITLES = ["OSINT & Recon", "Web & Password", "Exploit & System"]


# Cache of installed tool codes so the animated menu never hits the disk
# on every frame (that was the cause of the ~2fps lag).
INSTALLED_CACHE: set[str] = set()


def refresh_installed() -> set[str]:
    global INSTALLED_CACHE
    INSTALLED_CACHE = {c for c, item in TOOLS_27.items() if find_binary(item["bins"])}
    return INSTALLED_CACHE


def is_installed(code: str) -> bool:
    return code in INSTALLED_CACHE


def _extract_version_line(output: str) -> str:
    for line in output.splitlines():
        c = line.strip()
        if c:
            return c[:46]
    return "OK"


def probe_tool(code: str, item: dict, deep: bool = False) -> dict:
    path = find_binary(item["bins"], deep=deep)
    hint = install_hint(item)
    base = {"code": code, "name": item["name"], "label": item["label"], "hint": hint, "path": path}
    if not path:
        return {**base, "installed": False, "working": False, "version": "not installed"}
    ver_args = item.get("ver_args", ["--version"])
    if ver_args is None:                      # GUI / interactive / slow tool: don't launch it
        return {**base, "installed": True, "working": True, "version": "installed"}
    try:
        proc = subprocess.run([path] + ver_args, capture_output=True, text=True, timeout=4,
                              check=False, stdin=subprocess.DEVNULL)
        combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
        working = bool(combined.strip())
        return {**base, "installed": True, "working": working,
                "version": _extract_version_line(combined) if working else f"err(exit={proc.returncode})"}
    except subprocess.TimeoutExpired:
        return {**base, "installed": True, "working": True, "version": "present (timeout on check)"}
    except OSError as exc:
        return {**base, "installed": True, "working": False, "version": f"os_error: {exc}"}


def get_installed_stats() -> tuple[int, list[tuple[str, dict, str]]]:
    refresh_installed()
    installed = 0
    missing: list[tuple[str, dict, str]] = []
    for code in sorted(TOOLS_27):
        item = TOOLS_27[code]
        if code in INSTALLED_CACHE:
            installed += 1
        else:
            missing.append((code, item, install_hint(item)))
    return installed, missing


# ---------------------------------------------------------------------------
#  NON-BLOCKING KEY READER  (for the animated menu)
# ---------------------------------------------------------------------------
class KeyReader:
    """Raw, lossless single-key reader (POSIX: os.read on the tty; Windows: msvcrt).

    POSIX reads go straight to the file descriptor (never through sys.stdin's
    internal buffer), and every byte read is queued, so fast typing or a key
    arriving together with Enter can never get stuck or lost.
    """

    def __init__(self):
        self.enabled = False
        self.fd = None
        self.old = None
        self.pending: list[str] = []
        self.decoder = None

    def start(self) -> bool:
        if not sys.stdin.isatty():
            return False
        if os.name == "nt":
            self.enabled = True
            return True
        try:
            import codecs, termios, tty
            self.fd = sys.stdin.fileno()
            self.old = termios.tcgetattr(self.fd)
            tty.setcbreak(self.fd)
            self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
            self.enabled = True
            return True
        except Exception:
            return False

    def stop(self) -> None:
        if self.enabled and os.name != "nt" and self.old is not None:
            try:
                import termios
                termios.tcsetattr(self.fd, termios.TCSADRAIN, self.old)
            except Exception:
                pass
        self.pending.clear()
        self.enabled = False

    def flush(self) -> None:
        """Drop stale keys typed before this screen appeared."""
        self.pending.clear()
        if os.name == "nt":
            import msvcrt
            while msvcrt.kbhit():
                msvcrt.getwch()
        elif self.fd is not None:
            try:
                import termios
                termios.tcflush(self.fd, termios.TCIFLUSH)
            except Exception:
                pass

    def get(self, timeout: float):
        if self.pending:
            return self.pending.pop(0)
        if os.name == "nt":
            import msvcrt
            end = time.monotonic() + timeout
            while True:
                if msvcrt.kbhit():
                    return msvcrt.getwch()
                if time.monotonic() >= end:
                    return None
                time.sleep(0.005)
        import select
        try:
            r, _, _ = select.select([self.fd], [], [], max(0.0, timeout))
        except (OSError, ValueError):
            return None
        if not r:
            return None
        try:
            data = os.read(self.fd, 1024)
        except OSError:
            return None
        if not data:
            return None
        self.pending.extend(self.decoder.decode(data))
        return self.pending.pop(0) if self.pending else None

    def skip_escape(self) -> None:
        """Consume the rest of an ANSI escape sequence (arrow keys, F-keys...)
        without eating any real key that was typed after it."""
        k = self.get(0.02)
        if k in ("[", "O"):
            for _ in range(16):
                k = self.get(0.02)
                if k is None or "@" <= k <= "~":
                    break


# ---------------------------------------------------------------------------
#  MAIN MENU RENDER  (white ASCII + text, flowing-rainbow borders)
# ---------------------------------------------------------------------------
MARGIN = 2
COLW = 28
INNER = COLW * 3  # 84


def _pad_cell(segments: list[tuple[str, str]], width: int = COLW) -> str:
    vis = sum(len(t) for t, _ in segments)
    body = "".join(f"{c}{t}{RESET}" for t, c in segments)
    return body + " " * max(0, width - vis)


def _slot(code: str) -> list[tuple[str, str]]:
    tool = TOOLS_27[code]
    installed = code in INSTALLED_CACHE
    name_col = WHITE                       # names always white
    code_col = WHITE                       # [12] numbers + brackets white
    dot = ("•", GREEN) if installed else ("•", RED)
    return [(" ", WHITE), (f"[{int(code)}]".ljust(5), code_col), (f"{tool['name']:<15}", name_col), dot]


def build_menu(phase: float, buffer: str, with_prompt: bool, msg: str = "") -> str:
    cols, _ = term_size()
    installed = len(INSTALLED_CACHE)  # cached -> no disk access per frame

    frame_w = INNER + 2
    art_w = max(len(l) for l in MENU_ART)
    block_w = max(art_w, frame_w)
    outer = max(0, (cols - block_w) // 2)
    bl = outer + (block_w - frame_w) // 2  # box left column (0-based)
    left_col = bl
    right_col = bl + 1 + INNER
    indent = " " * bl

    def bar(col):  # single rainbow vertical bar at absolute column
        return rainbow_char(col, "│", phase)

    lines: list[str] = []

    # original big banner, white, centered over the whole block
    for row in MENU_ART:
        pad = max(0, (block_w - len(row)) // 2)
        lines.append(" " * (outer + pad) + WHITE + row + RESET)
    sub_pad = max(0, (block_w - len(SUBTITLE)) // 2)
    lines.append(" " * (outer + sub_pad) + WHITE + SUBTITLE + RESET)
    lines.append("")

    # top border
    lines.append(indent + rainbow_run("┌" + "─" * INNER + "┐", left_col, phase))

    # controls row
    ctrl = [("  ", WHITE),
            ("[I]", WHITE), (" Info   ", WHITE),
            ("[D]", WHITE), (" Diag   ", WHITE),
            ("[Q]", WHITE), (" Exit", WHITE)]
    right = f"Tools {installed}/27 "
    cvis = sum(len(t) for t, _ in ctrl) + len(right)
    body = "".join(f"{c}{t}{RESET}" for t, c in ctrl) + " " * max(0, INNER - cvis) + f"{BLUE_SOFT}{right}{RESET}"
    lines.append(indent + bar(left_col) + body + bar(right_col))

    # spacer
    lines.append(indent + bar(left_col) + " " * INNER + bar(right_col))

    # category titles row (white)
    titles = ""
    for t in CAT_TITLES:
        titles += f"{WHITE}{BOLD}  {t}{RESET}" + " " * max(0, COLW - len(t) - 2)
    lines.append(indent + bar(left_col) + titles + bar(right_col))

    # rainbow underline row (flows under the three columns)
    und = ""
    for i in range(3):
        und += "  " + "─" * (COLW - 3) + " "
    und = rainbow_run(und[:INNER], left_col + 1, phase + 0.3)
    lines.append(indent + bar(left_col) + und + bar(right_col))

    # tool rows
    for r in range(9):
        row_body = _pad_cell(_slot(COL_1_KEYS[r])) + _pad_cell(_slot(COL_2_KEYS[r])) + _pad_cell(_slot(COL_3_KEYS[r]))
        lines.append(indent + bar(left_col) + row_body + bar(right_col))

    # bottom border
    lines.append(indent + rainbow_run("└" + "─" * INNER + "┘", left_col, phase))

    if with_prompt:
        cursor = "▏"
        lines.append("")
        lines.append(indent + f"{rainbow_char(left_col, '$', phase)} {WHITE}{buffer}{RESET}{BLUE}{cursor}{RESET}")
        hint = f"{RED}{msg}{RESET}" if msg else f"{GRAY}type 1-27, I, D or Q and press Enter{RESET}"
        lines.append(indent + "  " + hint)

    # assemble with per-line clear-to-EOL; clear-below at end
    out = "\033[H" + "\n".join(ln + "\033[K" for ln in lines) + "\033[0J"
    return out


def _normalize_cmd(text: str) -> str | None:
    """'p' / 'P' / ' 5 ' / '05' -> canonical command, or None if invalid."""
    t = text.strip().lower()
    if t in ("i", "d", "q"):
        return t
    if t.isascii() and t.isdigit() and 1 <= int(t) <= len(TOOLS_27):
        return f"{int(t):02d}"
    return None


def main_menu() -> str:
    """Returns a validated command: 'i', 'd', 'p', 'q' or a tool code '01'..'27'.

    Nothing runs until Enter is pressed, so a stray key never triggers an action.
    """
    reader = KeyReader()
    if not reader.start():
        clear_screen()
        sys.stdout.write(build_menu(0.0, "", with_prompt=False))
        sys.stdout.write("\n\n")
        sys.stdout.flush()
        while True:
            try:
                raw = input("  $ ")
            except EOFError:
                return "q"
            cmd = _normalize_cmd(raw)
            if cmd:
                return cmd
            print(f"  {RED}Unknown option - type 1-27, I, D or Q.{RESET}")

    reader.flush()
    buffer, msg = "", ""
    phase = 0.0
    hide_cursor()
    sys.stdout.write("\033[2J")
    try:
        while True:
            sys.stdout.write(build_menu(phase, buffer, True, msg))
            sys.stdout.flush()
            phase = (phase + 0.015) % 1.0
            key = reader.get(0.03)
            while key is not None:               # handle every queued key this frame
                if key in ("\r", "\n"):
                    if buffer:
                        cmd = _normalize_cmd(buffer)
                        if cmd:
                            return cmd
                        msg = f"'{buffer}' is not an option - type 1-27, I, D or Q"
                        buffer = ""
                elif key in ("\x7f", "\b"):
                    buffer, msg = buffer[:-1], ""
                elif key == "\x03":
                    raise KeyboardInterrupt
                elif key == "\x1b":                # ANSI escape sequence (arrows etc.)
                    reader.skip_escape()
                elif key in ("\x00", "\xe0"):     # Windows special-key prefix
                    reader.get(0.01)
                elif len(buffer) < 3 and (key in "0123456789" or key.lower() in ("i", "d", "q")):
                    buffer, msg = buffer + key.lower(), ""
                key = reader.get(0)
    finally:
        reader.stop()
        show_cursor()


# ---------------------------------------------------------------------------
#  INSTALL / DIAGNOSTICS / INFO
# ---------------------------------------------------------------------------
def hr(width: int, phase: float = 0.0) -> str:
    return "  " + rainbow_run("─" * width, 2, phase)


def _run_install_single(code, item, cmd, mgr) -> bool:
    print(f"\n  {BLUE}Installing latest {item['label']}...{RESET}")
    print(f"  {GRAY}CMD: {cmd}{RESET}")
    if cmd.startswith(("Install ", "Available on")):
        print(f"  {YELLOW}[!] Manual install for '{mgr}': {cmd}{RESET}")
        write_diag_log(f"Install [{code}] {item['name']} skipped (manual)")
        return False
    try:
        proc = subprocess.run(cmd, shell=True, check=False)
        info = probe_tool(code, item)
        if info["installed"] and info["working"]:
            print(f"  {GREEN}[+] {item['name']} ready ({info['version']}).{RESET}")
            write_diag_log(f"Install [{code}] {item['name']} SUCCESS")
            return True
        if info["installed"]:
            print(f"  {YELLOW}[~] {item['name']} installed (exit={proc.returncode}).{RESET}")
            return True
        print(f"  {RED}[-] {item['name']} install failed (exit={proc.returncode}).{RESET}")
        write_diag_log(f"Install [{code}] {item['name']} FAILED exit={proc.returncode}")
        return False
    except KeyboardInterrupt:
        print(f"\n  {RED}[!] Installation aborted.{RESET}")
        return False
    except OSError as exc:
        print(f"  {RED}[-] OS error installing {item['name']}: {exc}{RESET}")
        return False


def install_selected_tools(targets) -> None:
    mgr = detect_pkg_manager()
    if not targets:
        print(f"\n  {GREEN}[+] Nothing to install.{RESET}")
        time.sleep(0.7)
        return
    print()
    if mgr == "apt":
        print(f"  {BLUE}[*] Refreshing APT index...{RESET}")
        subprocess.run("sudo apt update", shell=True, check=False)
    ok = fail = 0
    for idx, (code, item, cmd) in enumerate(targets, 1):
        print(f"\n  {BLUE}[{idx}/{len(targets)}]{RESET}", end="")
        if _run_install_single(code, item, cmd, mgr):
            ok += 1
        else:
            fail += 1
    refresh_installed()  # keep the menu's installed-count accurate
    print(hr(78))
    print(f"  {GREEN}Succeeded:{RESET} {WHITE}{ok}{RESET}   {RED}Failed/Manual:{RESET} {WHITE}{fail}{RESET}")
    print(hr(78))
    input(f"  {BLUE}Press ENTER to continue...{RESET}")


def run_diagnostics_report() -> None:
    while True:
        clear_screen()
        print()
        print(f"  {WHITE}{BOLD}ENVIRONMENT & TOOL DIAGNOSTICS{RESET}")
        print(hr(88))
        print(f"  {WHITE}Platform:{RESET} {BLUE}{sys.platform} ({os.name}){RESET}   "
              f"{WHITE}Log:{RESET} {GRAY}{LOG_FILE.name}{RESET}")
        print(hr(88))
        print(f"  {GRAY}Scanning the whole system for every tool...{RESET}")
        # fast pass first (PATH + common dirs), then ONE deep scan for whatever is missing
        quick = {code: probe_tool(code, TOOLS_27[code]) for code in sorted(TOOLS_27)}
        missing_bins: list[str] = []
        for code, inf in quick.items():
            if not inf["path"]:
                missing_bins += TOOLS_27[code]["bins"]
        deep_hits = deep_scan(missing_bins) if missing_bins else {}
        ext = ".exe" if os.name == "nt" else ""
        results, actionable = [], []
        for code in sorted(TOOLS_27):
            info = quick[code]
            if not info["path"]:  # try to fill from the one-pass deep scan
                for b in TOOLS_27[code]["bins"]:
                    hit = deep_hits.get(b) or deep_hits.get(f"{b}{ext}")
                    if hit:
                        ver_args = TOOLS_27[code].get("ver_args", ["--version"])
                        try:
                            proc = subprocess.run([hit] + ver_args, capture_output=True,
                                                  text=True, timeout=4, check=False)
                            comb = (proc.stdout or "") + "\n" + (proc.stderr or "")
                            working = bool(comb.strip()) and proc.returncode in (0, 1, 2)
                            ver = _extract_version_line(comb) if working else f"err(exit={proc.returncode})"
                        except Exception:
                            working, ver = True, "present"
                        info = {**info, "path": hit, "installed": True,
                                "working": working, "version": ver}
                        break
            results.append(info)
            if info["installed"] and info["working"]:
                badge, vcol = f"{GREEN}OK     {RESET}", WHITE
            elif info["installed"]:
                badge, vcol = f"{YELLOW}WARN   {RESET}", YELLOW
                actionable.append((code, TOOLS_27[code], info["hint"]))
            else:
                badge, vcol = f"{RED}MISSING{RESET}", GRAY
                actionable.append((code, TOOLS_27[code], info["hint"]))
            print(f"  {WHITE}{'[' + str(int(code)) + ']':<5}{RESET}{WHITE}{info['name']:<15}{RESET} {badge}  {vcol}{info['version']:<46}{RESET}")
        okc = sum(1 for r in results if r["installed"] and r["working"])
        miss = sum(1 for r in results if not r["installed"])
        warn = sum(1 for r in results if r["installed"] and not r["working"])
        write_diag_log(f"Diagnostics ok={okc}/{len(TOOLS_27)} missing={miss} warn={warn}")
        print(hr(88))
        print(f"  {GREEN}Working:{RESET} {WHITE}{okc}/{len(TOOLS_27)}{RESET}   "
              f"{RED}Missing:{RESET} {WHITE}{miss}{RESET}   {YELLOW}Warn:{RESET} {WHITE}{warn}{RESET}")
        print(hr(88))
        if not actionable:
            print(f"  {GREEN}[+] Everything installed and working!{RESET}")
            input(f"\n  {BLUE}Press ENTER to return...{RESET}")
            return
        print(f"  {WHITE}Actions:{RESET} {GREEN}all{RESET}=install/fix all  |  "
              f"{BLUE}1-27{RESET}=one tool  |  {BLUE}ENTER{RESET}=return")
        choice = input(f"  {BLUE}Select: {RESET}").strip().lower()
        if choice == "":
            return
        if choice == "all":
            _on_normal_terminal(install_selected_tools, actionable)
        else:
            norm = choice.zfill(2) if choice.isdigit() else choice
            if norm in TOOLS_27:
                _on_normal_terminal(install_selected_tools, [(norm, TOOLS_27[norm], install_hint(TOOLS_27[norm]))])
            else:
                print(f"\n  {RED}[!] Invalid selection.{RESET}")
                time.sleep(0.6)


def install_all_tools() -> None:
    clear_screen()
    installed, missing = get_installed_stats()
    print()
    print(f"  {WHITE}{BOLD}MIXONTOOL BULK INSTALLER (ALL 27 TOOLS){RESET}")
    print(hr(78))
    print(f"  {WHITE}Installed:{RESET} {BLUE}{installed}/{len(TOOLS_27)}{RESET}    "
          f"{WHITE}Missing:{RESET} {YELLOW}{len(missing)}{RESET}")
    print(hr(78))
    if not missing:
        print(f"\n  {GREEN}[+] All 27 tools already installed!{RESET}\n")
        input(f"  {BLUE}Press ENTER to return...{RESET}")
        return
    for code, item, cmd in missing:
        print(f"   {BLUE}|-{RESET} {WHITE}{'[' + str(int(code)) + ']':<5}{RESET}{WHITE}{item['name']:<14}{RESET} {GRAY}({cmd[:46]}){RESET}")
    print()
    if input(f"  {YELLOW}[?] Install all {len(missing)} missing tools? [y/N]: {RESET}").strip().lower() not in {"y", "yes"}:
        print(f"\n  {BLUE_DIM}[!] Cancelled.{RESET}")
        time.sleep(0.6)
        return
    install_selected_tools(missing)


def animated_screen(render_fn, valid_keys=None) -> str:
    """Show a single-choice screen whose rainbow keeps flowing.

    render_fn(phase) -> full frame string (home-anchored, clears to end).
    Returns the pressed key (lowercased), or "" for Enter. Falls back to a
    static frame + input() when stdin is not a TTY.
    """
    reader = KeyReader()
    if not reader.start():
        sys.stdout.write(render_fn(0.0))
        sys.stdout.flush()
        try:
            return input("  > ").strip().lower()
        except EOFError:
            return ""
    reader.flush()
    phase = 0.0
    hide_cursor()
    sys.stdout.write("\033[2J")
    try:
        while True:
            sys.stdout.write(render_fn(phase))
            sys.stdout.flush()
            phase = (phase + 0.015) % 1.0
            k = reader.get(0.04)
            if k is None:
                continue
            if k in ("\r", "\n"):
                return ""
            if k == "\x03":
                raise KeyboardInterrupt
            if k == "\x1b":
                reader.skip_escape()
                continue
            if k.isprintable():
                kk = k.lower()
                if valid_keys is None or kk in valid_keys:
                    return kk
    finally:
        reader.stop()
        show_cursor()


def _panel_lines(title: str, rows: list[str], footer: list[str], phase: float, width: int = 66) -> list[str]:
    """Rainbow-bordered panel as a list of lines (white text, flowing border)."""
    lb = rainbow_char(2, "│", phase)
    rb = rainbow_char(3 + width, "│", phase)

    def row_line(content: str) -> str:
        return f"  {lb} {content}" + " " * max(0, width - 1 - vis_len(content)) + rb

    out = ["  " + rainbow_run("┌" + "─" * width + "┐", 2, phase),
           row_line(f"{WHITE}{BOLD}{title}{RESET}"),
           "  " + rainbow_run("├" + "─" * width + "┤", 2, phase)]
    out += [row_line(r) for r in rows]
    out.append("  " + rainbow_run("├" + "─" * width + "┤", 2, phase))
    out += [row_line(r) for r in footer]
    out.append("  " + rainbow_run("└" + "─" * width + "┘", 2, phase))
    return out


def _frame(lines: list[str]) -> str:
    return "\033[H" + "\n".join(ln + "\033[K" for ln in lines) + "\033[0J"


def show_info_screen() -> None:
    installed, missing = get_installed_stats()
    rows = [
        f"{WHITE}Creator:{RESET}      {BLUE}mixon{RESET}",
        f"{WHITE}Created with:{RESET} {BLUE}Python{RESET}",
        f"{WHITE}Status:{RESET}       {BLUE}{installed}/{len(TOOLS_27)}{RESET} {WHITE}installed ({len(missing)} missing){RESET}",
        f"{GRAY}For authorized security testing / educational use only.{RESET}",
    ]
    footer = [f"{WHITE}[A] Install all tools     [ENTER] Return{RESET}"]

    def render(phase):
        return _frame([""] + _panel_lines("MIXONTOOL  -  INFO & CREATOR", rows, footer, phase))

    if animated_screen(render, valid_keys={"a"}) == "a":
        _on_normal_terminal(install_all_tools)


# ---------------------------------------------------------------------------
#  TOOL LAUNCHER
# ---------------------------------------------------------------------------
def _read_choice(valid_keys: set) -> str:
    """Blocking single-key read for a static screen. '' == Enter."""
    reader = KeyReader()
    if not reader.start():
        try:
            return input("  > ").strip().lower()[:1]
        except EOFError:
            return ""
    reader.flush()
    try:
        while True:
            k = reader.get(0.2)
            if k is None:
                continue
            if k in ("\r", "\n"):
                return ""
            if k == "\x03":
                raise KeyboardInterrupt
            if k == "\x1b":
                reader.skip_escape()
                continue
            if k.isprintable() and k.lower() in valid_keys:
                return k.lower()
    finally:
        reader.stop()


CLEAN_PAGE = "\033[H\033[2J\033[3J"   # cursor home + clear screen + clear scrollback


def _on_normal_terminal(fn, *a, **k):
    """Run fn on the real terminal on a completely clean page.

    Before: leave the UI screen and wipe the terminal (incl. scrollback), so no
    old commands or text are visible. After: wipe again, so tool output never
    lingers behind the menu or after MIXONTOOL exits.
    """
    saved = None
    if os.name != "nt" and sys.stdin.isatty():
        try:
            import termios
            saved = termios.tcgetattr(sys.stdin.fileno())
        except Exception:
            saved = None
    leave_alt_screen()
    show_cursor()
    sys.stdout.write(CLEAN_PAGE)
    sys.stdout.flush()
    try:
        return fn(*a, **k)
    finally:
        if saved is not None:              # undo anything a tool changed (echo, raw mode...)
            try:
                import termios
                termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, saved)
            except Exception:
                pass
        sys.stdout.write(RESET + "\033[r\033[?25h" + CLEAN_PAGE)
        sys.stdout.flush()
        enter_alt_screen()
        hide_cursor()


def _run_installed_tool(code: str, item: dict, path: str) -> None:
    line = hr(70)
    print()
    print(f"  {WHITE}{BOLD}[{int(code)}] {item['label']}{RESET}  {GRAY}{item['desc']}{RESET}")
    print(line)
    print(f"  {GRAY}example:{RESET} {WHITE}{item['bins'][0]} {item['example']}{RESET}".rstrip())
    print()
    try:
        raw = input(f"  {WHITE}Arguments{RESET} {GRAY}(Enter = none, x = cancel):{RESET} ").strip()
    except EOFError:
        return
    if raw.lower() == "x":
        return
    try:
        parsed = shlex.split(raw, posix=(os.name != "nt")) if raw else []
    except ValueError as exc:
        print(f"\n  {RED}[!] Argument error: {exc}{RESET}")
        input(f"  {GRAY}Press Enter to return...{RESET}")
        return
    cmd = [path] + parsed
    if item.get("root") and os.name != "nt" and os.geteuid() != 0 and shutil.which("sudo"):
        cmd = ["sudo"] + cmd
    # fresh page for the tool itself: header, then only the tool's own output
    sys.stdout.write(CLEAN_PAGE)
    print(f"  {WHITE}{BOLD}[{int(code)}] {item['label']}{RESET}   {GRAY}$ {' '.join([item['bins'][0]] + parsed)}{RESET}")
    print(line)
    print()
    sys.stdout.flush()
    started = time.monotonic()
    status = ""
    try:
        proc = subprocess.run(cmd, check=False, cwd=str(FILES_DIR))   # result files land in mixontoolfiles/
        status = f"exit code {proc.returncode}"
        write_diag_log(f"Tool [{code}] {item['name']} exit={proc.returncode}")
    except KeyboardInterrupt:
        status = "stopped (Ctrl+C)"
    except OSError as exc:
        status = f"error: {exc}"
    took = time.monotonic() - started
    print()
    print(line)
    print(f"  {WHITE}{item['label']} finished{RESET} {GRAY}- {status}, {took:.1f}s{RESET}")
    try:
        input(f"  {GRAY}Press Enter to return to MIXONTOOL...{RESET}")
    except EOFError:
        pass


def run_tool_launcher(code: str) -> None:
    item = TOOLS_27[code]
    clear_screen()
    print(f"\n  {WHITE}{BOLD}[{int(code)}] {item['label']}{RESET}")
    print(f"  {GRAY}Searching your system for {item['label']}...{RESET}")
    sys.stdout.flush()
    info = probe_tool(code, item, deep=True)  # search the whole machine
    path = info["path"]
    clear_screen()
    print()
    print(f"  {WHITE}{BOLD}[{int(code)}] {item['label']}{RESET}")
    print(hr(70))
    print(f"  {WHITE}Description:{RESET} {WHITE}{item['desc']}{RESET}")
    print(f"  {WHITE}Binaries:{RESET}    {BLUE}{', '.join(item['bins'])}{RESET}")
    if path:
        print(f"  {WHITE}Status:{RESET}      {GREEN}INSTALLED{RESET} {GRAY}({path}){RESET}")
        print(f"  {WHITE}Version:{RESET}     {BLUE}{info['version']}{RESET}")
        print()
        print(f"  {WHITE}Run? [R]     Reinstall? [I]     Main menu [Enter]{RESET}")
        choice = _read_choice({"r", "i"})
        if choice == "r":
            _on_normal_terminal(_run_installed_tool, code, item, path)
        elif choice == "i":
            _on_normal_terminal(install_selected_tools, [(code, item, info["hint"])])
    else:
        print(f"  {WHITE}Status:{RESET}      {RED}NOT FOUND IN PATH{RESET}")
        print(f"  {WHITE}Install:{RESET}     {WHITE}{info['hint']}{RESET}")
        print()
        print(f"  {WHITE}Install now? [I]      Main menu [Enter]{RESET}")
        if _read_choice({"i"}) == "i":
            _on_normal_terminal(install_selected_tools, [(code, item, info["hint"])])


# ---------------------------------------------------------------------------
#  MAIN LOOP
# ---------------------------------------------------------------------------
def main() -> None:
    enter_alt_screen()
    try:
        boot_animation()
        while True:
            cmd = main_menu()
            if cmd == "q":
                write_diag_log("Session exit")
                break
            if cmd == "i":
                show_info_screen()
            elif cmd == "d":
                run_diagnostics_report()
            elif cmd in TOOLS_27:
                run_tool_launcher(cmd)
    except (KeyboardInterrupt, EOFError):
        write_diag_log("Session interrupted/EOF")
    finally:
        show_cursor()
        leave_alt_screen()
        sys.stdout.write(RESET + CLEAN_PAGE)   # leave a clean terminal behind
        print(f"  {WHITE}mixontool{RESET}  {GRAY}https://github.com/mixonek/mixontool{RESET}")


if __name__ == "__main__":
    main()
