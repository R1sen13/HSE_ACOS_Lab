from client.main import parse_args, read_command


def test_default_count_is_one_exchange() -> None:
    assert parse_args([]).count == 1


def test_read_command_normalizes_input() -> None:
    assert read_command(lambda _: "  PiNg  ") == "ping"


def test_read_command_keeps_other_command() -> None:
    assert read_command(lambda _: "status") == "status"
