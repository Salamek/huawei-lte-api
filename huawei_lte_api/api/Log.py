from huawei_lte_api.ApiGroup import ApiGroup
from huawei_lte_api.Session import GetResponseType


class Log(ApiGroup):
    def loginfo(self) -> GetResponseType:
        return self._get_dict("log/loginfo")
