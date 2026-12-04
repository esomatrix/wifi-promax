#!/usr/bin/env python3
"""Wifi ProMax for macOS, Windows and Linux. Local only. Needs Python 3.8+.

Usage:  python3 server.py [--open]      then open http://127.0.0.1:8765
        python3 server.py --demo        shows made-up data and measures nothing (=windows or =linux for that look)
        python3 server.py --no-memory   do not check anything while the page is closed
        python3 server.py --app         for the Mac app: use any free port if the usual one is taken,
                                        and stop when the app that started it goes away

What it does while the page is open:
  - once a second, asks the router and 1.1.1.1 for a reply and times it (ping)
  - every 30 s, reads the Wi-Fi signal strength
  - on a Mac, every 3 s, reads whether the AirDrop radio (awdl0) is on
  - once at start, and when "Scan again" is pressed, lists the Wi-Fi networks in range
  - once at start, and when "Find again" is pressed, lists the devices on this network
    (it knocks on each address of the local network and reads which ones answered)
  - once at start, and when "Check again" is pressed, lists the apps that use the internet
    (names and amounts only, never what is sent)
What it does while the page is closed, for as long as this program keeps running:
  - once a minute, five small pings to the router, so it can remember the week
It changes no settings. It listens on 127.0.0.1 only. The speed test (about 10 MB)
runs only when the button on the page is pressed. What it remembers stays in a
folder on this computer (see util.data_dir).
"""
import errno
import http.client
import ipaddress
import json
import os
import re
import shutil
import signal
import socket
import statistics
import sys
import tempfile
import threading
import time
import webbrowser
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from advice import PROVIDER_GAP_MS, advise  # noqa: E402
from apps import by_links, by_speed  # noqa: E402
from memory import HICCUP_MS, History, KnownDevices, week_insight  # noqa: E402
from util import IS_MAC, IS_WINDOWS, clean_name, data_dir, run, signal_word  # noqa: E402

if IS_WINDOWS:
    import platform_win as P  # noqa: E402
elif IS_MAC:
    import platform_mac as P  # noqa: E402
else:
    import platform_linux as P  # noqa: E402

PORT = int(os.environ.get("WIFITUNER_DASH_PORT", "8765"))
DATA_DIR = data_dir()
STATE_FILE = os.path.join(DATA_DIR, "dashboard.json")
INTERNET_HOST = "1.1.1.1"
SPEED_URL = "https://speed.cloudflare.com"
SPEED_DOWN_BYTES = 4000000      # downloaded twice
SPEED_UP_BYTES = 2000000        # uploaded once
WINDOW = 60             # seconds shown on the page
MIN_COMPARE_S = 120     # seconds needed in each AirDrop state before giving a verdict
IDLE_STOP_S = 10        # the page counts as closed this long after it stops asking
QUIET_EVERY_S = 60      # while the page is closed: one small check this often
QUIET_PINGS = 5
SPEED_ADVICE_S = 24 * 3600     # an older speed test is still shown, but no longer advised on
MAC_ADDR = re.compile(r"^(?:[0-9a-f]{2}:){5}[0-9a-f]{2}$")
DEMO = next((a.split("=", 1)[1] if "=" in a else "mac" for a in sys.argv[1:] if a.startswith("--demo")), None)
MEMORY = "--no-memory" not in sys.argv

H = History(os.path.join(DATA_DIR, "history.json"))
K = KnownDevices(os.path.join(DATA_DIR, "devices.json"))


def ping_once(host):
    return P.parse_ping(run(P.ping_cmd(host), timeout=3))


