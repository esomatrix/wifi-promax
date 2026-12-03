"""Tests for the dashboard's text readers and decisions. They run on any computer:

    python3 -m unittest discover -s tests -v

The Windows samples below follow the documented output of ping, route, arp and netsh.
They are not captures from a real Windows computer. If you have one, replacing them
with real captures (names removed) is a very welcome contribution.
"""
import ipaddress
import json
import os
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "dashboard"))
os.environ["WIFITUNER_DATA"] = tempfile.mkdtemp(prefix="wifituner-test-")

import advice  # noqa: E402
import demo  # noqa: E402
import memory  # noqa: E402
import platform_linux as linux  # noqa: E402
import platform_mac as mac  # noqa: E402
import platform_win as win  # noqa: E402
import server  # noqa: E402
import util  # noqa: E402


class Util(unittest.TestCase):
    def test_signal_words(self):
        self.assertEqual(util.signal_word(-50), ("strong", 4))
        self.assertEqual(util.signal_word(-60), ("good", 3))
        self.assertEqual(util.signal_word(-70), ("weak", 2))
        self.assertEqual(util.signal_word(-85), ("poor", 1))

    def test_quality_to_rssi(self):
        self.assertEqual(util.quality_to_rssi(100), -50)
        self.assertEqual(util.quality_to_rssi(0), -100)
        self.assertEqual(util.quality_to_rssi(250), -50)

    def test_names_are_made_plain(self):
        self.assertEqual(util.clean_name("Cafe\x00\x1b[31m Wi-Fi\n"), "Cafe[31m Wi-Fi")
        self.assertEqual(len(util.clean_name("x" * 100, 32)), 32)

    def test_band(self):
        self.assertEqual(util.band_for_channel(6), "2.4 GHz")
        self.assertEqual(util.band_for_channel(40), "5 GHz")


class Mac(unittest.TestCase):
    def test_ping(self):
        self.assertEqual(mac.parse_ping("64 bytes from 192.168.1.1: icmp_seq=0 ttl=64 time=5.123 ms"), 5.1)
        self.assertIsNone(mac.parse_ping("Request timeout for icmp_seq 0"))
        self.assertIsNone(mac.parse_ping(""))

    def test_route_and_address(self):
        route = "   route to: default\n    gateway: 192.168.1.1\n  interface: en0\n      flags: <UP,GATEWAY>\n"
        self.assertEqual(mac.parse_route(route), ("192.168.1.1", "en0"))
        self.assertEqual(mac.parse_route("route: writing to routing socket: not in table"), (None, None))
        ifc = "en0: flags=8863<UP> mtu 1500\n\tinet 192.168.1.23 netmask 0xffffff00 broadcast 192.168.1.255\n"
        self.assertEqual(mac.parse_ifconfig(ifc), ("192.168.1.23", 24))

    def test_signal(self):
        data = {"SPAirPortDataType": [{"spairport_airport_interfaces": [
            {"_name": "awdl0"},
            {"_name": "en0", "spairport_current_network_information": {
                "_name": "Example", "spairport_network_channel": "40 (5GHz, 80MHz)",
                "spairport_signal_noise": "-51 dBm / -93 dBm"}}]}]}
        sig = mac.parse_airport(json.dumps(data))
        self.assertEqual((sig["rssi"], sig["noise"], sig["band"], sig["channel"], sig["label"]),
                         (-51, -93, "5 GHz", "40", "strong"))
        self.assertNotIn("Example", json.dumps(sig))       # the network name is not passed on
        self.assertIsNone(mac.parse_airport("not json"))
        self.assertIsNone(mac.parse_airport(json.dumps({"SPAirPortDataType": [{}]})))

    def test_arp(self):
        text = ("? (192.168.1.1) at a4:b:c:d:e:f on en0 ifscope [ethernet]\n"
                "? (192.168.1.9) at (incomplete) on en0 ifscope [ethernet]\n"
                "? (10.0.0.5) at aa:bb:cc:dd:ee:ff on en5 ifscope [ethernet]\n")
        self.assertEqual(mac.parse_arp(text, "en0"), {"192.168.1.1": "a4:0b:0c:0d:0e:0f"})

    def test_names_and_airdrop(self):
        self.assertEqual(mac.parse_mdns("Living-Room-TV.local.\n"), "Living Room TV")
        self.assertEqual(mac.parse_mdns(";; connection timed out; no servers could be reached\n"), "")
        self.assertEqual(mac.parse_awdl("awdl0: flags=8863<UP,BROADCAST,RUNNING> mtu 1500\n\tstatus: active\n"), "on")
        self.assertEqual(mac.parse_awdl("awdl0: flags=8822<BROADCAST,SMART> mtu 1500\n\tstatus: inactive\n"), "off")
        self.assertEqual(mac.parse_awdl(""), "unknown")


