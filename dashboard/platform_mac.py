"""macOS back end for the dashboard. Every function only reads; none changes a setting.

Functions named parse_* take text and return data, so they can be tested on any computer.
"""
import ipaddress
import json
import os
import re

from apps import is_internet
from util import clean_name, run, signal_word

NAME = "mac"
IPV4 = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")
BANDS = {"2": "2.4 GHz", "5": "5 GHz", "6": "6 GHz"}


# ---- ping ------------------------------------------------------------------
def ping_cmd(host):
    return ["/sbin/ping", "-c", "1", "-W", "1000", host]


def parse_ping(text):
    m = re.search(r"time=([\d.]+)\s*ms", text)
    return round(float(m.group(1)), 1) if m else None


# ---- this computer's place on the network -----------------------------------
def parse_route(text):
    g = re.search(r"gateway:\s*(\S+)", text)
    i = re.search(r"interface:\s*(\w+)", text)
    gw = g.group(1) if g else None
    return (gw if gw and IPV4.match(gw) else None), (i.group(1) if i else None)


def parse_netstat_route(text):
    """Reads `netstat -rn -f inet`. The first default route through a router on Wi-Fi or a cable (en0, en1...)."""
    for line in text.splitlines():
        cols = line.split()
        if len(cols) >= 4 and cols[0] == "default" and IPV4.match(cols[1]):
            iface = next((c for c in cols[2:] if re.match(r"en\d+$", c)), None)
            if iface:
                return cols[1], iface
    return None, None


def parse_ifconfig(text):
    m = re.search(r"inet (\d+\.\d+\.\d+\.\d+) netmask (0x[0-9a-f]{8})", text)
    if not m:
        return None, None
    return m.group(1), bin(int(m.group(2), 16)).count("1")


def net_info():
    gateway, iface = parse_route(run(["/sbin/route", "-n", "get", "default"]))
    if not gateway or (iface or "").startswith("utun"):         # a VPN took over: find the router behind it
        behind = parse_netstat_route(run(["/usr/sbin/netstat", "-rn", "-f", "inet"]))
        if behind[0]:
            gateway, iface = behind
    ip, bits = parse_ifconfig(run(["/sbin/ifconfig", iface])) if iface else (None, None)
    network = ipaddress.ip_network("%s/%d" % (ip, bits), strict=False) if ip else None
    return {"gateway": gateway, "iface": iface, "ip": ip, "network": network}


# ---- Wi-Fi signal -------------------------------------------------------------
def parse_airport(text):
    """Reads the output of: system_profiler SPAirPortDataType -json"""
    try:
        interfaces = json.loads(text)["SPAirPortDataType"][0].get("spairport_airport_interfaces", [])
    except Exception:
        return None
    for itf in interfaces:
        cur = itf.get("spairport_current_network_information")
        if not cur:
            continue
        chan = str(cur.get("spairport_network_channel", ""))       # e.g. "40 (5GHz, 80MHz)"
        sig = str(cur.get("spairport_signal_noise", ""))            # e.g. "-51 dBm / -93 dBm"
        m = re.match(r"\s*(-?\d+) dBm(?:\s*/\s*(-?\d+) dBm)?", sig)
        if not m:
            continue
        rssi = int(m.group(1))
        b = re.search(r"\((\d)", chan)
        word, bars = signal_word(rssi)
        # The network name is deliberately not returned here.
        return {"rssi": rssi, "quality": None, "noise": int(m.group(2)) if m.group(2) else None,
                "band": BANDS.get(b.group(1), "") if b else "", "channel": chan.split(" ")[0][:6],
                "label": word, "bars": bars}
    return None


def wifi_signal():
    return parse_airport(run(["/usr/sbin/system_profiler", "SPAirPortDataType", "-json"], timeout=20))


# ---- networks in range ----------------------------------------------------------
def scan_networks(here):
    """Runs the small helper next to this file: the built one if it is there (the Mac app ships it),
    otherwise the Swift source, which needs Apple's command line tools."""
    helper = os.path.join(here, "wifi-scan")
    command = [helper] if os.path.exists(helper) else ["/usr/bin/swift", os.path.join(here, "scan.swift")]
    out = run(command, timeout=60)
    try:
        raw = json.loads(out.strip().split("\n")[-1])
        return {"current_channel": int(raw.get("current_channel") or 0), "current_name": None,
                "current_band": raw.get("current_band"), "networks": raw["networks"]}
    except Exception:
        return None


# ---- devices on the local network -------------------------------------------------
def parse_arp(text, iface):
    found = {}
    for line in text.splitlines():
        a = re.search(r"\((\d+\.\d+\.\d+\.\d+)\) at ([0-9a-f:]+) on (\w+)", line)
        if not a or a.group(3) != iface:
            continue
        octets = [o.zfill(2) for o in a.group(2).split(":")]
        if len(octets) == 6:
            found[a.group(1)] = ":".join(octets)
    return found


def arp_table(info):
    return parse_arp(run(["/usr/sbin/arp", "-an"]), info["iface"])


