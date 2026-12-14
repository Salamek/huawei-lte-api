"""Endpoint wiring for methods used by newer (WebUI 6) firmware UIs."""

from typing import Any, cast
from unittest.mock import Mock

import pytest
import requests

from huawei_lte_api.api.Developer import Developer
from huawei_lte_api.api.Device import Device
from huawei_lte_api.api.Dhcp import Dhcp
from huawei_lte_api.api.DialUp import DialUp
from huawei_lte_api.api.Monitoring import Monitoring
from huawei_lte_api.api.Staticroute import Staticroute
from huawei_lte_api.api.System import System
from huawei_lte_api.api.WebServer import WebServer
from huawei_lte_api.exceptions import ResponseErrorNotSupportedException
from huawei_lte_api.Session import Session


def make_group(cls: type[Any]) -> tuple[Any, Mock]:
    session = Mock(spec=Session)
    session.get.return_value = {"ok": True}
    return cls(cast("Session", session)), session


@pytest.mark.parametrize(
    ("cls", "method", "endpoint"),
    [
        (Device, "nbr_cell_info", "device/nbrcellinfo"),
        (Device, "sec_cell_info", "device/seccellinfo"),
        (Dhcp, "static_arp_info", "dhcp/static-arp-info"),
        (DialUp, "apn_retry", "dialup/apn-retry"),
        (Monitoring, "best_position_status", "monitoring/best-position-status"),
        (Monitoring, "best_position_result", "monitoring/best-position-result"),
        (Monitoring, "best_position_result_v2", "monitoring/best-position-result-v2"),
        (Monitoring, "best_signal_position_remind", "monitoring/best-signal-position-remind"),
        (Staticroute, "static_route", "staticroute/staticroute"),
        (Staticroute, "static_route_type", "staticroute/staticroutetype"),
        (Staticroute, "lan_interface", "staticroute/laninterface"),
        (Staticroute, "available_interface", "staticroute/availableinterface"),
        (WebServer, "accessibility", "webserver/accessibility"),
    ],
)
def test_read_endpoints(cls: type[Any], method: str, endpoint: str) -> None:
    group, session = make_group(cls)
    assert getattr(group, method)() == {"ok": True}
    session.get.assert_called_once_with(endpoint, params=None, prefix="api")


def test_system_list_endpoints() -> None:
    session = Mock(spec=Session)
    session.get.return_value = [{"ID": "1"}]
    system = System(cast("Session", session))

    assert system.topology() == [{"ID": "1"}]
    session.get.assert_called_once_with("system/topology", params=None, prefix="api")
    assert system.onlinestate("1") == [{"ID": "1"}]
    session.get.assert_called_with("system/onlinestate", params={"devid": "1"}, prefix="api")


def test_atport_status_prefers_developer_endpoint() -> None:
    group, session = make_group(Developer)
    assert group.atport_status() == {"ok": True}
    session.get.assert_called_once_with("developer/atport-status", params=None, prefix="api")


def test_atport_status_falls_back_to_app_endpoint() -> None:
    session = Mock(spec=Session)
    session.get.side_effect = [ResponseErrorNotSupportedException("100002: No support", 100002), {"ok": True}]
    group = Developer(cast("Session", session))

    assert group.atport_status() == {"ok": True}
    assert [call.args[0] for call in session.get.call_args_list] == ["developer/atport-status", "app/atport-status"]


def test_atport_status_falls_back_on_http_404() -> None:
    group, session = make_group(Developer)
    response = requests.Response()
    response.status_code = 404
    session.get.side_effect = [requests.HTTPError(response=response), {"ok": True}]

    assert group.atport_status() == {"ok": True}
    assert [call.args[0] for call in session.get.call_args_list] == ["developer/atport-status", "app/atport-status"]


@pytest.mark.parametrize("status", [403, 500])
def test_atport_status_propagates_other_http_errors(status: int) -> None:
    group, session = make_group(Developer)
    response = requests.Response()
    response.status_code = status
    session.get.side_effect = requests.HTTPError(response=response)

    with pytest.raises(requests.HTTPError) as exc:
        group.atport_status()
    assert exc.value.response is response
    session.get.assert_called_once_with("developer/atport-status", params=None, prefix="api")