WIN_ROUTE = """===========================================================================
Interface List
 12...aa bb cc dd ee ff ......Intel(R) Wi-Fi 6 AX201 160MHz
  1...........................Software Loopback Interface 1
===========================================================================

IPv4 Route Table
===========================================================================
Active Routes:
Network Destination        Netmask          Gateway       Interface  Metric
          0.0.0.0          0.0.0.0      192.168.1.1     192.168.1.23     35
          0.0.0.0          0.0.0.0         10.8.0.1         10.8.0.2    500
        127.0.0.0        255.0.0.0         On-link         127.0.0.1    331
      192.168.1.0    255.255.255.0         On-link      192.168.1.23    291
     192.168.1.23  255.255.255.255         On-link      192.168.1.23    291
    192.168.1.255  255.255.255.255         On-link      192.168.1.23    291
        224.0.0.0        240.0.0.0         On-link      192.168.1.23    291
===========================================================================
"""

WIN_ARP = """
Interface: 10.8.0.2 --- 0x9
  Internet Address      Physical Address      Type
  10.8.0.1              00-11-22-33-44-55     dynamic

Interface: 192.168.1.23 --- 0xc
  Internet Address      Physical Address      Type
  192.168.1.1           A4-0B-0C-0D-0E-0F     dynamic
  192.168.1.40          8e-12-34-56-78-9a     dynamic
  192.168.1.255         ff-ff-ff-ff-ff-ff     static
  224.0.0.22            01-00-5e-00-00-16     static
"""

WIN_IFACE = """
There is 1 interface on the system:

    Name                   : Wi-Fi
    Description            : Intel(R) Wi-Fi 6 AX201 160MHz
    Physical address       : aa:bb:cc:dd:ee:ff
    State                  : connected
    SSID                   : Example Home
    AP BSSID               : 11:22:33:44:55:66
    Band                   : 5 GHz
    Channel                : 40
    Radio type             : 802.11ac
    Receive rate (Mbps)    : 433.3
    Transmit rate (Mbps)   : 433.3
    Signal                 : 85%
    Profile                : Example Home

    Hosted network status  : Not available
"""

WIN_IFACE_GERMAN = """
    Name                   : WLAN
    Status                 : Verbunden
    SSID                   : Beispiel
    BSSID                  : 11:22:33:44:55:66
    Funktyp                : 802.11n
    Kanal                  : 6
    Empfangsrate (MBit/s)  : 144.4
    Signal                 : 70%
"""

WIN_NETWORKS = """
Interface name : Wi-Fi
There are 3 networks currently visible.

SSID 1 : Example Home
    Network type            : Infrastructure
    Authentication          : WPA2-Personal
    Encryption              : CCMP
    BSSID 1                 : 11:22:33:44:55:66
         Signal             : 85%
         Radio type         : 802.11ac
         Band               : 5 GHz
         Channel            : 40
         Basic rates (Mbps) : 6 12 24
         Other rates (Mbps) : 9 18 36 48 54
    BSSID 2                 : 11:22:33:44:55:67
         Signal             : 60%
         Radio type         : 802.11n
         Channel            : 6
         Basic rates (Mbps) : 1 2 5.5 11

SSID 2 : Neighbour
    Network type            : Infrastructure
    Authentication          : WPA2-Personal
    Encryption              : CCMP
    BSSID 1                 : 22:33:44:55:66:77
         Signal             : 30%
         Radio type         : 802.11ax
         Band               : 5 GHz
         Channel            : 40

SSID 3 :
    Network type            : Infrastructure
    BSSID 1                 : 33:44:55:66:77:88
         Signal             : 44%
         Channel            : 11
"""