def parse_mdns(text):
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith(";"):
            name = line.rstrip(".")
            if name.endswith(".local"):
                name = name[:-6]
            return clean_name(name.replace("-", " "))
    return ""


def device_name(ip):
    """Ask the device itself for its name (Bonjour). Many phones do not answer."""
    return parse_mdns(run(["/usr/bin/dig", "+short", "-x", ip, "@224.0.0.251", "-p", "5353", "+time=1", "+tries=1"], timeout=4))


def computer_name():
    return clean_name(run(["/usr/sbin/scutil", "--get", "ComputerName"]).strip())


# ---- AirDrop radio ------------------------------------------------------------------
def parse_awdl(text):
    if not text:
        return "unknown"
    flags = re.search(r"flags=\w+<([^>]*)>", text)
    up = bool(flags) and "UP" in flags.group(1).split(",")
    return "on" if up and "status: active" in text else "off"


def airdrop_state():
    return parse_awdl(run(["/sbin/ifconfig", "awdl0"]))


# ---- apps using the internet --------------------------------------------------------
APP_SECONDS = 5
# Local ports for finding things inside the home. Traffic on them never goes to the internet.
HOME_PORTS = {"67", "68", "137", "138", "1900", "3702", "3722", "5353", "5355"}
APP_NAMES = {"cloudd": "iCloud", "bird": "iCloud", "cloudphotod": "iCloud Photos", "photolibraryd": "iCloud Photos",
             "softwareupdated": "Software Update", "com.apple.WebKit.Networking": "Safari / WebKit"}
SYSTEM_FOLDERS = ("/System/", "/usr/libexec/", "/usr/sbin/", "/usr/bin/", "/sbin/")


def _address_port(text, is_v6):
    """'1.2.3.4:443' or 'fe80::1%en0.443' -> (address, port)."""
    host, _, port = text.strip().rpartition("." if is_v6 else ":")
    return host, port


def is_internet_link(link):
    """Reads one connection of nettop, such as 'tcp4 192.168.1.5:50000<->1.1.1.1:443'."""
    is_udp, is_v6 = link.startswith("udp"), link[3] == "6"
    local, _, remote = link[5:].partition("<->")
    host = _address_port(remote, is_v6)[0]
    if host in ("", "*"):                       # no fixed other end, as in many video calls
        return is_udp and _address_port(local, is_v6)[1] not in HOME_PORTS
    return is_internet(host)


def parse_nettop(text):
    """Reads nettop with two samples; the second holds what moved in between.
    Returns {process id: {"short", "down", "up"}}, internet traffic only."""
    samples, program = [], None
    for line in text.splitlines():
        if line.startswith(",bytes_in"):                # the heading starts a new sample
            samples.append({})
            program = None
            continue
        row = re.match(r"(.+),(\d*),(\d*),$", line)
        if not row or not samples:
            continue
        title, down, up = row.groups()
        if "<->" not in title:                          # a program: its connections follow
            program = re.match(r"(.*)\.(\d+)$", title)
        elif program and is_internet_link(title):
            app = samples[-1].setdefault(int(program.group(2)), {"short": program.group(1), "down": 0, "up": 0})
            app["down"] += int(down or 0)
            app["up"] += int(up or 0)
    return samples[1] if len(samples) == 2 else None


def parse_ps(text):
    """Reads `ps -o pid=,comm=`: {process id: path}."""
    rows = re.findall(r"^\s*(\d+)\s+(\S.*?)\s*$", text, re.M)
    return {int(pid): path for pid, path in rows}


def app_name(path):
    """Path of a running program -> (name people know, whether it is part of macOS)."""
    base = path.split("/")[-1]
    if base in APP_NAMES:
        return APP_NAMES[base], True
    bundle = re.search(r"/([^/]+)\.app/", path)
    if bundle:
        name = bundle.group(1)
    else:                                               # .../claude/versions/2.1.0 -> claude
        names = [p for p in path.split("/") if p not in ("", "versions") and not re.match(r"[\d.]+$", p)]
        name = names[-1] if names else base
    return clean_name(name), path.startswith(SYSTEM_FOLDERS)


def internet_apps():
    """See apps.py. Watches for a few seconds. Needs no password."""
    traffic = parse_nettop(run(["/usr/bin/nettop", "-x", "-n", "-d", "-L", "2", "-s", str(APP_SECONDS),
                                "-t", "wifi", "-t", "wired", "-J", "bytes_in,bytes_out"], timeout=APP_SECONDS + 15))
    if not traffic:
        return None if traffic is None else []
    paths = parse_ps(run(["/bin/ps", "-o", "pid=,comm=", "-p", ",".join(map(str, traffic))]))
    rows = []
    for pid, app in traffic.items():
        # A program that closed during the check has no path any more: use its short name.
        name, system = app_name(paths[pid]) if pid in paths else (clean_name(app["short"]), False)
        rows.append({"name": name, "system": system, "down": app["down"], "up": app["up"]})
    return rows
