from __future__ import annotations

import base64
import hashlib
import json
from codecs import BOM_UTF8
from io import BytesIO
from typing import cast
from unittest.mock import Mock
from xml.parsers.expat import ExpatError

import pytest
import requests

from huawei_lte_api.api.Sms import Sms
from huawei_lte_api.api.User import User
from huawei_lte_api.Connection import Connection
from huawei_lte_api.enums.client import ResponseCodeEnum, TokenResolver
from huawei_lte_api.enums.user import LoginErrorEnum, PasswordTypeEnum
from huawei_lte_api.exceptions import (
    LoginErrorAlreadyLoginException,
    LoginErrorPasswordWrongException,
    LoginErrorUsernamePasswordModifyException,
    LoginErrorUsernamePasswordOverrunException,
    LoginErrorUsernamePasswordWrongException,
    LoginErrorUsernameWrongException,
    RequestFormatException,
    ResponseErrorException,
    ResponseErrorLoginCsrfException,
    ResponseErrorLoginRequiredException,
    ResponseErrorNotSupportedException,
    ResponseErrorSystemBusyException,
    ResponseErrorWrongSessionToken,
)
from huawei_lte_api.Session import Session


def make_response(
    content: bytes,
    *,
    response_headers: dict[str, str] | None = None,
    history: list[requests.Response] | None = None,
) -> requests.Response:
    response = Mock(spec=requests.Response)
    response.status_code = 200
    response.content = content
    response.headers = response_headers or {}
    response.history = history or []
    return cast("requests.Response", response)


def make_session() -> tuple[Session, Mock]:
    requests_session = Mock(spec=requests.Session)
    requests_session.get.return_value = make_response(b'<meta name="csrf_token" content="csrf-token">')
    session = Session("http://router", timeout=5, requests_session=cast("requests.Session", requests_session))
    return session, requests_session


def test_post_set_sends_cesu8_xml_and_updates_csrf_token() -> None:
    session, requests_session = make_session()
    requests_session.post.return_value = make_response(
        b"<response>OK</response>",
        response_headers={"__RequestVerificationToken": "next-token"},
    )

    result = session.post_set("sms/send-sms", {"Content": "A & < \U0001f600"})

    assert result == "OK"
    request = requests_session.post.call_args
    assert request.args[0] == "http://router/api/sms/send-sms"
    assert request.kwargs["headers"] == {
        "Content-Type": "application/xml",
        "__RequestVerificationToken": "csrf-token",
    }
    assert request.kwargs["timeout"] == 5
    assert b"A &amp; &lt; \xed\xa0\xbd\xed\xb8\x80" in request.kwargs["data"]
    assert session.request_verification_tokens == ["csrf-token", "next-token"]


def test_homepage_http_error_stops_token_discovery() -> None:
    requests_session = Mock(spec=requests.Session)
    response = requests.Response()
    response.status_code = 403
    response.raw = BytesIO(b"Forbidden")
    requests_session.get.return_value = response

    with pytest.raises(requests.HTTPError, match="403"):
        Session("http://router", requests_session=cast("requests.Session", requests_session))

    requests_session.get.assert_called_once()


def test_get_raises_http_error_for_empty_json_error_response() -> None:
    session, requests_session = make_session()
    response = requests.Response()
    response.status_code = 500
    response.raw = BytesIO()
    response.headers["Content-Type"] = "application/json"
    requests_session.get.return_value = response

    with pytest.raises(requests.HTTPError, match="500"):
        session.get("device/information")


def test_get_converts_cesu8_in_xml_response() -> None:
    session, requests_session = make_session()
    requests_session.get.return_value = make_response(
        b"<response><Message>Hello \xed\xa0\xbd\xed\xb8\x80</Message></response>",
        response_headers={"Content-Type": "application/xml; charset=UTF-8"},
    )

    result = session.get("sms/message")

    assert result == {"Message": "Hello \U0001f600"}
    request = requests_session.get.call_args
    assert request.args[0] == "http://router/api/sms/message"
    assert request.kwargs["headers"] == {"__RequestVerificationToken": "csrf-token"}


