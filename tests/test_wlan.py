from typing import cast
from unittest.mock import Mock

import pytest

from huawei_lte_api.api.WLan import MacFilterDevice, MacFilterSettings, WLan, WLanSettings
from huawei_lte_api.enums.wlan import MacFilterModeEnum
from huawei_lte_api.Session import Session

SSID = {
    "Index": "0",
    "WifiEnable": "1",
    "WifiSsid": "Home",
    "WifiMac": None,
    "WifiBroadcast": "1",
    "WifiAuthmode": "WPA2-PSK",
    "WifiWpaencryptionmodes": "AES",
    "WifiWepKeyIndex": "1",
    "wifiguestofftime": "0",
}
GUEST = {**SSID, "Index": "1", "WifiSsid": "Guest", "wifiisguestnetwork": "1"}


def test_read_edit_write_mac_filters() -> None:
    session = Mock(spec=Session)
    wlan = WLan(cast("Session", session))
    empty = {"Index": "3", "WifiMacFilterStatus": "0", "WifiMacFilterMac0": None, "wifihostname0": None}
    existing = {"Index": "1", "WifiMacFilterStatus": "1", "WifiMacFilterMac0": "00:11:22:33:44:55", "wifihostname0": "phone"}
    session.get.return_value = {"Ssids": {"Ssid": [existing, empty]}}
    session.post_set.return_value = "OK"

    settings = wlan.mac_filter_settings()
    session.post_set.assert_not_called()
    assert settings[0].mode is MacFilterModeEnum.WHITELIST
    assert settings[0].devices == [MacFilterDevice("00:11:22:33:44:55", "phone")]
    assert settings[1].mode is MacFilterModeEnum.DISABLED
    assert not settings[1].devices
    settings[1].mode = MacFilterModeEnum.BLACKLIST
    settings[1].devices.append(MacFilterDevice("AA:BB:CC:DD:EE:FF", "tablet"))
    assert wlan.set_mac_filter_settings(settings) == "OK"
    updated = {"Index": "3", "WifiMacFilterStatus": "2", "WifiMacFilterMac0": "AA:BB:CC:DD:EE:FF", "wifihostname0": "tablet"}
    session.get.assert_called_once_with("wlan/multi-macfilter-settings", params=None, prefix="api")
    session.post_set.assert_called_once_with("wlan/multi-macfilter-settings", {"Ssids": {"Ssid": [existing, updated]}})


@pytest.mark.parametrize("first_slot", [{}, {"WifiMacFilterMac0": " "}])
def test_clear_single_ssid_mac_filter(first_slot: dict) -> None:
    session = Mock(spec=Session)
    wlan = WLan(cast("Session", session))
    row = {"Index": "2", "WifiMacFilterStatus": " 2 ", **first_slot, "WifiMacFilterMac1": " 00:11:22:33:44:55 "}
    session.get.return_value = {"Ssids": {"Ssid": row}}
    (settings,) = wlan.mac_filter_settings()
    assert settings.devices == [MacFilterDevice("00:11:22:33:44:55")]
    settings.devices.clear()
    assert settings.to_dict() == {
        "Index": "2",
        "WifiMacFilterStatus": "2",
        "WifiMacFilterMac0": None,
        "wifihostname0": None,
        "WifiMacFilterMac1": None,
        "wifihostname1": None,
    }


def test_invalid_mac_filters_do_not_contact_router() -> None:
    session = Mock(spec=Session)
    wlan = WLan(cast("Session", session))
    with pytest.raises(ValueError, match="At least one"):
        wlan.set_mac_filter_settings([])
    settings = MacFilterSettings(0, MacFilterModeEnum.BLACKLIST, slot_count=1)
    settings.devices.extend([MacFilterDevice("00:11:22:33:44:55"), MacFilterDevice("AA:BB:CC:DD:EE:FF")])
    with pytest.raises(ValueError, match="slots"):
        wlan.set_mac_filter_settings([settings])
    session.get.assert_not_called()
    session.post_set.assert_not_called()


def test_padded_wifi_flags_preserve_ssid() -> None:
    settings = WLanSettings.from_dict({**GUEST, "WifiEnable": " 1 ", "WifiBroadcast": "1\n", "wifiisguestnetwork": " 1", "WifiSsid": " Home "})
    assert settings.enabled
    assert settings.broadcast
    assert settings.is_guest_network
    assert settings.to_dict()["WifiSsid"] == " Home "


def test_read_edit_write_single_ssid() -> None:
    session = Mock(spec=Session)
    session.get.return_value = {"Ssids": {"Ssid": {**SSID, "WifiWpapsk": "masked"}}}
    session.post_set.return_value = "OK"
    wlan = WLan(cast("Session", session))

    networks = wlan.settings()
    assert len(networks) == 1
    assert networks[0].enabled
    assert not networks[0].is_guest_network
    session.post_set.assert_not_called()

    networks[0].enabled = False
    assert wlan.set_settings(networks) == "OK"
    session.get.assert_called_once_with("wlan/multi-basic-settings", params=None, prefix="api")
    session.post_set.assert_called_once_with(
        "wlan/multi-basic-settings",
        {"Ssids": {"Ssid": [{**SSID, "WifiEnable": "0"}]}, "WifiRestart": 1},
    )


def test_save_selected_networks_without_get() -> None:
    session = Mock(spec=Session)
    wlan = WLan(cast("Session", session))
    networks = [WLanSettings.from_dict(row) for row in (SSID, GUEST)]
    wlan.set_settings(network for network in networks if network.is_guest_network)
    session.get.assert_not_called()
    assert session.post_set.call_args.args[1]["Ssids"]["Ssid"] == [{**SSID, "Index": "1", "WifiSsid": "Guest"}]


@pytest.mark.parametrize("guest_only", [True, False])
def test_deprecated_switches_warn_once_and_update_matching_networks(*, guest_only: bool) -> None:
    session = Mock(spec=Session)
    session.get.return_value = {"Ssids": {"Ssid": [SSID, GUEST]}}
    wlan = WLan(cast("Session", session))
    switch = wlan.wifi_guest_network_switch if guest_only else wlan.wifi_network_switch
    with pytest.warns(DeprecationWarning, match="set_settings") as warnings:
        switch(status=False)
    assert len(warnings) == 1
    session.get.assert_called_once()
    session.post_set.assert_called_once()
    rows = session.post_set.call_args.args[1]["Ssids"]["Ssid"]
    assert [row["Index"] for row in rows] == (["1"] if guest_only else ["0", "1"])
    assert all(row["WifiEnable"] == "0" for row in rows)


def test_missing_guest_network_does_not_restart_wifi() -> None:
    session = Mock(spec=Session)
    session.get.return_value = {"Ssids": {"Ssid": [SSID]}}
    wlan = WLan(cast("Session", session))
    with pytest.warns(DeprecationWarning, match="wifi_guest_network_switch"), pytest.raises(ValueError, match="At least one"):
        wlan.wifi_guest_network_switch(status=False)
    session.post_set.assert_not_called()
