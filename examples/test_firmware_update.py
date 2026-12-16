from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import Mock, call, patch

import pytest
import requests

from examples import firmware_update

if TYPE_CHECKING:
    from pathlib import Path


def mock_router() -> Mock:
    client = Mock()
    client.global_.module_switch.return_value = {"localupdate_enabled": "1"}
    client.monitoring.status.return_value = {}
    client.monitoring.check_notifications.return_value = {"OnlineUpdateStatus": "14"}
    client.file_manager.upload.return_value = "ok"
    return client


def test_status_retry_never_repeats_upload(tmp_path: Path) -> None:
    client = mock_router()
    package = tmp_path / "device.bin"
    package.write_bytes(b"test")
    client.monitoring.check_notifications.side_effect = [
        {"OnlineUpdateStatus": "14"},
        {"OnlineUpdateStatus": "60"},
        requests.ConnectionError,
        {"OnlineUpdateStatus": "90"},
    ]
    with patch("examples.firmware_update.time.sleep") as sleep:
        firmware_update.upload(client, package)
    client.file_manager.upload.assert_called_once()
    assert sleep.call_args_list == [call(6), call(3), call(10)]


@pytest.mark.parametrize("error", [requests.Timeout, requests.ConnectionError])
def test_interrupted_upload_polls_without_resending(tmp_path: Path, error: type[requests.RequestException]) -> None:
    client = mock_router()
    package = tmp_path / "device.bin"
    package.write_bytes(b"test")
    client.file_manager.upload.side_effect = error(TimeoutError("timed out"))
    client.monitoring.check_notifications.side_effect = [
        {"OnlineUpdateStatus": "14"},
        {"OnlineUpdateStatus": "20"},
    ]
    with patch("examples.firmware_update.time.sleep"), patch("builtins.input", return_value="n"), pytest.raises(RuntimeError, match="DOWNLOAD_FAILED"):
        firmware_update.upload(client, package)
    client.file_manager.upload.assert_called_once()
    assert client.monitoring.check_notifications.call_count == 2


def test_download_failed_requires_confirmation_before_upload(tmp_path: Path) -> None:
    client = mock_router()
    client.monitoring.check_notifications.return_value = {"OnlineUpdateStatus": "20"}
    with patch("builtins.input", return_value=""), pytest.raises(RuntimeError, match="DOWNLOAD_FAILED"):
        firmware_update.upload(client, tmp_path / "device.bin")
    client.file_manager.upload.assert_not_called()


def test_continue_download_failed_uploads_once_and_only_reprompts_for_monitoring(tmp_path: Path) -> None:
    client = mock_router()
    package = tmp_path / "device.bin"
    package.write_bytes(b"test")
    client.monitoring.check_notifications.side_effect = [{"OnlineUpdateStatus": code} for code in ("20", "20", "20", "60", "90")]
    with patch("examples.firmware_update.time.sleep"), patch("builtins.input", side_effect=["yes", "y"]) as prompt:
        firmware_update.upload(client, package)
    assert prompt.call_count == 2
    assert "upload" in prompt.call_args_list[0].args[0]
    assert "monitoring" in prompt.call_args_list[1].args[0]
    client.file_manager.upload.assert_called_once()


@pytest.mark.parametrize("status", [51, 70, 80])
def test_update_failure_stops_polling(status: int) -> None:
    client = mock_router()
    client.monitoring.check_notifications.return_value = {"OnlineUpdateStatus": str(status)}
    with patch("examples.firmware_update.time.sleep"), pytest.raises(RuntimeError, match="Router reported"):
        firmware_update.wait_for_update(client)
    client.monitoring.check_notifications.assert_called_once()


@pytest.mark.parametrize("status", [30, 60])
def test_busy_router_refuses_upload(tmp_path: Path, status: int) -> None:
    client = mock_router()
    client.monitoring.check_notifications.return_value = {"OnlineUpdateStatus": str(status)}
    with pytest.raises(RuntimeError, match="not idle"):
        firmware_update.upload(client, tmp_path / "device.bin")
    client.file_manager.upload.assert_not_called()


def test_preview_does_not_upload(tmp_path: Path) -> None:
    package = tmp_path / "device.BIN"
    package.write_bytes(b"test")
    client = mock_router()
    client.device.information.return_value = {"DeviceName": "router", "SoftwareVersion": "1"}
    with (
        patch("sys.argv", ["firmware_update.py", "http://router", str(package)]),
        patch("examples.firmware_update.getpass"),
        patch("examples.firmware_update.Connection") as connection,
        patch("examples.firmware_update.Client", return_value=client),
    ):
        firmware_update.main()
    assert connection.call_args.kwargs["timeout"] == (120, 120)
    client.file_manager.upload.assert_not_called()
