<div align="center">

# MIXONTOOL

**An animated terminal multitool & diagnostics launcher for security tooling.**
Built with **Python**.

![menu](assets/menu.png)

</div>

---

## ✨ Features

- **27 security tools** grouped into 3 clean categories:
  - **OSINT & Recon** — theHarvester, Amass, Recon-ng, Sherlock, Nmap, Masscan, enum4linux, Wireshark, tcpdump
  - **Web & Password** — SQLmap, Nikto, Gobuster, Burp Suite, Hydra, John, Hashcat, Aircrack-ng, NetExec
  - **Exploit & System** — Metasploit, SET, TheFatRat, Radare2, Binwalk, journalctl, systemctl, ss, ip
- **Live diagnostics** — detects what's installed, shows versions, and installs/updates missing tools with the right package manager (apt / dnf / pacman / pipx / pip).
- **Clean white TUI** — white ASCII art and borders, fsociety-style mask intro on launch, truecolor.
- **Fullscreen on launch** and cross-platform (Linux / Windows / macOS).

### Boot animation
![loader](assets/loader.gif)

### Intro
![intro](assets/intro.png)

---

## 📦 Download & run

### Linux / macOS (terminal)
```bash
git clone https://github.com/mixonek/mixontool.git
cd mixontool
bash launch.sh
```

### Windows (cmd)
```bat
git clone https://github.com/mixonek/mixontool.git
cd mixontool
launch.bat
```

Don't have git? Click **Code → Download ZIP** on GitHub, extract it, then run
`launch.bat` (Windows) or `bash launch.sh` (Linux/macOS).

---

## 🔧 Requirements

- **Python 3.10+** (uses only the standard library — no `pip install` needed for the UI)
- **A truecolor terminal** for the colors: Windows Terminal, GNOME Terminal, iTerm2, Kitty, Alacritty, etc.

Install Python:
```bash
sudo apt install python3          # Debian / Ubuntu / Kali
sudo pacman -S python             # Arch
```
On Windows, get Python from <https://www.python.org/downloads/> (tick **Add Python to PATH**).

---

## 🕹️ Usage

Once it boots, type at the `$` prompt and press **Enter**:

| Input      | Action                                   |
|------------|------------------------------------------|
| `1`–`27`   | Open a tool (run it or install it)       |
| `I`        | Info & creator / install all tools       |
| `D`        | Diagnostics (versions + health check)    |
| `Q`        | Quit                                     |

Opening a tool shows its status: type `r` to run it, `i` to install it, or
`quit` to go back. Running a tool clears the screen and starts the real tool
exactly as if you typed it yourself (its own banner, menu and prompt), with
only the MIXONTOOL repo link above it. When the tool ends (or `Ctrl+C`), type
`quit` to return to a clean main menu.
Installing uses your package manager and asks for `sudo` when needed.

---

## 📁 Project structure

```
mixontool/
├── mixontool.py        # main launcher (Python TUI)
├── launch.bat           # Windows launcher
├── launch.sh            # Linux / macOS launcher
├── assets/              # screenshots for this README
└── mixontoolfiles/     # everything the tool generates lands here
    ├── mixontool_diag.log
    └── ...              # result files written by the tools
```

All runtime output (logs and files the tools save) is written into
**`mixontoolfiles/`**, so the repo root stays clean. That folder is created
automatically on first run.

---

## ⚠️ Disclaimer

This project is for **authorized security testing and educational use only**.
Use it exclusively on systems you own or have **explicit written permission** to
test. You are
responsible for complying with all applicable laws. See
[SECURITY.md](SECURITY.md).

---

## 📜 License

[MIT](LICENSE) © 2026 **mixon**
