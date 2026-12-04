"""Windows back end for the dashboard. Every function only reads; none changes a setting.

It uses tools that ship with Windows 10 and 11: ping, route, arp and netsh.
Windows prints labels in the system language, so the parse_* functions avoid
depending on English words wherever the numbers alone are enough.

STATUS: written from the documented output of these tools and checked against
sample text in tests/. It has not yet been run on a real Windows computer with Wi-Fi.
"""
import csv
import ctypes
import io
import ipaddress
import re
import socket
import time

from apps import is_internet
from util import band_for_channel, clean_name, quality_to_rssi, run, signal_word

NAME = "windows"
IP = r"\d{1,3}(?:\.\d{1,3}){3}"
SCAN_WAIT_S = 4             # Windows asks drivers to finish a scan within this long
CHANNEL_WORDS = ("channel", "kanal", "canal", "canale", "kanaal")


# ---- ping ------------------------------------------------------------------
def ping_cmd(host):
    return ["ping", "-n", "1", "-w", "1000", host]


def parse_ping(text):
    """'time=5ms' and 'time<1ms' in English; other languages keep the '=5ms' shape.
    Russian writes the unit in its own letters."""
    m = re.search(r"[=<]\s*(\d+)\s*(?:ms|мс)", text)
    return float(m.group(1)) if m else None


# ---- this computer's place on the network -----------------------------------
def parse_route_print(text):
    """Reads `route print -4`. The columns are numbers, so this works in any language."""
    best = None
    rows = []
    for line in text.splitlines():
        cols = line.split()
        if len(cols) >= 5 and re.fullmatch(IP, cols[0]) and re.fullmatch(IP, cols[1]) and cols[-1].isdigit() \
                and re.fullmatch(IP, cols[-2]):
            rows.append(cols)
            if cols[0] == "0.0.0.0" and cols[1] == "0.0.0.0" and re.fullmatch(IP, cols[2]):
                metric = int(cols[-1])
                if best is None or metric < best[0]:
                    best = (metric, cols[2], cols[-2])
    if not best:
        return {"gateway": None, "iface": None, "ip": None, "network": None}
    gateway, my_ip = best[1], best[2]
    network = None
    for cols in rows:      # the row that describes the local network this computer sits in
        if cols[-2] != my_ip or cols[1] in ("0.0.0.0", "255.255.255.255"):
            continue
        try:
            net = ipaddress.ip_network("%s/%s" % (cols[0], cols[1]))
        except ValueError:
            continue
        if ipaddress.ip_address(my_ip) in net and not net.is_multicast and not net.is_loopback:
            network = net
            break
    if network is None:
        network = ipaddress.ip_network(my_ip + "/24", strict=False)
    return {"gateway": gateway, "iface": my_ip, "ip": my_ip, "network": network}


def net_info():
    return parse_route_print(run(["route", "print", "-4"]))


# ---- Wi-Fi signal -------------------------------------------------------------
def _pairs(text):
    for line in text.splitlines():
        if " : " in line:
            key, value = line.split(" : ", 1)
            yield key.strip(), value.strip()
        elif line.rstrip().endswith(" :"):
            yield line.rstrip()[:-2].strip(), ""


def parse_wlan_interface(text):
    """Reads `netsh wlan show interfaces`. Returns (signal, network name, channel)."""
    quality = rssi = channel = None
    name, band = "", ""
    for key, value in _pairs(text):
        low = key.lower()
        if re.fullmatch(r"\d{1,3}\s*%", value) and quality is None:
            quality = int(value.rstrip("% "))
        elif low == "rssi" and re.fullmatch(r"-\d{1,3}", value):
            rssi = int(value)
        elif key == "SSID":
            name = clean_name(value, 32)
        elif re.fullmatch(r"\d(?:[.,]\d)?\s*GHz", value):
            band = value.replace(",", ".").replace(" ", "").replace("GHz", " GHz")
        elif low in CHANNEL_WORDS and value.isdigit():
            channel = int(value)
    if quality is None and rssi is None:
        return None, name, channel
    if rssi is None:
        rssi = quality_to_rssi(quality)
    if not band and channel:
        band = band_for_channel(channel)
    word, bars = signal_word(rssi)
    signal = {"rssi": rssi, "quality": quality, "noise": None, "band": band,
              "channel": str(channel or ""), "label": word, "bars": bars}
    return signal, name, channel


def wifi_signal():
    return parse_wlan_interface(run(["netsh", "wlan", "show", "interfaces"]))[0]


# ---- networks in range ----------------------------------------------------------
def parse_wlan_networks(text):
    """Reads `netsh wlan show networks mode=bssid`."""
    networks, name, entry = [], None, None

    def close():
        if entry and entry.get("rssi") is not None:
            if not entry["band"] and entry["channel"]:
                entry["band"] = band_for_channel(entry["channel"])
            networks.append(entry)

    for key, value in _pairs(text):
        if re.fullmatch(r"SSID \d+", key):
            close()
            entry, name = None, clean_name(value, 32)
        elif re.fullmatch(r"BSSID \d+", key) and name is not None:
            close()
            entry = {"name": name, "channel": 0, "band": "", "rssi": None, "saved": False}
        elif entry is not None:
            if re.fullmatch(r"\d{1,3}\s*%", value) and entry["rssi"] is None:
                entry["rssi"] = quality_to_rssi(value.rstrip("% "))
            elif re.fullmatch(r"\d(?:[.,]\d)?\s*GHz", value):
                entry["band"] = value.replace(",", ".").replace(" ", "").replace("GHz", " GHz")
            elif re.fullmatch(r"\d{1,3}", value) and not entry["channel"]:
                entry["channel"] = int(value)       # the first bare number in a block is the channel
    close()
    return networks


