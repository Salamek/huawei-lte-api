from email import policy
from email.parser import BytesParser
from io import BytesIO
from unittest.mock import patch

import requests

from huawei_lte_api.api.FileManager import FileManager
from huawei_lte_api.Session import Session


def test_firmware_multipart_matches_local_update_form() -> None:
    homepage = requests.Response()
    homepage.status_code = 200
    homepage.raw = BytesIO(b'<meta name="csrf_token" content="first"><meta name="csrf_token" content="second">')
    reply = requests.Response()
    reply.status_code = 200
    reply.raw = BytesIO(b"OK")
    payload = b"\x00\xff\r\nfirmware"
    with requests.Session() as http, patch.object(http, "send", side_effect=[homepage, reply]) as send:
        manager = FileManager(Session("http://router", requests_session=http))
        assert manager.upload(BytesIO(payload), "updates/device.BIN") == "ok"

    assert send.call_count == 2
    request = send.call_args.args[0]
    assert request.method == "POST"
    assert request.url == "http://router/api/filemanager/upload"
    header = f"Content-Type: {request.headers['Content-Type']}\r\n\r\n".encode()
    message = BytesParser(policy=policy.default).parsebytes(header + request.body)
    assert message.get_content_type() == "multipart/form-data"
    parts = list(message.iter_parts())
    assert [part.get_param("name", header="content-disposition") for part in parts] == ["csrf_token", "cur_path", "uploadfile"]
    assert [part.get_payload(decode=True) for part in parts] == [b"csrf:first", b"OU:device.BIN", payload]
    assert parts[2].get_filename() == "device.BIN"