# ---- networks in range ----------------------------------------------------------
def group_networks(raw, now=None):
    """Turns the raw list from the back end into one row per network name.
    Names are set by whoever owns each router: shown as text only, never acted on."""
    found = raw["networks"]
    current = int(raw.get("current_channel") or 0)
    band = raw.get("current_band")      # channel numbers repeat between bands: 37 on 6 GHz is not 37 on 5 GHz

    def on_my_channel(channel, other_band):
        return channel == current and (not band or not other_band or other_band == band)
    if raw.get("current_name"):
        mine = clean_name(raw["current_name"], 32)
    else:
        # "Yours" = the one remembered network name that is on the channel this computer is using.
        names = {n["name"] for n in found if n["name"] and n.get("saved") and n["channel"] == current}
        mine = names.pop() if len(names) == 1 else None
    groups = {}
    for n in found:
        name = clean_name(n.get("name") or "", 32)
        g = groups.setdefault(name, {"name": name, "rssi": -200, "bands": set(), "channels": set(),
                                    "shared_rssi": None})       # strongest radio on this computer's channel
        if on_my_channel(int(n.get("channel") or 0), str(n.get("band") or "")[:8]):
            strength = int(n.get("rssi") or -200)
            g["shared_rssi"] = strength if g["shared_rssi"] is None else max(g["shared_rssi"], strength)
        g["rssi"] = max(g["rssi"], int(n.get("rssi") or -200))
        if n.get("band"):
            g["bands"].add(str(n["band"])[:8])
        if n.get("channel"):
            g["channels"].add(int(n["channel"]))
    rows = []
    for g in groups.values():
        word, bars = signal_word(g["rssi"])
        rows.append({
            "name": g["name"], "hidden": g["name"] == "", "mine": mine is not None and g["name"] == mine,
            "rssi": g["rssi"], "label": word, "bars": bars,
            "bands": sorted(g["bands"]), "channels": sorted(g["channels"]),
            "same_channel": g["shared_rssi"] is not None,
        })
    rows.sort(key=lambda r: (not r["mine"], -r["rssi"]))
    sharing = sum(1 for g in groups.values() if (mine is None or g["name"] != mine)
                  and g["shared_rssi"] is not None and g["shared_rssi"] >= -75)
    return {"at": now or time.time(), "mine": mine, "channel": current, "sharing": sharing, "list": rows[:40]}


def scan_job(net_id):
    try:
        raw = P.scan_networks(HERE)
        with S.lock:
            if S.net_id != net_id:
                pass                    # the computer moved to another network meanwhile: this list is stale
            elif raw:
                S.networks, S.scan_error = group_networks(raw), None
            else:
                S.scan_error = "failed"
    except Exception:
        with S.lock:
            S.scan_error = "failed"
    finally:
        time.sleep(2)          # let the Wi-Fi settle before readings count again
        with S.lock:
            S.scan_running = False


def start_scan():
    with S.lock:
        if S.scan_running:
            return False
        S.scan_running, S.scan_error = True, None
        net_id = S.net_id
    threading.Thread(target=scan_job, args=(net_id,), daemon=True).start()
    return True


# ---- devices on the local network -------------------------------------------------
def device_rows(info, table, names, my_name, known=None):
    """Builds the list shown on the page from the ARP table.
    known: {hardware address: {"label", "named", "new"}} from memory.KnownDevices."""
    net, my_ip, gateway = info["network"], info["ip"], info["gateway"]
    known = known or {}
    rows = [{"id": "", "ip": my_ip, "name": my_name, "kind": "this", "private": False,
             "label": "", "named": False, "new": False}]
    for ip, mac in table.items():
        first = int(mac.split(":")[0], 16)
        if ip == my_ip or ipaddress.ip_address(ip) not in net:
            continue
        if first & 1 or ip == str(net.broadcast_address):      # broadcast and group addresses are not devices
            continue
        kind = "router" if ip == gateway else "device"
        k = known.get(mac, {}) if kind == "device" else {}
        rows.append({"id": mac, "ip": ip, "name": names.get(ip, ""), "kind": kind, "private": bool(first & 2),
                     "label": k.get("label", ""), "named": bool(k.get("named")), "new": bool(k.get("new"))})
    order = {"this": 0, "router": 1, "device": 2}
    rows.sort(key=lambda r: (order[r["kind"]], not r["new"], r["label"] == "" and r["name"] == "",
                             int(ipaddress.ip_address(r["ip"]))))
    return rows[:200]


