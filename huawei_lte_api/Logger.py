import logging
import re


def _endpoint_path(endpoint: str) -> str:
    # Keep URLs, query parameters and fragments out of the log record itself.
    path = endpoint.partition("?")[0].partition("#")[0]
    return path if re.fullmatch(r"[a-zA-Z0-9_./-]+", path) and not path.startswith("//") else "<custom endpoint>"


class Logger(logging.LoggerAdapter):
    """Log transport metadata through the application's existing logging configuration."""

    def __init__(self, name: str) -> None:
        super().__init__(logging.getLogger(name), {})

    def request(self, method: str, endpoint: str) -> None:
        self.debug("Request: %s %s", method, _endpoint_path(endpoint))

    def response(self, method: str, endpoint: str, status: int) -> None:
        self.debug("Response: %s %s [%d]", method, _endpoint_path(endpoint), status)

    def response_error(self, code: int) -> None:
        self.debug("Router error: %d", code)
