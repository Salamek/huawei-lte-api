from __future__ import annotations

import logging
from typing import TYPE_CHECKING
from unittest.mock import Mock

import requests

from huawei_lte_api.api.Pb import Pb
from huawei_lte_api.api.Sms import Sms
from huawei_lte_api.Connection import Connection
from huawei_lte_api.enums.client import TokenResolver
from huawei_lte_api.Session import Session

if TYPE_CHECKING:
    import pytest


def make_session(response_content: bytes) -> Session:
    response = Mock(spec=requests.Response)
    response.content = response_content
    response.headers = {}
    response.history = []
    session = Session.__new__(Session)
    session.requests_session = Mock()
    session.requests_session.post.return_value = response
    session.request_verification_tokens = ["token"]
    session.url = "http://router/"
    session.timeout = None
    return session


def test_received_messages_are_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    session = make_session(
        b"<response><Count>1</Count><Messages><Message><Index>40000</Index><Phone>+420123456789</Phone>"
        b"<Content>Secret code</Content><Sca>+420603052000</Sca></Message></Messages></response>"
    )

    with caplog.at_level(logging.DEBUG):
        result = Sms(session).get_sms_list()

    assert result["Messages"]["Message"][0]["Content"] == "Secret code"
    assert "40000" in caplog.text
    assert "Secret code" not in caplog.text
    assert "+420123456789" not in caplog.text
    assert "+420603052000" not in caplog.text


def test_sent_messages_are_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    session = make_session(b"<response>OK</response>")

    with caplog.at_level(logging.DEBUG):
        Sms(session).send_sms(["+420123456789"], "Secret code")

    assert "sms/send-sms" in caplog.text
    assert "Secret code" not in caplog.text
    assert "+420123456789" not in caplog.text


def test_phone_book_entries_are_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    session = make_session(
        b"<response><Phonebooks><Phonebook><Index>1</Index>"
        b"<Field><Name>FormattedName</Name><Value>John Doe</Value></Field>"
        b"<Field><Name>MobilePhone</Name><Value>+420123456789</Value></Field>"
        b"</Phonebook></Phonebooks></response>"
    )

    with caplog.at_level(logging.DEBUG):
        Pb(session).get_pb_list(key_word="John")

    assert "MobilePhone" in caplog.text
    assert "John" not in caplog.text
    assert "+420123456789" not in caplog.text


def test_credentials_are_not_logged(caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Session, "__init__", lambda *_args, **_kwargs: None)
    monkeypatch.setattr("huawei_lte_api.Connection.UserSession", Mock())

    with caplog.at_level(logging.DEBUG):
        Connection("http://admin:hunter2@192.168.8.1/", token_resolver=TokenResolver.AUTO)

    assert "http://192.168.8.1/" in caplog.text
    assert "admin" not in caplog.text
    assert "hunter2" not in caplog.text