def test_xml_preserves_leaf_text_but_ignores_indentation() -> None:
    session, http = make_session()
    http.get.return_value = make_response(
        b'<response>\n  <Items>\n    <Content>  </Content><Content/><Content> a\n </Content>\n  </Items><Label lang="en">   </Label><Other> x </Other>\n</response>'
    )
    assert session.get("test") == {
        "Items": {"Content": ["  ", None, " a\n "]},
        "Label": {"@lang": "en", "#text": "   "},
        "Other": " x ",
    }


def test_sms_preserves_part_boundaries_but_parses_padded_metadata() -> None:
    session, http = make_session()
    http.post.side_effect = [
        make_response(
            b"<response>\n<Count> 2 </Count><Messages>\n"
            b"<Message><Index>1</Index><Phone> +123 </Phone><SmsType>2</SmsType>"
            b"<Date> 2020-01-01 12:00:00 </Date><Content>Hello </Content></Message>\n"
            b"<Message><Index>2</Index><SmsType>2</SmsType><Date>2020-01-01 12:00:00</Date>"
            b"<Content>world\n</Content></Message>\n</Messages>\n</response>"
        ),
        make_response(b"<response><Count>0</Count><Messages>\n  </Messages></response>"),
    ]
    messages = list(Sms(session).get_messages())
    assert messages[0].phone == "+123"
    assert [message.content for message in messages] == ["Hello ", "world\n"]


@pytest.mark.parametrize("container", [b"<Messages/>", b"<Messages>\n </Messages>", b"<Messages><Message> </Message></Messages>"])
def test_empty_sms_list(container: bytes) -> None:
    session, http = make_session()
    http.post.return_value = make_response(b"<response><Count>0</Count>" + container + b"</response>")
    assert Sms(session).get_sms_list()["Messages"] == {"Message": []}


def test_padded_token_and_acknowledgement() -> None:
    http = Mock(spec=requests.Session)
    http.get.return_value = make_response(b"<response><TokInfo> token\n</TokInfo></response>")
    http.post.return_value = make_response(b"<response>\n  OK\n</response>")
    session = Session("http://router", requests_session=cast("requests.Session", http), token_resolver=TokenResolver.SES_TOK_INFO)
    assert session.post_set("test") == "OK"
    assert http.post.call_args.kwargs["headers"]["__RequestVerificationToken"] == "token"


def test_sms_list_removes_invalid_xml_controls_without_losing_messages() -> None:
    session, http = make_session()
    http.post.return_value = make_response(
        b"<response><Messages>"
        b"<Message><Content>Missed call:\x0f\nToday\t12:00</Content></Message>"
        b"<Message><Content>Hello \xed\xa0\xbd\xed\xb8\x80</Content></Message>"
        b"</Messages></response>"
    )

    messages = Sms(session).get_sms_list()["Messages"]["Message"]

    assert messages == [{"Content": "Missed call:\nToday\t12:00"}, {"Content": "Hello \U0001f600"}]


def test_xml_preserves_valid_controls_and_normalizes_carriage_returns() -> None:
    response = make_response(b"<response>A\x00\x08\tB\x0b\x0c\nC\x0e\x1f\rD\x7fE</response>")
    assert Session._process_response_data(response) == {"response": "A\tB\nC\nD\x7fE"}  # noqa: SLF001


def test_json_rejects_unescaped_control_characters() -> None:
    with pytest.raises(json.JSONDecodeError):
        Session._process_response_data(make_response(b'{"message":"a\x0fb"}'))  # noqa: SLF001


@pytest.mark.parametrize(
    ("content", "content_type"),
    [
        (b'{"response": {"State": 1}}', "application/json; charset=UTF-8"),
        (b'{"response": {"State": 1}}', "application/problem+json"),
        (b'{"response": {"State": 1}}', "text/html"),
        (BOM_UTF8 + b'  {"response": {"State": 1}}', "application/xml"),
    ],
)
def test_process_response_data_detects_json(content: bytes, content_type: str) -> None:
    response = make_response(content, response_headers={"Content-Type": content_type})

    assert Session._process_response_data(response) == {"response": {"State": 1}}  # noqa: SLF001


def test_process_response_data_detects_xml_despite_json_header() -> None:
    response = make_response(
        BOM_UTF8 + b'  <?xml version="1.0"?><response>OK</response>',
        response_headers={"Content-Type": "application/json"},
    )
    assert Session._process_response_data(response) == {"response": "OK"}  # noqa: SLF001


