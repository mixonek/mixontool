"""Registry of the 27 tools and how to install them on each package manager.

Every install command here is real and was checked against the package
source: Linux distribution packages, PyPI / the tool's own git repository
for Python tools, and on Windows the winget community repository and the
official Scoop buckets (Main, Extras). Tools that have no Windows package
carry a note instead of a command.
"""

import shutil
from functools import lru_cache
from typing import Any

from .config import IS_NT

# texts that describe a manual install instead of a command to run
MANUAL_PREFIXES = ("Install ", "Available on", "Not available on Windows", "No package manager")

WINGET_ARGS = "--exact --accept-package-agreements --accept-source-agreements"

# how to get a package manager when none is present
GET_WINDOWS_MANAGER = (
    'No package manager found. Install winget ("App Installer" from the Microsoft Store) '
    "or Scoop (https://scoop.sh), then try again."
)


@lru_cache(maxsize=1)
def detect_pkg_manager() -> str:
    """The package manager MIXONTOOL installs with on this OS ("unknown" if none)."""
    managers = ("winget", "scoop", "choco") if IS_NT else ("apt", "dnf", "yum", "pacman", "apk", "brew")
    for mgr in managers:
        if shutil.which(mgr):
            return mgr
    return "unknown"


def _python_installer_cmd(pipx_pkg: str | None, pip_pkg: str | None) -> str:
    """pipx first, then pip; on Windows pip installs for the current user."""
    pkg = pipx_pkg or pip_pkg
    if not pkg:
        return ""
    if IS_NT:
        steps = [f"pipx install --force {pipx_pkg}"] if pipx_pkg else []
        steps.append(f"pip install --user --upgrade {pkg}")
        return "(" + " || ".join(steps) + ")"
    if pipx_pkg:
        return (
            f"(pipx install --force {pipx_pkg} "
            f"|| pip install --upgrade --break-system-packages {pkg} "
            f"|| pip install --upgrade {pkg})"
        )
    return f"(pip install --upgrade --break-system-packages {pkg} || pip install --upgrade {pkg})"


def windows_install_cmd(code: str, item: dict) -> str:
    """Install command chain for Windows: winget, then Scoop, then pipx/pip.

    Only managers present on this machine are used. Returns a manual note
    when the tool has no Windows package or no usable manager is installed.
    """
    win = WINDOWS.get(code, {})
    if "note" in win:
        return "Not available on Windows: " + win["note"]
    steps = []
    if win.get("winget") and shutil.which("winget"):
        steps.append(f"winget install --id {win['winget']} {WINGET_ARGS}")
    if win.get("scoop") and shutil.which("scoop"):
        steps.append(f"scoop install {win['scoop']}")
    py = _python_installer_cmd(item.get("pipx"), item.get("pip"))
    if py:
        steps.append(py[1:-1])
    if not steps:
        return GET_WINDOWS_MANAGER
    return "(" + " || ".join(steps) + ")"


def install_hint(item: dict, code: str | None = None) -> str:
    """The install command (or manual note) for one tool on this machine."""
    if IS_NT:
        code = code or next((c for c, it in TOOLS_27.items() if it is item), "")
        return windows_install_cmd(code, item)
    mgr = detect_pkg_manager()
    pkg_map = item.get("pkg", {})
    if mgr in pkg_map:
        return pkg_map[mgr]
    py_cmd = _python_installer_cmd(item.get("pipx"), item.get("pip"))
    if py_cmd:
        return py_cmd
    return pkg_map.get("default", f"Install latest '{item['bins'][0]}' via system package manager")


