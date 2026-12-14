from __future__ import annotations

import json
import logging
import re
import urllib.parse
from email.message import EmailMessage
from typing import TYPE_CHECKING, Any, Callable, TypeVar, cast
from urllib.parse import urlparse, urlunparse

import requests
import xmltodict

from huawei_lte_api.enums.client import ResponseCodeEnum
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
    ) -> None:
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
    def _process_response_data(response: requests.Response) -> dict | list:
        data = response.content

        is_json = None
        content_type = response.headers.get("Content-Type")
        if content_type:
            # Weed out Content-Type parameters with EmailMessage
            # (cgi.parse_header is deprecated as of Python 3.11)
            msg = EmailMessage()
            msg["Content-Type"] = content_type
            content_type = msg.get_content_type()
            if content_type.endswith(("/json", "+json")):
                is_json = True
            elif content_type.endswith(("/xml", "+xml")):
                is_json = False
            # Others are not conclusive, e.g. text/html may have JSON or XML

        # Resort to content sniffing if Content-Type wasn't conclusive
        if is_json is None and data and data[0:1] in (b"{", b"["):
            is_json = True

        if is_json:
            # Some endpoints (e.g. voice/* on devices without voice support)
            # reply 200 with a JSON content type but an empty body.
            if not data.strip():
                return {}
            try:
                return json.loads(data)
            except (json.JSONDecodeError, UnicodeDecodeError):
                if response.history:
                    return {"error": {"code": ResponseCodeEnum.ERROR_SYSTEM_NO_SUPPORT, "message": ""}}
                # Fall through and try XML parsing below.

        # In some cases unsupported methods, e.g. in config namespace,
        # respond with a redirect to the home page, which may not
        # parse as XML (even though it's labeled XHTML). Try to detect
        # such cases, and return a generated "not supported" error
        # instead of letting the XML parse error pass through.
        try:
            return xmltodict.parse(cesu8_fix(data), dict_constructor=dict) if data else {}
        except:
            if response.history:
                return {"error": {"code": ResponseCodeEnum.ERROR_SYSTEM_NO_SUPPORT, "message": ""}}
            raise

    @staticmethod
    def _check_response_status(data: dict | list) -> dict | list | str:
        # A few endpoints (e.g. system/HostInfo, system/onlinestate) return a
        # bare JSON array instead of an object; pass it through untouched.
        if isinstance(data, list):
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
        # Reset
        self.request_verification_tokens = []

        # Lets try to parse csrf_token from homepage html head meta[name="csrf_token"]
        response = self.requests_session.get(self.url, timeout=self.timeout)
        response.raise_for_status()

        csrf_tokens = self.csrf_re.findall(response.content.decode("UTF-8"))
        if csrf_tokens:
            self.request_verification_tokens = csrf_tokens
        else:
            # If we did not find anything in HTML, lets try to ask API for it
            token = self._get_token()
            if token is not None:
                self.request_verification_tokens.append(token)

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
        _LOGGER.debug("Sending XML request to endpoint %s: %s", endpoint, data)
        response = cast(
            "GetResponseType",
            self._post(endpoint, data, refresh_csrf, prefix, is_encrypted, is_json),
        )
        _LOGGER.debug("Received XML response from endpoint %s: %s", endpoint, response)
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
        _LOGGER.debug("Sending XML request to endpoint %s: %s", endpoint, data)
        response = cast(
            "SetResponseType",
            self._post(endpoint, data, refresh_csrf, prefix, is_encrypted, is_json),
        )
        _LOGGER.debug("Received XML response from endpoint %s: %s", endpoint, response)
        return response

    @_try_or_reload_and_retry
    def _post(
        self,
        endpoint: str,
        data: dict | list | int | None = None,
        refresh_csrf: bool = False,
        prefix: str = "api",
        is_encrypted: bool = False,
        is_json: bool = False,
    ) -> GetResponseType | SetResponseType:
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

        response_data = cast("str", self._check_response_status(self._process_response_data(response)))

        return response_data  # noqa: RET504 # complex enough

    def post_file(
        self,
        endpoint: str,
        files: dict,
        data: dict | None = None,
        prefix: str = "api",
    ) -> str:
        if self.request_verification_tokens:
            if data is None:
                data = {}
            data["csrf_token"] = self.request_verification_tokens[0]

        response = self.requests_session.post(
            self._build_final_url(endpoint, prefix),
            files=files,
            data=data,
            timeout=self.timeout,
        )
        response.raise_for_status()

        return response.content.decode("UTF-8").lower()

    @_try_or_reload_and_retry
    def get(self, endpoint: str, params: dict | None = None, prefix: str = "api") -> dict:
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

        return cast("dict", self._check_response_status(self._process_response_data(response)))

    def _get_token(self) -> str | None:
        try:
            data = self.get("webserver/token")
            return data["token"]
        except ResponseErrorNotSupportedException:
            try:
                data = self.get("webserver/SesTokInfo")
                return data["TokInfo"]
            except ResponseErrorNotSupportedException:
                return None

    def _get_encryption_key(self) -> dict:
        if not self.encryption_key:
            self.encryption_key = self.get("webserver/publickey")
        return self.encryption_key

    def _get_rsa_padding(self) -> int:
        state_login = self.get("user/state-login")
        return int(state_login["rsapadingtype"]) if "rsapadingtype" in state_login else 0

    def close(self) -> None:
        if not self._custom_requests_session:
            self.requests_session.close()

    def __enter__(self) -> Session:
        return self

    def __exit__(self, exc_type: type[BaseException] | None, exc_value: BaseException | None, traceback: TracebackType | None) -> None:
        self.close()
