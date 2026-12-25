from __future__ import annotations

import json
import logging
import re
import urllib.parse
from codecs import BOM_UTF8
from typing import TYPE_CHECKING, Any, Callable, TypeVar, Union, cast
from urllib.parse import urlparse, urlunparse
from xml.parsers.expat import ExpatError

import requests
import xmltodict

from huawei_lte_api.enums.client import ResponseCodeEnum, TokenResolver
from huawei_lte_api.exceptions import (
    RequestFormatException,
    ResponseErrorException,
    ResponseErrorLoginCsrfException,
    ResponseErrorLoginRequiredException,
    ResponseErrorNotSupportedException,
    ResponseErrorSystemBusyException,
    ResponseErrorWrongSessionToken,
)
from huawei_lte_api.Tools import Tools

if TYPE_CHECKING:
    from types import TracebackType

_LOGGER = logging.getLogger(__name__)

T = TypeVar("T")
GetResponseType = dict[str, Any]
SetResponseType = str
ResponseData = Union[dict, list, str, int, float, bool, None]

# Compared case-insensitively, endpoints do not agree on the casing
SENSITIVE_FIELDS = frozenset(
    {
        # Credentials
        "clientproof",
        "confirmpwd",
        "currentpassword",
        "currentpin",
        "newpassword",
        "newpin",
        "password",
        "pukcode",
        "serversignature",
        "username",
        "wifiwepkey1",
        "wifiwepkey2",
        "wifiwepkey3",
        "wifiwepkey4",
        "wifiwpapsk",
        # SMS and USSD messages
        "content",
        "pdu",
        "phone",
        "phones",
        "sca",
        # Phone book entries and searches
        "keyword",
        "value",
    }
)


def _redact(data: object) -> object:
    if isinstance(data, dict):
        # Keys are not always strings, see Pb.pb_new()
        return {key: "**REDACTED**" if value and str(key).lower() in SENSITIVE_FIELDS else _redact(value) for key, value in data.items()}
    if isinstance(data, list):
        return [_redact(item) for item in data]
    return data


class _Redacted:
    """Redact data only if the log record gets formatted."""

    def __init__(self, data: object) -> None:
        self._data = data

    def __str__(self) -> str:
        return str(_redact(self._data))


def _strip_xml_indentation(_path: list, key: str, value: ResponseData) -> tuple[str, ResponseData]:
    # xmltodict also uses #text for leaf values with attributes. Only discard
    # whitespace between child elements, never the text of a leaf.
    if isinstance(value, dict) and "#text" in value:
        has_children = any(not name.startswith(("@", "#")) for name in value)
        if has_children and value["#text"].isspace():
            del value["#text"]
    return key, value


def _try_or_reload_and_retry(fn: Callable[..., T]) -> Callable[..., T]:
    def wrapped(*args: str | dict | list | int | bool | Session | None, **kw: str | dict | list | int | bool | None) -> T:
        try:
            return fn(*args, **kw)
        except ResponseErrorLoginCsrfException:
            if isinstance(args[0], Session):
                args[0].reload()
            return fn(*args, **kw)

    return wrapped


def cesu8_encode(text: str) -> bytes:
    out = bytearray()

    for char in text:
        code = ord(char)

        if code <= 0xFFFF:
            out.extend(char.encode())
        elif code <= 0x10FFFF:
            # cesu-8 sequence: a surrogate pair encoded with the utf-8 algorithm
            base = code - 0x10000

            high = chr(0xD800 + (base >> 10))
            out.extend(high.encode(errors="surrogatepass"))

            low = chr(0xDC00 + (base & 0x3FF))
            out.extend(low.encode(errors="surrogatepass"))
        else:
            error = f"Invalid character: {code}"
            raise ValueError(error)

    return bytes(out)


