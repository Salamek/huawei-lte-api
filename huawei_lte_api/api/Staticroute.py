from huawei_lte_api.ApiGroup import ApiGroup
from huawei_lte_api.Session import GetResponseType


class Staticroute(ApiGroup):
    def wanpath(self) -> GetResponseType:
        return self._session.get("staticroute/wanpath")

    def static_route(self) -> GetResponseType:
        return self._session.get("staticroute/staticroute")

    def static_route_type(self) -> GetResponseType:
        return self._session.get("staticroute/staticroutetype")

    def lan_interface(self) -> GetResponseType:
        return self._session.get("staticroute/laninterface")

    def available_interface(self) -> GetResponseType:
        return self._session.get("staticroute/availableinterface")
