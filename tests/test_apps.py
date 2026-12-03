"""Tests for the list of apps that use the internet. They run on any computer:

    python3 -m unittest discover -s tests -v
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "dashboard"))

import apps  # noqa: E402
import demo  # noqa: E402
import platform_linux as linux  # noqa: E402
import platform_mac as mac  # noqa: E402
import platform_win as win  # noqa: E402


class Shared(unittest.TestCase):
    def test_internet_addresses(self):
        for host in ("1.1.1.1", "2606:4700:4700::1111", "[2606:4700:4700::1111]", "::ffff:1.1.1.1"):
            self.assertTrue(apps.is_internet(host), host)
        for host in ("192.168.1.5", "10.0.0.2", "127.0.0.1", "0.0.0.0", "224.0.0.251", "fe80::1%en0", "[::1]",
                     "::ffff:192.168.1.5", "*", "", "name"):
            self.assertFalse(apps.is_internet(host), host)

    def test_by_speed(self):
        rows = [{"name": "A", "system": False, "down": 100000, "up": 0}, {"name": "B", "system": True, "down": 5000000, "up": 0},
                {"name": "A", "system": True, "down": 400000, "up": 100000}, {"name": "tiny", "system": True, "down": 10, "up": 0}]
        self.assertEqual(apps.by_speed(rows, 5), [
            {"name": "B", "system": True, "level": "heavy", "down": 8.0, "up": 0.0},
            {"name": "A", "system": False, "level": "some", "down": 0.8, "up": 0.16}])
        self.assertEqual(apps.by_speed([], 5), [])

    def test_by_links(self):
        rows = [{"name": "A", "system": False, "links": 2}, {"name": "B", "system": True, "links": 4}, {"name": "A", "system": False, "links": 3}]
        self.assertEqual(apps.by_links(rows), [{"name": "A", "system": False, "links": 5}, {"name": "B", "system": True, "links": 4}])


class Mac(unittest.TestCase):
    def test_only_internet_links_count(self):
        for link in ("tcp4 192.168.1.5:50000<->1.1.1.1:443", "tcp6 2606:4700:4700::1.50000<->2606:4700:4700::1111.443",
                     "udp4 *:50123<->*:*"):
            self.assertTrue(mac.is_internet_link(link), link)
        for link in ("tcp4 192.168.1.5:50000<->192.168.1.40:7000", "tcp4 127.0.0.1:50000<->127.0.0.1:8765",
                     "tcp6 fe80::1%en0.49152<->fe80::2%en0.62854", "udp4 192.168.1.5:5353<->224.0.0.251:5353",
                     "udp4 *:5353<->*:*", "udp6 *.5353<->*.*", "tcp4 *:22<->*:*"):
            self.assertFalse(mac.is_internet_link(link), link)

    def test_nettop(self):
        text = "\n".join([
            ",bytes_in,bytes_out,", "Web Browser.10,900,900,", "tcp4 192.168.1.5:1<->1.1.1.1:443,900,900,",
            ",bytes_in,bytes_out,", "Web Browser.10,700,60,", "tcp4 192.168.1.5:1<->1.1.1.1:443,500,50,",
            "udp4 192.168.1.5:2<->8.8.8.8:443,100,10,", "tcp4 192.168.1.5:3<->192.168.1.9:445,100,0,",
            "a, odd.name.11,5,5,", "tcp4 192.168.1.5:4<->1.0.0.1:443,5,,"])
        self.assertEqual(mac.parse_nettop(text), {10: {"short": "Web Browser", "down": 600, "up": 60},
                                                  11: {"short": "a, odd.name", "down": 5, "up": 0}})
        self.assertIsNone(mac.parse_nettop(""))
        self.assertIsNone(mac.parse_nettop(",bytes_in,bytes_out,\n"))           # one sample says nothing

    def test_names(self):
        self.assertEqual(mac.app_name("/Applications/Google Chrome.app/Contents/Frameworks/H.app/Contents/MacOS/H"), ("Google Chrome", False))
        self.assertEqual(mac.app_name("/System/Applications/Mail.app/Contents/MacOS/Mail"), ("Mail", True))
        self.assertEqual(mac.app_name("/System/Library/X.framework/Support/cloudd"), ("iCloud", True))
        self.assertEqual(mac.app_name("/Users/x/.local/share/tool/versions/2.1.0"), ("tool", False))
        self.assertEqual(mac.parse_ps("  10 /Applications/A B.app/Contents/MacOS/A B\n x\n"), {10: "/Applications/A B.app/Contents/MacOS/A B"})


class Linux(unittest.TestCase):
    def test_ss(self):
        text = ('ESTAB 0 0 192.168.1.5:50000 1.1.1.1:443 users:(("firefox",pid=12,fd=5),("firefox",pid=12,fd=6))\n'
                '\t cubic rto:204 bytes_sent:520 bytes_acked:521 bytes_received:34771 segs_out:9\n'
                'ESTAB 0 0 [2606:4700:4700::1]:50001 [2606:4700:4700::1111]:443 users:(("curl",pid=13,fd=5)) cubic bytes_received:70\n'
                'ESTAB 0 0 192.168.1.5:22 192.168.1.9:50002 users:(("sshd",pid=14,fd=3))\n\t cubic bytes_received:10\n'
                'ESTAB 0 0 192.168.1.5:50003 1.0.0.1:443\n\t cubic bytes_received:99\n')
        self.assertEqual(sorted((c["name"], c["down"], c["up"]) for c in linux.parse_ss(text).values()),
                         [("curl", 70, 0), ("firefox", 34771, 521)])
        self.assertEqual(linux.parse_ss(""), {})


class Windows(unittest.TestCase):
    def test_netstat(self):
        text = ("\n  Aktive Verbindungen\n\n  Proto  Lokale Adresse  Remoteadresse  Status  PID\n"
                "  TCP    0.0.0.0:135            0.0.0.0:0              ABHOEREN        900\n"
                "  TCP    192.168.1.5:50000      1.1.1.1:443            HERGESTELLT     12\n"
                "  TCP    192.168.1.5:50001      1.0.0.1:443            HERGESTELLT     12\n"
                "  TCP    192.168.1.5:50002      192.168.1.9:445        HERGESTELLT     4\n"
                "  TCP    192.168.1.5:50003      1.1.1.1:443            WARTEND         0\n"
                "  TCP    [2606:4700:4700::1]:1  [2606:4700:4700::1111]:443  HERGESTELLT  13\n"
                "  UDP    0.0.0.0:5353           *:*                                    900\n")
        self.assertEqual(win.parse_netstat(text), {12: 2, 13: 1})

    def test_processes(self):
        text = '"Id","ProcessName","Description"\r\n"12","chrome","Google Chrome"\r\n"13","tool",\r\n"14","svchost","Host Process"\r\n'
        self.assertEqual(win.parse_processes(text), {12: ("Google Chrome", False), 13: ("tool", False), 14: ("Windows", True)})
        self.assertEqual(win.parse_processes(""), {})


class Demo(unittest.TestCase):
    def test_rows_look_like_real_ones(self):
        speed = apps.by_speed([{"name": "A", "system": False, "down": 10**6, "up": 0}], 5)[0]
        links = apps.by_links([{"name": "A", "system": False, "links": 1}])[0]
        for platform, real in (("mac", speed), ("linux", speed), ("windows", links)):
            for row in demo.snapshot(platform)["apps"]["last"]["list"]:
                self.assertEqual(set(row), set(real))


if __name__ == "__main__":
    unittest.main()
