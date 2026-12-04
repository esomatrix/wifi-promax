// Lists the Wi-Fi networks in range as JSON on stdout. Read-only: it joins nothing and changes nothing.
// Used by server.py. A scan takes a few seconds and briefly interrupts Wi-Fi traffic.
import CoreWLAN
import Foundation

func clean(_ s: String?) -> String {
    guard let s = s else { return "" }
    let ok = s.unicodeScalars.filter { !CharacterSet.controlCharacters.contains($0) }
    return String(String(String.UnicodeScalarView(ok)).prefix(32))
}

guard let wifi = CWWiFiClient.shared().interface() else { print("{\"error\":\"no wifi\"}"); exit(0) }
let current = wifi.wlanChannel()?.channelNumber ?? 0
func bandName(_ channel: CWChannel?) -> String {
    switch channel?.channelBand {
    case .band2GHz?: return "2.4 GHz"
    case .band5GHz?: return "5 GHz"
    case .band6GHz?: return "6 GHz"
    default: return ""
    }
}
var saved = Set<String>()
if let profiles = wifi.configuration()?.networkProfiles.array as? [CWNetworkProfile] {
    for p in profiles { if let s = p.ssid { saved.insert(s) } }
}
guard var found = try? wifi.scanForNetworks(withSSID: nil) else { print("{\"error\":\"scan failed\"}"); exit(0) }
if let remembered = wifi.cachedScanResults() { found.formUnion(remembered) }
var list: [[String: Any]] = []
for n in found {
    let ch = n.wlanChannel?.channelNumber ?? 0
    list.append(["name": clean(n.ssid), "channel": ch, "band": bandName(n.wlanChannel), "rssi": n.rssiValue,
                 "saved": n.ssid != nil && saved.contains(n.ssid!)])
}
let out: [String: Any] = ["current_channel": current, "current_band": bandName(wifi.wlanChannel()), "networks": list]
if let data = try? JSONSerialization.data(withJSONObject: out), let text = String(data: data, encoding: .utf8) { print(text) }
