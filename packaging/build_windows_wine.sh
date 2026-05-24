#!/usr/bin/env bash
# =============================================================================
# build_windows_wine.sh — Cross-compile LocalTorrent.exe on Linux using Wine
# =============================================================================
# Requirements:
#   sudo pacman -S wine   (Arch)
#   OR: sudo apt install wine (Ubuntu/Debian)
#
# This script downloads a portable Windows Python into Wine and uses it to
# run PyInstaller, producing a genuine Windows .exe without needing a VM.
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
WINE_DIR="${ROOT_DIR}/.wine-build"
PYTHON_VERSION="3.12.10"
PYTHON_EXE_URL="https://www.python.org/ftp/python/${PYTHON_VERSION}/python-${PYTHON_VERSION}-amd64.exe"

export WINEARCH=win64
export WINEPREFIX="${WINE_DIR}/wineprefix"
export WINEDEBUG=-all   # Suppress Wine debug noise

echo "==> [1/6] Checking Wine..."
command -v wine >/dev/null 2>&1 || {
    echo "ERROR: wine not found."
    echo "  Arch:   sudo pacman -S wine"
    echo "  Ubuntu: sudo apt install wine"
    exit 1
}
wine --version

echo "==> [2/6] Setting up Wine prefix..."
mkdir -p "${WINEPREFIX}"
wineboot --init 2>/dev/null || true

echo "==> [3/6] Downloading Windows Python ${PYTHON_VERSION} (Installer)..."
PYTHON_EXE="${WINE_DIR}/python-installer.exe"
PYTHON_DIR="${WINEPREFIX}/drive_c/Python"

if [ ! -f "${PYTHON_EXE}" ]; then
    wget -q "${PYTHON_EXE_URL}" -O "${PYTHON_EXE}"
fi

if [ ! -f "${PYTHON_DIR}/python.exe" ]; then
    echo "Installing Python silently inside Wine (with Tkinter support)..."
    wine "${PYTHON_EXE}" /quiet InstallAllUsers=1 TargetDir="C:\Python" Include_test=0 Include_doc=0 Include_tcltk=1 Include_pip=1 2>/dev/null || true
    
    # Check if installation succeeded
    if [ ! -f "${PYTHON_DIR}/python.exe" ]; then
        echo "ERROR: Failed to install Python inside Wine prefix."
        exit 1
    fi
    echo "Python installed successfully."
else
    echo "Python is already installed inside Wine prefix."
fi

echo "==> [4/6] Installing PyInstaller in Wine Python..."
WINE_PYTHON="wine ${PYTHON_DIR}/python.exe"
${WINE_PYTHON} -m pip install --upgrade --quiet pip
${WINE_PYTHON} -m pip install --quiet pyinstaller

echo "==> [5/6] Building Windows EXE with PyInstaller..."
cd "${ROOT_DIR}"
${WINE_PYTHON} -m PyInstaller localtorrent.spec --clean --noconfirm

EXE="${ROOT_DIR}/dist/localtorrent.exe"
if [ ! -f "${EXE}" ]; then
    echo "ERROR: PyInstaller did not produce ${EXE}"
    exit 1
fi

# Rename for clarity
mv "${EXE}" "${ROOT_DIR}/dist/LocalTorrent-Windows.exe"

echo "==> [6/6] Done!"
echo ""
echo "    EXE:  ${ROOT_DIR}/dist/LocalTorrent-Windows.exe"
echo "    Size: $(du -sh "${ROOT_DIR}/dist/LocalTorrent-Windows.exe" | cut -f1)"
echo ""
echo "    Copy this file to a Windows machine and run it directly."
