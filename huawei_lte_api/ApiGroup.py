from __future__ import annotations

from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from huawei_lte_api.Session import GetResponseType, Session


class ApiGroup:
    def __init__(self, session: Session) -> None:
        self._session = session

    # Endpoint methods declare the expected shape without rejecting firmware variations.
    def _get_dict(self, endpoint: str, params: dict | None = None, prefix: str = "api") -> GetResponseType:
        return cast("GetResponseType", self._session.get(endpoint, params=params, prefix=prefix))

    def _get_list(self, endpoint: str, params: dict | None = None, prefix: str = "api") -> list[GetResponseType]:
        return cast("list[GetResponseType]", self._session.get(endpoint, params=params, prefix=prefix))
