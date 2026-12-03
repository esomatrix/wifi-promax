"""Regression checks for the measuring service: moving to another network, readings taken
during our own tests, and starting when the port is taken. They run on any computer:

    python3 -m unittest discover -s tests -v
"""
import ipaddress
import os
import socket
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "dashboard"))
os.environ.setdefault("WIFITUNER_DATA", tempfile.mkdtemp(prefix="wifituner-test-"))

import server  # noqa: E402

HOME, CAFE = "a4:0b:0c:0d:0e:0f", "66:77:88:99:aa:bb"        # two routers


def on_network(router, gateway="192.168.1.1"):
    """Makes the computer look connected to the network of this router."""
    info = {"gateway": gateway, "iface": "en0", "ip": "192.168.1.23", "network": ipaddress.ip_network("192.168.1.0/24")}
    return mock.patch.multiple(server.P, net_info=lambda: info, arp_table=lambda _info: {gateway: router} if router else {})


def readings(ms, count=60, busy=False, start=None):
    start = start or time.time() - count
    return [{"t": start + i, "gw": ms, "net": 20.0, "busy": busy} for i in range(count)]


class FreshState(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(server, "S", server.State())
        patch.start()
        self.addCleanup(patch.stop)
        server.S.speed = None


class AnotherNetwork(FreshState):
    def at_home_with_results(self):
        with on_network(HOME):
            server.refresh_net()
        server.S.samples.extend(readings(5.0))
        server.S.speed = {"down": 2.0, "up": 1.0, "at": time.time(), "net": HOME}       # slow enough to blame the provider
        server.S.devices = {"at": time.time(), "rev": 0, "list": [
            {"id": "", "ip": "192.168.1.23", "name": "Mac", "kind": "this", "private": False, "label": "", "named": False, "new": False}]}
        server.S.networks = {"at": time.time(), "mine": "Home", "channel": 40, "sharing": 0, "list": []}
        server.S.scanned_once = server.S.devices_once = True

    def test_results_stay_while_on_the_same_network(self):
        self.at_home_with_results()
        with on_network(HOME):
            server.refresh_net()
            now = server.snapshot()
        self.assertEqual(now["advice"]["code"], "provider_slow")
        self.assertEqual(now["speed"]["last"]["down"], 2.0)
        self.assertNotIn("net", now["speed"]["last"])               # the router's address is not sent to the page
        self.assertIsNotNone(now["devices"]["last"])

    def test_moving_forgets_devices_readings_and_speed(self):
        self.at_home_with_results()
        with on_network(CAFE):
            server.refresh_net()
            server.S.samples.extend(readings(5.0))
            now = server.snapshot()
        self.assertIsNone(now["devices"]["last"])
        self.assertIsNone(now["networks"]["last"])
        self.assertIsNone(now["speed"]["last"])
        self.assertEqual(now["advice"]["code"], "all_good")         # not "provider_slow" from the speed measured at home
        self.assertFalse(server.S.scanned_once or server.S.devices_once)    # both lists are made again

    def test_speed_comes_back_with_the_network(self):
        self.at_home_with_results()
        for router in (CAFE, HOME):
            with on_network(router):
                server.refresh_net()
                now = server.snapshot()
        self.assertEqual(now["speed"]["last"]["down"], 2.0)

    def test_a_short_drop_or_a_silent_router_is_not_a_move(self):
        self.at_home_with_results()
        with mock.patch.object(server, "ping_once", lambda host: None):
            for router in (None, HOME):                             # the router does not give its address, then does
                with on_network(router):
                    server.refresh_net()
                self.assertEqual(server.S.net_id, HOME)
        with mock.patch.object(server.P, "net_info", lambda: {}):   # Wi-Fi off for a moment
            server.refresh_net()
        with on_network(HOME):
            server.refresh_net()
        self.assertIsNotNone(server.S.devices)

    def test_a_list_that_arrives_after_moving_is_dropped(self):
        self.at_home_with_results()
        with on_network(CAFE):
            server.refresh_net()
        found = {"at": time.time(), "rev": 0, "list": []}
        with mock.patch.object(server, "find_devices", lambda info, net_id: found), \
                mock.patch.object(server.P, "scan_networks", lambda here: {"current_channel": 1, "networks": []}), \
                mock.patch.object(server.time, "sleep", lambda s: None):
            server.devices_job(server.S.net, HOME)                  # both were started at home
            server.scan_job(HOME)
            self.assertIsNone(server.S.devices)
            self.assertIsNone(server.S.networks)
            server.devices_job(server.S.net, CAFE)
            server.scan_job(CAFE)
        self.assertIs(server.S.devices, found)
        self.assertIsNotNone(server.S.networks)

    def test_lists_wait_for_the_old_ones_to_finish(self):
        self.at_home_with_results()
        server.S.scan_running = server.S.devices_running = True     # both still running for the home network
        with on_network(CAFE), mock.patch.object(server.threading, "Thread") as thread:
            server.refresh_net()
            server.start_lists()
            self.assertFalse(server.S.scanned_once)                  # not given up: tried again next second
            thread.assert_not_called()
            server.S.scan_running = False                            # the old scan ended; its list was dropped
            server.start_lists()
            self.assertTrue(server.S.scanned_once and server.S.scan_running)
            self.assertEqual(thread.call_args.kwargs["args"], (CAFE,))
            server.S.scan_running = False
            server.start_lists()
            self.assertFalse(server.S.devices_once)                  # the old device search is still running
            server.S.devices_running = False
            server.start_lists()
            self.assertTrue(server.S.devices_once and server.S.devices_running)
            self.assertEqual(thread.call_args.kwargs["args"][1], CAFE)

    def test_a_speed_result_remembers_its_network(self):
        with on_network(HOME):
            server.refresh_net()
        with mock.patch.object(server, "speed_test", lambda: {"down": 40.0, "up": 9.0, "at": 1.0}), \
                mock.patch.object(server, "save_state", lambda: None):
            server.speedtest_job()
        self.assertEqual(server.S.speed["net"], HOME)
        with open(server.STATE_FILE, "w") as f:                     # a result saved by an older version has no network
            f.write('{"down": 3.0, "up": 1.0, "at": 5.0}')
        self.addCleanup(os.unlink, server.STATE_FILE)
        server.S.speed = server.load_state()[0]
        self.assertIsNone(server.speed_here(HOME))


class BusyReadings(FreshState):
    def verdict(self, samples):
        server.S.samples.extend(samples)
        with on_network(HOME):
            server.refresh_net()
            return server.snapshot()

    def test_stalls_during_our_own_tests_do_not_count(self):
        start = time.time() - 60
        now = self.verdict(readings(5.0, 40, start=start) + readings(None, 20, busy=True, start=start + 40))
        self.assertEqual(now["status"]["level"], "smooth")
        self.assertEqual((now["status"]["hiccups"], now["status"]["lost"], now["status"]["steady_pct"]), (0, 0, 100))
        self.assertEqual(now["advice"]["code"], "all_good")
        self.assertEqual(sum(1 for s in now["series"] if s["busy"]), 20)       # they are still on the chart

    def test_real_stalls_still_count(self):
        start = time.time() - 60
        now = self.verdict(readings(5.0, 40, start=start) + readings(None, 20, start=start + 40))
        self.assertEqual(now["status"]["level"], "rough")
        self.assertEqual(now["status"]["lost"], 20)

    def test_no_verdict_from_busy_readings_alone(self):
        self.assertEqual(self.verdict(readings(None, 30, busy=True))["status"]["level"], "starting")


class Starting(unittest.TestCase):
    def setUp(self):
        self.browser = mock.patch.object(server.webbrowser, "open").start()
        mock.patch.object(server, "sampler", lambda: None).start()
        mock.patch.object(server, "save_state", lambda: None).start()
        mock.patch.object(server.H, "save", lambda: None).start()
        mock.patch.object(server.signal, "signal").start()
        mock.patch.object(server.Server, "serve_forever", lambda httpd: httpd.server_close()).start()
        mock.patch("builtins.print").start()
        self.addCleanup(mock.patch.stopall)

    def taken_port(self, by):
        """A port that is in use, by something else or by another copy of the dashboard."""
        holder = socket.socket() if by == "other" else server.Server(("127.0.0.1", 0), server.Handler)
        if by == "other":
            holder.bind(("127.0.0.1", 0))
            holder.listen(1)
            port = holder.getsockname()[1]
        else:
            port = holder.server_address[1]
            server.threading.Thread(target=holder.handle_request, daemon=True).start()
        self.addCleanup(holder.close if by == "other" else holder.server_close)
        mock.patch.object(server, "PORT", port).start()
        return port

    def start(self, *args):
        with mock.patch.object(sys, "argv", ["server.py"] + list(args)):
            return server.main()

    def test_port_taken_by_something_else(self):
        self.taken_port("other")
        self.assertEqual(self.start("--open"), 1)
        self.browser.assert_not_called()                # no browser on a page that is not ours

    def test_port_taken_by_another_copy(self):
        port = self.taken_port("copy")
        self.assertEqual(self.start("--open"), 0)
        self.browser.assert_called_once_with("http://127.0.0.1:%d/" % port)

    def test_other_start_failures_are_reported(self):
        with mock.patch.object(server, "Server", side_effect=PermissionError("not allowed")):
            self.assertEqual(self.start("--open"), 1)
        self.browser.assert_not_called()

    def test_the_app_gets_a_free_port(self):
        port = self.taken_port("other")
        with mock.patch.object(server.threading, "Thread"):
            self.assertEqual(self.start("--app"), 0)
        self.assertNotEqual(server.PORT, port)
        self.browser.assert_not_called()                # the app shows the page in its own window

    def test_a_free_port_starts_normally(self):
        probe = socket.socket()
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        probe.close()
        with mock.patch.object(server, "PORT", port):
            self.assertEqual(self.start("--open"), 0)
        self.browser.assert_called_once_with("http://127.0.0.1:%d/" % port)


if __name__ == "__main__":
    unittest.main()