class Apps(unittest.TestCase):
    def test_only_internet_traffic_counts(self):
        self.assertTrue(mac.is_internet("tcp4 192.168.1.5:50000<->1.1.1.1:443"))
        self.assertTrue(mac.is_internet("tcp6 2606:4700:4700::1.50000<->2606:4700:4700::1111.443"))
        self.assertTrue(mac.is_internet("udp4 *:50123<->*:*"))                              # a video call
        for home in ("tcp4 192.168.1.5:50000<->192.168.1.40:7000", "tcp4 127.0.0.1:50000<->127.0.0.1:8765",
                     "tcp6 fe80::1%en0.49152<->fe80::2%en0.62854", "udp4 192.168.1.5:5353<->224.0.0.251:5353",
                     "udp4 *:5353<->*:*", "udp6 *.5353<->*.*", "tcp4 *:22<->*:*"):
            self.assertFalse(mac.is_internet(home), home)

    def test_reading(self):
        text = ("\n".join([",bytes_in,bytes_out,", "Web Browser.10,900,900,", "tcp4 192.168.1.5:1<->1.1.1.1:443,900,900,",
                           ",bytes_in,bytes_out,", "Web Browser.10,700,60,", "tcp4 192.168.1.5:1<->1.1.1.1:443,500,50,",
                           "udp4 192.168.1.5:2<->8.8.8.8:443,100,10,", "tcp4 192.168.1.5:3<->192.168.1.9:445,100,0,",
                           "a, odd.name.11,5,5,", "tcp4 192.168.1.5:4<->1.0.0.1:443,5,,"]))
        self.assertEqual(mac.parse_nettop(text), {10: [600, 60, "Web Browser"], 11: [5, 0, "a, odd.name"]})
        self.assertIsNone(mac.parse_nettop(""))
        self.assertIsNone(mac.parse_nettop(",bytes_in,bytes_out,\n"))                        # one sample says nothing

    def test_names(self):
        self.assertEqual(mac.app_name("/Applications/Google Chrome.app/Contents/Frameworks/H.app/Contents/MacOS/Google Chrome Helper"),
                         ("Google Chrome", False))
        self.assertEqual(mac.app_name("/System/Applications/Mail.app/Contents/MacOS/Mail"), ("Mail", True))
        self.assertEqual(mac.app_name("/System/Library/PrivateFrameworks/CloudKitDaemon.framework/Support/cloudd"), ("iCloud", True))
        self.assertEqual(mac.app_name("/Users/x/.local/share/tool/versions/2.1.0"), ("tool", False))
        self.assertEqual(mac.parse_ps("  10 /Applications/A B.app/Contents/MacOS/A B\n x\n"), {10: "/Applications/A B.app/Contents/MacOS/A B"})

    def test_grouped_and_sorted(self):
        rows = server.group_apps([{"name": "A", "system": False, "down": 100000, "up": 0}, {"name": "B", "system": True, "down": 5000000, "up": 0},
                                  {"name": "A", "system": False, "down": 400000, "up": 100000}, {"name": "tiny", "system": True, "down": 10, "up": 0}], 5)
        self.assertEqual([(r["name"], r["down"], r["up"], r["level"]) for r in rows], [("B", 8.0, 0.0, "heavy"), ("A", 0.8, 0.16, "some")])
        self.assertEqual(server.group_apps([], 5), [])

    def test_other_systems_leave_it_out(self):
        self.assertIsNone(win.internet_apps)
        self.assertIsNone(linux.internet_apps)
        self.assertFalse(demo.snapshot("windows")["apps"]["supported"])


