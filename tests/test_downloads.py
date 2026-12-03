"""Builds the download packages, unpacks the one for this computer and starts it the way a person would.

    python3 tests/test_downloads.py
"""
import os
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "downloads"))
import build

PORT = 8798
SYSTEM = {"darwin": "mac", "win32": "windows"}.get(sys.platform, "linux")


def check_contents(system, path):
    with zipfile.ZipFile(path) as z:
        names = {n.split("/", 1)[1] for n in z.namelist()}
        start = build.PACKAGES[system][1]
        for need in (start, "Read me first.txt", "LICENSE.txt", "dashboard/server.py", "dashboard/dashboard.html"):
            assert need in names, "%s package has no %s" % (system, need)
        mode = z.getinfo("%s/%s" % (build.FOLDER, start)).external_attr >> 16
        assert mode & 0o100, "the start file cannot be opened"
        data = z.read("%s/%s" % (build.FOLDER, start))
        assert (b"\r\n" in data) == (system == "windows"), "wrong line endings in the %s start file" % system


def main():
    paths = {s: build.build(s) for s in build.PACKAGES}
    for system, path in paths.items():
        check_contents(system, path)

    where = tempfile.mkdtemp(prefix="wifi promax test ")         # a space in the path, as many people have
    if SYSTEM == "windows":
        with zipfile.ZipFile(paths[SYSTEM]) as z:
            z.extractall(where)
    else:
        subprocess.run(["unzip", "-q", paths[SYSTEM], "-d", where], check=True)
    start = os.path.join(where, build.FOLDER, build.PACKAGES[SYSTEM][1])
    env = dict(os.environ, WIFITUNER_DASH_PORT=str(PORT), WIFITUNER_DATA=tempfile.mkdtemp(), BROWSER="true")
    if SYSTEM == "windows":
        cmd, extra = ["cmd", "/c", start], {}
    else:                                                       # the Mac file is started directly, which needs its mark
        cmd, extra = ([start] if SYSTEM == "mac" else ["sh", start]), {"start_new_session": True}
    proc = subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL, **extra)
    try:
        for _ in range(120):
            try:
                with urllib.request.urlopen("http://127.0.0.1:%d/" % PORT, timeout=5) as r:
                    assert r.status == 200
                    break
            except OSError:
                assert proc.poll() is None, "the start file stopped by itself"
                time.sleep(0.5)
        else:
            raise SystemExit("the package did not start")
        print("OK  three packages built, and the %s one starts" % SYSTEM)
    finally:
        if SYSTEM == "windows":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
        else:
            os.killpg(proc.pid, signal.SIGKILL)


if __name__ == "__main__":
    main()
