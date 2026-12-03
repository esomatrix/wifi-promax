"""Turns the readings into ONE thing to do. The page holds the wording (English and Arabic);
this file only decides which advice applies and passes along the numbers it needs.

Order matters: the first rule that fits wins, most urgent first.
"""

PROVIDER_GAP_MS = 150       # internet answers this much slower than the router: the provider is the slow part
SLOW_DOWNLOAD_MBPS = 5      # below this, video stutters even on a perfect Wi-Fi


def advise(status, signal=None, speed=None, airdrop=None, networks=None, new_devices=0, week=None, platform="mac"):
    level = status.get("level")
    facts = {"gw_ms": status.get("typical_ms"), "net_ms": status.get("internet_ms"),
             "down": speed.get("down") if speed else None, "platform": platform}

    def say(code, tone, **more):
        return {"code": code, "tone": tone, "facts": dict(facts, **more)}

    if level == "starting":
        return say("starting", "idle")
    if level == "offline":
        return say("offline", "bad")
    if level == "no_internet":
        return say("no_internet", "bad")

    if level in ("hiccup", "rough"):
        if signal and signal.get("label") in ("weak", "poor"):
            return say("weak_signal", "warn")
        if airdrop and airdrop.get("code") == "cause" and airdrop.get("state") == "on":
            return say("airdrop", "warn")
        if networks and networks.get("sharing", 0) > 0:
            return say("crowded", "warn", sharing=networks["sharing"])
        return say("stalls", "warn")

    # From here on the Wi-Fi itself is fine.
    gw, net = status.get("typical_ms"), status.get("internet_ms")
    slow_reply = gw is not None and net is not None and net - gw > PROVIDER_GAP_MS
    slow_speed = facts["down"] is not None and facts["down"] < SLOW_DOWNLOAD_MBPS
    if slow_reply or slow_speed:
        return say("provider_slow", "warn")
    if new_devices:
        return say("new_device", "warn", count=new_devices)
    if week and week.get("code") == "bad_hours":
        return say("bad_hours", "good", start=week["from"], end=week["to"])
    return say("all_good", "good")
