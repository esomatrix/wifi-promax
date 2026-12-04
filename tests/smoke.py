"""Starts the real dashboard on this computer for a few seconds and checks that it answers.

    python3 tests/smoke.py

It uses whatever network the computer has. It does not need Wi-Fi: without it, the
Wi-Fi parts simply come back empty. It never runs the speed test.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8799
BASE = "http://127.0.0.1:%d" % PORT


def get(path, headers=None, method="GET"):
    req = urllib.request.Request(BASE + path, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


def main():
    env = dict(os.environ, WIFITUNER_DASH_PORT=str(PORT), WIFITUNER_DATA=tempfile.mkdtemp(prefix="wifituner-smoke-"))
    proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "dashboard", "server.py")], env=env)
    try:
        for _ in range(40):
            try:
                if get("/")[0] == 200:
                    break
            except OSError:
                time.sleep(0.25)
        else:
            raise SystemExit("the dashboard did not start")

        live = None
        began = time.time()
        give_up = began + 120          # a network that ignores pings makes every reading slow
        while time.time() < give_up:
            status, body = get("/api/live", headers={"X-WifiTuner": "1"})
            assert status == 200, status
            live = json.loads(body)
            if len(live["series"]) >= 5 and time.time() - began >= 12:
                break
            time.sleep(1)

        for key in ("platform", "status", "advice", "series", "signal", "speed", "airdrop", "networks", "devices", "apps", "week"):
            assert key in live, "missing " + key
        assert live["status"]["level"] in ("starting", "smooth", "hiccup", "rough", "offline", "no_internet"), live["status"]
        assert len(live["series"]) >= 5, "expected at least 5 readings, got %d" % len(live["series"])
        assert live["speed"]["running"] is False

        # Safety guards: a request under another site's name, and a button press without the page's header.
        assert get("/api/live", headers={"Host": "example.com:%d" % PORT})[0] == 403
        assert get("/api/speedtest", method="POST")[0] == 403
        assert get("/api/device-name", method="POST")[0] == 403
        assert get("/api/apps", method="POST")[0] == 403
        assert get("/api/device-name", method="POST", headers={"X-WifiTuner": "1"})[0] == 400      # no device given
        assert get("/nothing-here")[0] == 404

        answered = sum(1 for s in live["series"] if s["ms"] is not None)
        assert live["advice"]["code"] and live["week"]["code"] in ("learning", "steady", "bad_hours")
        print("OK  platform=%s  level=%s  advice=%s  connected=%s  readings=%d (answered %d)  signal=%s  networks=%s  devices=%s" % (
            live["platform"], live["status"]["level"], live["advice"]["code"], live["connected"], len(live["series"]), answered,
            "yes" if live["signal"] else "none",
            len(live["networks"]["last"]["list"]) if live["networks"]["last"] else "none",
            len(live["devices"]["last"]["list"]) if live["devices"]["last"] else "none"))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    main()
