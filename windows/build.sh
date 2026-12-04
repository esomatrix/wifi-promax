#!/bin/sh
# Builds the Windows setup programs in dist/. It runs on a Mac (no Windows needed):
#   sh windows/build.sh
# Each setup program carries its own Python, so the person who gets it installs nothing else.
#   Wifi-ProMax-<version>-windows-x64-Setup.exe     ordinary Windows 10 and 11 computers
#   Wifi-ProMax-<version>-windows-arm64-Setup.exe   Windows on ARM computers
# These are unsigned local test builds. Windows may show a publisher or reputation warning.
#
# It needs two tools, zig (to build "Wifi ProMax.exe") and makensis (NSIS, to build the setup
# program). If they are not installed it uses its own copies in build/windows/tools, which it
# downloads and checks the first time.
set -eu
cd "$(dirname "$0")/.."

VERSION=1.3.0
# Python from https://github.com/astral-sh/python-build-standalone, checked against these SHA-256 sums.
PYTHON=3.12.16
RELEASE=20261201
SUM_x86_64=952f83b16f7e8023bac5e1c48dba9e4c1b9a14d63341eb5433c05869093acb97
SUM_aarch64=78595db52b1583c4be3491581ec4116a0973e3ec22a8f216b6675fbac544fdfd
# zig from https://ziglang.org/download/ (for an Apple-chip Mac) and NSIS from https://nsis.sourceforge.io
ZIG_VERSION=0.17.1
SUM_zig=75f1bc7a1e9852f17ec9a0c1895f767c4ec56d46bc8a834920eece1d0359dd8d
NSIS_VERSION=3.13
SUM_nsis_src=a8ffe024602d46b6d766f9e1ce30c324ad2a24daeacd3efc2642d436a0c157ac
SUM_nsis_zip=ba63dffc4410ee89193e1cb5a41989991bd77c61068da17e3156d136b7b0b3d8
# Parts of Python the app never uses.
UNUSED="python.exe pythonw.exe include libs Scripts LICENSE.txt
  Lib/site-packages Lib/ensurepip Lib/idlelib Lib/turtledemo Lib/lib2to3 Lib/pydoc_data Lib/test Lib/venv
  Lib/tkinter/test Lib/sqlite3 DLLs/_sqlite3.pyd DLLs/sqlite3.dll DLLs/_msi.pyd DLLs/winsound.pyd"
# Everything else that may sit next to "Wifi ProMax.exe"; installer.nsi removes exactly these.
EXPECTED="DLLs Lib tcl app LICENSE.txt PYTHON-LICENSE.txt Wifi ProMax.exe python3.dll python312.dll vcruntime140.dll vcruntime140_1.dll"

WORK=build/windows
DL=$WORK/dl
TOOLS=$WORK/tools
mkdir -p "$DL" "$TOOLS" dist

fetch() {  # fetch <address> <file> <sha-256>
  [ -f "$DL/$2" ] || curl -fsSL --proto '=https' -o "$DL/$2" "$1"
  [ "$(shasum -a 256 "$DL/$2" | cut -d' ' -f1)" = "$3" ] || { echo "Wrong checksum: $2"; exit 1; }
}

# --- the two tools ---------------------------------------------------------------------------
ZIG=$(command -v zig || true)
if [ -z "$ZIG" ]; then
  [ "$(uname -sm)" = "Darwin arm64" ] || { echo "Install zig first: https://ziglang.org/download/"; exit 1; }
  if [ ! -x "$TOOLS/zig/zig" ]; then
    fetch "https://ziglang.org/download/$ZIG_VERSION/zig-aarch64-macos-$ZIG_VERSION.tar.xz" zig.tar.xz "$SUM_zig"
    mkdir -p "$TOOLS/zig" && tar -xf "$DL/zig.tar.xz" -C "$TOOLS/zig" --strip-components 1
  fi
  ZIG=$TOOLS/zig/zig
