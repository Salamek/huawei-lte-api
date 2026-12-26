import logging

import pytest
import requests

from tests.test_session import make_authenticated_connection, make_response, make_session


def test_debug_records_exclude_credentials_and_payloads(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="huawei_lte_api")
    connection, http = make_authenticated_connection()
    http.post.return_value = make_response(b"<response><Content>private-message</Content></response>")
    result = connection.post_get("sms/sms-list", {"UnknownField": "private-request"})
    assert result["Content"] == "private-message"

    http.post.return_value = make_response(b"OK")
    connection.post_file("filemanager/upload", {"file": ("private-name", b"private-data")})
    assert "Initializing connection" in caplog.messages
    assert "Request: GET user/state-login" in caplog.messages
    assert "Response: POST user/login [200]" in caplog.messages
    assert "Response: POST sms/sms-list [200]" in caplog.messages
    assert "Response: POST filemanager/upload [200]" in caplog.messages
    for record in caplog.records:
        for value in ("admin", "secret", "c2VjcmV0", "csrf-token", "private-"):
            assert value not in record.getMessage()
            assert value not in repr(record.args)


def test_http_error_logs_status_without_query(caplog: pytest.LogCaptureFixture) -> None:
    session, http = make_session()
    response = make_response(b"")
    response.status_code = 403
    http.get.return_value = response
    http.get.return_value.raise_for_status.side_effect = requests.HTTPError()
    caplog.set_level(logging.DEBUG, logger="huawei_lte_api.Session")
    with pytest.raises(requests.HTTPError):
        session.get("device/info?key=private-query", params={"token": "private-token"})
    assert caplog.messages == ["Request: GET device/info", "Response: GET device/info [403]"]


def test_log_each_attempt_without_router_error_text(caplog: pytest.LogCaptureFixture) -> None:
    session, http = make_session()
    http.post.side_effect = [
        make_response(b"<error><code>125002</code><message>private-error</message></error>"),
        make_response(b"<response>OK</response>"),
    ]
    caplog.set_level(logging.DEBUG, logger="huawei_lte_api.Session")
    assert session.post_set("device/control", {"Control": 1}) == "OK"
    assert caplog.messages.count("Request: POST device/control") == 2
    assert "Router error: 125002" in caplog.messages
    assert "Reloading session" in caplog.messages
    assert "private-error" not in caplog.text
