#!/usr/bin/env python3

"""
Example code to add MAC addresses to your blocklist.

Examples:
  # Add a single MAC address
  python3 mac_filter.py http://192.168.8.1/ --username admin --password PASSWORD --mac 66:77:88:99:AA:BB --hostname device_name --status 2

  # Add multiple MAC addresses
  python3 mac_filter.py http://192.168.8.1/ --username admin --password PASSWORD --mac 66:77:88:99:AA:BB 11:22:33:44:55:66 --hostname device1 device2 --status 2
"""

from argparse import ArgumentParser

from huawei_lte_api.api.WLan import MacFilterDevice, WLan
from huawei_lte_api.Connection import Connection
from huawei_lte_api.enums.wlan import MacFilterModeEnum

parser = ArgumentParser()
parser.add_argument("url", type=str)
parser.add_argument("--username", type=str)
parser.add_argument("--password", type=str)
parser.add_argument("--mac", required=True, nargs="+", help="One or more MAC addresses to filter")
parser.add_argument("--hostname", required=True, nargs="+", help="Hostnames corresponding to MAC addresses")
parser.add_argument("--index", type=int, default=0, help="Index for the SSID (default: 0)")
parser.add_argument("--status", type=int, choices=(1, 2), required=True, help="Filter status (1=whitelist, 2=blacklist)")
args = parser.parse_args()

# Validate that we have the same number of MACs and hostnames
if len(args.mac) != len(args.hostname):
    parser.error("The number of MAC addresses and hostnames must be the same")

with Connection(args.url, username=args.username, password=args.password) as connection:
    wlan = WLan(connection)

    settings = wlan.mac_filter_settings()
    network = next((item for item in settings if item.index == args.index), None)
    if network is None:
        parser.error(f"SSID index {args.index} not found")
    mode = MacFilterModeEnum(args.status)
    if network.devices and network.mode != mode:
        parser.error("Refusing to change the mode of a non-empty filter list")
    network.mode = mode
    network.devices.extend(MacFilterDevice(mac, hostname) for mac, hostname in zip(args.mac, args.hostname))
    print(f"Response: {wlan.set_mac_filter_settings(settings)}")
