from huawei_lte_api.ApiGroup import ApiGroup
from huawei_lte_api.Session import GetResponseType


class Wifi(ApiGroup):
    def config(self) -> GetResponseType:
        return self._get_dict("wifi/config.xml", prefix="config")

    def configure(self) -> GetResponseType:
        return self._get_dict("wifi/configure.xml", prefix="config")

    def country_channel(self) -> GetResponseType:
        return self._get_dict("wifi/countryChannel.xml", prefix="config")

    def channel_auto_match_hardware(self) -> GetResponseType:
        return self._get_dict("wifi/channelAutoMatchHardware.xml", prefix="config")
