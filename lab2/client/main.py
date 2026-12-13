from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Callable

from client.client import PingPongClient
from shared import config
from shared.file_manager import FileManager


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ping-Pong IPC client (N1)")
    parser.add_argument(
        "--count",
        type=int,
        default=1,
        help="number of exchanges to perform (0 - infinite)",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser.parse_args(argv)


def read_command(input_func: Callable[[str], str] = input) -> str:
    return input_func("> ").strip().lower()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    log = logging.getLogger("client")

    manager = FileManager(config.SHARED_FILE_PATH)
    is_open = False
    exit_code = 0

    try:
        while True:
            command = read_command()

            if command in {"exit", "quit"}:
                break

            if command != config.MESSAGE_PING:
                print(
                    f'command "{command}" not found. '
                    "Try another command (e.g. ping)"
                )
                continue

            if not is_open:
                try:
                    manager.open()
                    is_open = True
                except OSError as exc:
                    log.error("cannot open shared file: %s", exc)
                    exit_code = 1
                    continue

            client = PingPongClient(manager)
            ok = client.run(None if args.count == 0 else args.count)
            log.info("done: %d successful exchange(s)", client.completed)
            if not ok:
                exit_code = 1

    except (KeyboardInterrupt, EOFError):
        log.info("interrupted by user")
        exit_code = 130

    finally:
        if is_open:
            try:
                manager.close()
            except OSError as exc:
                log.error("failed to close shared file: %s", exc)
                exit_code = 1

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
