"""Fake netsh / networksetup / nmcli for tests.

Called as: wifi.py <tool name> <args...>. Logs the full argument list, then
turns the fake Hub port on when the SSID matches the fake Hub's SSID and off
for any other network. Set "wifi_fail": true in control.json to make it fail, "wifi_fail_quiet"
to make it fail the way macOS does (a message but exit 0), and "wifi_delay_s" to make
a switch take that long. Asking which network is
joined now (nmcli -t -f active,ssid ..., netsh wlan show interfaces,
networksetup -getairportnetwork, ipconfig getsummary) answers with control.json's
"network". "mac_hides" acts like macOS 15: networksetup says it is not
associated, and "redacted" makes ipconfig hide the name too.
"""
import json
import os
import sys
import time
from pathlib import Path

STATE = Path(os.environ["FAKE_HUB_STATE"])
CONTROL = STATE / "control.json"


def ssid_from(tool: str, args: list) -> str:
    if tool == "netsh":  # netsh wlan connect name=<ssid>
        for a in args:
            if a.startswith("name="):
                return a[len("name="):]
        return ""
    if tool == "networksetup":  # networksetup -setairportnetwork <dev> <ssid>
        return args[2] if len(args) >= 3 else ""
    if tool == "nmcli":  # nmcli device wifi connect <ssid>
        return args[3] if len(args) >= 4 else ""
    return ""


def main() -> int:
    tool, args = sys.argv[1], sys.argv[2:]
    with open(STATE / "wifi.log", "a", encoding="utf-8") as f:
        f.write(json.dumps({"tool": tool, "args": args}) + "\n")
    ctrl = {}
    for _ in range(100):
        try:
            ctrl = json.loads(CONTROL.read_text(encoding="utf-8"))
            break
        except (OSError, ValueError):
            time.sleep(0.01)
    network = ctrl.get("network", "")
    if tool == "nmcli" and args[:3] == ["-t", "-f", "active,ssid"]:
        print("no:Neighbor5G")
        if network:
            print(f"yes:{network}")
        return 0
    if tool == "netsh" and args[:3] == ["wlan", "show", "interfaces"]:
        print("    Name                   : Wi-Fi")
        if network:
            print(f"    SSID                   : {network}")
            print("    BSSID                  : 00:11:22:33:44:55")
        return 0
    hides = ctrl.get("mac_hides", "")
    if tool == "networksetup" and args[:1] == ["-getairportnetwork"]:
        print(f"Current Wi-Fi Network: {network}" if network and not hides
              else "You are not associated with an AirPort network.")
        return 0
    if tool == "ipconfig" and args[:1] == ["getsummary"]:
        print("<dictionary> {")
        if network:
            print("  BSSID : <redacted>")
            print(f"  SSID : {'<redacted>' if hides == 'redacted' else network}")
        print("}")
        return 0
    time.sleep(float(ctrl.get("wifi_delay_s", 0)))  # a real switch takes seconds
    if ctrl.get("wifi_fail"):
        print(f"{tool}: could not connect to the network", file=sys.stderr)
        return 1
    ssid = ssid_from(tool, args)
    if ctrl.get("wifi_fail_quiet"):  # like macOS networksetup: says it failed, exits 0
        print(f"Could not find network {ssid}.")
        return 0
    ctrl["hub_up"] = ssid == ctrl.get("hub_ssid")
    ctrl["network"] = ssid
    tmp = CONTROL.with_suffix(".tmp-wifi")
    tmp.write_text(json.dumps(ctrl), encoding="utf-8")
    for _ in range(100):  # Windows refuses to replace a file another process has open
        try:
            os.replace(tmp, CONTROL)
            break
        except PermissionError:
            time.sleep(0.01)
    print("Connection request was completed successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
