import uuid

import pytest

from shared import protocol


VALID_UUID = str(uuid.uuid4())


def test_make_empty() -> None:
    message = protocol.make_empty()
    assert message == {"state": protocol.STATE_EMPTY}
    assert protocol.validate_message(message) is True


def test_make_request() -> None:
    message = protocol.make_request(VALID_UUID)
    assert message == {
        "state": protocol.STATE_REQUEST,
        "request_id": VALID_UUID,
        "message": protocol.MESSAGE_PING,
    }
    assert protocol.validate_message(message) is True


def test_make_response() -> None:
    message = protocol.make_response(VALID_UUID)
    assert message == {
        "state": protocol.STATE_RESPONSE,
        "request_id": VALID_UUID,
        "message": protocol.MESSAGE_PONG,
    }
    assert protocol.validate_message(message) is True


def test_make_error() -> None:
    message = protocol.make_error("something failed")
    assert message == {
        "state": protocol.STATE_ERROR,
        "message": "something failed",
    }
    assert protocol.validate_message(message) is True


@pytest.mark.parametrize(
    "value, expected",
    [
        (VALID_UUID, True),
        ("not-a-uuid", False),
        ("", False),
        (123, False),
        (None, False),
    ],
)
def test_uuid_check(value: object, expected: bool) -> None:
    assert protocol.uuid_check(value) is expected


@pytest.mark.parametrize(
    "invalid_message",
    [
        "not a dict",
        [],
        {},
        {"state": "UNKNOWN"},
        {"state": protocol.STATE_EMPTY, "extra": 1},
        {"state": protocol.STATE_ERROR},
        {"state": protocol.STATE_ERROR, "message": 123},
        {"state": protocol.STATE_REQUEST, "message": protocol.MESSAGE_PING},
        {"state": protocol.STATE_REQUEST, "request_id": 1, "message": protocol.MESSAGE_PING},
        {"state": protocol.STATE_REQUEST, "request_id": "bad-uuid", "message": protocol.MESSAGE_PING},
        {"state": protocol.STATE_REQUEST, "request_id": VALID_UUID, "message": protocol.MESSAGE_PONG},
        {"state": protocol.STATE_RESPONSE, "message": protocol.MESSAGE_PONG},
        {"state": protocol.STATE_RESPONSE, "request_id": 1, "message": protocol.MESSAGE_PONG},
        {"state": protocol.STATE_RESPONSE, "request_id": "bad-uuid", "message": protocol.MESSAGE_PONG},
        {"state": protocol.STATE_RESPONSE, "request_id": VALID_UUID, "message": protocol.MESSAGE_PING},
    ],
)
def test_validate_message_rejects_invalid_payloads(invalid_message: object) -> None:
    with pytest.raises(ValueError):
        protocol.validate_message(invalid_message)
