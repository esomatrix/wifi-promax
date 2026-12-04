"""Regression checks: a router that ignores pings, old speed tests, Russian ping replies,
channel numbers shared between bands, saving from several threads, other websites, a Mac with a VPN
and building the Linux package on Windows."""
import importlib.util
import json
import os
import pathlib
import tarfile
import tempfile
import threading
import time
import unittest
import urllib.request
from unittest import mock

from test_server import HOME, ROOT, FreshState, on_network, readings, server   # sets the import path

import memory  # noqa: E402
import platform_mac  # noqa: E402
import platform_win  # noqa: E402


class SilentRouter(FreshState):
    def look(self, net_ms, heard=False):
        with on_network(HOME):
            server.refresh_net()
        server.S.gw_heard = heard
        server.S.samples.extend(dict(s, net=net_ms) for s in readings(None))
        return server.snapshot()

    def test_working_internet_is_not_rough(self):
        now = self.look(20.0)
        self.assertTrue(now["status"]["router_silent"])
        self.assertEqual((now["status"]["level"], now["status"]["lost"]), ("smooth", 0))
        self.assertEqual(now["advice"]["code"], "all_good")

    def test_slow_internet_still_shows(self):
        self.assertEqual(self.look(400.0)["status"]["level"], "rough")

    def test_a_router_that_used_to_answer_is_still_judged(self):
        self.assertEqual(self.look(20.0, heard=True)["status"]["level"], "rough")

    def test_no_stalls_are_remembered_for_it(self):
        with on_network(HOME), mock.patch.object(server, "ping_once", lambda host: None), \
                mock.patch.object(server.H, "add") as add, mock.patch.object(server.H, "save"), \
                mock.patch.object(server.time, "sleep"):
            server.quiet_check()
        add.assert_not_called()


class OldSpeedTest(FreshState):
    def advice(self, age):
        with on_network(HOME):
            server.refresh_net()
        server.S.samples.extend(readings(5.0))
        server.S.speed = {"down": 2.0, "up": 1.0, "at": time.time() - age, "net": HOME}
        return server.snapshot()

    def test_a_fresh_result_is_advised_on(self):
        self.assertEqual(self.advice(60)["advice"]["code"], "provider_slow")

    def test_an_old_result_is_shown_but_not_advised_on(self):
        now = self.advice(2 * 24 * 3600)
        self.assertEqual(now["advice"]["code"], "all_good")
        self.assertEqual(now["speed"]["last"]["down"], 2.0)


class RussianWindows(unittest.TestCase):
    def test_ping_reply(self):
        self.assertEqual(platform_win.parse_ping("число байт=32 время=5мс TTL=64"), 5.0)
        self.assertEqual(platform_win.parse_ping("число байт=32 время<1мс TTL=64"), 1.0)


class WindowsScan(unittest.TestCase):
    def test_a_fresh_scan_is_asked_for_before_the_list_is_read(self):
        steps = []
        with mock.patch.object(platform_win, "request_scan", lambda: steps.append("scan") or True),                 mock.patch.object(platform_win.time, "sleep", lambda s: steps.append("wait")),                 mock.patch.object(platform_win, "run", lambda cmd, timeout=5: steps.append("list") or ""):
            platform_win.scan_networks(".")
        self.assertEqual(steps[:3], ["scan", "wait", "list"])


class Bands(unittest.TestCase):
    def group(self, band, *others):
        found = [{"name": "me", "channel": 37, "band": "6 GHz", "rssi": -50}]
        found += [{"name": "n", "channel": c, "band": b, "rssi": r} for c, b, r in others]
        return server.group_networks({"current_channel": 37, "current_band": band, "current_name": "me",
                                      "networks": found})

    def test_same_number_on_another_band_is_not_shared(self):
        self.assertEqual(self.group("6 GHz", (37, "5 GHz", -50))["sharing"], 0)

    def test_same_band_is_shared(self):
        self.assertEqual(self.group("6 GHz", (37, "6 GHz", -50))["sharing"], 1)

    def test_strength_is_that_of_the_shared_radio(self):
        self.assertEqual(self.group("6 GHz", (37, "6 GHz", -85), (1, "2.4 GHz", -40))["sharing"], 0)

    def test_unknown_band_compares_numbers_only(self):
        self.assertEqual(self.group(None, (37, "5 GHz", -50))["sharing"], 1)