@pytest.mark.parametrize(
    ("content", "expected"),
    [(b"false", False), (b"1000", 1000), (b"1.5", 1.5), (b'"OK"', "OK"), (b"null", None)],
)
def test_json_primitives_pass_through_status_check(content: bytes, expected: object) -> None:
    data = Session._process_response_data(make_response(content))  # noqa: SLF001
    assert Session._check_response_status(data) == expected  # noqa: SLF001


@pytest.mark.parametrize(("content", "error"), [(b"plain text", json.JSONDecodeError), (b"<response>", ExpatError)])
def test_invalid_response_raises_parse_error(content: bytes, error: type[Exception]) -> None:
    with pytest.raises(error):
        Session._process_response_data(make_response(content))  # noqa: SLF001


@pytest.mark.parametrize("content", [b"", b" \n\t", BOM_UTF8])
def test_process_response_data_handles_empty_response(content: bytes) -> None:
    assert Session._process_response_data(make_response(content)) == {}  # noqa: SLF001


def test_process_response_data_handles_empty_json_body() -> None:
    # e.g. voice/* on CPEs without voice support: 200, JSON content type, no body
    response = make_response(b"", response_headers={"Content-Type": "application/json; charset=UTF-8"})
    assert Session._process_response_data(response) == {}  # noqa: SLF001


def test_process_response_data_parses_json_array_root() -> None:
    # e.g. system/HostInfo returns a bare JSON array
    response = make_response(b'[{"ID": "1"}, {"ID": "2"}]', response_headers={"Content-Type": "application/json"})
    assert Session._process_response_data(response) == [{"ID": "1"}, {"ID": "2"}]  # noqa: SLF001


def test_check_response_status_passes_through_list_root() -> None:
    assert Session._check_response_status([{"ID": "1"}]) == [{"ID": "1"}]  # noqa: SLF001


@pytest.mark.parametrize("content", [b"<html>not valid XML", b"not JSON"])
def test_process_response_data_maps_invalid_redirect_to_not_supported(content: bytes) -> None:
    redirect = make_response(b"", response_headers={"Location": "/html/home.html"})
    response = make_response(content, history=[redirect])

    data = Session._process_response_data(response)  # noqa: SLF001

    with pytest.raises(ResponseErrorNotSupportedException):
        Session._check_response_status(data)  # noqa: SLF001


@pytest.mark.parametrize(
    ("code", "expected_exception"),
    [
        (ResponseCodeEnum.ERROR_SYSTEM_UNKNOWN, ResponseErrorException),
        (ResponseCodeEnum.ERROR_SYSTEM_NO_SUPPORT, ResponseErrorNotSupportedException),
        (ResponseCodeEnum.ERROR_SYSTEM_NO_RIGHTS, ResponseErrorLoginRequiredException),
        (ResponseCodeEnum.ERROR_SYSTEM_BUSY, ResponseErrorSystemBusyException),
        (ResponseCodeEnum.ERROR_FORMAT_ERROR, RequestFormatException),
        (ResponseCodeEnum.ERROR_SYSTEM_CSRF, ResponseErrorLoginCsrfException),
        (ResponseCodeEnum.ERROR_WRONG_SESSION_TOKEN, ResponseErrorWrongSessionToken),
    ],
)
def test_check_response_status_maps_error_codes(code: ResponseCodeEnum, expected_exception: type[ResponseErrorException]) -> None:
    with pytest.raises(expected_exception) as exc_info:
        Session._check_response_status({"error": {"code": str(code.value), "message": ""}})  # noqa: SLF001

    assert exc_info.value.code == code.value


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        (-1, ResponseCodeEnum.ERROR_DEFAULT),
        (100006, ResponseCodeEnum.ERROR_PARAMETER_ERROR),
        (100007, ResponseCodeEnum.ERROR_SAVE_CONFIG_FILE_ERROR),
        (100008, ResponseCodeEnum.ERROR_GET_CONFIG_FILE_ERROR),
        (100009, ResponseCodeEnum.ERROR_WRITE_ERROR),
    ],
)
def test_general_error_codes_remain_generic_exceptions(code: int, expected: ResponseCodeEnum) -> None:
    with pytest.raises(ResponseErrorException) as exc_info:
        Session._check_response_status({"error": {"code": str(code)}})  # noqa: SLF001

    assert exc_info.type is ResponseErrorException
    assert exc_info.value.code == expected