TOOLS_27: dict[str, dict[str, Any]] = {
    # OSINT & RECON (01-09)
    "01": {
        "name": "theharvester",
        "label": "theHarvester",
        "bins": ["theHarvester", "theharvester"],
        "ver_args": ["--version"],
        "desc": "Passive OSINT: emails, subdomains, hosts.",
        "example": "-d example.com -b crtsh",
        "pipx": "git+https://github.com/laramies/theHarvester",
        "pip": "git+https://github.com/laramies/theHarvester",
        "pkg": {
            "apt": "sudo apt install -y theharvester",
            "pacman": "sudo pacman -S --needed --noconfirm theharvester",
        },
    },
    "02": {
        "name": "amass",
        "label": "Amass",
        "bins": ["amass"],
        "ver_args": ["version"],
        "desc": "Attack surface mapping, subdomain enum.",
        "example": "enum -passive -d example.com",
        "pkg": {
            "apt": "sudo apt install -y amass",
            "pacman": "sudo pacman -S --needed --noconfirm amass",
            "default": "Install latest amass via package manager or official release",
        },
    },
    "03": {
        "name": "recon-ng",
        "label": "Recon-ng",
        "bins": ["recon-ng"],
        "ver_args": ["--version"],
        "desc": "Modular reconnaissance framework.",
        "example": "",
        "pkg": {
            "apt": "sudo apt install -y recon-ng",
            "pacman": "sudo pacman -S --needed --noconfirm recon-ng",
            "default": "Install latest recon-ng via OS package manager",
        },
    },
    "04": {
        "name": "sherlock",
        "label": "Sherlock OSINT",
        "bins": ["sherlock"],
        "ver_args": ["--version"],
        "desc": "Find social accounts by username.",
        "example": "--version",
        "pipx": "sherlock-project",
        "pip": "sherlock-project",
        "pkg": {
            "apt": "sudo apt install -y sherlock",
            "pacman": "sudo pacman -S --needed --noconfirm sherlock",
        },
    },
    "05": {
        "name": "nmap",
        "label": "Nmap",
        "bins": ["nmap"],
        "ver_args": ["--version"],
        "desc": "Network discovery and service scan.",
        "example": "-sV -T4 scanme.nmap.org",
        "pkg": {
            "apt": "sudo apt install -y nmap",
            "dnf": "sudo dnf install -y nmap",
            "pacman": "sudo pacman -S --needed --noconfirm nmap",
            "default": "Install latest nmap via OS package manager",
        },
    },
    "06": {
        "name": "masscan",
        "label": "Masscan",
        "bins": ["masscan"],
        "ver_args": ["--version"],
        "root": True,
        "desc": "Fast TCP port and IP range scanner.",
        "example": "--version",
        "pkg": {
            "apt": "sudo apt install -y masscan",
            "dnf": "sudo dnf install -y masscan",
            "pacman": "sudo pacman -S --needed --noconfirm masscan",
            "default": "Install latest masscan via OS package manager",
        },
    },
    "07": {
        "name": "enum4linux",
        "label": "Enum4linux",
        "bins": ["enum4linux", "enum4linux-ng"],
        "ver_args": ["-h"],
        "desc": "SMB / Samba enumeration.",
        "example": "-h",
        "pkg": {
            "apt": "sudo apt install -y enum4linux",
            "pacman": "sudo pacman -S --needed --noconfirm enum4linux",
            "default": "Install latest enum4linux via OS package manager",
        },
    },
    "08": {
        "name": "wireshark",
        "label": "Wireshark / Tshark",
        "bins": ["tshark", "wireshark"],
        "ver_args": ["--version"],
        "desc": "Packet capture / protocol analyzer.",
        "example": "-D",
        "pkg": {
            "apt": "sudo apt install -y tshark wireshark",
            "dnf": "sudo dnf install -y wireshark-cli wireshark",
            "pacman": "sudo pacman -S --needed --noconfirm wireshark-cli wireshark-qt",
            "default": "Install latest wireshark/tshark via OS package manager",
        },
    },
    "09": {
        "name": "tcpdump",
        "label": "tcpdump",
        "bins": ["tcpdump"],
        "ver_args": ["--version"],
        "desc": "CLI packet sniffer / traffic filter.",
        "example": "-D",
        "pkg": {
            "apt": "sudo apt install -y tcpdump",
            "dnf": "sudo dnf install -y tcpdump",
            "pacman": "sudo pacman -S --needed --noconfirm tcpdump",
            "default": "Install latest tcpdump via OS package manager",
        },
    },
    # WEB & PASSWORD (10-18)
    "10": {
        "name": "sqlmap",
        "label": "SQLmap",
        "bins": ["sqlmap"],
        "ver_args": ["--version"],
        "desc": "SQL injection detection and testing.",
        "example": "--version",
        "pipx": "sqlmap",
        "pip": "sqlmap",
        "pkg": {
            "apt": "sudo apt install -y sqlmap",
            "dnf": "sudo dnf install -y sqlmap",
            "pacman": "sudo pacman -S --needed --noconfirm sqlmap",
        },
    },
    "11": {
        "name": "nikto",
        "label": "Nikto",
        "bins": ["nikto"],
        "ver_args": ["-Version"],
        "desc": "Web server configuration scanner.",
        "example": "-h http://example.com",
        "pkg": {
            "apt": "sudo apt install -y nikto",
            "pacman": "sudo pacman -S --needed --noconfirm nikto",
            "default": "Install latest nikto via OS package manager",
        },
    },
    "12": {
        "name": "gobuster",
        "label": "Gobuster",
        "bins": ["gobuster"],
        "ver_args": ["version"],
        "desc": "Directory / DNS brute-forcer.",
        "example": "dir -u http://example.com -w /usr/share/wordlists/dirb/common.txt",
        "pkg": {
            "apt": "sudo apt install -y gobuster",
            "pacman": "sudo pacman -S --needed --noconfirm gobuster",
            "default": "Install latest gobuster via OS package manager",
        },
    },
    "13": {
        "name": "burpsuite",
        "label": "Burp Suite",
        "bins": ["burpsuite", "BurpSuiteCommunity"],
        "ver_args": None,
        "desc": "Web app security testing proxy.",
        "example": "",
        "pkg": {
            "apt": "sudo apt install -y burpsuite",
            "pacman": "sudo pacman -S --needed --noconfirm burpsuite",
            "default": "Install latest Burp Suite from official vendor package",
        },
    },
    "14": {
        "name": "hydra",
        "label": "THC Hydra",
        "bins": ["hydra"],
        "ver_args": ["-h"],
        "desc": "Network login testing (SSH/FTP/HTTP).",
        "example": "-h",
        "pkg": {
            "apt": "sudo apt install -y hydra",
            "dnf": "sudo dnf install -y hydra",
            "pacman": "sudo pacman -S --needed --noconfirm hydra",
            "default": "Install latest hydra via OS package manager",
        },
    },
    "15": {
        "name": "johntheripper",
        "label": "John the Ripper",
        "bins": ["john"],
        "ver_args": ["--list=build-info"],
        "desc": "Password auditing / hash cracker.",
        "example": "--test",
        "pkg": {
            "apt": "sudo apt install -y john",
            "dnf": "sudo dnf install -y john",
            "pacman": "sudo pacman -S --needed --noconfirm john",
            "default": "Install latest john via OS package manager",
        },
    },
    "16": {
        "name": "hashcat",
        "label": "Hashcat",
        "bins": ["hashcat"],
        "ver_args": ["--version"],
        "desc": "Password hash recovery / auditing.",
        "example": "--benchmark",
        "pkg": {
            "apt": "sudo apt install -y hashcat",
            "dnf": "sudo dnf install -y hashcat",
            "pacman": "sudo pacman -S --needed --noconfirm hashcat",
            "default": "Install latest hashcat via OS package manager",
        },
    },
    "17": {
        "name": "aircrack-ng",
        "label": "Aircrack-ng",
        "bins": ["aircrack-ng"],
        "ver_args": ["--help"],
        "desc": "802.11 wireless auditing suite.",
        "example": "--help",
        "pkg": {
            "apt": "sudo apt install -y aircrack-ng",
            "dnf": "sudo dnf install -y aircrack-ng",
            "pacman": "sudo pacman -S --needed --noconfirm aircrack-ng",
            "default": "Install latest aircrack-ng via OS package manager",
        },
    },
    "18": {
        "name": "crackmapexec",
        "label": "NetExec / CME",
        "bins": ["nxc", "crackmapexec"],
        "ver_args": ["--version"],
        "desc": "SMB / LDAP / WinRM auditing.",
        "example": "--help",
        "pipx": "git+https://github.com/Pennyw0rth/NetExec",
        "pip": "git+https://github.com/Pennyw0rth/NetExec",
        "pkg": {
            "apt": "sudo apt install -y netexec",
            "pacman": "sudo pacman -S --needed --noconfirm netexec",
        },
    },
    # EXPLOIT & SYSTEM (19-27)
    "19": {
        "name": "metasploit",
        "label": "Metasploit",
        "bins": ["msfconsole"],
        "ver_args": None,
        "desc": "Exploitation / auxiliary framework.",
        "example": "-q",
        "pkg": {
            "apt": "sudo apt install -y metasploit-framework",
            "pacman": "sudo pacman -S --needed --noconfirm metasploit",
            "default": "Install latest metasploit-framework via official packages",
        },
    },
    "20": {
        "name": "setoolkit",
        "label": "SE Toolkit",
        "bins": ["setoolkit"],
        "ver_args": None,
        "root": True,
        "desc": "Social engineering testing framework.",
        "example": "",
        "pkg": {
            "apt": "sudo apt install -y set",
            "default": "Install latest setoolkit via distribution package",
        },
    },
    "21": {
        "name": "thefatrat",
        "label": "TheFatRat",
        "bins": ["fatrat", "thefatrat"],
        "ver_args": None,
        "root": True,
        "desc": "Payload generation (authorized lab).",
        "example": "",
        "pkg": {"default": "Install latest from trusted upstream repo in isolated lab"},
    },
    "22": {
        "name": "radare2",
        "label": "Radare2",
        "bins": ["r2", "radare2"],
        "ver_args": ["-v"],
        "desc": "Reverse engineering / binary analysis.",
        "example": "-v",
        "pkg": {
            "apt": "sudo apt install -y radare2",
            "dnf": "sudo dnf install -y radare2",
            "pacman": "sudo pacman -S --needed --noconfirm radare2",
            "default": "Install latest radare2 via OS package manager",
        },
    },
    "23": {
        "name": "binwalk",
        "label": "Binwalk",
        "bins": ["binwalk"],
        "ver_args": ["-h"],
        "desc": "Firmware analysis / extraction.",
        "example": "-h",
        "pkg": {
            "apt": "sudo apt install -y binwalk",
            "dnf": "sudo dnf install -y binwalk",
            "pacman": "sudo pacman -S --needed --noconfirm binwalk",
            "default": "Install latest binwalk via OS package manager",
        },
    },
    "24": {
        "name": "journalctl",
        "label": "journalctl",
        "bins": ["journalctl"],
        "ver_args": ["--version"],
        "desc": "Systemd journal log viewer.",
        "example": "-n 20 --no-pager",
        "pkg": {
            "apt": "sudo apt install -y systemd",
            "dnf": "sudo dnf install -y systemd",
            "pacman": "sudo pacman -S --needed --noconfirm systemd",
            "default": "Available on systemd-based Linux",
        },
    },
    "25": {
        "name": "systemctl",
        "label": "systemctl",
        "bins": ["systemctl"],
        "ver_args": ["--version"],
        "desc": "Systemd service / unit manager.",
        "example": "--failed",
        "pkg": {
            "apt": "sudo apt install -y systemd",
            "dnf": "sudo dnf install -y systemd",
            "pacman": "sudo pacman -S --needed --noconfirm systemd",
            "default": "Available on systemd-based Linux",
        },
    },
    "26": {
        "name": "ss",
        "label": "ss",
        "bins": ["ss"],
        "ver_args": ["-V"],
        "desc": "Socket statistics / listening ports.",
        "example": "-tulnp",
        "pkg": {
            "apt": "sudo apt install -y iproute2",
            "dnf": "sudo dnf install -y iproute",
            "pacman": "sudo pacman -S --needed --noconfirm iproute2",
            "default": "Install latest iproute2",
        },
    },
    "27": {
        "name": "ip",
        "label": "ip",
        "bins": ["ip"],
        "ver_args": ["-V"],
        "desc": "Interfaces, addresses, routing.",
        "example": "addr show",
        "pkg": {
            "apt": "sudo apt install -y iproute2",
            "dnf": "sudo dnf install -y iproute",
            "pacman": "sudo pacman -S --needed --noconfirm iproute2",
            "default": "Install latest iproute2",
        },
    },
}


