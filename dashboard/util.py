"""Small helpers shared by the dashboard and its macOS / Windows back ends."""
import os
import subprocess
import sys

IS_WINDOWS = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"
# On Windows: do not flash a console window for every command, and read the
# command output in the console's own character set.
_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0) if IS_WINDOWS else 0
_ENCODING = "oem" if IS_WINDOWS else "utf-8"


def run(cmd, timeout=5):
    """Run a command and return what it printed. Returns '' on any failure."""
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=_FLAGS)
        return p.stdout.decode(_ENCODING, errors="replace")
    except Exception:
        return ""


def clean_name(text, limit=40):
    """Names of networks and devices are chosen by other people. Keep them as plain,
    printable, short text. They are only ever displayed, never acted on."""
    return "".join(ch for ch in str(text) if ch.isprintable())[:limit].strip()


def signal_word(rssi):
    """Signal strength in dBm -> (plain word, bars out of 4)."""
    if rssi >= -55:
        return "strong", 4
    if rssi >= -65:
        return "good", 3
    if rssi >= -75:
        return "weak", 2
    return "poor", 1


def quality_to_rssi(percent):
    """Windows reports signal as 0-100 %. This is the usual conversion to dBm."""
    percent = max(0, min(100, int(percent)))
    return int(percent / 2) - 100


def band_for_channel(channel):
    return "2.4 GHz" if 1 <= int(channel) <= 14 else "5 GHz"


def data_dir():
    """Where the dashboard keeps what it remembers. Nothing in it leaves the computer."""
    if os.environ.get("WIFITUNER_DATA"):
        return os.environ["WIFITUNER_DATA"]
    if IS_WINDOWS:
        return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "WifiTuner")
    if IS_MAC:
        return os.path.expanduser("~/Library/Application Support/WifiTuner")
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "WifiTuner")


def band_for_freq(mhz):
    mhz = int(float(mhz))
    return "2.4 GHz" if mhz < 3000 else "5 GHz" if mhz < 5925 else "6 GHz"


def channel_for_freq(mhz):
    mhz = int(float(mhz))
    if mhz == 2484:
        return 14
    if mhz < 3000:
        return (mhz - 2407) // 5
    if mhz < 5925:
        return (mhz - 5000) // 5
    return (mhz - 5950) // 5
