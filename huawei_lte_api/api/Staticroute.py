from huawei_lte_api.ApiGroup import ApiGroup
from huawei_lte_api.Session import GetResponseType


class Staticroute(ApiGroup):
    def wanpath(self) -> GetResponseType:
        return self._get_dict("staticroute/wanpath")

    def static_route(self) -> GetResponseType:
        return self._get_dict("staticroute/staticroute")

    def static_route_type(self) -> GetResponseType:
        return self._get_dict("staticroute/staticroutetype")

    def lan_interface(self) -> GetResponseType:
        return self._get_dict("staticroute/laninterface")

    def available_interface(self) -> GetResponseType:
        return self._get_dict("staticroute/availableinterface")
