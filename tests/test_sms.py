from __future__ import annotations

from typing import cast
from unittest.mock import Mock

from huawei_lte_api.api.Sms import Message, Sms, merge_multipart_messages
from huawei_lte_api.enums.sms import StatusEnum, TypeEnum
from huawei_lte_api.Session import Session

DATE = "2020-01-01 12:00:00"


def row(index: int, content: str | None, phone: str = "+1", *, sms_type: TypeEnum = TypeEnum.MULTIPART, status: int = 1, date: str = DATE) -> dict:
    return {"Index": str(index), "Phone": phone, "Content": content, "Date": date, "SmsType": str(sms_type.value), "Smstat": str(status)}


def read(*pages: list, merge: bool = True) -> list[Message]:
    session = Mock(spec=Session)
    session.post_get.side_effect = [{"Count": str(len(page)), "Messages": {"Message": page}} for page in (*pages, [])]
    messages = list(Sms(cast("Session", session)).get_messages())
    return merge_multipart_messages(messages) if merge else messages


def test_get_messages_does_not_merge_parts() -> None:
    messages = read([row(2, "world"), row(1, "Hello ")], merge=False)
    assert [(m.content, m.part_indexes) for m in messages] == [("world", [2]), ("Hello ", [1])]


def test_scrambled_parts_across_pages_are_merged_in_index_order() -> None:
    messages = read([row(2, "b"), row(1, "a")], [row(3, "c", status=0)])
    assert len(messages) == 1
    assert messages[0].content == "abc"
    assert messages[0].index == 1
    assert messages[0].part_indexes == [1, 2, 3]
    assert messages[0].status == StatusEnum.NEW


def test_part_repeated_on_next_page_is_used_once() -> None:
    messages = read([row(3, "c"), row(2, "b")], [row(2, "b"), row(1, "a")])
    assert [(m.content, m.part_indexes) for m in messages] == [("abc", [1, 2, 3])]


def test_messages_read_by_the_caller_can_be_merged() -> None:
    parts = [Message.from_dict(data) for data in (row(2, "world"), row(1, "Hello "), row(2, "world"))]
    assert [(m.content, m.part_indexes) for m in merge_multipart_messages(iter(parts))] == [("Hello world", [1, 2])]


def test_only_parts_of_same_sms_are_merged_and_order_is_kept() -> None:
    messages = read(
        [
            row(9, "single", sms_type=TypeEnum.SINGLE),
            row(3, "b"),
            row(4, "other sender", phone="+2"),
            row(2, "a"),
            row(1, "older", date="2019-01-01 12:00:00"),
            row(8, "single too", sms_type=TypeEnum.SINGLE),
        ]
    )
    assert [m.content for m in messages] == ["single", "ab", "other sender", "older", "single too"]


def test_merging_twice_keeps_all_part_indexes() -> None:
    merged = read([row(2, "b"), row(1, "a")])
    assert [(m.content, m.part_indexes) for m in merge_multipart_messages(merged)] == [("ab", [1, 2])]


def test_whitespace_at_part_boundaries_is_kept() -> None:
    assert [m.content for m in read([row(3, "world"), row(2, "\n"), row(1, "Hello ")])] == ["Hello \nworld"]


def test_empty_part_does_not_break_merge() -> None:
    assert [m.content for m in read([row(1, "a"), row(2, None)])] == ["a"]