CESU8 = re.compile(b"\xed[\xa0-\xaf][\x80-\xbf]\xed[\xb0-\xbf][\x80-\xbf]")
INVALID_XML_CONTROLS = re.compile(rb"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def cesu8_fix(blob: bytes) -> bytes:
    while match := CESU8.search(blob):
        index = match.start()
        cesu8 = blob[index : index + 6]
        code = 0x10000 + ((cesu8[1] & 0x0F) << 16) + ((cesu8[2] & 0x3F) << 10) + ((cesu8[4] & 0x0F) << 6) + (cesu8[5] & 0x3F)
        blob = blob[0:index] + chr(code).encode() + blob[index + 6 :]

    return blob


class Session:
    encryption_key = None
    csrf_re = re.compile(r'name="csrf_token"\s+content="(\S+)"')
    request_verification_tokens: list[str]

    def __init__(
        self,
        url: str,
        timeout: float | tuple[float, float] | None = None,
        requests_session: requests.Session | None = None,
        token_resolver: TokenResolver = TokenResolver.AUTO,
    ) -> None:
        self.token_resolver = TokenResolver(token_resolver)
        self.request_verification_tokens = []
        # Auth info embedded in the URL may reportedly cause problems, strip it
        parsed_url = urlparse(url)
        clear_url = urlunparse(
            (
                parsed_url.scheme,
                parsed_url.netloc.rpartition("@")[-1],
                *parsed_url[2:],
            )
        )

        if requests_session:
            self.requests_session = requests_session
            self._custom_requests_session = True
        else:
            self.requests_session = requests.Session()
            self._custom_requests_session = False

        if not clear_url.endswith("/"):
            clear_url += "/"
        self.url = clear_url
        self.timeout = timeout

        # Try catch to close session correctly when _initialize_csrf_tokens_and_session fails
        try:
            self._initialize_csrf_tokens_and_session()
        except Exception:
            if not self._custom_requests_session:
                self.requests_session.close()
            raise

    def reload(self) -> None:
        self._initialize_csrf_tokens_and_session()

    @staticmethod
    def _create_request_xml(data: dict | list | int) -> bytes:
        wrapped_in_request = {
            "request": data,
        }

        return cesu8_encode(xmltodict.unparse(wrapped_in_request))

    @staticmethod
    def _process_response_data(response: requests.Response) -> ResponseData:
        data = response.content.removeprefix(BOM_UTF8).strip()
        if not data:
            return {}

        # Firmware doesn't reliably label XML and JSON responses.
        try:
            if data.startswith(b"<"):
                # Some routers embed raw control characters from SMS content in XML.
                data = INVALID_XML_CONTROLS.sub(b"", data)
                return xmltodict.parse(cesu8_fix(data), dict_constructor=dict, strip_whitespace=False, postprocessor=_strip_xml_indentation)
            return json.loads(data)
        except (ExpatError, json.JSONDecodeError, UnicodeDecodeError):
            # Unsupported endpoints sometimes redirect to the HTML home page.
            if response.history:
                return {"error": {"code": ResponseCodeEnum.ERROR_SYSTEM_NO_SUPPORT, "message": ""}}
            raise

    @staticmethod
    def _check_response_status(data: ResponseData) -> ResponseData:
        if not isinstance(data, dict):
            return data

        error_code_to_message = {
            ResponseCodeEnum.ERROR_SYSTEM_BUSY.value: "System busy",
            ResponseCodeEnum.ERROR_SYSTEM_NO_RIGHTS.value: "No rights (needs login)",
            ResponseCodeEnum.ERROR_SYSTEM_NO_SUPPORT.value: "No support",
            ResponseCodeEnum.ERROR_SYSTEM_UNKNOWN.value: "Unknown",
            ResponseCodeEnum.ERROR_SYSTEM_CSRF.value: "Session error",
            ResponseCodeEnum.ERROR_WRONG_SESSION_TOKEN.value: "Wrong Session Token",
            ResponseCodeEnum.ERROR_FORMAT_ERROR.value: "Request format error",
        }

        error_code_to_exception = {
            ResponseCodeEnum.ERROR_SYSTEM_BUSY.value: ResponseErrorSystemBusyException,
            ResponseCodeEnum.ERROR_SYSTEM_NO_RIGHTS.value: ResponseErrorLoginRequiredException,
            ResponseCodeEnum.ERROR_SYSTEM_NO_SUPPORT.value: ResponseErrorNotSupportedException,
            ResponseCodeEnum.ERROR_SYSTEM_UNKNOWN.value: ResponseErrorException,
            ResponseCodeEnum.ERROR_SYSTEM_CSRF.value: ResponseErrorLoginCsrfException,
            ResponseCodeEnum.ERROR_WRONG_SESSION_TOKEN.value: ResponseErrorWrongSessionToken,
            ResponseCodeEnum.ERROR_FORMAT_ERROR.value: RequestFormatException,
        }

        if "error" in data:
            error = data.get("error", {})
            error_code = int(error["code"])
            message = error.get("message")
            if isinstance(message, str):
                message = message.strip()
            if not message:
                message = error_code_to_message.get(error_code, "Unknown")

            exc_msg = f"{error_code}: {message}"
            raise error_code_to_exception.get(error_code, ResponseErrorException)(
                exc_msg,
                error_code,
            )

        response = data.get("response", data)
        return response if response is not None else {}

    def _initialize_csrf_tokens_and_session(self) -> None:
        self.request_verification_tokens = []
        resolver = self.token_resolver

        if resolver in (TokenResolver.AUTO, TokenResolver.HTML):
            response = self.requests_session.get(self.url, timeout=self.timeout)
            response.raise_for_status()
            self.request_verification_tokens = self.csrf_re.findall(response.content.decode("UTF-8"))
            if self.request_verification_tokens:
                return
            if resolver is TokenResolver.HTML:
                msg = "No CSRF tokens found in the router homepage"
                raise ValueError(msg)

        sources = (TokenResolver.WEB_SERVER_TOKEN, TokenResolver.SES_TOK_INFO) if resolver is TokenResolver.AUTO else (resolver,)
        for source in sources:
            try:
                token = self._get_token(source)
            except ResponseErrorNotSupportedException:
                if resolver is not TokenResolver.AUTO:
                    raise
                continue
            if resolver is not TokenResolver.AUTO and not token:
                msg = f"No CSRF token returned by {source.value}"
                raise ValueError(msg)
            if token is not None:
                self.request_verification_tokens.append(token)
            return

    def _get_token(self, source: TokenResolver) -> str | None:
        # A CSRF error during token discovery must not recursively trigger reload().
        data = cast("GetResponseType", self._get(source.value))
        token = data["TokInfo" if source is TokenResolver.SES_TOK_INFO else "token"]
        return (token or "").strip() or None

    def _build_final_url(self, endpoint: str, prefix: str = "api") -> str:
        return urllib.parse.urljoin(self.url + f"{prefix}/", endpoint)

    def _encrypt_data(self, data: bytes) -> bytes:
        rsa_padding = self._get_rsa_padding()
        pubkey_data = self._get_encryption_key()
        rsa_e = pubkey_data.get("encpubkeye")
        rsa_n = pubkey_data.get("encpubkeyn")
        if not rsa_n or not rsa_e:
            msg = "No pub key was found"
            raise ValueError(msg)
        return Tools.rsa_encrypt(rsa_e, rsa_n, data, rsa_padding)

    def post_get(
        self,
        endpoint: str,
        data: dict | list | int | None = None,
        refresh_csrf: bool = False,
        prefix: str = "api",
        is_encrypted: bool = False,
        is_json: bool = False,
    ) -> GetResponseType:
        _LOGGER.debug("Sending XML request to endpoint %s: %s", endpoint, _Redacted(data))
        response = cast(
            "GetResponseType",
            self._post(endpoint, data, refresh_csrf, prefix, is_encrypted, is_json),
        )
        _LOGGER.debug("Received XML response from endpoint %s: %s", endpoint, _Redacted(response))
        return response

    def post_set(
        self,
        endpoint: str,
        data: dict | list | int | None = None,
        refresh_csrf: bool = False,
        prefix: str = "api",
        is_encrypted: bool = False,
        is_json: bool = False,
    ) -> SetResponseType:
        _LOGGER.debug("Sending XML request to endpoint %s: %s", endpoint, _Redacted(data))
        response = cast(
            "SetResponseType",
            self._post(endpoint, data, refresh_csrf, prefix, is_encrypted, is_json),
        )
        _LOGGER.debug("Received XML response from endpoint %s: %s", endpoint, _Redacted(response))
        return response.strip() if isinstance(response, str) else response

    @_try_or_reload_and_retry
    def _post(
        self,
        endpoint: str,
        data: dict | list | int | None = None,
        refresh_csrf: bool = False,
        prefix: str = "api",
        is_encrypted: bool = False,
        is_json: bool = False,
    ) -> ResponseData:
        headers = {}

        if is_encrypted:
            headers["Content-Type"] = "application/x-www-form-urlencoded; charset=UTF-8;enc"
            headers["encrypt_transmit"] = "encrypt_transmit"
        else:
            headers["Content-Type"] = "application/xml"

        if self.request_verification_tokens:
            if len(self.request_verification_tokens) > 1:
                headers["__RequestVerificationToken"] = self.request_verification_tokens.pop(0)
            else:
                headers["__RequestVerificationToken"] = self.request_verification_tokens[0]

        data_encoded = json.dumps(data).encode() if is_json else self._create_request_xml(data) if data else b""

        response = self.requests_session.post(
            self._build_final_url(endpoint, prefix),
            data=self._encrypt_data(data_encoded) if is_encrypted else data_encoded,
            headers=headers,
            timeout=self.timeout,
        )
        response.raise_for_status()

        if refresh_csrf:
            self.request_verification_tokens = []

        if "__RequestVerificationTokenone" in response.headers:
            self.request_verification_tokens.append(response.headers["__RequestVerificationTokenone"])
            if "__RequestVerificationTokentwo" in response.headers:
                self.request_verification_tokens.append(response.headers["__RequestVerificationTokentwo"])
        elif "__RequestVerificationToken" in response.headers:
            self.request_verification_tokens.append(response.headers["__RequestVerificationToken"])
        else:
            _LOGGER.debug("Failed to get CSRF from POST response headers")

        return self._check_response_status(self._process_response_data(response))

    def post_file(
        self,
        endpoint: str,
        files: dict,
        data: dict | None = None,
        prefix: str = "api",
    ) -> str:
        if self.request_verification_tokens:
            # The local update form sends the prefixed token before the other fields.
            data = {"csrf_token": f"csrf:{self.request_verification_tokens[0]}", **(data or {})}

        response = self.requests_session.post(
            self._build_final_url(endpoint, prefix),
            files=files,
            data=data,
            timeout=self.timeout,
        )
        response.raise_for_status()

        return response.content.decode("UTF-8").lower()

    @_try_or_reload_and_retry
    def get(self, endpoint: str, params: dict | None = None, prefix: str = "api") -> ResponseData:
        return self._get(endpoint, params, prefix)

    def _get(self, endpoint: str, params: dict | None = None, prefix: str = "api") -> ResponseData:
        headers = {}
        if len(self.request_verification_tokens) == 1:
            headers["__RequestVerificationToken"] = self.request_verification_tokens[0]

        response = self.requests_session.get(
            self._build_final_url(endpoint, prefix),
            params=params,
            headers=headers,
            timeout=self.timeout,
        )
        response.raise_for_status()

        return self._check_response_status(self._process_response_data(response))

    def _get_encryption_key(self) -> dict:
        if not self.encryption_key:
            self.encryption_key = cast("GetResponseType", self.get("webserver/publickey"))
        return self.encryption_key

    def _get_rsa_padding(self) -> int:
        state_login = cast("GetResponseType", self.get("user/state-login"))
        return int(state_login["rsapadingtype"]) if "rsapadingtype" in state_login else 0

    def close(self) -> None:
        if not self._custom_requests_session:
            self.requests_session.close()

    def __enter__(self) -> Session:
        return self

    def __exit__(self, exc_type: type[BaseException] | None, exc_value: BaseException | None, traceback: TracebackType | None) -> None:
        self.close()
