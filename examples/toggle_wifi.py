#!/usr/bin/env python3
"""
Example code on how to toggle Wi-Fi on and off:
python3 toggle_wifi.py http://admin:PASSWORD@192.168.8.1/ 1
python3 toggle_wifi.py http://admin:PASSWORD@192.168.8.1/ 0
"""

from argparse import ArgumentParser

from huawei_lte_api.Client import Client
from huawei_lte_api.Connection import Connection
from huawei_lte_api.enums.client import ResponseEnum

parser = ArgumentParser()
parser.add_argument("url", type=str)
parser.add_argument("enabled", type=int, choices=(0, 1), help="0 to disable Wi-Fi, 1 to enable it")
parser.add_argument("--username", type=str)
parser.add_argument("--password", type=str)
args = parser.parse_args()

with Connection(args.url, username=args.username, password=args.password) as connection:
    client = Client(connection)
    networks = client.wlan.settings()
    for network in networks:
        network.enabled = bool(args.enabled)
    if client.wlan.set_settings(networks) == ResponseEnum.OK.value:
        print("Wi-Fi was toggled successfully")
    else:
        print("Error")
