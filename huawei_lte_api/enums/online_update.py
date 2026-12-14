import enum


@enum.unique
class OnlineUpdateStatusEnum(enum.IntEnum):
    """OnlineUpdateStatus from monitoring/check-notifications on the B310s-22."""

    IDLE = 10
    QUERYING = 11
    NEW_VERSION_FOUND = 12
    QUERY_FAILED = 13
    UP_TO_DATE = 14
    DOWNLOAD_FAILED = 20
    DOWNLOADING = 30
    DOWNLOAD_PENDING = 31
    DOWNLOAD_COMPLETE = 40
    READY_TO_UPDATE = 50
    BATTERY_LOW = 51
    UPDATING = 60
    FAILED_WITH_DATA = 70
    FAILED_WITHOUT_DATA = 80
    SUCCESS_WITH_DATA = 90
    SUCCESS_WITHOUT_DATA = 100
