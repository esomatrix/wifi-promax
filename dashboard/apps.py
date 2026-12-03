"""Turns what the platform back ends saw into the list of apps shown on the page.

Each back end has internet_apps(), which returns one row per program, or None if it failed:
  macOS and Linux  {"name", "system", "down", "up"}   bytes moved in APP_SECONDS seconds
  Windows          {"name", "system", "links"}        open connections, because Windows
                                                      tells speeds to administrators only
"""
import ipaddress

HEAVY_MBPS, SOME_MBPS, SHOWN_MBPS = 5, 0.5, 0.01
MAX_ROWS = 40


def is_internet(host):
    """True for an address on the internet, False for one inside the home or on this computer."""
    try:
        ip = ipaddress.ip_address(host.strip("[]").split("%")[0])
    except ValueError:
        return False
    ip = getattr(ip, "ipv4_mapped", None) or ip         # ::ffff:192.168.1.5 is really 192.168.1.5
    return ip.is_global and not ip.is_multicast


def _merge(rows, amounts):
    """One row per app name, with the amounts added up. An app is part of the system only if all of it is."""
    merged = {}
    for r in rows:
        app = merged.setdefault(r["name"], dict(r, **{a: 0 for a in amounts}))
        app["system"] = app["system"] and r["system"]
        for a in amounts:
            app[a] += r[a]
    return list(merged.values())


def by_speed(rows, seconds):
    """Biggest first, in megabits per second. Tiny amounts are left out."""
    def mbps(size):
        return size * 8 / 1e6 / seconds

    result = []
    for app in _merge(rows, ("down", "up")):
        down, up = mbps(app["down"]), mbps(app["up"])
        total = down + up
        if total >= SHOWN_MBPS:
            level = "heavy" if total >= HEAVY_MBPS else "some" if total >= SOME_MBPS else "light"
            result.append({"name": app["name"], "system": app["system"], "level": level,
                           "down": round(down, 2), "up": round(up, 2)})
    result.sort(key=lambda a: (-a["down"] - a["up"], a["name"]))
    return result[:MAX_ROWS]


def by_links(rows):
    """Most connections first."""
    return sorted(_merge(rows, ("links",)), key=lambda a: (-a["links"], a["name"]))[:MAX_ROWS]
