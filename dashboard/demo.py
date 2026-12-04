"""Made-up readings for `server.py --demo`. Nothing here is measured and nothing is real:
the network names, device names and addresses are invented. Used for screenshots, and
to let people look at the dashboard before running it on their own network."""
import time

from advice import advise
from memory import HOUR, week_insight
from util import signal_word

_SPIKES = {44: 138.0, 43: 72.0, 21: None, 20: 95.0, 9: 64.0}     # seconds ago -> delay (None = no answer)


def _series():
    rows, seed = [], 7
    for ago in range(60, 0, -1):
        seed = (seed * 1103515245 + 12345) % 2147483648          # fixed pattern, same every time
        ms = _SPIKES[ago] if ago in _SPIKES else round(4.5 + (seed % 40) / 10.0, 1)
        net = None if ms is None else round(ms + 11.0 + (seed % 30) / 10.0, 1)     # the internet reply includes the Wi-Fi part
        rows.append({"ago": float(ago), "ms": ms, "net": net, "busy": False})
    return rows


def _network(name, rssi, bands, channels, mine=False, same=False):
    word, bars = signal_word(rssi)
    return {"name": name, "hidden": name == "", "mine": mine, "rssi": rssi, "label": word, "bars": bars,
            "bands": bands, "channels": channels, "same_channel": same or mine}


def _device(ip, kind="device", name="", label="", private=False, new=False):
    return {"id": "" if kind == "this" else "02:00:00:00:00:%02x" % int(ip.split(".")[-1]),
            "ip": ip, "name": name, "kind": kind, "private": private,
            "label": label, "named": bool(label), "new": new}


def _week(now):
    """Six days of made-up hours: calm all day, rough from 8 to 11 in the evening."""
    this_hour = int(now // HOUR) * HOUR
    hours = {}
    for back in range(1, 6 * 24):
        start = this_hour - back * HOUR
        hour = time.localtime(start).tm_hour
        if 1 <= hour <= 6:
            continue                                   # the computer was asleep
        share = 0.11 if hour in (21, 22) else 0.07 if hour == 20 else 0.012 if hour in (9, 14) else 0.006
        checks = 1800
        hours[start] = [checks, int(checks * share), int(checks * share / 6), checks * 6.0, checks]
    return week_insight(hours)


def snapshot(platform="mac"):
    now = time.time()
    series = _series()
    hiccups = sum(1 for s in series if s["ms"] is None or s["ms"] > 50)
    mac = platform == "mac"
    signal = {"rssi": -52 if mac else -56, "quality": 88 if platform == "windows" else None,
              "noise": -93 if mac else None, "band": "5 GHz", "channel": "40",
              "label": "strong" if mac else "good", "bars": 4 if mac else 3}
    if mac:
        airdrop = {"state": "off", "code": "cause", "need_s": 120,
                   "on": {"secs": 300, "hiccups": 31, "per_min": 6.2}, "off": {"secs": 180, "hiccups": 2, "per_min": 0.7}}
    else:
        airdrop = {"state": "unsupported", "code": "collecting", "need_s": 120,
                   "on": {"secs": 0, "hiccups": 0, "per_min": None}, "off": {"secs": 0, "hiccups": 0, "per_min": None}}
    networks = {"at": now - 120, "mine": "Home Wi-Fi", "channel": 40, "sharing": 1, "list": [
        _network("Home Wi-Fi", -48, ["2.4 GHz", "5 GHz"], [6, 40], mine=True),
        _network("Coffee Corner", -63, ["5 GHz"], [40], same=True),
        _network("", -66, ["5 GHz"], [36]),
        _network("Flat 12", -71, ["2.4 GHz"], [1]),
        _network("Bookshop Guest", -74, ["2.4 GHz", "5 GHz"], [11, 52]),
        _network("Print Studio", -82, ["2.4 GHz"], [6]),
        _network("Garden Office", -88, ["5 GHz"], [149]),
    ]}
    this_name = {"mac": "Demo MacBook", "windows": "Demo PC", "linux": "Demo Laptop"}.get(platform, "Demo PC")
    devices = {"at": now - 90, "rev": 0, "list": [
        _device("192.168.0.23", "this", name=this_name),
        _device("192.168.0.1", "router"),
        _device("192.168.0.60", private=True, new=True),
        _device("192.168.0.47", label="Mum's phone", private=True),
        _device("192.168.0.31", name="Living Room TV", label="TV"),
        _device("192.168.0.52", name="Office Printer"),
    ]}
    apps = [
        {"name": "Cloud Backup", "system": False, "level": "heavy", "down": 0.2, "up": 8.4},
        {"name": "Web Browser", "system": False, "level": "some", "down": 2.6, "up": 0.1},
        {"name": "Music Player", "system": False, "level": "light", "down": 0.3, "up": 0.02},
        {"name": "Software Update", "system": True, "level": "light", "down": 0.04, "up": 0.01},
    ]
    if platform == "windows":
        apps = [{"name": a["name"], "system": a["system"], "links": n} for a, n in zip(apps, (14, 9, 3, 2))]
    status = {"level": "hiccup", "router_silent": False, "seconds": 60, "hiccups": hiccups, "lost": 1,
              "steady_pct": round(100.0 * (60 - hiccups) / 60), "typical_ms": 6.4, "internet_ms": 18.0}
    speed = {"down": 48.2, "up": 11.6, "at": now - 600}
    week = _week(now)
    return {
        "now": now, "demo": True, "platform": platform, "connected": True, "hiccup_ms": 50, "window": 60,
        "memory": True,
        "status": status,
        "advice": advise(status, signal, speed, airdrop, networks, 1, week, platform),
        "series": series,
        "signal": signal, "signal_read": True,
        "speed": {"last": speed, "running": False, "error": None},
        "airdrop": airdrop,
        "networks": {"last": networks, "running": False, "error": None},
        "devices": {"last": devices, "running": False, "error": None},
        "apps": {"last": {"at": now - 60, "seconds": None if platform == "windows" else 5, "list": apps}, "running": False, "error": None},
        "week": week,
    }