def test_session_falls_back_to_token_endpoint() -> None:
    requests_session = Mock(spec=requests.Session)
    requests_session.get.side_effect = [
        make_response(b"<html></html>"),
        make_response(b"<response><token>fallback-token</token></response>"),
    ]

    session = Session("http://router", requests_session=cast("requests.Session", requests_session))

    assert session.request_verification_tokens == ["fallback-token"]
    assert requests_session.get.call_args_list[1].args[0] == "http://router/api/webserver/token"


def test_auto_tries_ses_tok_info_only_after_unsupported_token_endpoint() -> None:
    http = Mock(spec=requests.Session)
    http.get.side_effect = [
        make_response(b"<html></html>"),
        make_response(b"<error><code>100002</code></error>"),
        make_response(b"<response><TokInfo>fallback</TokInfo></response>"),
    ]

    session = Session("http://router", requests_session=cast("requests.Session", http))

    assert session.request_verification_tokens == ["fallback"]
    assert [call.args[0] for call in http.get.call_args_list] == [
        "http://router/",
        "http://router/api/webserver/token",
        "http://router/api/webserver/SesTokInfo",
    ]


@pytest.mark.parametrize(
    ("resolver", "path", "body"),
    [
        (TokenResolver.HTML, "", b'<meta name="csrf_token" content="fresh">'),
        (TokenResolver.WEB_SERVER_TOKEN, "api/webserver/token", b"<response><token>fresh</token></response>"),
        (TokenResolver.SES_TOK_INFO, "api/webserver/SesTokInfo", b"<response><TokInfo>fresh</TokInfo></response>"),
    ],
)
def test_connection_uses_only_selected_token_source_on_init_and_reload(resolver: TokenResolver, path: str, body: bytes) -> None:
    http = Mock(spec=requests.Session)
    http.get.return_value = make_response(body)
    connection = Connection("http://router", requests_session=cast("requests.Session", http), token_resolver=resolver)
    assert connection.request_verification_tokens == ["fresh"]

    connection.reload()

    assert connection.request_verification_tokens == ["fresh"]
    assert [call.args[0] for call in http.get.call_args_list] == [f"http://router/{path}"] * 2


@pytest.mark.parametrize(
    ("resolver", "body", "error"),
    [
        (TokenResolver.HTML, b"<html></html>", ValueError),
        (TokenResolver.SES_TOK_INFO, b"<response><TokInfo/></response>", ValueError),
        (TokenResolver.WEB_SERVER_TOKEN, b"<error><code>100002</code></error>", ResponseErrorNotSupportedException),
        (TokenResolver.SES_TOK_INFO, b"<error><code>125002</code></error>", ResponseErrorLoginCsrfException),
    ],
)
def test_explicit_resolver_does_not_retry_or_fall_back(resolver: TokenResolver, body: bytes, error: type[Exception]) -> None:
    http = Mock(spec=requests.Session)
    http.get.return_value = make_response(body)
    with pytest.raises(error):
        Session("http://router", requests_session=cast("requests.Session", http), token_resolver=resolver)
    http.get.assert_called_once()


def test_csrf_error_reloads_session_and_retries_once() -> None:
    requests_session = Mock(spec=requests.Session)
    requests_session.get.side_effect = [
        make_response(b'<meta name="csrf_token" content="first-token">'),
        make_response(b'<meta name="csrf_token" content="second-token">'),
    ]
    requests_session.post.side_effect = [
        make_response(b"<error><code>125002</code><message></message></error>"),
        make_response(b"<response>OK</response>"),
    ]
    session = Session("http://router", requests_session=cast("requests.Session", requests_session))

    assert session.post_set("device/control", {"Control": 1}) == "OK"
    assert requests_session.post.call_count == 2
    assert requests_session.post.call_args_list[0].kwargs["headers"]["__RequestVerificationToken"] == "first-token"
    assert requests_session.post.call_args_list[1].kwargs["headers"]["__RequestVerificationToken"] == "second-token"


