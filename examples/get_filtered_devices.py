#!/usr/bin/env python3

"""
Example code to get the list of filtered devices and the filter status.

Examples:
  # Get the list of filtered devices and the filter status
  python3 get_filtered_devices.py http://192.168.8.1/ --username admin --password PASSWORD
"""

from argparse import ArgumentParser

from huawei_lte_api.api.WLan import WLan
from huawei_lte_api.Connection import Connection

parser = ArgumentParser()
parser.add_argument("url", type=str)
parser.add_argument("--username", type=str)
parser.add_argument("--password", type=str)
parser.add_argument("--extended", action="store_true", help="Use the extended endpoint with separate blacklists and whitelists")
args = parser.parse_args()

with Connection(args.url, username=args.username, password=args.password) as connection:
    wlan = WLan(connection)

    if args.extended:
        print(f"Filter Status: {wlan.get_filter_status()}")
        for group in wlan.get_filtered_devices():
            print(group)
    else:
        for settings in wlan.mac_filter_settings():
            print(f"SSID {settings.index}: {settings.mode.name}")
            for device in settings.devices:
                print(device)
