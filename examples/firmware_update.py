#!/usr/bin/env python3
"""Preview a local firmware update. Uploading may immediately flash and reboot the router.

From the repository root:
python -m examples.firmware_update http://192.168.8.1/ firmware.BIN

Only add --upload after independently verifying the package for this exact device.
Keep power connected. If monitoring fails, check the router before retrying.
"""

from __future__ import annotations

import re
import time
from argparse import ArgumentParser
from getpass import getpass
from pathlib import Path

import requests

from huawei_lte_api.Client import Client
from huawei_lte_api.Connection import Connection
from huawei_lte_api.enums.online_update import OnlineUpdateStatusEnum as Status

WARNING = "Flash at your own risk. If your router turns into a brick or explodes in your face, the maintainers aren't responsible."


def update_status(client: Client) -> Status:
    return Status(int(client.monitoring.check_notifications()["OnlineUpdateStatus"]))


def confirm_download_failure(action: str) -> None:
    try:
        answer = input(f"Router reported DOWNLOAD_FAILED (20). Continue {action}? [y/N] ")
    except EOFError:
        answer = ""
    if answer.strip().lower() not in ("y", "yes"):
        msg = "Stopped after DOWNLOAD_FAILED (20). Check the router before retrying."
        raise RuntimeError(msg)


def wait_for_update(client: Client, timeout: int = 900) -> None:
    deadline = time.monotonic() + timeout
    delay = 6
    previous = None
    while time.monotonic() + delay < deadline:
        time.sleep(delay)
        try:
            status = update_status(client)
        except requests.RequestException:
            print("Status unavailable. Retrying the status check in 10 seconds.")
            delay = 10
            continue
        print("Update status:", status.name)
        if status in (Status.SUCCESS_WITH_DATA, Status.SUCCESS_WITHOUT_DATA):
            return
        if status == Status.DOWNLOAD_FAILED and previous != status:
            confirm_download_failure("monitoring without resending the firmware")
        if status in (Status.BATTERY_LOW, Status.FAILED_WITH_DATA, Status.FAILED_WITHOUT_DATA):
            msg = f"Router reported {status.name}"
            raise RuntimeError(msg)
        previous = status
        delay = 3
    msg = "Update outcome unknown. Check the router; do not retry the upload automatically."
    raise TimeoutError(msg)


def preview(client: Client, package: Path) -> None:
    if package.suffix.lower() not in (".bin", ".zip") or not package.is_file() or not package.stat().st_size:
        msg = "Expected a non-empty .bin or .zip firmware file"
        raise ValueError(msg)
    device = client.device.information()
    print("Device:", device["DeviceName"], "Current firmware:", device["SoftwareVersion"])
    print("Package:", package.name, "Bytes:", package.stat().st_size)
    print("Update status:", update_status(client).name)
    print("Verify the package source, model and firmware compatibility before uploading.")


def upload(client: Client, package: Path) -> None:
    if str(client.global_.module_switch().get("localupdate_enabled")).strip() != "1":
        msg = "Local updates are not enabled"
        raise RuntimeError(msg)
    if str(client.monitoring.status().get("voice_busy")).strip() == "1":
        msg = "Voice call in progress"
        raise RuntimeError(msg)
    status = update_status(client)
    if status == Status.DOWNLOAD_FAILED:
        confirm_download_failure("with the firmware upload")
    elif status not in (Status.IDLE, Status.NEW_VERSION_FOUND, Status.UP_TO_DATE):
        msg = "Router is not idle or ready for a local update"
        raise RuntimeError(msg)

    with package.open("rb") as firmware:
        try:
            response = client.file_manager.upload(firmware, package.name)
        except (requests.Timeout, requests.ConnectionError):
            # A socket timeout during sendall can surface as ConnectionError.
            print("Upload connection lost or timed out. Checking router status without resending the firmware.")
        else:
            if not re.search(r"(?:^|>)\s*ok\s*(?:<|$)", response, re.IGNORECASE):
                msg = "Upload not acknowledged. Check the WebUI before taking any further action."
                raise RuntimeError(msg)
    wait_for_update(client)


def main() -> None:
    parser = ArgumentParser(description=__doc__, epilog=WARNING)
    parser.add_argument("url", help="Router URL without credentials")
    parser.add_argument("package", type=Path)
    parser.add_argument("--username", default="admin")
    parser.add_argument("--upload", action="store_true", help="Prompt to upload and install firmware")
    args = parser.parse_args()
    # urllib3 also uses the connect timeout while sending the firmware.
    with Connection(args.url, username=args.username, password=getpass("Router password: "), timeout=(120, 120)) as connection:
        client = Client(connection)
        preview(client, args.package)
        if not args.upload:
            print("Preview only. No firmware uploaded.")
            return
        print(WARNING)
        if input("This can flash and reboot your router. Type INSTALL to proceed: ") != "INSTALL":
            print("Cancelled.")
            return
        try:
            upload(client, args.package)
        except (RuntimeError, TimeoutError) as exc:
            raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
