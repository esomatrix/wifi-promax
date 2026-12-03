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