class Windows(unittest.TestCase):
    def test_ping(self):
        self.assertEqual(win.parse_ping("Reply from 192.168.1.1: bytes=32 time=5ms TTL=64"), 5.0)
        self.assertEqual(win.parse_ping("Reply from 192.168.1.1: bytes=32 time<1ms TTL=64"), 1.0)
        self.assertEqual(win.parse_ping("Antwort von 192.168.1.1: Bytes=32 Zeit=12ms TTL=64"), 12.0)
        self.assertEqual(win.parse_ping("Réponse de 192.168.1.1 : octets=32 temps=7 ms TTL=64"), 7.0)
        self.assertIsNone(win.parse_ping("Request timed out.\n    Packets: Sent = 1, Received = 0, Lost = 1 (100% loss),"))
        self.assertIsNone(win.parse_ping("Reply from 192.168.1.23: Destination host unreachable."))

    def test_route(self):
        info = win.parse_route_print(WIN_ROUTE)
        self.assertEqual(info["gateway"], "192.168.1.1")          # lowest metric wins
        self.assertEqual(info["ip"], "192.168.1.23")
        self.assertEqual(info["network"], ipaddress.ip_network("192.168.1.0/24"))
        self.assertIsNone(win.parse_route_print("no routes here")["gateway"])

    def test_arp(self):
        self.assertEqual(win.parse_arp(WIN_ARP, "192.168.1.23"), {
            "192.168.1.1": "a4:0b:0c:0d:0e:0f", "192.168.1.40": "8e:12:34:56:78:9a",
            "192.168.1.255": "ff:ff:ff:ff:ff:ff", "224.0.0.22": "01:00:5e:00:00:16"})

    def test_signal(self):
        sig, name, channel = win.parse_wlan_interface(WIN_IFACE)
        self.assertEqual((sig["quality"], sig["rssi"], sig["band"], sig["channel"], sig["label"]),
                         (85, -58, "5 GHz", "40", "good"))
        self.assertEqual((name, channel), ("Example Home", 40))
        sig, name, channel = win.parse_wlan_interface(WIN_IFACE_GERMAN)
        self.assertEqual((sig["quality"], sig["band"], name, channel), (70, "2.4 GHz", "Beispiel", 6))
        self.assertIsNone(win.parse_wlan_interface("The Wireless AutoConfig Service (wlansvc) is not running.")[0])

    def test_networks(self):
        nets = win.parse_wlan_networks(WIN_NETWORKS)
        self.assertEqual([(n["name"], n["channel"], n["band"], n["rssi"]) for n in nets], [
            ("Example Home", 40, "5 GHz", -58), ("Example Home", 6, "2.4 GHz", -70),
            ("Neighbour", 40, "5 GHz", -85), ("", 11, "2.4 GHz", -78)])
        self.assertEqual(win.parse_wlan_networks("Location services are turned off."), [])

    def test_device_name(self):
        self.assertEqual(win.parse_ping_name("Pinging LIVING-ROOM-TV.local [192.168.1.40] with 32 bytes of data:", "192.168.1.40"), "LIVING ROOM TV")
        self.assertEqual(win.parse_ping_name("Pinging 192.168.1.40 with 32 bytes of data:", "192.168.1.40"), "")


class Core(unittest.TestCase):
    def test_networks_grouped_with_known_name(self):
        raw = {"current_channel": 40, "current_name": "Example Home", "networks": win.parse_wlan_networks(WIN_NETWORKS)}
        out = server.group_networks(raw, now=1.0)
        self.assertEqual(out["mine"], "Example Home")
        self.assertEqual([r["name"] for r in out["list"]], ["Example Home", "", "Neighbour"])
        self.assertEqual(out["list"][0]["bands"], ["2.4 GHz", "5 GHz"])
        self.assertTrue(out["list"][1]["hidden"])
        self.assertEqual(out["sharing"], 0)                 # the neighbour on channel 40 is too faint to count

    def test_networks_grouped_by_guess(self):
        raw = {"current_channel": 40, "current_name": None, "networks": [
            {"name": "Home", "channel": 40, "band": "5 GHz", "rssi": -50, "saved": True},
            {"name": "Cafe", "channel": 40, "band": "5 GHz", "rssi": -60, "saved": False},
            {"name": "Work", "channel": 1, "band": "2.4 GHz", "rssi": -40, "saved": True}]}
        out = server.group_networks(raw, now=1.0)
        self.assertEqual((out["mine"], out["sharing"]), ("Home", 1))
        raw["networks"].append({"name": "Home2", "channel": 40, "band": "5 GHz", "rssi": -55, "saved": True})
        self.assertIsNone(server.group_networks(raw, now=1.0)["mine"])      # two candidates: do not guess

    def test_device_rows(self):
        info = {"gateway": "192.168.1.1", "ip": "192.168.1.23", "network": ipaddress.ip_network("192.168.1.0/24")}
        rows = server.device_rows(info, win.parse_arp(WIN_ARP, "192.168.1.23"), {"192.168.1.40": ""}, "My PC")
        self.assertEqual([(r["ip"], r["kind"], r["private"]) for r in rows], [
            ("192.168.1.23", "this", False), ("192.168.1.1", "router", False), ("192.168.1.40", "device", True)])

    def test_airdrop_verdict(self):
        code = lambda on, off: server.verdict({"on": list(on), "off": list(off)}, "on")["code"]  # noqa: E731
        self.assertEqual(code((60, 5), (0, 0)), "collecting")
        self.assertEqual(code((180, 20), (180, 2)), "cause")
        self.assertEqual(code((180, 20), (180, 18)), "not_cause")
        self.assertEqual(code((180, 20), (180, 11)), "unclear")
        self.assertEqual(code((180, 2), (180, 2)), "calm")

    def test_speed_numbers(self):
        self.assertAlmostEqual(server.parse_curl_timing("4000000 0.200 1.200 200"), 32.0)
        self.assertAlmostEqual(server.parse_curl_timing("4000000 0,200 1,200 200"), 32.0)   # comma decimals
        self.assertIsNone(server.parse_curl_timing("0 0.0 0.0 000"))
        self.assertIsNone(server.parse_curl_timing(""))