class OtherWebsites(FreshState):
    def poll(self, headers):
        httpd = server.Server(("127.0.0.1", 0), server.Handler)
        self.addCleanup(httpd.server_close)
        port = httpd.server_address[1]
        threading.Thread(target=httpd.handle_request, daemon=True).start()
        with mock.patch.object(server, "PORT", port), mock.patch.object(server, "DEMO", None), \
                mock.patch.object(server, "snapshot", lambda: {}):
            request = urllib.request.Request("http://127.0.0.1:%d/api/live" % port, headers=headers)
            urllib.request.urlopen(request, timeout=5).close()
        return server.S.last_poll

    def test_a_bare_request_does_not_start_measuring(self):
        self.assertEqual(self.poll({}), 0.0)

    def test_the_page_does(self):
        self.assertGreater(self.poll({"X-WifiTuner": "1"}), 0.0)


class MacVpn(unittest.TestCase):
    def test_the_router_behind_the_vpn_is_found(self):
        table = ("Destination        Gateway            Flags      Netif Expire\n"
                 "default            link#17            UCSg       utun3\n"
                 "default            192.168.1.1        UGScIg     en0\n")
        self.assertEqual(platform_mac.parse_netstat_route(table), ("192.168.1.1", "en0"))

        def run(cmd, timeout=5):
            if cmd[0].endswith("route"):
                return "  interface: utun3\n"
            if cmd[0].endswith("netstat"):
                return table
            return "inet 192.168.1.23 netmask 0xffffff00" if cmd[1] == "en0" else ""

        with mock.patch.object(platform_mac, "run", run):
            info = platform_mac.net_info()
        self.assertEqual((info["gateway"], info["iface"], info["ip"]), ("192.168.1.1", "en0", "192.168.1.23"))


class LinuxPackageFromWindows(unittest.TestCase):
    def test_windows_line_endings_are_removed(self):
        spec = importlib.util.spec_from_file_location("linux_build", os.path.join(ROOT, "linux", "build.py"))
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        script = pathlib.Path(tempfile.mkdtemp()) / "wifi-promax"
        script.write_bytes(b"#!/bin/sh\r\nexit 0\r\n")
        with tarfile.open(str(script) + ".tar", "w") as archive:
            build.add_text(archive, script, "usr/bin/wifi-promax", 0o755)
        with tarfile.open(str(script) + ".tar") as archive:
            data = archive.extractfile(archive.getmembers()[0]).read()
        self.assertEqual(data, b"#!/bin/sh\nexit 0\n")


class Saving(unittest.TestCase):
    def test_threads_do_not_lose_writes(self):
        folder = tempfile.mkdtemp()
        path, failed, real = os.path.join(folder, "d.json"), [], os.replace

        def replace(a, b):
            try:
                real(a, b)
            except OSError:
                failed.append(a)
                raise

        def write(n):
            for _ in range(100):
                memory._save(path, {"k": "x" * (n * 5000)})

        with mock.patch.object(memory.os, "replace", replace):
            threads = [threading.Thread(target=write, args=(n,)) for n in (1, 2, 3)]
            for th in threads:
                th.start()
            for th in threads:
                th.join()
        self.assertEqual(failed, [])
        with open(path, encoding="utf-8") as f:
            json.load(f)
        self.assertEqual(os.listdir(folder), ["d.json"])


if __name__ == "__main__":
    unittest.main()