@pytest.mark.parametrize(
    ("password_type", "expected_password"),
    [
        (PasswordTypeEnum.BASE_64, base64.b64encode(b"secret").decode()),
        (
            PasswordTypeEnum.SHA256,
            base64.b64encode(
                hashlib.sha256(b"admin" + base64.b64encode(hashlib.sha256(b"secret").hexdigest().encode("ascii")) + b"csrf-token").hexdigest().encode("ascii")
            ).decode(),
        ),
    ],
)
def test_user_login_encodes_password(password_type: PasswordTypeEnum, expected_password: str) -> None:
    session = Mock(spec=Session)
    session.request_verification_tokens = ["csrf-token"]
    session.get.return_value = {"State": "-1", "password_type": str(password_type.value)}
    session.post_set.return_value = "OK"

    assert User(cast("Session", session)).login("admin", "secret") is True
    session.post_set.assert_called_once_with(
        "user/login",
        {
            "Username": "admin",
            "Password": expected_password,
            "password_type": password_type.value,
        },
        refresh_csrf=True,
    )


def test_user_login_skips_request_when_already_logged_in() -> None:
    session = Mock(spec=Session)
    session.get.return_value = {"State": "0"}

    assert User(cast("Session", session)).login("admin", "secret") is True
    session.post_set.assert_not_called()


@pytest.mark.parametrize(
    ("code", "expected_exception"),
    [
        (LoginErrorEnum.USERNAME_WRONG, LoginErrorUsernameWrongException),
        (LoginErrorEnum.PASSWORD_WRONG, LoginErrorPasswordWrongException),
        (LoginErrorEnum.ALREADY_LOGIN, LoginErrorAlreadyLoginException),
        (LoginErrorEnum.USERNAME_PWD_WRONG, LoginErrorUsernamePasswordWrongException),
        (LoginErrorEnum.USERNAME_PWD_OVERRUN, LoginErrorUsernamePasswordOverrunException),
        (LoginErrorEnum.USERNAME_PWD_MODIFY, LoginErrorUsernamePasswordModifyException),
    ],
)
def test_user_login_maps_authentication_errors(code: LoginErrorEnum, expected_exception: type[ResponseErrorException]) -> None:
    session = Mock(spec=Session)
    session.request_verification_tokens = ["csrf-token"]
    session.get.return_value = {"State": "-1"}
    session.post_set.side_effect = ResponseErrorException("router error", code.value)

    with pytest.raises(expected_exception) as exc_info:
        User(cast("Session", session)).login("admin", "secret")

    assert exc_info.value.code == code.value


def make_authenticated_connection() -> tuple[Connection, Mock]:
    requests_session = Mock(spec=requests.Session)
    requests_session.get.side_effect = [
        make_response(b'<meta name="csrf_token" content="csrf-token">'),
        make_response(b"<response><State>-1</State><password_type>0</password_type></response>"),
    ]
    requests_session.post.return_value = make_response(b"<response>OK</response>")

    connection = Connection("http://admin:secret@router", requests_session=cast("requests.Session", requests_session))
    return connection, requests_session


def test_connection_uses_url_credentials_but_removes_them_from_requests() -> None:
    _, requests_session = make_authenticated_connection()

    assert requests_session.get.call_args_list[0].args[0] == "http://router/"
    assert requests_session.get.call_args_list[1].args[0] == "http://router/api/user/state-login"
    login_request = requests_session.post.call_args
    assert login_request.args[0] == "http://router/api/user/login"
    assert b"<Username>admin</Username>" in login_request.kwargs["data"]
    assert b"<Password>c2VjcmV0</Password>" in login_request.kwargs["data"]


def test_cleanup_ignores_wrong_session_token_but_explicit_logout_raises() -> None:
    connection, http = make_authenticated_connection()
    http.post.return_value = make_response(b"<error><code>125003</code></error>")

    with pytest.raises(ResponseErrorWrongSessionToken):
        User(connection).logout()
    connection.close()


def test_logout_with_wrong_session_token_preserves_original_exception() -> None:
    connection, http = make_authenticated_connection()
    http.post.return_value = make_response(b"<error><code>125003</code></error>")
    original = RuntimeError("application error")

    with pytest.raises(RuntimeError) as exc_info, connection:
        raise original

    assert exc_info.value is original
    assert http.post.call_args.args[0] == "http://router/api/user/logout"


def test_cleanup_propagates_unexpected_logout_errors() -> None:
    connection, http = make_authenticated_connection()
    http.post.return_value = make_response(b"<error><code>100004</code></error>")

    with pytest.raises(ResponseErrorSystemBusyException):
        connection.close()
