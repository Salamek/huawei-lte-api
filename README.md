# huawei-lte-api
API For huawei LAN/WAN LTE Modems,
you can use this to simply send SMS, get information about your internet usage, signal, and tons of other stuff

[![Tox tests](https://github.com/Salamek/huawei-lte-api/actions/workflows/python-test.yml/badge.svg)](https://github.com/Salamek/huawei-lte-api/actions/workflows/python-test.yml)

> Please consider sponsoring if you're using this package commercially, my time is not free :) You can sponsor me by clicking on "Sponsor" button in top button row. Thank You.


## Tested on:
#### 3G/LTE Routers:
* Huawei B310s-22 (tested with firmware `21.311.06.03.55` and `21.329.01.01.55`)
* Huawei B311-221
* Huawei B315s-22
* Huawei B525s-23a
* Huawei B525s-65a
* Huawei B715s-23c
* Huawei B528s
* Huawei B535-232
* Huawei B628-265
* Huawei B612-233
* Huawei B818-263
* Huawei E5180s-22
* Huawei E5186s-22a
* Huawei E5576-320
* Huawei E5577Cs-321
* Huawei E8231
* Huawei E5573s-320
* SoyeaLink B535-333
  
 
#### 3G/LTE USB sticks:
(Device must support NETWork mode aka. "HiLink" version, it wont work with serial mode)
* Huawei E3131
* Huawei E8372h-608
* Huawei E3372
* Huawei E3531
* Huawei E5530As-2


#### 5G Routers:
* Huawei 5G CPE Pro 2 (H122-373)
* Huawei 5G CPE Pro (H112-372)
* Huawei 5G CPE 5s (H153-381) — [Home Assistant may display 4G instead of 5G](https://github.com/Salamek/huawei-lte-api/issues/265)
* Huawei 5G CPE6 (H165-383)
* Huawei 5G CPE C7 (H173-381)

(probably will work for other Huawei LTE devices too)

### Will NOT work on:
#### LTE Routers:
* Huawei B2368-22 (Incompatible firmware, testing device needed!)
* Huawei B593s-22 (Incompatible firmware, testing device needed!)


## Installation

### PIP (pip3 on some distros)
```bash
pip install huawei-lte-api
```
### Repository
You can also use these repositories maintained by me
#### Debian and derivatives

Add repository by running these commands

```bash
wget -O- https://repository.salamek.cz/deb/salamek.gpg | sudo tee /usr/share/keyrings/salamek-archive-keyring.gpg
echo "deb     [signed-by=/usr/share/keyrings/salamek-archive-keyring.gpg] https://repository.salamek.cz/deb/pub all main" | sudo tee /etc/apt/sources.list.d/salamek.cz.list
```

And then you can install a package python3-huawei-lte-api

```bash
apt update && apt install python3-huawei-lte-api
```

#### Archlinux

Add repository by adding this at end of file /etc/pacman.conf

```
[salamek]
Server = https://repository.salamek.cz/arch/pub/any
SigLevel = Optional
```

and then install by running

```bash
pacman -Sy python-huawei-lte-api
```

#### Gentoo

```bash
emerge dev-python/huawei-lte-api
```


## Usage

```python3
from huawei_lte_api.Client import Client
from huawei_lte_api.Connection import Connection

# with Connection('http://192.168.8.1/') as connection: For limited access, I have valid credentials no need for limited access
with Connection("http://admin:MY_SUPER_TRUPER_PASSWORD@192.168.8.1/") as connection:
    client = Client(connection)  # This just simplifies access to separate API groups, you can use device = Device(connection) if you want

    print(client.device.signal())  # Can be accessed without authorization
    print(client.device.information())  # Needs valid authorization, will throw exception if invalid credentials are passed in URL


# For more API calls just look on code in the huawei_lte_api/api folder, there is no separate DOC yet
```
Result dict
```python
{
    "DeviceName": "B310s-22",
    "SerialNumber": "MY_SERIAL_NUMBER",
    "Imei": "MY_IMEI",
    "Imsi": "MY_IMSI",
    "Iccid": "MY_ICCID",
    "Msisdn": None,
    "HardwareVersion": "WL1B310FM03",
    "SoftwareVersion": "21.311.06.03.55",
    "WebUIVersion": "17.100.09.00.03",
    "MacAddress1": "EHM:MY:MAC",
    "MacAddress2": None,
    "ProductFamily": "LTE",
    "Classify": "cpe",
    "supportmode": None,
    "workmode": "LTE",
}
```

### Choosing a CSRF token source

By default, `TokenResolver.AUTO` looks for tokens on the router homepage. If none are
present, it tries `webserver/token`, then `webserver/SesTokInfo` if the first endpoint
reports that it is unsupported.

If your firmware requires a specific source, pass `token_resolver` to `Connection`
or `Session`. For example:

```python
from huawei_lte_api.Connection import Connection
from huawei_lte_api.enums.client import TokenResolver

with Connection("http://admin:password@192.168.8.1/", token_resolver=TokenResolver.SES_TOK_INFO) as connection:
    print(connection.get("device/information"))
```

`HTML`, `WEB_SERVER_TOKEN` and `SES_TOK_INFO` use only the selected source, including
on session reload. The two API options skip the homepage entirely.

### Editing Wi-Fi networks

Use `client.wlan.settings()` and `client.wlan.set_settings()` instead of the deprecated
`wifi_network_switch()` and `wifi_guest_network_switch()` helpers. For example, to
disable only guest networks:

```python
guests = [network for network in client.wlan.settings() if network.is_guest_network]
if guests:
    for network in guests:
        network.enabled = False
    client.wlan.set_settings(guests)
```

`settings()` reads the profiles once. `set_settings()` sends only the supplied
profiles and requests a Wi-Fi restart. An empty selection raises `ValueError`
without sending a request.

### Reading long SMS

A long SMS is stored by the router as several parts. Use `merge_multipart_messages()` to get it as one message:

```python3
from huawei_lte_api.api.Sms import merge_multipart_messages

for message in merge_multipart_messages(client.sms.get_messages()):
    print(message.phone, message.content)
    print("Part indexes:", message.part_indexes)
```

Pass raw, unmerged messages from the same SMS box. If you fetch multiple pages, combine the raw
messages before merging them once. Mixing merged messages with raw parts can duplicate or reorder text.

For a merged SMS, `message.index` identifies only the first part. Use `message.part_indexes`
to mark all parts as read or delete them.

The router does not expose part numbers, so this is a heuristic of the library: parts are matched by sender and date.
Two long SMS from one sender with the same date are merged together, and a missing or still arriving part is not detected.

`get_messages()` reads all pages. To limit the reading, get the pages yourself and merge them.
A long SMS split over pages you did not read will be incomplete:

```python3
from huawei_lte_api.api.Sms import Message, merge_multipart_messages

response = client.sms.get_sms_list()  # First page only
messages = merge_multipart_messages(Message.from_dict(data) for data in response["Messages"]["Message"])
```

## Code examples

Some code [examples](examples/) are in [/examples](examples/)  folder

### Local firmware update

We tested [firmware_update.py](examples/firmware_update.py) on a Huawei B310s-22
(hardware `WL1B310FM03`), upgrading from `21.311.06.03.55` to `21.329.01.01.55`.

From the repository root, preview a local `.bin` or `.zip` file without uploading it:

```sh
python -m examples.firmware_update http://192.168.8.1/ firmware.BIN
```

The script prompts for the router password and shows the model, installed firmware,
update status, file name and size. It does **not** verify the package's authenticity
or compatibility with your hardware.

**Uploading can immediately start installation and reboot the router.** Verify the
package for your exact device first. To proceed, append `--upload` to the command
and type `INSTALL` when prompted. Keep the router powered throughout the update.

If the connection drops during upload, the script checks the update status without
resending the file. If the outcome is unclear, check the installed version in the
WebUI before attempting another upload.

### Monitoring

* Monitoring traffic and signal https://github.com/littlejo/huawei-lte-examples
* Set band, show signal level and bandwidth for Huawei mobile broadband B525s-23a. https://github.com/octave21/huawei-lte
* Application that monitors Internet connectivity and restarts router when internet is not reachable https://github.com/Salamek/netkeeper
* Monitoring app with nice TUI interface (just like htop) https://github.com/pdo-smith/5gtop

### SMS

* Relay received SMS into your email https://github.com/chenwei791129/Huawei-LTE-Router-SMS-to-E-mail-Sender

## Ports to other languages

* TypeScript/JavaScript https://github.com/Salamek/huawei-lte-api-ts
* PHP https://github.com/icetee/huawei-lte-api-php

## Donations

* 250 CZK (9.79 EUR) for B535-232 fund, thx @larsvinc !
* 371,69 CZK (14.32 EUR) by Oleg Jusaew
* 292 CZK (11.50 EUR) by Toth-Mate Akos
* 441 CZK (18.12 EUR) by Olexandr Shamin
