#!/usr/bin/env bash
# =============================================================================
# build_windows_installer.sh — Build LocalTorrent Windows Installer via Wine
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
WINE_DIR="${ROOT_DIR}/.wine-build"
INNO_VERSION="6.7.2"
INNO_TAG="is-6_7_2"
INNO_URL="https://github.com/jrsoftware/issrc/releases/download/${INNO_TAG}/innosetup-${INNO_VERSION}.exe"

export WINEARCH=win64
export WINEPREFIX="${WINE_DIR}/wineprefix"
export WINEDEBUG=-all

echo "==> [1/5] Checking Wine..."
command -v wine >/dev/null 2>&1 || {
    echo "ERROR: wine not found."
    echo "  Arch:   sudo pacman -S wine"
    echo "  Ubuntu: sudo apt install wine"
    exit 1
}
wine --version

echo "==> [2/5] Verifying Windows EXE..."
EXE="${ROOT_DIR}/dist/LocalTorrent-Windows.exe"
if [ ! -f "${EXE}" ]; then
    echo "Windows EXE not found. Building it first using Wine Python..."
    bash "${SCRIPT_DIR}/build_windows_wine.sh"
fi

echo "==> [3/5] Setting up Inno Setup in Wine..."
INNO_SETUP_EXE="${WINE_DIR}/innosetup-setup.exe"
INNO_DIR="${WINEPREFIX}/drive_c/InnoSetup"
ISCC_EXE="${INNO_DIR}/ISCC.exe"

if [ ! -f "${ISCC_EXE}" ]; then
    echo "Downloading Inno Setup ${INNO_VERSION}..."
    if [ ! -f "${INNO_SETUP_EXE}" ]; then
        wget -q "${INNO_URL}" -O "${INNO_SETUP_EXE}"
    fi
    echo "Installing Inno Setup silently into Wine..."
    wine "${INNO_SETUP_EXE}" /SILENT /VERYSILENT /SUPPRESSMSGBOXES /DIR="C:\InnoSetup" /PORTABLE=1 2>/dev/null || true
    
    # Check if it succeeded
    if [ ! -f "${ISCC_EXE}" ]; then
        echo "ERROR: Failed to install Inno Setup. ${ISCC_EXE} not found."
        exit 1
    fi
    echo "Inno Setup installed successfully."
else
    echo "Inno Setup already installed."
fi

echo "==> [4/5] Compiling Windows Installer..."
cd "${ROOT_DIR}"
# Run the Inno Setup compiler
wine "${INNO_DIR}/ISCC.exe" "packaging/localtorrent.iss"

INSTALLER="${ROOT_DIR}/dist/LocalTorrent-Windows-Setup.exe"
if [ ! -f "${INSTALLER}" ]; then
    echo "ERROR: Inno Setup compiler did not produce ${INSTALLER}"
    exit 1
fi

echo "==> [5/5] Done!"
echo ""
echo "    Installer:  ${INSTALLER}"
echo "    Size:       $(du -sh "${INSTALLER}" | cut -f1)"
echo ""
echo "    Distribute this setup file to let Windows users install LocalTorrent!"