class _Interface(ctypes.Structure):            # WLAN_INTERFACE_INFO
    _fields_ = [("guid", ctypes.c_ubyte * 16), ("description", ctypes.c_uint16 * 256), ("state", ctypes.c_int)]


class _Interfaces(ctypes.Structure):           # WLAN_INTERFACE_INFO_LIST, which holds `count` of them
    _fields_ = [("count", ctypes.c_uint32), ("index", ctypes.c_uint32), ("first", _Interface * 1)]


def request_scan():
    """Asks every Wi-Fi card to look around now. netsh only prints what Windows already remembers,
    which is often just the network in use. True if a scan was started."""
    try:
        wlan = ctypes.WinDLL("wlanapi")
        handle, version = ctypes.c_void_p(), ctypes.c_uint32()
        if wlan.WlanOpenHandle(2, None, ctypes.byref(version), ctypes.byref(handle)):
            return False
        try:
            found = ctypes.POINTER(_Interfaces)()
            if wlan.WlanEnumInterfaces(handle, None, ctypes.byref(found)):
                return False
            try:
                cards = ctypes.cast(found.contents.first, ctypes.POINTER(_Interface))
                results = [wlan.WlanScan(handle, ctypes.byref(cards[i].guid), None, None, None)
                           for i in range(found.contents.count)]
                return 0 in results
            finally:
                wlan.WlanFreeMemory(found)
        finally:
            wlan.WlanCloseHandle(handle, None)
    except (AttributeError, OSError):          # no WLAN service, or not Windows
        return False


def scan_networks(here):
    if request_scan():
        time.sleep(SCAN_WAIT_S)
    networks = parse_wlan_networks(run(["netsh", "wlan", "show", "networks", "mode=bssid"], timeout=20))
    signal, name, channel = parse_wlan_interface(run(["netsh", "wlan", "show", "interfaces"]))
    if not networks:
        return None
    return {"current_channel": channel or 0, "current_name": name or None,
            "current_band": signal["band"] if signal else None, "networks": networks}


# ---- devices on the local network -------------------------------------------------
def parse_arp(text, my_ip):
    """Reads `arp -a`. Only the block that belongs to this computer's address is used."""
    found, mine = {}, False
    for line in text.splitlines():
        head = re.search(r":\s*(" + IP + r")\s+---\s+0x", line)
        if head:
            mine = head.group(1) == my_ip
            continue
        row = re.match(r"\s*(" + IP + r")\s+((?:[0-9a-fA-F]{2}-){5}[0-9a-fA-F]{2})\s", line)
        if row and mine:
            found[row.group(1)] = row.group(2).lower().replace("-", ":")
    return found


def arp_table(info):
    return parse_arp(run(["arp", "-a"]), info["ip"])


def parse_ping_name(text, ip):
    m = re.search(r"(\S+)\s+\[" + re.escape(ip) + r"\]", text)
    name = m.group(1) if m else ""
    for suffix in (".local", ".lan", ".home"):
        if name.lower().endswith(suffix):
            name = name[:-len(suffix)]
    return "" if name == ip else clean_name(name.replace("-", " "))


def device_name(ip):
    """`ping -a` asks Windows to look the name up. Many phones give none."""
    return parse_ping_name(run(["ping", "-a", "-n", "1", "-w", "300", ip], timeout=6), ip)


def computer_name():
    return clean_name(socket.gethostname())


# ---- AirDrop radio ------------------------------------------------------------------
def airdrop_state():
    return "unsupported"        # AirDrop exists on Apple devices only


# ---- apps using the internet --------------------------------------------------------
APP_SECONDS = None          # Windows tells speeds to administrators only, so connections are counted instead
SERVICES = "svchost"


def parse_netstat(text):
    """Reads `netstat -ano`: {process id: open connections to the internet}."""
    links = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 5 or parts[0] != "TCP":
            continue
        host, pid = parts[2].rpartition(":")[0], int(parts[-1])
        if pid and is_internet(host):               # process 0 only holds connections that have already closed
            links[pid] = links.get(pid, 0) + 1
    return links


def parse_processes(text):
    """Reads Get-Process as CSV: {process id: (name people know, whether it is part of Windows)}."""
    found = {}
    for row in csv.DictReader(io.StringIO(text)):
        name = row["ProcessName"]
        if name.lower() == SERVICES:
            found[int(row["Id"])] = ("Windows", True)
        else:
            found[int(row["Id"])] = (clean_name(row["Description"] or name), False)
    return found


def internet_apps():
    """See apps.py. Needs no administrator permission."""
    connections = run(["netstat", "-ano"], timeout=15)
    links = parse_netstat(connections)
    if not links:
        return [] if connections else None
    names = parse_processes(run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                                 "Get-Process -Id %s -ErrorAction SilentlyContinue | Select-Object Id,ProcessName,Description"
                                 " | ConvertTo-Csv -NoTypeInformation" % ",".join(map(str, links))], timeout=20))
    if not names:
        return None
    return [{"name": names[pid][0], "system": names[pid][1], "links": count}
            for pid, count in links.items() if pid in names]
