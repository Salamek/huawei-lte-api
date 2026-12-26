from __future__ import annotations

import dataclasses
import warnings
from collections import OrderedDict
from typing import TYPE_CHECKING, Any

from huawei_lte_api.ApiGroup import ApiGroup
from huawei_lte_api.enums.wlan import AuthModeEnum, MacFilterModeEnum, WepEncryptModeEnum, WpaEncryptModeEnum
from huawei_lte_api.Tools import Tools

if TYPE_CHECKING:
    from collections.abc import Iterable

    from huawei_lte_api.Session import GetResponseType, SetResponseType

# Constants for repeated string patterns
WIFI_MAC_FILTER_MAC_TEMPLATE = "WifiMacFilterMac{}"
WIFI_HOSTNAME_TEMPLATE = "wifihostname{}"


@dataclasses.dataclass
class MacFilterDevice:
    mac: str
    hostname: str | None = None


@dataclasses.dataclass
class MacFilterSettings:
    """One shared list of devices, interpreted according to this SSID's mode."""

    index: int
    mode: MacFilterModeEnum
    devices: list[MacFilterDevice] = dataclasses.field(default_factory=list)
    slot_count: int | None = None

    @classmethod
    def from_dict(cls, data: dict) -> MacFilterSettings:
        devices = []
        prefix = WIFI_MAC_FILTER_MAC_TEMPLATE.format("")
        indices = [int(key[len(prefix) :]) for key in data if key.startswith(prefix) and key[len(prefix) :].isdigit()]
        for i in sorted(indices):
            mac = (data[WIFI_MAC_FILTER_MAC_TEMPLATE.format(i)] or "").strip()
            if mac:
                devices.append(MacFilterDevice(mac, data.get(WIFI_HOSTNAME_TEMPLATE.format(i))))
        slots = max(indices) + 1 if indices else None
        return cls(int(data["Index"]), MacFilterModeEnum(int(data["WifiMacFilterStatus"])), devices, slots)

    def to_dict(self) -> dict[str, str | None]:
        slots = self.slot_count if self.slot_count is not None else len(self.devices)
        if len(self.devices) > slots:
            msg = f"SSID {self.index} has only {slots} MAC filter slots"
            raise ValueError(msg)

        data: dict[str, str | None] = {"Index": str(self.index), "WifiMacFilterStatus": str(self.mode.value)}
        # Explicitly clear unused slots so removed devices don't remain on the router.
        for i in range(slots):
            device = self.devices[i] if i < len(self.devices) else None
            data[WIFI_MAC_FILTER_MAC_TEMPLATE.format(i)] = device.mac if device else None
            data[WIFI_HOSTNAME_TEMPLATE.format(i)] = device.hostname if device else None
        return data


@dataclasses.dataclass
class WLanSettings:
    index: int
    enabled: bool
    ssid: str
    mac: str | None
    broadcast: bool
    auth_mode: str
    id: str | None
    radius_key: str | None
    wpa_encryption_modes: str
    wep_key_index: int
    guest_off_time: int
    is_guest_network: bool

    @classmethod
    def from_dict(cls, data: dict) -> WLanSettings:
        return WLanSettings(
            index=int(data.get("Index", 0)),
            enabled=str(data.get("WifiEnable")).strip() == "1",
            ssid=data.get("WifiSsid", ""),
            mac=data.get("WifiMac"),
            broadcast=str(data.get("WifiBroadcast")).strip() == "1",
            auth_mode=(data.get("WifiAuthmode") or "").strip(),
            wpa_encryption_modes=(data.get("WifiWpaencryptionmodes") or "").strip(),
            wep_key_index=int(data.get("WifiWepKeyIndex", 0)),
            guest_off_time=int(data.get("wifiguestofftime", 0)),
            is_guest_network=str(data.get("wifiisguestnetwork")).strip() == "1",
            id=data.get("ID"),
            radius_key=data.get("WifiRadiusKey"),
        )

    def to_dict(self) -> dict[str, str | None]:
        return {
            "Index": str(self.index),
            "WifiEnable": "1" if self.enabled else "0",
            "WifiSsid": self.ssid,
            "WifiMac": self.mac,
            "WifiBroadcast": "1" if self.broadcast else "0",
            "WifiAuthmode": self.auth_mode,
            "WifiWpaencryptionmodes": self.wpa_encryption_modes,
            "WifiWepKeyIndex": str(self.wep_key_index),
            "wifiguestofftime": str(self.guest_off_time),
        }


