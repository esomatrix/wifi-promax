"""Makes the three download packages, one for each system, in dist/.

    python3 downloads/build.py
"""
import os
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
FOLDER = "Wifi ProMax"
PACKAGES = {                    # system: (start file here, its name in the package, Windows line endings)
    "mac": ("start-dashboard.command", "Start Wifi ProMax.command", False),
    "windows": ("start-dashboard.bat", "Start Wifi ProMax.bat", True),
    "linux": ("start-dashboard.sh", "start-wifi-promax.sh", False),
}
STAMP = (2026, 12, 3, 0, 0, 0)          # a fixed date, so the same files always make the same package


def text_bytes(path, windows):
    with open(path, encoding="utf-8") as f:     # any line ending is read as a plain one
        text = f.read()
    data = text.replace("\n", "\r\n" if windows else "\n").encode("utf-8")
    # Notepad reads Arabic and Swedish correctly when a text file starts with this mark.
    return b"\xef\xbb\xbf" + data if windows and path.endswith(".txt") else data


def add(z, name, data, runnable=False):
    info = zipfile.ZipInfo("%s/%s" % (FOLDER, name), STAMP)
    info.create_system = 3                      # keeps the "can be opened" mark that Mac and Linux need
    info.external_attr = (0o100755 if runnable else 0o100644) << 16
    info.compress_type = zipfile.ZIP_DEFLATED
    z.writestr(info, data)


def build(system):
    start, start_name, windows = PACKAGES[system]
    os.makedirs(DIST, exist_ok=True)
    out = os.path.join(DIST, "wifi-promax-%s.zip" % system)
    with zipfile.ZipFile(out, "w") as z:
        add(z, start_name, text_bytes(os.path.join(ROOT, start), windows), runnable=True)
        add(z, "Read me first.txt", text_bytes(os.path.join(ROOT, "downloads", "read-me-%s.txt" % system), windows))
        add(z, "LICENSE.txt", text_bytes(os.path.join(ROOT, "LICENSE"), False))
        folder = os.path.join(ROOT, "dashboard")
        for name in sorted(os.listdir(folder)):
            if name.endswith((".py", ".html", ".swift")):
                add(z, "dashboard/" + name, text_bytes(os.path.join(folder, name), False))
    return out


if __name__ == "__main__":
    for system in PACKAGES:
        path = build(system)
        print("%s  %d KB" % (os.path.relpath(path, ROOT), os.path.getsize(path) // 1024))