LINUX_NMCLI = """*:Example Home:40:5200 MHz:85
 :Example Home:6:2437 MHz:60
 :Caf\\: Corner:40:5200 MHz:30
 ::11:2462 MHz:44
"""


class Linux(unittest.TestCase):
    def test_ping(self):
        self.assertEqual(linux.parse_ping("64 bytes from 192.168.1.1: icmp_seq=1 ttl=64 time=5.12 ms"), 5.1)
        self.assertIsNone(linux.parse_ping("1 packets transmitted, 0 received, 100% packet loss, time 0ms"))

    def test_route_and_address(self):
        text = ("default via 10.8.0.1 dev tun0 proto static metric 900\n"
                "default via 192.168.1.1 dev wlan0 proto dhcp src 192.168.1.23 metric 600\n")
        self.assertEqual(linux.parse_default_route(text), ("192.168.1.1", "wlan0"))
        self.assertEqual(linux.parse_default_route(""), (None, None))
        addr = "3: wlan0    inet 192.168.1.23/24 brd 192.168.1.255 scope global dynamic noprefixroute wlan0\\       valid_lft 85000sec"
        self.assertEqual(linux.parse_addr(addr), ("192.168.1.23", 24))

    def test_signal(self):
        text = ("Inter-| sta-|   Quality        |   Discarded packets               | Missed | WE\n"
                " face | tus | link level noise |  nwid  crypt   frag  retry   misc | beacon | 22\n"
                " wlan0: 0000   60.  -50.  -256        0      0      0      0      0        0\n")
        self.assertEqual(linux.parse_proc_wireless(text), ("wlan0", -50))
        self.assertEqual(linux.parse_proc_wireless("header\nheader\n"), (None, None))
        self.assertEqual(linux.parse_iw_link("Connected to 11:22:33:44:55:66 (on wlan0)\n\tfreq: 5200\n\tsignal: -50 dBm"), 5200)
        self.assertEqual((util.band_for_freq(5200), util.channel_for_freq(5200)), ("5 GHz", 40))
        self.assertEqual((util.band_for_freq(2437), util.channel_for_freq(2437)), ("2.4 GHz", 6))

    def test_networks(self):
        nets, name, channel = linux.parse_nmcli_wifi(LINUX_NMCLI)
        self.assertEqual((name, channel), ("Example Home", 40))
        self.assertEqual([(n["name"], n["channel"], n["band"], n["rssi"]) for n in nets], [
            ("Example Home", 40, "5 GHz", -58), ("Example Home", 6, "2.4 GHz", -70),
            ("Caf: Corner", 40, "5 GHz", -85), ("", 11, "2.4 GHz", -78)])
        self.assertEqual(linux.parse_nmcli_wifi("Error: NetworkManager is not running.")[0], [])

    def test_devices(self):
        text = ("192.168.1.1 lladdr A4:0B:0C:0D:0E:0F REACHABLE\n192.168.1.9  FAILED\n"
                "192.168.1.40 lladdr 8e:12:34:56:78:9a STALE\nfe80::1 lladdr a4:0b:0c:0d:0e:0f router STALE\n")
        self.assertEqual(linux.parse_neigh(text), {"192.168.1.1": "a4:0b:0c:0d:0e:0f", "192.168.1.40": "8e:12:34:56:78:9a"})
        self.assertEqual(linux.parse_resolved_name("192.168.1.40\tLiving-Room-TV.local\n", "192.168.1.40"), "Living Room TV")
        self.assertEqual(linux.parse_resolved_name("Failed to resolve address", "192.168.1.40"), "")


