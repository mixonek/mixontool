# MIXONTOOL

A terminal launcher, installer and health check for 27 common security tools.
Pick a tool from one menu, and MIXONTOOL starts the real tool exactly as if you
typed its command yourself, installs it if it is missing, and tells you which
tools on the machine actually work.

![main menu](assets/menu.png)

Works on Linux, Windows and macOS. Written in Python, standard library only.

---

## Requirements

- Python 3.10 or newer
- A terminal with colour support (Windows Terminal, GNOME Terminal, Konsole, iTerm2, Kitty, ...)
- The security tools themselves are optional: MIXONTOOL can install them for you

Install Python if needed:

```bash
sudo apt install python3      # Debian / Ubuntu / Kali
sudo pacman -S python         # Arch
```

On Windows, install Python from <https://www.python.org/downloads/> and tick
**Add Python to PATH**.

---

## Install and run

**Linux / macOS**

```bash
git clone https://github.com/mixonek/mixontool.git
cd mixontool
bash launch.sh
```

**Windows: ready-made `mixontool.exe`**

Download `mixontool.exe` from the
[Releases page](https://github.com/mixonek/mixontool/releases) and
double-click it. No Python needed. The `mixontoolfiles/` folder (log,
remembered tool paths) is created next to the exe. The exe is not signed, so
Windows SmartScreen may ask once: **More info → Run anyway**.

**Windows from source (cmd or PowerShell)**

```bat
git clone https://github.com/mixonek/mixontool.git
cd mixontool
launch.bat
```

Without git: **Code → Download ZIP** on GitHub, extract it, run `launch.bat`
(Windows) or `bash launch.sh` (Linux / macOS). You can also run
`python mixontool.py` directly.

The launchers check for Python 3.10+ and create the `mixontoolfiles/` folder.
Run from an administrator terminal (Windows) or with `sudo` only when a tool
needs it (packet capture, raw scans).

---

## Using it

### Main menu

Type at the `$` prompt and press **Enter**:

| Input        | Action                                        |
|--------------|-----------------------------------------------|
| `1` – `27`   | Open a tool (status, run, install)            |
| `I`          | Info and *install all missing tools*          |
| `D`          | Diagnostics: check every tool                 |
| `Q` / `quit` | Exit at once (no confirmation)                |

`Tools N/27` in the top-right corner is the number of tools found on this
machine. A green dot means the tool was found, a red dot means it was not.
`Ctrl+C` in the main menu also exits.

### Tool screen

Shows the description, the binary that was found, its status and version:

- `INSTALLED`: found and it answered its version / help call
- `INSTALLED (not checked)`: found, but not launched to check it (GUI and slow tools: Burp Suite, Metasploit, SET, TheFatRat) or the check timed out
- `INSTALLED, NOT WORKING`: found but broken (for example a missing library)
- `NOT FOUND IN PATH`: not installed; the screen shows the install command

Type `r` + Enter to run, `i` + Enter to install / reinstall, `quit` to go back.

### Running a tool

1. `r` starts the tool at once, with no arguments, exactly as if you typed
   its name in a terminal. The screen and the scrollback are cleared and the
   top of the window shows a fixed header:

   ```
   https://github.com/mixonek/mixontool
     type quit to return to the menu ›                    nmap · running
     ──────────────────────────────────────────────────────────────────
   Nmap 7.94 ( https://nmap.org )          <- the tool, scrolling below the header
   ...
   ```

   Below it the real tool shows whatever it shows on its own: its banner,
   help, menu or console prompt, with its own colours. The output is not
   captured or changed. Tools with their own console (Metasploit, Recon-ng,
   SET, radare2, ...) keep running and you type their commands in them;
   command-line tools such as Nmap print their banner and help and then end.
2. `Ctrl+C` goes to the tool only (in `msfconsole` it stops the running
   module, `nmap` stops the scan); MIXONTOOL keeps running.
3. When the tool ends, the header shows its exit code (`nmap · exit 255`) and
   the cursor waits on the quit bar. Type `quit` (any letter case) to go back
   to a clean main menu. Anything else is ignored. `Ctrl+C` or `Ctrl+D` also
   go back.

Because the header stays on top, output that scrolls past the window cannot
be scrolled back to (the terminal does not keep lines scrolled under a fixed
header). Tools that clear the whole screen (for example SET) cover the header
while they run; it is drawn again when they end. In a very small window the
header is not pinned and the quit bar appears under the output instead.

Tools run in the `mixontoolfiles/` folder, so files they save (for example
`nmap -oN scan.txt`) land there.

### Diagnostics (`D`)

Checks all 27 tools in parallel and, for any tool not found on the PATH,
scans the disk (home folder, `/opt`, `/usr/local`, `/snap`, `/usr`, or the
Program Files and AppData folders on Windows). Results:

| Status    | Meaning                                                 |
|-----------|---------------------------------------------------------|
| `OK`      | Found and it answered its version / help call           |
| `FOUND`   | Found, not verified (not launched, or the check timed out) |
| `WARN`    | Found but not working                                   |
| `MISSING` | Not found                                               |

Then type `all` to install or fix every `WARN` / `MISSING` tool, a number
(`1`–`27`) for one tool, or `quit` to go back.

Tools found outside the PATH (for example cloned from GitHub into your home
folder) are remembered in `mixontoolfiles/tool_paths.json`, so they show as
installed on the next start.

### Info and install all (`I`)

Shows how many tools are installed. Type `a` + Enter to install every missing
tool (you are asked to confirm), or `quit` to go back.

---

## Installing tools

MIXONTOOL runs the real install command for the operating system it is on and
checks the result. It never runs Linux commands on Windows or the other way
round, and a tool counts as installed only when the command succeeded **and**
the tool is found and working afterwards. One failed tool does not stop the
rest of a batch. Tools that are already installed and working are skipped
(except when you choose **reinstall** for that tool).

**Linux / macOS**: the system package manager (`apt`, `dnf`, `pacman`, ...)
with `sudo`, and `pipx` / `pip` for Python tools. Before an `apt` install the
package index is refreshed.

**Windows**: `winget` first, then Scoop, then `pipx` / `pip` for Python tools.
Only managers that are installed are used; with none, MIXONTOOL tells you how
to get winget (*App Installer* from the Microsoft Store) or Scoop
(<https://scoop.sh>). winget installers may show a UAC (administrator) prompt;
Scoop and `pip --user` install for the current user without administrator
rights. Scoop's `extras` bucket is added automatically when needed (Scoop needs
`git` for that: `scoop install git`).

| #  | Tool | Example (typed in a terminal) | Windows install |
|----|------|-------------------|-----------------|
| 1  | theHarvester | `-d example.com -b crtsh` | pipx / pip from GitHub (needs Python 3.14+) |
| 2  | Amass | `enum -passive -d example.com` | winget `OWASP.Amass`, Scoop `amass` |
| 3  | Recon-ng | *(no arguments: opens its console)* | Linux / macOS only |
| 4  | Sherlock | `someusername` | pipx / pip `sherlock-project` |
| 5  | Nmap | `-sV -T4 scanme.nmap.org` | winget `Insecure.Nmap`, Scoop `nmap` |
| 6  | Masscan | `-p80,443 192.168.1.0/24 --rate 1000` | no package (build from source) |
| 7  | enum4linux | `-a 192.168.1.10` | Linux only |
| 8  | Wireshark / tshark | `-D` (list interfaces) | winget `WiresharkFoundation.Wireshark`, Scoop `extras/wireshark` |
| 9  | tcpdump | `-D` | Linux / macOS only (use tshark on Windows) |
| 10 | sqlmap | `-u "http://testphp.vulnweb.com/listproducts.php?cat=1" --batch` | pipx / pip `sqlmap` |
| 11 | Nikto | `-h http://example.com` | no package (needs Perl) |
| 12 | Gobuster | `dir -u http://example.com -w wordlist.txt` | Scoop `gobuster` |
| 13 | Burp Suite | *(no arguments: GUI)* | winget `PortSwigger.BurpSuite.Community` |
| 14 | THC Hydra | `-l admin -P passwords.txt ssh://192.168.1.10` | no package |
| 15 | John the Ripper | `--test` | no package (official Windows build) |
| 16 | Hashcat | `-b` (benchmark) | Scoop `hashcat` |
| 17 | Aircrack-ng | `-w wordlist.txt capture.cap` | Scoop `extras/aircrack-ng` |
| 18 | NetExec | `smb 192.168.1.0/24` | pipx / pip from GitHub (needs Python 3.11+) |
| 19 | Metasploit | `-q` | Scoop `extras/metasploit-framework` |
| 20 | SET | *(no arguments)* | Linux only |
| 21 | TheFatRat | *(no arguments)* | Linux only |
| 22 | Radare2 | `-A /bin/ls` | Scoop `radare2` |
| 23 | Binwalk | `firmware.bin` | no package (Binwalk v3: `cargo install binwalk`) |
| 24 | journalctl | `-n 20 --no-pager` | Linux only |
| 25 | systemctl | `--failed` | Linux only |
| 26 | ss | `-tulnp` | Linux only (`netstat -ano` on Windows) |
| 27 | ip | `addr show` | Linux only (`ipconfig` on Windows) |

theHarvester and NetExec are installed from their official GitHub
repositories: the names on PyPI are not those tools. Official download links
for every tool are in [TOOLS.txt](TOOLS.txt).

---

## Files and logs

Everything MIXONTOOL writes goes into `mixontoolfiles/` (ignored by git):

- `mixontool_diag.log`: start / exit, tools started and their exit codes,
  install results and diagnostics summaries. Rotated at 512 KB (one backup, `.log.1`).
- `tool_paths.json`: paths of tools found outside the PATH.
- Files the tools save themselves.

Set `MIXONTOOL_DEBUG=1` to also log debug details (for bug reports).

---

## Project structure

```
mixontool/
├── mixontool.py        # entry point: python mixontool.py
├── launch.sh           # Linux / macOS launcher
├── launch.bat          # Windows launcher (or use mixontool.exe from Releases)
├── mixon/              # the program
│   ├── app.py          # start-up and main loop
│   ├── screens.py      # main menu, tool screen, diagnostics, info
│   ├── runner.py       # run -> tool -> quit -> clean menu (every tool)
│   ├── tools.py        # the 27 tools and their install commands
│   ├── installer.py    # Linux and Windows installer
│   ├── discovery.py    # finding tools (PATH, folders, disk scan)
│   ├── probe.py        # checking that a tool runs, reading its version
│   ├── process.py      # starting processes, Ctrl+C handling
│   ├── term.py         # terminal control (colours, screens, state)
│   ├── ui.py           # key reader, quit command line, drawing helpers
│   ├── intro.py        # launch intro
│   ├── log.py          # log file
│   └── config.py       # paths and constants
├── tests/              # pytest suite
├── .github/workflows/  # Windows tests + mixontool.exe build
├── assets/             # README images
└── mixontoolfiles/     # runtime files (created on first run)
```

---

## Development

```bash
pip install -r requirements-dev.txt
python -m pytest          # tests (the terminal tests need Linux or macOS)
python -m ruff check .    # lint, incl. import order
python -m black --check . # formatting
python -m mypy mixon      # type checks
```

The program has no runtime dependencies (`requirements.txt` is empty on
purpose).

`mixontool.exe` is built by GitHub Actions on Windows
(`.github/workflows/build-exe.yml`): every push to `main` and every pull
request runs the tests on Windows and builds the exe (download it from the
run's *Artifacts*); publishing a release on GitHub (any tag name) attaches
the exe to that release. To build it yourself on Windows:

```bat
pip install pyinstaller
pyinstaller --onefile --console --name mixontool --icon assets/mixontool.ico mixontool.py
``` Changes are listed in [CHANGELOG.md](CHANGELOG.md).

---

## Legal

For authorized security testing and education only: use it on systems you
own or have written permission to test. You are responsible for complying
with the law. See [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE) © 2026 mixon