def find_devices(info, net_id):
    """Devices on the same local network as this computer. Read-only: it sends one empty
    packet to each local address so the computer learns who is there, then reads that list."""
    if not info or not info.get("ip") or not info.get("network"):
        return None
    net, my_ip = info["network"], info["ip"]
    if net.num_addresses > 1024 or not net.is_private:
        net = ipaddress.ip_network(my_ip + "/24", strict=False)
        if not net.is_private:
            return None
        info = dict(info, network=net)
    hosts = [str(h) for h in net.hosts()]
    for _ in range(2):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setblocking(False)
        for h in hosts:
            if h != my_ip:
                try:
                    sock.sendto(b"", (h, 9))
                except OSError:
                    pass
        sock.close()
        time.sleep(1.2)
    table = {ip: mac for ip, mac in P.arp_table(info).items()
             if ip != my_ip and ipaddress.ip_address(ip) in net and MAC_ADDR.match(mac)}
    names = {}

    def lookup(ip):
        names[ip] = P.device_name(ip)

    threads = [threading.Thread(target=lookup, args=(ip,)) for ip in list(table)[:64]]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    others = [mac for ip, mac in table.items() if ip != info["gateway"]]
    known = K.observe(net_id, others) if net_id else {}
    if net_id:
        K.save()
    return {"at": time.time(), "rev": 0, "list": device_rows(info, table, names, P.computer_name(), known)}


def devices_job(info, net_id):
    try:
        found = find_devices(info, net_id)
        with S.lock:
            if S.net_id != net_id:
                pass                    # the computer moved to another network meanwhile: this list is stale
            elif found:
                S.devices, S.devices_error = found, None
            else:
                S.devices_error = "failed"
    except Exception:
        with S.lock:
            S.devices_error = "failed"
    finally:
        with S.lock:
            S.devices_running = False


def start_devices():
    with S.lock:
        if S.devices_running:
            return False
        S.devices_running, S.devices_error = True, None
        info, net_id = S.net, S.net_id
    threading.Thread(target=devices_job, args=(info, net_id), daemon=True).start()
    return True


def name_device(dev, label):
    """Saves the name you typed for a device and updates the list on the page."""
    dev = str(dev).lower()
    if not MAC_ADDR.match(dev):
        return False
    with S.lock:
        net_id = S.net_id
    view = K.set_label(net_id, dev, clean_name(label, 40)) if net_id else None
    if view is None:
        return False
    with S.lock:
        if S.devices:
            for row in S.devices["list"]:
                if row["id"] == dev:
                    row.update(label=view["label"], named=view["named"], new=view["new"])
            S.devices["rev"] += 1
    return True


# ---- apps using the internet --------------------------------------------------------
def check_apps():
    rows = P.internet_apps()
    if rows is None:
        return None
    listed = by_speed(rows, P.APP_SECONDS) if P.APP_SECONDS else by_links(rows)
    return {"at": time.time(), "seconds": P.APP_SECONDS, "list": listed}


def apps_job():
    try:
        checked = check_apps()
    except Exception:
        checked = None
    with S.lock:
        if checked:
            S.apps = checked
        S.apps_error = None if checked else "failed"
        S.apps_running = False


def start_apps():
    with S.lock:
        if S.apps_running:
            return False
        S.apps_running, S.apps_error = True, None
    threading.Thread(target=apps_job, daemon=True).start()
    return True


# ---- speed test -------------------------------------------------------------------
def parse_curl_timing(text):
    """'<bytes> <start seconds> <end seconds> <http code>' -> megabits per second, or None."""
    parts = text.strip().replace(",", ".").split()
    try:
        size, start, end, code = float(parts[0]), float(parts[1]), float(parts[2]), parts[3]
    except (IndexError, ValueError):
        return None
    if code != "200" or size <= 0 or end - start <= 0:
        return None
    return size * 8 / 1e6 / (end - start)


def speed_test():
    """Two downloads and one upload against Cloudflare's speed test, using curl
    (it ships with macOS, with Windows 10 and 11, and with most Linux systems). About 10 MB."""
    curl = shutil.which("curl")
    if not curl:
        return None
    downs = []
    for _ in range(2):
        out = run([curl, "-s", "-m", "120", "-o", os.devnull,
                   "-w", "%{size_download} %{time_starttransfer} %{time_total} %{http_code}",
                   "%s/__down?bytes=%d" % (SPEED_URL, SPEED_DOWN_BYTES)], timeout=130)
        mbps = parse_curl_timing(out)
        if mbps:
            downs.append(mbps)
    if not downs:
        return None
    up = None
    tmp = tempfile.NamedTemporaryFile(prefix="wifituner-", delete=False)
    try:
        tmp.write(b"\0" * SPEED_UP_BYTES)
        tmp.close()
        out = run([curl, "-s", "-m", "120", "-o", os.devnull, "-X", "POST",
                   "-H", "Content-Type: application/octet-stream", "--data-binary", "@" + tmp.name,
                   "-w", "%{size_upload} %{time_pretransfer} %{time_total} %{http_code}",
                   SPEED_URL + "/__up"], timeout=130)
        up = parse_curl_timing(out)
    finally:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass
    return {"down": round(sum(downs) / len(downs), 1), "up": round(up, 1) if up else 0.0, "at": time.time()}


