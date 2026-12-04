"""What the dashboard remembers between runs. Two small files in the data folder:

  history.json   one line of totals per hour, per network, for the last 8 days
  devices.json   the names you gave your devices, and when each was first seen

Nothing here leaves the computer. Networks are told apart by the router's hardware
address, so readings from a cafe never mix with readings from home.
"""
import json
import os
import statistics
import tempfile
import threading
import time

HOUR = 3600
KEEP_HOURS = 8 * 24
HICCUP_MS = 50
MIN_SAMPLES_PER_HOUR = 30       # fewer checks than this in an hour is too little to judge it
MIN_HOURS_TO_JUDGE = 6          # hours of memory needed before saying anything about the day
BAD_SHARE = 0.05                # an hour is "rough" when 5% or more of its checks stalled


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


# One save at a time: several threads save, and an older copy must never land on top of a newer one.
_SAVING = threading.RLock()


def _save(path, data):
    tmp = None
    with _SAVING:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=os.path.dirname(path),
                                             suffix=".tmp", delete=False) as f:
                tmp = f.name
                json.dump(data, f)
            os.replace(tmp, path)
        except OSError:
            if tmp and os.path.exists(tmp):
                os.remove(tmp)


# ---- week memory -------------------------------------------------------------------
class History:
    """Per network, per hour: [checks, stalls, no answer, sum of delays, answered]."""

    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.data = {k: v for k, v in _load(path).items() if isinstance(v, dict)}

    def add(self, net_id, when, ms):
        if not net_id:
            return
        key = str(int(when // HOUR) * HOUR)
        with self.lock:
            row = self.data.setdefault(net_id, {}).setdefault(key, [0, 0, 0, 0.0, 0])
            row[0] += 1
            if ms is None:
                row[1] += 1
                row[2] += 1
            else:
                row[3] += ms
                row[4] += 1
                if ms > HICCUP_MS:
                    row[1] += 1

    def hours(self, net_id):
        with self.lock:
            return {int(k): list(v) for k, v in self.data.get(net_id, {}).items()}

    def save(self, now=None):
        cutoff = (now or time.time()) - KEEP_HOURS * HOUR
        with _SAVING:
            self._write(cutoff)

    def _write(self, cutoff):
        with self.lock:
            for net_id in list(self.data):
                kept = {k: v for k, v in self.data[net_id].items() if int(k) >= cutoff}
                if kept:
                    self.data[net_id] = kept
                else:
                    del self.data[net_id]
            snapshot = json.loads(json.dumps(self.data))
        _save(self.path, snapshot)


def week_insight(hours, localtime=time.localtime):
    """Turns the hourly totals of one network into a 'typical day' and one plain finding.

    hours: {hour start (epoch seconds): [checks, stalls, no answer, sum of delays, answered]}
    """
    by_hour = {h: {"n": 0, "stalls": 0, "days": set()} for h in range(24)}
    remembered, all_days = 0, set()
    for start, row in hours.items():
        if row[0] < MIN_SAMPLES_PER_HOUR:
            continue
        lt = localtime(start)
        day = (lt.tm_year, lt.tm_yday)
        slot = by_hour[lt.tm_hour]
        slot["n"] += row[0]
        slot["stalls"] += row[1]
        slot["days"].add(day)
        remembered += 1
        all_days.add(day)

    shares = {h: (s["stalls"] / s["n"]) for h, s in by_hour.items() if s["n"]}
    typical = statistics.median(shares.values()) if shares else 0.0
    bad = {h for h, share in shares.items() if share >= BAD_SHARE and share >= 2 * typical}
    profile = [{"hour": h, "n": by_hour[h]["n"], "days": len(by_hour[h]["days"]),
                "share": round(shares[h], 4) if h in shares else None, "bad": h in bad} for h in range(24)]
    out = {"code": "learning", "hours": remembered, "days": len(all_days), "profile": profile}
    if remembered < MIN_HOURS_TO_JUDGE:
        return out
    if not bad:
        out["code"] = "steady"
        return out
    # The longest run of rough hours in a row (a run may pass midnight). Ties: the rougher one.
    best = None
    for start in sorted(bad):
        if (start - 1) % 24 in bad and len(bad) < 24:
            continue                                  # not the first hour of its run
        length = 1
        while (start + length) % 24 in bad and length < 24:
            length += 1
        weight = sum(shares[(start + i) % 24] for i in range(length))
        if best is None or (length, weight) > (best[0], best[1]):
            best = (length, weight, start)
    length, _, start = best
    run_hours = [(start + i) % 24 for i in range(length)]
    out.update({"code": "bad_hours", "from": start, "to": (start + length) % 24,
                "bad_days": max(len(by_hour[h]["days"]) for h in run_hours)})
    return out


# ---- the names you give your devices ------------------------------------------------
class KnownDevices:
    """Per network: when it was first looked at, and one record per device."""

    def __init__(self, path):
        self.path = path
        self.lock = threading.Lock()
        self.data = {k: v for k, v in _load(path).items() if isinstance(v, dict) and "devices" in v}

    def observe(self, net_id, ids, now=None):
        """Remembers the devices seen just now. Returns their records.
        A device is 'new' when it first shows up after the very first look at this network."""
        now = now or time.time()
        with self.lock:
            net = self.data.get(net_id)
            if net is None:
                net = self.data[net_id] = {"first_look": now, "devices": {}}
            for dev in ids:
                if dev not in net["devices"] and len(net["devices"]) < 500:
                    net["devices"][dev] = {"label": "", "first_seen": now, "known": False}
            return {dev: self._view(net, dev) for dev in ids if dev in net["devices"]}

    @staticmethod
    def _view(net, dev):
        rec = net["devices"][dev]
        named = bool(rec.get("label"))
        return {"label": rec.get("label", ""), "named": named,
                "new": not named and not rec.get("known") and rec["first_seen"] > net["first_look"]}

    def set_label(self, net_id, dev, label):
        """Naming a device also marks it as one you know. An empty name removes the name only."""
        with self.lock:
            net = self.data.get(net_id)
            if not net or dev not in net["devices"]:
                return None
            net["devices"][dev]["label"] = label
            net["devices"][dev]["known"] = True
            view = self._view(net, dev)
        self.save()
        return view

    def save(self):
        with _SAVING:
            with self.lock:
                snapshot = json.loads(json.dumps(self.data))
            _save(self.path, snapshot)