COL_1_KEYS = ["01", "02", "03", "04", "05", "06", "07", "08", "09"]


COL_2_KEYS = ["10", "11", "12", "13", "14", "15", "16", "17", "18"]


COL_3_KEYS = ["19", "20", "21", "22", "23", "24", "25", "26", "27"]


CAT_TITLES = ["OSINT & Recon", "Web & Password", "Exploit & System"]


# Windows packages, verified in the winget community repository and the
# official Scoop buckets. Python tools (theHarvester, Sherlock, sqlmap,
# NetExec) use their pipx/pip entries above and need no row here.
WINDOWS: dict[str, dict[str, str]] = {
    "02": {"winget": "OWASP.Amass", "scoop": "amass"},
    "03": {"note": "Recon-ng supports Linux and macOS only."},
    "05": {"winget": "Insecure.Nmap", "scoop": "nmap"},
    "06": {"note": "no package; build from https://github.com/robertdavidgraham/masscan."},
    "07": {"note": "enum4linux needs Samba tools (Linux only)."},
    "08": {"winget": "WiresharkFoundation.Wireshark", "scoop": "extras/wireshark"},
    "09": {"note": "tcpdump is Linux/macOS only; use Wireshark / tshark [8] on Windows."},
    "11": {"note": "no package; Nikto needs Perl, see https://github.com/sullo/nikto."},
    "12": {"scoop": "gobuster"},
    "13": {"winget": "PortSwigger.BurpSuite.Community"},
    "14": {"note": "no package; THC Hydra is built for Linux / Cygwin."},
    "15": {"note": "no package; download the Windows build from https://www.openwall.com/john/."},
    "16": {"scoop": "hashcat"},
    "17": {"scoop": "extras/aircrack-ng"},
    "19": {"scoop": "extras/metasploit-framework"},
    "20": {"note": "SET supports Linux only."},
    "21": {"note": "TheFatRat supports Linux only."},
    "22": {"scoop": "radare2"},
    "23": {"note": "no package; Binwalk v3 is built with Rust (cargo install binwalk)."},
    "24": {"note": "journalctl is part of systemd (Linux)."},
    "25": {"note": "systemctl is part of systemd (Linux)."},
    "26": {"note": "ss is part of iproute2 (Linux); on Windows use netstat -ano."},
    "27": {"note": "ip is part of iproute2 (Linux); on Windows use ipconfig / route print."},
}
