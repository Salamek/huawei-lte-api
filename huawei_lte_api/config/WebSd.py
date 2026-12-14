from huawei_lte_api.ApiGroup import ApiGroup
from huawei_lte_api.Session import GetResponseType


class WebSd(ApiGroup):
    def config(self) -> GetResponseType:
        return self._get_dict("websd/config.xml", prefix="config")
