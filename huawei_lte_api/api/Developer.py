from http import HTTPStatus

from requests import HTTPError

from huawei_lte_api.ApiGroup import ApiGroup
from huawei_lte_api.exceptions import ResponseErrorNotSupportedException
from huawei_lte_api.Session import GetResponseType


class Developer(ApiGroup):
    def developermode_featureswitch(self) -> GetResponseType:
        """
        Get the status of the developer mode feature switch.

        :return: Developer mode feature switch status.

        Usage example:
        >>> developer = Developer(session)
        >>> featureswitch_status = developer.developermode_featureswitch()
        >>> print(featureswitch_status)
        """
        return self._get_dict("developer/developermode-featureswitch")

    def atport_status(self) -> GetResponseType:
        """
        Get the status of the AT port.

        :return: AT port status.

        Usage example:
        >>> developer = Developer(session)
        >>> atport_status = developer.atport_status()
        >>> print(atport_status)
        """
        # Newer Web UIs expose this under developer/; older firmware used app/.
        try:
            return self._get_dict("developer/atport-status")
        except ResponseErrorNotSupportedException:
            pass
        except HTTPError as exc:
            if exc.response is None or exc.response.status_code != HTTPStatus.NOT_FOUND:
                raise
        return self._get_dict("app/atport-status")
