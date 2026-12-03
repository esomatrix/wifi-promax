"""macOS back end for the dashboard. Every function only reads; none changes a setting.

Functions named parse_* take text and return data, so they can be tested on any computer.
"""
import ipaddress
import json
import os
import re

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


def parse_ifconfig(text):
    m = re.search(r"inet (\d+\.\d+\.\d+\.\d+) netmask (0x[0-9a-f]{8})", text)
    if not m:
        return None, None
    return m.group(1), bin(int(m.group(2), 16)).count("1")


def net_info():
    gateway, iface = parse_route(run(["/sbin/route", "-n", "get", "default"]))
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
    """Runs the small Swift helper next to this file. Needs Apple's command line tools."""
    out = run(["/usr/bin/swift", os.path.join(here, "scan.swift")], timeout=60)
    try:
        raw = json.loads(out.strip().split("\n")[-1])
        return {"current_channel": int(raw.get("current_channel") or 0), "current_name": None,
                "networks": raw["networks"]}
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
_CONNECTION = re.compile(r"^(?:tcp|udp)[46] .*<->")
# Ports for finding things inside the home. Traffic on them never goes to the internet.
_HOME_PORTS = {"67", "68", "137", "138", "1900", "3702", "3722", "5353", "5355"}
_MAC_NAMES = {"cloudd": "iCloud", "bird": "iCloud", "cloudphotod": "iCloud Photos", "photolibraryd": "iCloud Photos",
              "softwareupdated": "Software Update", "com.apple.WebKit.Networking": "Safari / WebKit"}


def _address_port(text, v6):
    """'1.2.3.4:443' or 'fe80::1%en0.443' -> (address, port)."""
    host, _, port = text.rpartition("." if v6 else ":")
    return host.split("%")[0], port


def is_internet(connection):
    """True if this connection goes to the internet, not to something in the home."""
    v6 = connection[3] == "6"
    local, _, remote = connection[5:].partition("<->")
    host, _ = _address_port(remote.strip(), v6)
    if host in ("", "*"):                       # no fixed other end, as in many video calls
        return connection.startswith("udp") and _address_port(local.strip(), v6)[1] not in _HOME_PORTS
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_global and not ip.is_multicast
    except ValueError:
        return False


def parse_nettop(text):
    """Output of nettop with two samples: the second holds what moved in between.
    Returns {process id: [bytes down, bytes up, short name]}, internet traffic only."""
    blocks, current = [], None
    for line in text.splitlines():
        if line.startswith(",bytes_in"):
            current = {}
            blocks.append(current)
            pid, short = None, ""
            continue
        parts = line.rsplit(",", 3)
        if current is None or len(parts) != 4:
            continue
        name = parts[0]
        if _CONNECTION.match(name):
            if pid is not None and is_internet(name):
                try:
                    down, up = int(parts[1] or 0), int(parts[2] or 0)
                except ValueError:
                    continue
                row = current.setdefault(pid, [0, 0, short])
                row[0] += max(0, down)
                row[1] += max(0, up)
        else:
            m = re.search(r"\.(\d+)$", name)
            pid, short = (int(m.group(1)), name[:m.start()]) if m else (None, "")
    return blocks[1] if len(blocks) >= 2 else None


def app_name(path):
    """Path of a running program -> (name people know, whether it is part of macOS)."""
    base = path.rstrip("/").split("/")[-1]
    system = path.startswith(("/System/", "/usr/libexec/", "/usr/sbin/", "/usr/bin/", "/sbin/"))
    if base in _MAC_NAMES:
        return _MAC_NAMES[base], True
    app = re.search(r"/([^/]+)\.app/", path)
    if app:
        return clean_name(app.group(1)), system
    for part in reversed([p for p in path.split("/") if p]):        # .../claude/versions/2.1.0 -> claude
        if not re.match(r"^[\d.]+$", part) and part not in ("versions", "bin"):
            return clean_name(part), system
    return clean_name(base), system


def parse_ps(text):
    found = {}
    for line in text.splitlines():
        m = re.match(r"\s*(\d+)\s+(\S.*)$", line)
        if m:
            found[int(m.group(1))] = m.group(2).strip()
    return found


def internet_apps():
    """Watches for a few seconds which programs send and receive. Reads only, needs no password.
    Returns [{"name", "system", "down", "up"}] in bytes, or None if it did not work."""
    traffic = parse_nettop(run(["/usr/bin/nettop", "-x", "-n", "-d", "-L", "2", "-s", str(APP_SECONDS), "-t", "wifi", "-t", "wired",
                                "-J", "bytes_in,bytes_out"], timeout=APP_SECONDS + 15))
    if traffic is None:
        return None
    traffic = {pid: t for pid, t in traffic.items() if t[0] or t[1]}
    paths = parse_ps(run(["/bin/ps", "-o", "pid=,comm=", "-p", ",".join(str(p) for p in traffic)])) if traffic else {}
    rows = []
    for pid, (down, up, short) in traffic.items():
        # A program that closed during the check has no path any more: use the short name.
        name, system = app_name(paths[pid]) if pid in paths else (clean_name(short), False)
        if name:
            rows.append({"name": name, "system": system, "down": down, "up": up})
    return rows