def _status(level, gw=6.0, net=18.0):
    return {"level": level, "typical_ms": gw, "internet_ms": net}


class Advice(unittest.TestCase):
    def code(self, *args, **kw):
        return advice.advise(*args, **kw)["code"]

    def test_urgent_things_first(self):
        self.assertEqual(self.code(_status("starting")), "starting")
        self.assertEqual(self.code(_status("offline")), "offline")
        self.assertEqual(self.code(_status("no_internet")), "no_internet")

    def test_when_the_wifi_stalls(self):
        weak = {"label": "weak"}
        self.assertEqual(self.code(_status("rough"), signal=weak, networks={"sharing": 2}), "weak_signal")
        self.assertEqual(self.code(_status("hiccup"), airdrop={"code": "cause", "state": "on"}), "airdrop")
        self.assertEqual(self.code(_status("hiccup"), airdrop={"code": "cause", "state": "off"}, networks={"sharing": 1}), "crowded")
        self.assertEqual(self.code(_status("hiccup"), signal={"label": "strong"}, networks={"sharing": 0}), "stalls")

    def test_when_the_wifi_is_fine(self):
        self.assertEqual(self.code(_status("smooth", 6, 240)), "provider_slow")
        self.assertEqual(self.code(_status("smooth"), speed={"down": 3.0}), "provider_slow")
        self.assertEqual(self.code(_status("smooth"), speed={"down": 48.0}, new_devices=2), "new_device")
        week = {"code": "bad_hours", "from": 21, "to": 23}
        out = advice.advise(_status("smooth"), week=week)
        self.assertEqual((out["code"], out["facts"]["start"], out["facts"]["end"]), ("bad_hours", 21, 23))
        self.assertEqual(self.code(_status("smooth"), week={"code": "learning"}), "all_good")


def _fake_local(start):
    return time.gmtime(start)


