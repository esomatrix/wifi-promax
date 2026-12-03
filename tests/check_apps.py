"""Downloads at a known speed and checks that this computer's app list sees it.

    python3 tests/check_apps.py

It downloads 10 MB from Cloudflare's speed test.
"""
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "dashboard"))
import server  # noqa: E402

LIMIT_KB, WARM_UP_S = 1000, 2               # 1000 KB/s is 8.2 Mbps
URL = "https://speed.cloudflare.com/__down?bytes=10000000"


def main():
    curl = subprocess.Popen([shutil.which("curl"), "-s", "-f", "--limit-rate", "%dk" % LIMIT_KB, "-o", os.devnull, URL])
    try:
        time.sleep(WARM_UP_S)
        if curl.poll() is not None:
            raise SystemExit("the test download did not start")
        checked = server.check_apps()
    finally:
        curl.kill()
    print(checked)
    found = [a for a in checked["list"] if "curl" in a["name"].lower()]
    assert found, "the download was not seen"
    if checked["seconds"]:
        assert 6 <= found[0]["down"] <= 11, "measured %s Mbps, expected about 8" % found[0]["down"]
    print("OK  %s" % found[0])


if __name__ == "__main__":
    main()