fi
case "$ZIG" in /*) ;; *) ZIG="$PWD/$ZIG" ;; esac

MAKENSIS=$(command -v makensis || true)
if [ -z "$MAKENSIS" ]; then
  if [ ! -x "$TOOLS/nsis/makensis" ]; then
    # NSIS publishes a Windows program only. Its compiler is built here from its source, and the
    # ready-made parts that end up inside the setup program come from its Windows package.
    base="https://downloads.sourceforge.net/project/nsis/NSIS%203/$NSIS_VERSION"
    fetch "$base/nsis-$NSIS_VERSION-src.tar.bz2" nsis-src.tar.bz2 "$SUM_nsis_src"
    fetch "$base/nsis-$NSIS_VERSION.zip" nsis.zip "$SUM_nsis_zip"
    rm -rf "$TOOLS/nsis-src" "$TOOLS/nsis" "$TOOLS/nsis-zip"
    mkdir -p "$TOOLS/nsis-src" && tar -xf "$DL/nsis-src.tar.bz2" -C "$TOOLS/nsis-src" --strip-components 1
    unzip -q "$DL/nsis.zip" -d "$TOOLS/nsis-zip" && mv "$TOOLS/nsis-zip/nsis-$NSIS_VERSION" "$TOOLS/nsis"
    python3 -m venv "$TOOLS/venv" && "$TOOLS/venv/bin/pip" -q install scons
    (cd "$TOOLS/nsis-src" && "../venv/bin/scons" -s makensis VERSION="$NSIS_VERSION" \
      SKIPSTUBS=all SKIPPLUGINS=all SKIPUTILS=all SKIPMISC=all NSIS_CONFIG_CONST_DATA_PATH=no)
    cp "$TOOLS/nsis-src/build/urelease/makensis/makensis" "$TOOLS/nsis/makensis"
  fi
  MAKENSIS=$TOOLS/nsis/makensis
  export NSISDIR="$PWD/$TOOLS/nsis"
fi

# --- one setup program for each kind of Windows computer --------------------------------------
for arch in x64 arm64; do
  [ "$arch" = x64 ] && name=x86_64 || name=aarch64
  PAY=$WORK/payload-$arch
  rm -rf "$PAY" "$WORK/python-$arch" "$WORK/exe-$arch"
  mkdir -p "$PAY/app/dashboard" "$WORK/python-$arch" "$WORK/exe-$arch"

  # Python for that kind of computer
  eval "want=\$SUM_$name"
  file="cpython-$PYTHON+$RELEASE-$name-pc-windows-msvc-install_only_stripped.tar.gz"
  fetch "https://github.com/astral-sh/python-build-standalone/releases/download/$RELEASE/$file" "$file" "$want"
  tar -xzf "$DL/$file" -C "$WORK/python-$arch"
  cp "$WORK/python-$arch/python/LICENSE.txt" "$PAY/PYTHON-LICENSE.txt"
  (cd "$WORK/python-$arch/python" && rm -rf $UNUSED)
  cp -R "$WORK/python-$arch/python/." "$PAY/"

  # "Wifi ProMax.exe", with its picture and version
  cp windows/WifiProMax.ico windows/launcher.manifest "$WORK/exe-$arch/"
  commas=$(echo "$VERSION" | tr . ,),0
  sed -e "s/VERSION_COMMAS/$commas/" -e "s/\"VERSION\"/\"$VERSION\"/g" windows/launcher.rc > "$WORK/exe-$arch/launcher.rc"
  (cd "$WORK/exe-$arch" && "$ZIG" rc /fo launcher.res launcher.rc >/dev/null)
  "$ZIG" cc -target "$name-windows-gnu" -Os -s -Wl,--subsystem,windows -o "$PAY/Wifi ProMax.exe" \
    windows/launcher.c "$WORK/exe-$arch/launcher.res"
  rm -f "$PAY/Wifi ProMax.pdb"

  # the app itself: the same dashboard as everywhere, and the Windows start file
  cp windows/wifi_promax.py windows/tray.py windows/WifiProMax.ico windows/WifiProMaxTray.ico windows/WifiProMaxTrayLight.ico "$PAY/app/"
  cp dashboard/*.py dashboard/dashboard.html "$PAY/app/dashboard/"
  rm -f "$PAY/app/dashboard/platform_mac.py" "$PAY/app/dashboard/platform_linux.py"
  cp LICENSE "$PAY/LICENSE.txt"
  find "$PAY" -name __pycache__ -prune -exec rm -rf {} +

  # installer.nsi removes files by name, so nothing unexpected may sit at the top of the folder
  for item in "$PAY"/*; do
    case " $EXPECTED " in *" $(basename "$item") "*) ;; *) echo "Unexpected file: $item"; exit 1 ;; esac
  done

  OUT="dist/Wifi-ProMax-$VERSION-windows-$arch-Setup.exe"
  rm -f "$OUT"
  "$MAKENSIS" -V2 -DVERSION="$VERSION" -DARCH="$arch" -DPAYLOAD="$PWD/$PAY" -DOUTFILE="$PWD/$OUT" windows/installer.nsi
  echo "$OUT  $(du -h "$OUT" | cut -f1)"
done
