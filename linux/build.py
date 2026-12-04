"""Build Wifi ProMax .deb packages, including a checked, relocatable CPython runtime."""

import argparse
import hashlib
import io
from pathlib import Path, PurePosixPath
import shutil
import tarfile
import tempfile
import urllib.request


SOURCE = Path(__file__).resolve().parent
DEFAULT_ROOT = SOURCE.parent
VERSION = "1.3.0"
PYTHON_VERSION = "3.12.16"
PYTHON_RELEASE = "20261201"
ARCHITECTURES = {
    "amd64": ("x86_64", "9c494efad4224aa6f6ed2e0083ff26abd2a743c6698451fd99758974b453a617"),
    "arm64": ("aarch64", "75e8448caee1ad84d8ed3b923e7f48046da746b5f944acc9ff0834b5d27d4f67"),
}
INSTALL_ROOT = PurePosixPath("usr/lib/wifi-promax")
RUNTIME_OMIT = {
    "include", "share", "lib/pkgconfig", "lib/python3.12/site-packages", "lib/python3.12/ensurepip",
    "lib/python3.12/config-3.12-x86_64-linux-gnu", "lib/python3.12/config-3.12-aarch64-linux-gnu",
    "lib/python3.12/idlelib", "lib/python3.12/lib2to3", "lib/python3.12/turtledemo",
}


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def runtime_file(machine, expected_digest, cache):
    cached = cache / f"cpython-{PYTHON_VERSION}-{machine}.tar.gz"
    if cached.is_file() and sha256(cached) == expected_digest:
        return cached
    url = (
        "https://github.com/astral-sh/python-build-standalone/releases/download/"
        f"{PYTHON_RELEASE}/cpython-{PYTHON_VERSION}%2B{PYTHON_RELEASE}-{machine}"
        "-unknown-linux-gnu-install_only_stripped.tar.gz"
    )
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as temp:
        downloaded = Path(temp) / cached.name
        with urllib.request.urlopen(url, timeout=60) as remote, downloaded.open("wb") as local:
            shutil.copyfileobj(remote, local)
        if sha256(downloaded) != expected_digest:
            raise ValueError(f"Unexpected SHA-256 for {cached.name}")
        downloaded.replace(cached)
    return cached


def archive_entry(data, name, mode):
    entry = tarfile.TarInfo("./" + str(name))
    entry.size = len(data)
    entry.mode = mode
    return entry, io.BytesIO(data)


def add_file(archive, path, name, mode=0o644):
    archive.addfile(*archive_entry(path.read_bytes(), name, mode))


def add_text(archive, path, name, mode=0o644):
    """For files Linux reads: a Windows checkout may have given them line endings that break them."""
    archive.addfile(*archive_entry(path.read_bytes().replace(b"\r\n", b"\n"), name, mode))


def add_runtime(archive, runtime):
    with tarfile.open(runtime, "r|gz") as upstream:
        for entry in upstream:
            path = PurePosixPath(entry.name)
            if path.is_absolute() or ".." in path.parts or path.parts[0] != "python":
                raise ValueError(f"Unexpected path in the Python archive: {path}")
            relative = path.relative_to("python")
            if any(relative == skipped or skipped in relative.parents for skipped in map(PurePosixPath, RUNTIME_OMIT)):
                continue
            if relative.parent == PurePosixPath("bin") and relative.name not in {"python", "python3", "python3.12"}:
                continue
            entry.name = "./" + str(INSTALL_ROOT / path)
            entry.uid = entry.gid = entry.mtime = 0
            entry.uname = entry.gname = "root"
            entry.pax_headers = {}
            if entry.islnk():
                entry.linkname = "./" + str(INSTALL_ROOT / entry.linkname)
            archive.addfile(entry, upstream.extractfile(entry) if entry.isreg() else None)


def data_archive(dest, runtime, root):
    with tarfile.open(dest, "w:xz", format=tarfile.GNU_FORMAT, preset=3) as archive:
        add_runtime(archive, runtime)
        add_text(archive, SOURCE / "launcher.py", INSTALL_ROOT / "launcher.py")
        add_text(archive, SOURCE / "wifi-promax", "usr/bin/wifi-promax", 0o755)
        desktop = "io.github.esomatrix.WifiProMax"
        add_text(archive, SOURCE / f"{desktop}.desktop", f"usr/share/applications/{desktop}.desktop")
        add_file(archive, root / "docs" / "icon.png", f"usr/share/pixmaps/{desktop}.png")
        add_file(archive, root / "LICENSE", "usr/share/doc/wifi-promax/copyright")
        dashboard = root / "dashboard"
        for path in sorted([*dashboard.glob("*.py"), dashboard / "dashboard.html"]):
            add_text(archive, path, INSTALL_ROOT / "dashboard" / path.name)
        return (sum(item.size for item in archive.getmembers()) + 1023) // 1024


def control_archive(dest, architecture, installed_kib):
    control = f"""Package: wifi-promax
Version: {VERSION}
Section: net
Priority: optional
Architecture: {architecture}
Maintainer: Wifi ProMax contributors <esomatrix@users.noreply.github.com>
Installed-Size: {installed_kib}
Depends: libc6 (>= 2.17), iproute2, iputils-ping, curl, xdg-utils, libx11-6, libxext6, libxft2, libxrender1, libfontconfig1
Suggests: network-manager, iw, avahi-utils
Homepage: https://esomatrix.github.io/wifi-promax/
Description: Local Wi-Fi diagnostics dashboard
 Measures Wi-Fi responsiveness, checks nearby networks, and shows
 information about the current connection in a local browser dashboard.
 Includes Python and a desktop launcher.
"""
    with tarfile.open(dest, "w:gz", format=tarfile.GNU_FORMAT) as archive:
        archive.addfile(*archive_entry(control.encode(), "control", 0o644))


def add_ar_member(output, source):
    size = source.stat().st_size
    header = f"{source.name:<16}{0:<12}{0:<6}{0:<6}{'100644':<8}{size:<10}`\n"
    output.write(header.encode("ascii"))
    with source.open("rb") as stream:
        shutil.copyfileobj(stream, output)
    if size % 2:
        output.write(b"\n")


def build(architecture, root, cache, output):
    runtime = runtime_file(*ARCHITECTURES[architecture], cache)
    package = output / f"wifi-promax_{VERSION}_{architecture}.deb"
    with tempfile.TemporaryDirectory(dir=output) as directory:
        temp = Path(directory)
        binary = temp / "debian-binary"
        control = temp / "control.tar.gz"
        data = temp / "data.tar.xz"
        binary.write_bytes(b"2.0\n")
        installed_kib = data_archive(data, runtime, root)
        control_archive(control, architecture, installed_kib)
        finished = temp / package.name
        with finished.open("wb") as archive:
            archive.write(b"!<arch>\n")
            for member in (binary, control, data):
                add_ar_member(archive, member)
        finished.replace(package)
    return package


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arch", action="append", choices=ARCHITECTURES)
    parser.add_argument("--source", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--cache", type=Path, default=DEFAULT_ROOT / "build" / "linux-python")
    parser.add_argument("--output", type=Path, default=DEFAULT_ROOT / "dist")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    for arch in args.arch or ARCHITECTURES:
        print(build(arch, args.source, args.cache, args.output), flush=True)


if __name__ == "__main__":
    main()