class WLan(ApiGroup):
    def wifi_feature_switch(self) -> GetResponseType:
        return self._get_dict("wlan/wifi-feature-switch")

    def station_information(self) -> GetResponseType:
        return self._get_dict("wlan/station-information")

    def basic_settings(self) -> GetResponseType:
        return self._get_dict("wlan/basic-settings")

    def set_basic_settings(self, ssid: str, hide: bool = False, wifi_restart: bool = False) -> SetResponseType:
        return self._session.post_set(
            "wlan/basic-settings",
            OrderedDict(
                (
                    ("WifiSsid", ssid),
                    ("WifiHide", hide),
                    ("WifiRestart", int(wifi_restart)),
                )
            ),
        )

    def security_settings(self) -> GetResponseType:
        return self._get_dict("wlan/security-settings")

    def set_security_settings(
        self,
        wpa_psk: str,
        wep_key: str = "",
        wpa_encryption_mode: WpaEncryptModeEnum = WpaEncryptModeEnum.MIX,
        wep_encryption_mode: WepEncryptModeEnum = WepEncryptModeEnum.WEP128,
        auth_mode: AuthModeEnum = AuthModeEnum.AUTO,
        wifi_restart: bool = True,
    ) -> SetResponseType:
        return self._session.post_set(
            "wlan/security-settings",
            OrderedDict(
                (
                    ("WifiAuthmode", auth_mode.value),
                    ("WifiWepKey1", wep_key),
                    ("WifiWpaencryptionmodes", wpa_encryption_mode.value),
                    ("WifiBasicencryptionmodes", wep_encryption_mode.value),
                    ("WifiWpapsk", wpa_psk),
                    ("WifiRestart", int(wifi_restart)),
                )
            ),
        )

    def multi_security_settings(self) -> GetResponseType:
        return self._get_dict("wlan/multi-security-settings")

    def multi_security_settings_ex(self) -> GetResponseType:
        return self._get_dict("wlan/multi-security-settings-ex")

    def multi_basic_settings(self) -> GetResponseType:
        return self._get_dict("wlan/multi-basic-settings")

    def set_multi_basic_settings(self, clients: list) -> SetResponseType:
        """Submit raw SSID settings and restart Wi-Fi."""
        return self._session.post_set(
            "wlan/multi-basic-settings",
            {
                "Ssids": {
                    "Ssid": clients,
                },
                "WifiRestart": 1,
            },
        )

    def settings(self) -> list[WLanSettings]:
        """Read one editable settings object per SSID."""
        data = Tools.enforce_list_response(self.multi_basic_settings(), "Ssid")
        return [WLanSettings.from_dict(item) for item in data["Ssids"]["Ssid"] or []]

    def set_settings(self, settings: Iterable[WLanSettings]) -> SetResponseType:
        """Save the supplied SSIDs and restart Wi-Fi without reading the router."""
        ssids = [item.to_dict() for item in settings]
        if not ssids:
            msg = "At least one Wi-Fi network is required"
            raise ValueError(msg)
        return self.set_multi_basic_settings(ssids)

    def host_list(self) -> GetResponseType:
        hosts = self._get_dict("wlan/host-list")
        # Make sure Hosts->Host is a list
        # It may be returned as a single dict if only one is associated,
        # as well as sometimes None.
        return Tools.enforce_list_response(hosts, "Host")

    def handover_setting(self) -> GetResponseType:
        return self._get_dict("wlan/handover-setting")

    def set_handover_setting(self, handover: int) -> SetResponseType:
        """
        G3_PREFER = 0
        WIFI_PREFER = 2
        :param handover:
        """
        return self._session.post_set(
            "wlan/handover-setting",
            {
                "Handover": handover,
            },
        )

    def multi_switch_settings(self) -> GetResponseType:
        return self._get_dict("wlan/multi-switch-settings")

    def mac_filter_settings(self) -> list[MacFilterSettings]:
        """Read the single-list MAC filter configuration for each SSID."""
        data = Tools.enforce_list_response(self.multi_macfilter_settings(), "Ssid")
        return [MacFilterSettings.from_dict(item) for item in data["Ssids"]["Ssid"]]

    def set_mac_filter_settings(self, settings: Iterable[MacFilterSettings]) -> SetResponseType:
        """Save the supplied SSIDs without fetching or merging existing filters."""
        ssids = [item.to_dict() for item in settings]
        if not ssids:
            msg = "At least one MAC filter configuration is required"
            raise ValueError(msg)
        return self.set_multi_macfilter_settings(ssids)

    def multi_macfilter_settings(self) -> GetResponseType:
        return self._get_dict("wlan/multi-macfilter-settings")

    def set_multi_macfilter_settings(self, clients: list) -> SetResponseType:
        """
        :param clients: list of dicts with format {'WifiMacFilterMac0': 'mac address','wifihostname0': 'name', 'Index': 'number', 'WifiMacFilterStatus': 'number(1 or 2)'}
        """
        return self._session.post_set(
            "wlan/multi-macfilter-settings",
            {
                "Ssids": {
                    "Ssid": clients,
                },
            },
        )

    def multi_macfilter_settings_ex(self) -> GetResponseType:
        return self._get_dict("wlan/multi-macfilter-settings-ex")

    def mac_filter(self) -> GetResponseType:
        return self._get_dict("wlan/mac-filter")

    def set_mac_filter(self, hostname: str, mac: str) -> SetResponseType:
        return self._session.post_set(
            "wlan/mac-filter",
            OrderedDict(
                (
                    ("wifihostname", hostname),
                    ("WifiMacFilterMac", mac),
                )
            ),
        )

    def oled_showpassword(self) -> GetResponseType:
        return self._get_dict("wlan/oled-showpassword")

    def wps(self) -> GetResponseType:
        return self._get_dict("wlan/wps")

    def wps_appin(self) -> GetResponseType:
        return self._get_dict("wlan/wps-appin")

    def set_wps_appin(self, wpsappintype: int = 0, wpsappin: int | None = None) -> SetResponseType:
        return self._session.post_set(
            "wlan/wps-appin",
            OrderedDict(
                (
                    ("wpsappintype", wpsappintype),
                    ("wpsappin", str(wpsappin) if wpsappin is not None else ""),
                )
            ),
        )

    def wps_pbc(self) -> GetResponseType:
        return self._get_dict("wlan/wps-pbc")

    def set_wps_pbc(self, wpsmode: int = 1, ssidindex: int = 0) -> SetResponseType:
        return self._session.post_set(
            "wlan/wps-pbc",
            OrderedDict(
                (
                    ("WPSMode", wpsmode),
                    ("ssidindex", ssidindex),
                )
            ),
        )

    def wps_switch(self) -> GetResponseType:
        return self._get_dict("wlan/wps-switch")

    def set_wps_switch(self, appinenable: int) -> SetResponseType:
        return self._session.post_set("wlan/wps-switch", OrderedDict((("appinenable", appinenable),)))

    def status_switch_settings(self) -> GetResponseType:
        return self._get_dict("wlan/status-switch-settings")

    def wifiprofile(self) -> GetResponseType:
        """
        Endpoint found by reverse engineering B310s-22 firmware, unknown usage, probably not implemented by Huawei
        :return:
        """
        return self._get_dict("wlan/wifiprofile")

    def wififrequence(self) -> GetResponseType:
        """
        Endpoint found by reverse engineering B310s-22 firmware, unknown usage, probably not implemented by Huawei
        :return:
        """
        return self._get_dict("wlan/wififrequence")

    def wifiscanresult(self) -> GetResponseType:
        """
        Endpoint found by reverse engineering B310s-22 firmware, unknown usage, probably not implemented by Huawei
        :return:
        """
        return self._get_dict("wlan/wifiscanresult")

    def wifi_guest_network_switch(self, status: bool) -> SetResponseType:
        """
        Turn on/off Wi-Fi guest network
        :param status: True->on, False->off
        """

        warnings.warn(
            "wifi_guest_network_switch() is deprecated. Use settings(), edit the guest networks and call set_settings().",
            DeprecationWarning,
            stacklevel=2,
        )
        return self._switch_networks(status, {"is_guest_network": True})

    def find_wlan_settings(self, criteria: dict) -> list[WLanSettings]:
        """
        Finds WLanSettings by provided criteria
        :param criteria: dict of key: value
        :return: List[WLanSettings]
        """
        return list(Tools.filter_iter(self.settings(), criteria))

    def save_wlan_settings(self, settings: Iterable[WLanSettings]) -> SetResponseType:
        """
        Saves modified list of WLanSettings
        :param settings:
        :return: SetResponseType
        """
        return self.set_settings(settings)

    def wifi_network_switch(self, status: bool, criteria: dict | None = None) -> SetResponseType:
        """
        Turn on/off Wi-Fi network by criteria, by default matches all wlans
        :param status: True->on, False->off
        :param criteria: Optional criteria to filter networks
        """
        warnings.warn(
            "wifi_network_switch() is deprecated. Use settings(), edit the networks and call set_settings().",
            DeprecationWarning,
            stacklevel=2,
        )
        return self._switch_networks(status, criteria or {})

    def _switch_networks(self, status: bool, criteria: dict) -> SetResponseType:
        items = self.find_wlan_settings(criteria)
        for item in items:
            item.enabled = status

        return self.set_settings(items)

    def wlandbho(self) -> GetResponseType:
        return self._get_dict("wlan/wlandbho")

    def wlan_guide_settings(self) -> GetResponseType:
        return self._get_dict("wlan/wlan-guide-settings")

    def set_wlan_guide_settings(self, ssid: str, wpa_psk: str, current_password: str, new_password: str) -> SetResponseType:
        ssids = Tools.enforce_list_response(self.wlan_guide_settings(), "Ssid")["Ssids"]["Ssid"]
        new_ssid = ssids[0] if len(ssids) > 0 else {"Index": "0"}
        new_ssid["WifiSsid"] = ssid
        new_ssid["WifiWpapsk"] = wpa_psk

        self._session.reload()

        data = {
            "Ssids": {
                "Ssid": [new_ssid],
            },
            "rebootInfo": {
                "isReboot": 0,
            },
            "accountInfo": {"currentpassword": current_password, "newpassword": new_password, "confirmpwd": new_password},
        }
        return self._session.post_set("wlan/wlan-guide-settings", data, refresh_csrf=True, is_encrypted=True)

    def wlanintelligent(self) -> GetResponseType:
        return self._get_dict("wlan/wlanintelligent")

    def guesttime_setting(self) -> GetResponseType:
        return self._get_dict("wlan/guesttime-setting")

    def filter_mac_addresses(self, mac_list: list[str], hostname_list: list[str], ssid_index: str = "0", filter_status: str = "2") -> SetResponseType:
        """
        Submit MAC addresses without reading existing entries. To append, edit mac_filter_settings() first.

        :param mac_list: List of MAC addresses to filter
        :param hostname_list: List of hostnames corresponding to the MAC addresses
        :param ssid_index: SSID index (default: '0')
        :param filter_status: '1' for whitelist, '2' for blacklist (default: '2')
        :return: API response

        Example:
            wlan.filter_mac_addresses(
                ['11:22:33:44:55:66', 'AA:BB:CC:DD:EE:FF'],
                ['Device1', 'Device2'],
                ssid_index='0',
                filter_status='2'
            )
        """
        if len(mac_list) != len(hostname_list):
            msg = "The number of MAC addresses and hostnames must be the same"
            raise ValueError(msg)

        clients = {
            "Index": ssid_index,
            "WifiMacFilterStatus": filter_status,
        }

        # Add each MAC address with the correct index
        for i, (mac, hostname) in enumerate(zip(mac_list, hostname_list)):
            clients[WIFI_MAC_FILTER_MAC_TEMPLATE.format(i)] = mac
            clients[WIFI_HOSTNAME_TEMPLATE.format(i)] = hostname

        return self.set_multi_macfilter_settings([clients])

    def _extract_mac_hostname_pairs(self, mac_list_dict: dict[str, str] | None) -> list[dict[str, str]]:
        """Helper method to extract MAC address and hostname pairs from response dictionary"""
        devices: list[dict[str, str]] = []
        if not isinstance(mac_list_dict, dict):
            return devices

        i = 0
        while WIFI_MAC_FILTER_MAC_TEMPLATE.format(i) in mac_list_dict:
            mac_key = WIFI_MAC_FILTER_MAC_TEMPLATE.format(i)
            hostname_key = WIFI_HOSTNAME_TEMPLATE.format(i)

            mac = (mac_list_dict.get(mac_key) or "").strip()
            hostname = mac_list_dict.get(hostname_key, "")

            if mac:
                devices.append({"mac": mac, "hostname": hostname})
            i += 1

        return devices

    def get_filtered_devices(self) -> list[dict[str, Any]]:
        """
        Read both lists from the extended MAC filter endpoint.

        :return: List of dictionaries containing filtered device information
        """
        response = self.multi_macfilter_settings_ex()
        result: list[dict[str, Any]] = []

        for ssid in Tools.enforce_list_response(response, "Ssid")["Ssids"]["Ssid"]:
            ssid_index = ssid.get("Index", "")

            # Process blacklist
            blacklist = ssid.get("wifimacblacklist")
            blacklist_devices = self._extract_mac_hostname_pairs(blacklist) if blacklist else []
            result.append(
                {
                    "ssid_index": ssid_index,
                    "filter_type": "blacklist",
                    "devices": blacklist_devices,
                }
            )

            # Process whitelist
            whitelist = ssid.get("wifimacwhitelist")
            whitelist_devices = self._extract_mac_hostname_pairs(whitelist) if whitelist else []
            result.append(
                {
                    "ssid_index": ssid_index,
                    "filter_type": "whitelist",
                    "devices": whitelist_devices,
                }
            )

        return result

    def get_filter_status(self) -> dict[str, bool | str]:
        """
        Read the global status from the extended MAC filter endpoint.

        :return: Dictionary with filter status information

        Example response:
        {
            'enabled': True,  # Whether MAC filtering is enabled
            'mode': 'blacklist'  # 'blacklist' or 'whitelist'
        }
        """
        response = self.multi_macfilter_settings_ex()

        enabled = str(response.get("enable")).strip() == "1"
        # Filter status: '1' for whitelist, '2' for blacklist
        filter_status = str(response.get("wifimacfilterstatus")).strip()
        mode = "whitelist" if filter_status == "1" else "blacklist"

        return {
            "enabled": enabled,
            "mode": mode,
        }