def speedtest_job():
    try:
        with S.lock:
            net_id = S.net_id
        speed = speed_test()
        with S.lock:
            if speed:
                speed["net"] = net_id               # a speed says something about this network only
                S.speed, S.speed_error = speed, None
            else:
                S.speed_error = "failed"
        if speed:
            save_state()
    except Exception:
        with S.lock:
            S.speed_error = "failed"
    finally:
        with S.lock:
            S.speed_running = False


# ---- saved state ------------------------------------------------------------------
def load_state():
    speed, counters = None, {"on": [0, 0], "off": [0, 0]}
    try:
        with open(STATE_FILE) as f:
            d = json.load(f)
        sp = d.get("speed", d)                      # older files held only the speed result
        if sp and "down" in sp:
            speed = {"down": float(sp["down"]), "up": float(sp["up"]), "at": float(sp["at"]), "net": sp.get("net")}
        c = d.get("counters")
        # AirDrop readings older than an hour are not compared with new ones.
        if c and time.time() - float(d.get("counters_at", 0)) < 3600:
            counters = {k: [int(c[k][0]), int(c[k][1])] for k in ("on", "off")}
    except Exception:
        pass
    return speed, counters


def save_state():
    with S.lock:
        d = {"speed": S.speed, "counters": S.counters, "counters_at": time.time()}
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(STATE_FILE, "w") as f:
            json.dump(d, f)
    except OSError:
        pass


class State:
    def __init__(self):
        self.lock = threading.Lock()
        self.samples = deque(maxlen=300)
        self.net = None                                 # gateway, interface, own address, local network
        self.net_id = None                              # the router's hardware address: tells networks apart
        self.last_net_id = None                         # the last network this computer was on
        self.gw_heard = False                           # has this network's router ever answered a ping?
        self.signal = None
        self.signal_at = 0.0
        self.signal_read = False                        # has a reading finished, with or without a result?
        self.airdrop = "unknown"
        self.speed, self.counters = load_state()        # counters: [seconds watched, hiccups]
        self.speed_running = False
        self.speed_error = None
        self.last_poll = 0.0
        self.networks = None
        self.scan_running = False
        self.scan_error = None
        self.scanned_once = False
        self.devices = None
        self.devices_running = False
        self.devices_error = None
        self.devices_once = False
        self.apps = None
        self.apps_running = False
        self.apps_error = None
        self.apps_once = False
        self.week = None
        self.week_at = 0.0


S = State()


def is_hiccup(ms):
    return ms is None or ms > HICCUP_MS


def refresh_net():
    """Where this computer sits, and which network it is on."""
    info = P.net_info()
    net_id = None
    gateway = info.get("gateway") if info else None
    if gateway:
        try:
            mac = P.arp_table(info).get(gateway)
            if not mac:                                 # the computer has not talked to the router yet
                ping_once(gateway)
                mac = P.arp_table(info).get(gateway)
        except Exception:
            mac = None
        net_id = mac if mac and MAC_ADDR.match(mac) else gateway
    with S.lock:
        if net_id == gateway and S.net and S.net.get("gateway") == gateway and S.net_id:
            net_id = S.net_id                           # the router did not give its address this once: same network
        if net_id and S.last_net_id and net_id != S.last_net_id:
            forget_network()
        S.net, S.net_id = info, net_id
        S.last_net_id = net_id or S.last_net_id
    return gateway, net_id


def forget_network():
    """The computer moved to another network. Nothing measured on the old one may be shown,
    or blamed, on the new one. Call with S.lock held. The speed result is kept with its network's
    name on it (see speed_here), so it comes back if the computer does."""
    S.samples.clear()
    S.gw_heard = False
    S.counters = {"on": [0, 0], "off": [0, 0]}
    S.signal, S.signal_at, S.signal_read = None, 0.0, False
    S.networks, S.scanned_once = None, False
    S.devices, S.devices_once = None, False
    S.week, S.week_at = None, 0.0


