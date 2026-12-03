#!/bin/sh
# Builds "Wifi ProMax.app" and a disk image of it in dist/. Needs a Mac with Apple's command line tools:
#   sh mac/build.sh
# The app carries its own Python and a built copy of the Wi-Fi scan helper, so the person who gets it
# needs neither Python nor Apple's tools. It runs on Apple and Intel Macs, macOS 11 or newer.
# It is signed "ad hoc": without a paid Apple Developer ID, a downloaded copy is stopped by the Mac
# the first time, until it is allowed in System Settings > Privacy & Security.
set -eu
cd "$(dirname "$0")/.."

VERSION=1.3.0
BUILD=${BUILD:-1}
# Python from https://github.com/astral-sh/python-build-standalone, checked against these SHA-256 sums.
PYTHON=3.12.16
RELEASE=20261201
SUM_aarch64=36a3944fac60849b70a557f7b3ae6bbe71ffd8776a903b836e9517067de83f65
SUM_x86_64=67787e702e1deee0e5b718668371b122ae3df669298890c47a5a1b03874b1607
# Parts of Python the dashboard never uses.
UNUSED="lib/libpython3.12.dylib lib/libtcl* lib/tcl* lib/tk* lib/itcl* lib/thread* lib/pkgconfig include share
  bin/2to3* bin/idle* bin/pip* bin/pydoc* bin/*-config
  lib/python3.12/site-packages lib/python3.12/ensurepip lib/python3.12/idlelib lib/python3.12/tkinter
  lib/python3.12/turtledemo lib/python3.12/lib2to3 lib/python3.12/pydoc_data lib/python3.12/config-3.12-darwin
  lib/python3.12/lib-dynload/_tkinter*"

APP="dist/Wifi ProMax.app"
INSIDE="$APP/Contents/Resources"
WORK=build/mac
rm -rf "$APP" "$WORK"
mkdir -p "$APP/Contents/MacOS" "$INSIDE/dashboard" "$WORK" build/python

for arch in arm64 x86_64; do
  # the app and the scan helper, once for each kind of Mac
  swiftc -O -target "$arch-apple-macos11" -o "$WORK/app-$arch" mac/WifiProMax.swift
  swiftc -O -target "$arch-apple-macos11" -o "$WORK/scan-$arch" dashboard/scan.swift

  # Python for that kind of Mac
  [ "$arch" = arm64 ] && name=aarch64 || name=x86_64
  file="cpython-$PYTHON+$RELEASE-$name-apple-darwin-install_only_stripped.tar.gz"
  [ -f "build/python/$file" ] || curl -fsSL --proto '=https' -o "build/python/$file" \
    "https://github.com/astral-sh/python-build-standalone/releases/download/$RELEASE/$file"
  eval "want=\$SUM_$name"
  [ "$(shasum -a 256 "build/python/$file" | cut -d' ' -f1)" = "$want" ] || { echo "Wrong checksum: $file"; exit 1; }
  mkdir "$WORK/python-$arch"
  tar -xzf "build/python/$file" -C "$WORK/python-$arch"
  (cd "$WORK/python-$arch/python" && rm -rf $UNUSED)
  mv "$WORK/python-$arch/python" "$INSIDE/python-$arch"
done

lipo -create "$WORK/app-arm64" "$WORK/app-x86_64" -output "$APP/Contents/MacOS/Wifi ProMax"
lipo -create "$WORK/scan-arm64" "$WORK/scan-x86_64" -output "$INSIDE/dashboard/wifi-scan"
cp dashboard/*.py dashboard/dashboard.html "$INSIDE/dashboard/"
cp LICENSE "$INSIDE/LICENSE.txt"
cp "$INSIDE/python-arm64/lib/python3.12/LICENSE.txt" "$INSIDE/PYTHON-LICENSE.txt"
cp mac/AppIcon.icns "$INSIDE/AppIcon.icns"
sed -e "s/VERSION/$VERSION/" -e "s/BUILD/$BUILD/" mac/Info.plist > "$APP/Contents/Info.plist"
find "$APP" -name __pycache__ -prune -exec rm -rf {} +

codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"

# the disk image: the app next to a shortcut to the Applications folder
IMAGE="dist/Wifi-ProMax-$VERSION-mac.dmg"
mkdir "$WORK/image"
cp -R "$APP" "$WORK/image/"
ln -s /Applications "$WORK/image/Applications"
rm -f "$IMAGE"
hdiutil create -quiet -volname "Wifi ProMax" -srcfolder "$WORK/image" -format UDZO "$IMAGE"
echo "$APP  $(du -sh "$APP" | cut -f1)"
echo "$IMAGE  $(du -h "$IMAGE" | cut -f1)"
