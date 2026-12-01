#!/usr/bin/env bash
# MIXONTOOL - Linux / macOS launcher
# Run:  bash launch.sh   (or ./launch.sh after: chmod +x launch.sh)
cd "$(dirname "$0")" || exit 1
mkdir -p mixontoolfiles

for py in python3 python; do
    if command -v "$py" >/dev/null 2>&1 && "$py" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
        exec "$py" mixontool.py "$@"
    fi
done

echo "[!] Python 3.10+ is required."
echo "    Debian / Ubuntu / Kali:  sudo apt install python3"
echo "    Arch:                    sudo pacman -S python"
exit 1