def speed_here(net_id):
    """The last speed result, if it was measured on the network this computer is on now. Call with S.lock held."""
    if not S.speed or not net_id or S.speed.get("net") != net_id:
        return None
    return {k: S.speed[k] for k in ("down", "up", "at")}


def quiet_check():
    """While the page is closed: a few pings to the router, kept for the week memory."""
    gateway, net_id = refresh_net()
    if not gateway:
        return
    readings = []
    for _ in range(QUIET_PINGS):
        readings.append((time.time(), ping_once(gateway)))
        time.sleep(0.2)
    with S.lock:
        S.gw_heard = S.gw_heard or any(ms is not None for _, ms in readings)
        heard = S.gw_heard
    if heard:                       # a router that never answers pings says nothing about the Wi-Fi
        for when, ms in readings:
            H.add(net_id, when, ms)
    H.save()


def start_lists():
    """Starts the lists the page shows, one after the other: networks, devices, apps.
    One that cannot start yet, because the one for the previous network is still running,
    is tried again a second later."""
    if not S.scanned_once:
        S.scanned_once = start_scan()
    elif not S.devices_once and not S.scan_running:
        S.devices_once = start_devices()
    elif S.devices_once and not S.apps_once and not S.devices_running:
        S.apps_once = start_apps()


def sampler():
    route_at = airdrop_at = quiet_at = 0.0
    saved_at = time.time()
    watching = False
    signal_busy = threading.Event()

    def refresh_signal():
        try:
            sig = P.wifi_signal()
            with S.lock:
                S.signal, S.signal_at = sig, time.time()
        except Exception:
            pass
        finally:
            with S.lock:
                S.signal_read = True
            signal_busy.clear()

    while True:
        t0 = time.time()
        if t0 - S.last_poll > IDLE_STOP_S:
            try:
                if watching:                            # the page was just closed: keep what it gathered
                    watching = False
                    save_state()
                    H.save()
                if MEMORY and t0 - quiet_at >= QUIET_EVERY_S:
                    quiet_at = t0
                    quiet_check()
            except Exception:
                pass
            time.sleep(1)
            continue
        watching = True
        try:
            if t0 - route_at > 30:
                refresh_net()
                route_at = t0
            if t0 - airdrop_at > 3:
                st = P.airdrop_state()
                with S.lock:
                    S.airdrop = st
                airdrop_at = t0
            if t0 - S.signal_at > 30 and not signal_busy.is_set():
                signal_busy.set()
                S.signal_at = t0
                threading.Thread(target=refresh_signal, daemon=True).start()
            start_lists()
            if t0 - saved_at > 30:
                save_state()
                H.save()
                saved_at = t0

            gw = S.net["gateway"] if S.net else None
            result = {}

            def one(key, host):
                try:
                    result[key] = ping_once(host) if host else None
                except Exception:
                    result[key] = None

            threads = [threading.Thread(target=one, args=("gw", gw)),
                       threading.Thread(target=one, args=("net", INTERNET_HOST))]
            for th in threads:
                th.start()
            for th in threads:
                th.join()

            with S.lock:
                busy = S.speed_running or S.scan_running or S.devices_running
                S.samples.append({"t": t0, "gw": result.get("gw"), "net": result.get("net"), "busy": busy})
                if result.get("gw") is not None:
                    S.gw_heard = True
                heard = S.gw_heard
                if gw and heard and not busy and S.airdrop in S.counters:
                    c = S.counters[S.airdrop]
                    c[0] += 1
                    if is_hiccup(result.get("gw")):
                        c[1] += 1
                net_id = S.net_id
            if gw and heard and not busy:
                H.add(net_id, t0, result.get("gw"))
        except Exception:
            pass                # one bad reading must not stop the measuring
        time.sleep(max(0.0, 1.0 - (time.time() - t0)))


def verdict(counters, airdrop):
    on_s, on_h = counters["on"]
    off_s, off_h = counters["off"]
    on_rate = on_h * 60.0 / on_s if on_s else None
    off_rate = off_h * 60.0 / off_s if off_s else None
    if on_s < MIN_COMPARE_S or off_s < MIN_COMPARE_S:
        code = "collecting"
    elif on_rate < 1.5:
        code = "calm"
    elif off_rate <= 0.4 * on_rate:
        code = "cause"
    elif off_rate >= 0.7 * on_rate:
        code = "not_cause"
    else:
        code = "unclear"
    return {
        "state": airdrop, "code": code, "need_s": MIN_COMPARE_S,
        "on": {"secs": on_s, "hiccups": on_h, "per_min": None if on_rate is None else round(on_rate, 1)},
        "off": {"secs": off_s, "hiccups": off_h, "per_min": None if off_rate is None else round(off_rate, 1)},
    }


