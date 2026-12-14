from huawei_lte_api.ApiGroup import ApiGroup
from huawei_lte_api.Session import GetResponseType


class PublicSysResources(ApiGroup):
    def config(self) -> GetResponseType:
        return self._get_dict("public_sys-resources/config.xml", prefix="usermanual")
