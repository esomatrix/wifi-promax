"""Linux back end for the dashboard. Every function only reads; none changes a setting.

It uses `ping` and `ip` (present on every desktop Linux), reads /proc/net/wireless for
the signal, and uses `nmcli` (NetworkManager) and `iw` when they are installed. Device
names come from `avahi-resolve` or `getent` when available.

STATUS: written from the documented output of these tools and checked against
sample text in tests/. It has not yet been run on a real Linux computer with Wi-Fi.
"""
import ipaddress
import re
import shutil
import socket
import time

from apps import is_internet
from util import band_for_freq, channel_for_freq, clean_name, quality_to_rssi, run, signal_word

NAME = "linux"
IP = r"\d{1,3}(?:\.\d{1,3}){3}"


# ---- ping ------------------------------------------------------------------
def ping_cmd(host):
    return ["ping", "-c", "1", "-W", "1", host]


def parse_ping(text):
    m = re.search(r"time[=<]\s*([\d.]+)\s*ms", text)
    return round(float(m.group(1)), 1) if m else None


# ---- this computer's place on the network -----------------------------------
def parse_default_route(text):
    """Reads `ip route show default`. With several default routes, the lowest metric wins."""
    best = None
    for line in text.splitlines():
        m = re.search(r"default via (" + IP + r") dev (\S+)", line)
        if not m:
            continue
        metric = re.search(r"metric (\d+)", line)
        metric = int(metric.group(1)) if metric else 0
        if best is None or metric < best[0]:
            best = (metric, m.group(1), m.group(2))
    return (best[1], best[2]) if best else (None, None)


def parse_addr(text):
    m = re.search(r"inet (" + IP + r")/(\d{1,2})", text)
    return (m.group(1), int(m.group(2))) if m else (None, None)


def net_info():
    gateway, iface = parse_default_route(run(["ip", "route", "show", "default"]))
    ip, bits = parse_addr(run(["ip", "-4", "-o", "addr", "show", "dev", iface])) if iface else (None, None)
    network = ipaddress.ip_network("%s/%d" % (ip, bits), strict=False) if ip else None
    return {"gateway": gateway, "iface": iface, "ip": ip, "network": network}


# ---- Wi-Fi signal -------------------------------------------------------------
def parse_proc_wireless(text):
    """Reads /proc/net/wireless. Returns (interface, signal in dBm) for the first Wi-Fi card."""
    for line in text.splitlines()[2:]:
        m = re.match(r"\s*(\S+):\s+\S+\s+(-?[\d.]+)\s+(-?[\d.]+)", line)
        if m:
            level = float(m.group(3).rstrip("."))
            if level > 0:                      # a few drivers report 0-100 instead of dBm
                level = quality_to_rssi(level)
            return m.group(1), int(level)
    return None, None


def parse_iw_link(text):
    m = re.search(r"freq:\s*([\d.]+)", text)
    return int(float(m.group(1))) if m else None


def wifi_signal():
    try:
        with open("/proc/net/wireless") as f:
            iface, rssi = parse_proc_wireless(f.read())
    except OSError:
        iface, rssi = None, None
    if rssi is None:
        return None
    freq = parse_iw_link(run(["iw", "dev", iface, "link"])) if shutil.which("iw") else None
    word, bars = signal_word(rssi)
    return {"rssi": rssi, "quality": None, "noise": None,
            "band": band_for_freq(freq) if freq else "", "channel": str(channel_for_freq(freq)) if freq else "",
            "label": word, "bars": bars}


# ---- networks in range ----------------------------------------------------------
def _split_terse(line):
    """nmcli -t separates fields with ':' and writes a real ':' inside a value as '\\:'."""
    fields, cur, i = [], "", 0
    while i < len(line):
        ch = line[i]
        if ch == "\\" and i + 1 < len(line):
            cur += line[i + 1]
            i += 2
            continue
        if ch == ":":
            fields.append(cur)
            cur = ""
        else:
            cur += ch
        i += 1
    fields.append(cur)
    return fields


