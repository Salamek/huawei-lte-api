import enum


@enum.unique
class TokenResolver(enum.Enum):
    AUTO = "auto"
    HTML = "html"
    WEB_SERVER_TOKEN = "webserver/token"  # noqa: S105 - endpoint path
    SES_TOK_INFO = "webserver/SesTokInfo"


@enum.unique
class ResponseEnum(enum.Enum):
    OK = "OK"


@enum.unique
class ResponseCodeEnum(enum.IntEnum):
    ERROR_DEFAULT = -1
    ERROR_SYSTEM_UNKNOWN = 100001
    ERROR_SYSTEM_NO_SUPPORT = 100002
    ERROR_SYSTEM_NO_RIGHTS = 100003
    ERROR_SYSTEM_BUSY = 100004
    ERROR_FORMAT_ERROR = 100005
    ERROR_PARAMETER_ERROR = 100006
    ERROR_SAVE_CONFIG_FILE_ERROR = 100007
    ERROR_GET_CONFIG_FILE_ERROR = 100008
    ERROR_WRITE_ERROR = 100009
    ERROR_VOICE_BUSY = 120001  # Unused
    ERROR_WRONG_TOKEN = 125001  # Unused
    ERROR_SYSTEM_CSRF = 125002
    ERROR_WRONG_SESSION_TOKEN = 125003