class Memory(unittest.TestCase):
    def test_history_counts_and_forgets(self):
        path = os.path.join(tempfile.mkdtemp(prefix="wifituner-hist-"), "history.json")
        h = memory.History(path)
        now = 1700000000
        for ms in (5.0, 80.0, None):
            h.add("aa:bb:cc:dd:ee:ff", now, ms)
        h.add("aa:bb:cc:dd:ee:ff", now - 9 * 24 * 3600, 5.0)            # older than the 8 days it keeps
        h.add(None, now, 5.0)                                            # no network known: not kept
        self.assertEqual(h.hours("aa:bb:cc:dd:ee:ff")[now // 3600 * 3600], [3, 2, 1, 85.0, 2])
        h.save(now)
        again = memory.History(path)
        self.assertEqual(list(again.hours("aa:bb:cc:dd:ee:ff")), [now // 3600 * 3600])
        self.assertEqual(again.hours("some other network"), {})

    def test_week_needs_enough_hours(self):
        hours = {3600 * i: [1800, 9, 0, 9000.0, 1800] for i in range(3)}
        out = memory.week_insight(hours, _fake_local)
        self.assertEqual((out["code"], out["hours"]), ("learning", 3))
        self.assertEqual(memory.week_insight({}, _fake_local)["code"], "learning")

    def test_week_finds_the_rough_evening(self):
        hours = {}
        for day in range(4):
            for hour in range(24):
                share = 0.10 if hour in (21, 22) else 0.005
                hours[(day * 24 + hour) * 3600] = [1800, int(1800 * share), 0, 9000.0, 1800]
        hours[5 * 24 * 3600] = [5, 5, 5, 0.0, 0]                         # too few checks to count
        out = memory.week_insight(hours, _fake_local)
        self.assertEqual((out["code"], out["from"], out["to"], out["bad_days"], out["days"]), ("bad_hours", 21, 23, 4, 4))
        self.assertEqual([p["hour"] for p in out["profile"] if p["bad"]], [21, 22])

    def test_week_run_can_pass_midnight(self):
        hours = {}
        for day in range(3):
            for hour in range(24):
                share = 0.12 if hour in (23, 0) else 0.004
                hours[(day * 24 + hour) * 3600] = [1800, int(1800 * share), 0, 9000.0, 1800]
        out = memory.week_insight(hours, _fake_local)
        self.assertEqual((out["code"], out["from"], out["to"]), ("bad_hours", 23, 1))

    def test_week_steady(self):
        hours = {i * 3600: [1800, 9, 0, 9000.0, 1800] for i in range(48)}
        self.assertEqual(memory.week_insight(hours, _fake_local)["code"], "steady")

    def test_device_names_and_new_devices(self):
        path = os.path.join(tempfile.mkdtemp(prefix="wifituner-known-"), "devices.json")
        k = memory.KnownDevices(path)
        first = k.observe("net", ["aa:aa:aa:aa:aa:01", "aa:aa:aa:aa:aa:02"], now=100)
        self.assertFalse(any(v["new"] for v in first.values()))            # there at the first look: not "new"
        later = k.observe("net", ["aa:aa:aa:aa:aa:01", "aa:aa:aa:aa:aa:03"], now=200)
        self.assertEqual({d: v["new"] for d, v in later.items()}, {"aa:aa:aa:aa:aa:01": False, "aa:aa:aa:aa:aa:03": True})
        named = k.set_label("net", "aa:aa:aa:aa:aa:03", "Mum's phone")
        self.assertEqual(named, {"label": "Mum's phone", "named": True, "new": False})
        self.assertIsNone(k.set_label("net", "aa:aa:aa:aa:aa:99", "x"))    # a device never seen cannot be named
        self.assertFalse(k.set_label("net", "aa:aa:aa:aa:aa:03", "")["new"])   # clearing the name keeps it known
        again = memory.KnownDevices(path)                                  # and it is all still there after a restart
        self.assertEqual(again.observe("net", ["aa:aa:aa:aa:aa:03"], now=300)["aa:aa:aa:aa:aa:03"]["new"], False)
        self.assertFalse(again.observe("another network", ["aa:aa:aa:aa:aa:03"], now=300)["aa:aa:aa:aa:aa:03"]["new"])

    def test_rows_carry_names_and_put_new_devices_first(self):
        info = {"gateway": "192.168.1.1", "ip": "192.168.1.23", "network": ipaddress.ip_network("192.168.1.0/24")}
        table = {"192.168.1.1": "a4:0b:0c:0d:0e:0f", "192.168.1.40": "8e:12:34:56:78:9a", "192.168.1.50": "8e:12:34:56:78:9b"}
        known = {"8e:12:34:56:78:9a": {"label": "TV", "named": True, "new": False},
                 "8e:12:34:56:78:9b": {"label": "", "named": False, "new": True}}
        rows = server.device_rows(info, table, {}, "My PC", known)
        self.assertEqual([(r["ip"], r["label"], r["new"]) for r in rows], [
            ("192.168.1.23", "", False), ("192.168.1.1", "", False), ("192.168.1.50", "", True), ("192.168.1.40", "TV", False)])


class Demo(unittest.TestCase):
    def test_demo_has_the_same_shape_as_real_data(self):
        real = server.snapshot()
        for platform in ("mac", "windows", "linux"):
            fake = demo.snapshot(platform)
            self.assertEqual(set(fake) - {"demo"}, set(real))
            self.assertEqual(set(fake["status"]), set(real["status"]))
            self.assertEqual(set(fake["airdrop"]), set(real["airdrop"]))
            self.assertEqual(set(fake["advice"]), set(real["advice"]))
            self.assertEqual(set(fake["devices"]["last"]["list"][0]), {"id", "ip", "name", "kind", "private", "label", "named", "new"})
            self.assertEqual(set(fake["apps"]), set(real["apps"]))
            self.assertTrue(fake["demo"])
        self.assertEqual(demo.snapshot("windows")["airdrop"]["state"], "unsupported")


if __name__ == "__main__":
    unittest.main()