def parse_nmcli_wifi(text):
    """Reads `nmcli -t -f IN-USE,SSID,CHAN,FREQ,SIGNAL dev wifi list`."""
    networks, current_name, current_channel = [], None, 0
    for line in text.splitlines():
        f = _split_terse(line)
        if len(f) < 5 or not f[2].strip().isdigit() or not f[4].strip().isdigit():
            continue
        name = clean_name(f[1], 32)
        channel = int(f[2])
        freq = re.match(r"\s*(\d+)", f[3])
        entry = {"name": name, "channel": channel, "band": band_for_freq(freq.group(1)) if freq else "",
                 "rssi": quality_to_rssi(f[4]), "saved": False}
        networks.append(entry)
        if f[0].strip() == "*":
            current_name, current_channel = name, channel
    return networks, current_name, current_channel


def scan_networks(here):
    if not shutil.which("nmcli"):
        return None
    cmd = ["nmcli", "-t", "-f", "IN-USE,SSID,CHAN,FREQ,SIGNAL", "dev", "wifi", "list"]
    networks, name, channel = parse_nmcli_wifi(run(cmd + ["--rescan", "yes"], timeout=30))
    if not networks:                           # asking for a fresh scan can be refused; fall back to the last one
        networks, name, channel = parse_nmcli_wifi(run(cmd, timeout=20))
    if not networks:
        return None
    bands = {n["band"] for n in networks if n["name"] == name and n["channel"] == channel}
    band = bands.pop() if len(bands) == 1 else None
    return {"current_channel": channel or 0, "current_name": name or None, "current_band": band,
            "networks": networks}


# ---- devices on the local network -------------------------------------------------
def parse_neigh(text):
    """Reads `ip neigh show dev IFACE`."""
    found = {}
    for line in text.splitlines():
        m = re.match(r"(" + IP + r")\s+lladdr\s+((?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2})", line.strip())
        if m:
            found[m.group(1)] = m.group(2).lower()
    return found


def arp_table(info):
    return parse_neigh(run(["ip", "neigh", "show", "dev", info["iface"]])) if info.get("iface") else {}


def parse_resolved_name(text, ip):
    """Reads `avahi-resolve -a IP` or `getent hosts IP`: the address, then the name."""
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] == ip:
            name = parts[1].rstrip(".")
            for suffix in (".local", ".lan", ".home"):
                if name.lower().endswith(suffix):
                    name = name[:-len(suffix)]
            return "" if name == ip else clean_name(name.replace("-", " "))
    return ""


def device_name(ip):
    if shutil.which("avahi-resolve"):
        name = parse_resolved_name(run(["avahi-resolve", "-a", ip], timeout=4), ip)
        if name:
            return name
    return parse_resolved_name(run(["getent", "hosts", ip], timeout=4), ip)


def computer_name():
    return clean_name(socket.gethostname())


# ---- AirDrop radio ------------------------------------------------------------------
def airdrop_state():
    return "unsupported"        # AirDrop exists on Apple devices only


# ---- apps using the internet --------------------------------------------------------
APP_SECONDS = 5


def parse_ss(text):
    """Reads `ss -tinpH`: a line per connection, with its counters on that line or the next.
    Returns {both ends of the connection: {"name", "down", "up"}}, internet connections of known programs only."""
    found = {}
    for block in re.split(r"\n(?=\S)", text):
        ends = re.search(r"\s(\S+):\d+\s+(\S+):\d+\s", block)
        program = re.search(r'users:\(\("([^"]+)"', block)
        if not ends or not program or not is_internet(ends.group(2)):
            continue
        counters = dict(re.findall(r"\b(bytes_received|bytes_acked):(\d+)", block))
        found[ends.group(0).strip()] = {"name": clean_name(program.group(1)),
                                        "down": int(counters.get("bytes_received", 0)),
                                        "up": int(counters.get("bytes_acked", 0))}
    return found


def internet_apps():
    """See apps.py. Compares two looks at the open connections. Needs no password, and sees
    TCP only: Linux keeps no counters for UDP, which video calls and some browsers use."""
    if not shutil.which("ss"):
        return None
    command = ["ss", "-tinpH"]
    before = parse_ss(run(command))
    time.sleep(APP_SECONDS)
    rows = []
    for ends, now in parse_ss(run(command)).items():
        start = before.get(ends, {"down": 0, "up": 0})          # a new connection started at zero
        rows.append({"name": now["name"], "system": False,
                     "down": max(0, now["down"] - start["down"]), "up": max(0, now["up"] - start["up"])})
    return rows
