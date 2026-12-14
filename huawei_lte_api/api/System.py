from huawei_lte_api.ApiGroup import ApiGroup
from huawei_lte_api.Session import GetResponseType


class System(ApiGroup):
    def devcapacity(self) -> GetResponseType:
        return self._get_dict("system/devcapacity")

    def deviceinfo(self) -> GetResponseType:
        return self._get_dict("system/deviceinfo")

    def deviceinfoex(self) -> GetResponseType:
        return self._get_dict("system/deviceinfoex")

    def onlineupg(self) -> GetResponseType:
        return self._session.post_get(
            "system/onlineupg",
            data={"action": "check", "data": {"UpdateAction": 1}},
            is_json=True,
        )

    def onlinestate(self, devid: str = "all") -> list[GetResponseType]:
        return self._get_list("system/onlinestate", {"devid": devid})

    def topology(self) -> list[GetResponseType]:
        return self._get_list("system/topology")

    def hostinfo(self) -> list[GetResponseType]:
        return self._get_list("system/HostInfo")
