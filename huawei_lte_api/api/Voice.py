from huawei_lte_api.ApiGroup import ApiGroup
from huawei_lte_api.Session import GetResponseType


class Voice(ApiGroup):
    def featureswitch(self) -> GetResponseType:
        return self._get_dict("voice/featureswitch")

    def sipaccount(self) -> GetResponseType:
        return self._get_dict("voice/sipaccount")

    def sipadvance(self) -> GetResponseType:
        return self._get_dict("voice/sipadvance")

    def sipserver(self) -> GetResponseType:
        return self._get_dict("voice/sipserver")

    def speeddial(self) -> GetResponseType:
        return self._get_dict("voice/speeddial")

    def functioncode(self) -> GetResponseType:
        return self._get_dict("voice/functioncode")

    def voiceadvance(self) -> GetResponseType:
        return self._get_dict("voice/voiceadvance")

    def voicebusy(self) -> GetResponseType:
        return self._get_dict("voice/voicebusy")

    def codec(self) -> GetResponseType:
        """
        Endpoint found by reverse engineering B310s-22 firmware, unknown usage, probably not implemented by Huawei
        :return:
        """
        return self._get_dict("voice/codec")

    def voiperstatus(self) -> GetResponseType:
        return self._get_dict("voice/voiperstatus")

    def volte(self) -> GetResponseType:
        return self._get_dict("voice/volte")