def snapshot():
    now = time.time()
    with S.lock:
        recent = [s for s in S.samples if now - s["t"] <= WINDOW + 1]
        gateway = S.net["gateway"] if S.net else None
        net_id = S.net_id
        signal = dict(S.signal) if S.signal else None
        signal_read = S.signal_read
        speed = speed_here(net_id)
        running, speed_error = S.speed_running, S.speed_error
        networks = {"last": S.networks, "running": S.scan_running, "error": S.scan_error}
        devices = {"last": json.loads(json.dumps(S.devices)) if S.devices else None,
                   "running": S.devices_running, "error": S.devices_error}
        apps = {"last": S.apps, "running": S.apps_running, "error": S.apps_error}
        air = verdict({k: list(v) for k, v in S.counters.items()}, S.airdrop)
        week, week_at = S.week, S.week_at
        gw_heard = S.gw_heard
    if week is None or now - week_at > 30:
        week = week_insight(H.hours(net_id)) if net_id else week_insight({})
        with S.lock:
            S.week, S.week_at = week, now
    # Our own speed test, scan and device search disturb the Wi-Fi. Readings taken meanwhile stay on
    # the chart but say nothing about the network, so the verdict is made from the calm ones only.
    calm = [s for s in recent if not s["busy"]]
    answered = [s["gw"] for s in calm if s["gw"] is not None]
    # Some routers never answer pings. If the internet answers through one, judge by the internet's
    # answers instead, with more room for delay because they travel much further.
    router_silent = bool(gateway) and not gw_heard and not answered and any(s["net"] is not None for s in calm)
    if router_silent:
        hiccups = sum(1 for s in calm if s["net"] is None or s["net"] > PROVIDER_GAP_MS)
        lost = sum(1 for s in calm if s["net"] is None)
    else:
        hiccups = sum(1 for s in calm if is_hiccup(s["gw"]))
        lost = sum(1 for s in calm if s["gw"] is None)
    last5 = calm[-5:]
    if len(calm) < 5:
        level = "starting"
    elif not gateway or all(s["gw"] is None and s["net"] is None for s in last5):
        level = "offline"
    elif all(s["net"] is None for s in last5):
        level = "no_internet"
    elif hiccups <= 2:
        level = "smooth"
    elif hiccups <= 10:
        level = "hiccup"
    else:
        level = "rough"
    net_ok = [s["net"] for s in calm if s["net"] is not None]
    status = {
        "level": level,
        "router_silent": router_silent,
        "seconds": len(recent),
        "hiccups": hiccups,
        "lost": lost,
        "steady_pct": round(100.0 * (len(calm) - hiccups) / len(calm)) if calm else None,
        "typical_ms": round(statistics.median(answered), 1) if answered else None,
        "internet_ms": round(statistics.median(net_ok), 1) if net_ok else None,
    }
    new_devices = sum(1 for d in devices["last"]["list"] if d["new"]) if devices["last"] else 0
    recent_speed = speed if speed and now - speed["at"] <= SPEED_ADVICE_S else None
    return {
        "now": now,
        "platform": P.NAME,
        "connected": bool(gateway),
        "hiccup_ms": HICCUP_MS,
        "window": WINDOW,
        "memory": MEMORY,
        "status": status,
        "advice": advise(status, signal, recent_speed, air, networks["last"], new_devices, week, P.NAME),
        "series": [{"ago": round(now - s["t"], 1), "ms": s["gw"], "net": s["net"], "busy": s["busy"]} for s in recent],
        "signal": signal,
        "signal_read": signal_read,
        "speed": {"last": speed, "running": running, "error": speed_error},
        "airdrop": air,
        "networks": networks,
        "devices": devices,
        "apps": apps,
        "week": week,
    }


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # Windows would otherwise let a second copy start on the same port.
    allow_reuse_address = not IS_WINDOWS


class Handler(BaseHTTPRequestHandler):
    server_version = "WifiTunerDashboard"

    def log_message(self, *args):
        pass

    def _host_ok(self):
        # Only answer requests addressed to this computer by its local name. Blocks other
        # websites from reaching this page through a look-alike address.
        return self.headers.get("Host", "") in ("127.0.0.1:%d" % PORT, "localhost:%d" % PORT)

    def _send(self, code, body, ctype):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                         "connect-src 'self'; img-src data:; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, code, obj):
        return self._send(code, json.dumps(obj), "application/json")

    def _body(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 2048:
                return {}
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, "forbidden", "text/plain")
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            try:
                with open(os.path.join(HERE, "dashboard.html"), "rb") as f:
                    return self._send(200, f.read(), "text/html; charset=utf-8")
            except OSError:
                return self._send(500, "dashboard.html is missing", "text/plain")
        if path == "/api/live":
            if DEMO:
                import demo
                return self._json(200, demo.snapshot(DEMO))
            # Another website can send this request, though it cannot read the answer. It cannot add the
            # header, so only this page counts as open and starts the measuring.
            if self.headers.get("X-WifiTuner") == "1":
                S.last_poll = time.time()
            return self._json(200, snapshot())
        return self._send(404, "not found", "text/plain")

    def do_POST(self):
        # The custom header cannot be sent by another website without this server's
        # permission, which it never gives. So only this page can press the buttons.
        if not self._host_ok() or self.headers.get("X-WifiTuner") != "1":
            return self._send(403, "forbidden", "text/plain")
        body = self._body()
        if DEMO:                                    # buttons do nothing on made-up data
            return self._json(202, {"running": False, "demo": True})
        if self.path == "/api/speedtest":
            with S.lock:
                if S.speed_running:
                    return self._json(409, {"running": True})
                S.speed_running, S.speed_error = True, None
            threading.Thread(target=speedtest_job, daemon=True).start()
            return self._json(202, {"running": True})
        if self.path == "/api/devices":
            return self._json(202 if start_devices() else 409, {"running": True})
        if self.path == "/api/apps":
            return self._json(202 if start_apps() else 409, {"running": True})
        if self.path == "/api/scan":
            return self._json(202 if start_scan() else 409, {"running": True})
        if self.path == "/api/device-name":
            ok = name_device(body.get("id", ""), body.get("label", ""))
            return self._json(200 if ok else 400, {"saved": ok})
        return self._send(404, "not found", "text/plain")


def is_this_dashboard(port):
    """True if the program that holds the port is another copy of this dashboard."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.request("GET", "/")
        return (conn.getresponse().getheader("Server") or "").startswith(Handler.server_version)
    except (OSError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def stop_with(parent):
    """Stops this program when the app that started it is gone, however that happened."""
    while os.getppid() == parent:
        time.sleep(1)
    os._exit(0)


def stop(*_):
    raise KeyboardInterrupt             # leaves serve_forever the same way Ctrl+C does, so the state is saved


def main():
    global PORT
    from_app = "--app" in sys.argv
    url = "http://127.0.0.1:%d/" % PORT
    try:
        httpd = Server(("127.0.0.1", PORT), Handler)
    except OSError as e:
        taken = e.errno == errno.EADDRINUSE
        if taken and from_app:
            httpd = Server(("127.0.0.1", 0), Handler)       # the app shows whatever address is printed below
            PORT = httpd.server_address[1]
            url = "http://127.0.0.1:%d/" % PORT
        elif taken and is_this_dashboard(PORT):
            print("Wifi ProMax is already running: %s" % url)
            if "--open" in sys.argv:
                webbrowser.open(url)
            return 0
        else:
            print("Wifi ProMax could not start on port %d: %s" % (PORT, "another program is using it." if taken else e))
            return 1
    signal.signal(signal.SIGTERM, stop)
    if from_app:
        threading.Thread(target=stop_with, args=(os.getppid(),), daemon=True).start()
    if not DEMO:
        threading.Thread(target=sampler, daemon=True).start()
    print("Wifi ProMax%s: %s   (Ctrl+C to stop)" % (" (demo data)" if DEMO else "", url), flush=True)
    if "--open" in sys.argv:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    if not DEMO:
        save_state()
        H.save()
    return 0


if __name__ == "__main__":
    sys.exit(main())
