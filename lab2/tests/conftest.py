import json
import threading
from pathlib import Path
from typing import Callable

import pytest

from client.client import PingPongClient
from server.server import PingPongServer
from shared import protocol
from shared.file_manager import FileManager


FAST_POLL = 0.01
FAST_TIMEOUT = 0.25
LOCK_HOLD_SECONDS = 0.15
LAB2_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture
def make_shared_file(tmp_path: Path) -> Callable[[dict | None, str], Path]:
    def factory(initial_state: dict | None = None, name: str = "shared_file.json") -> Path:
        path = tmp_path / name
        content = protocol.make_empty() if initial_state is None else initial_state
        path.write_text(json.dumps(content), encoding="utf-8")
        return path

    return factory


@pytest.fixture
def shared_file(make_shared_file: Callable[[dict | None, str], Path]) -> Path:
    return make_shared_file()


@pytest.fixture
def read_json() -> Callable[[Path], dict]:
    def reader(path: Path) -> dict:
        return json.loads(path.read_text(encoding="utf-8"))

    return reader


@pytest.fixture
def start_server() -> Callable[[Path, int], tuple[PingPongServer, threading.Thread]]:
    def starter(path: Path, max_requests: int) -> tuple[PingPongServer, threading.Thread]:
        manager = FileManager(path)
        manager.open()
        server = PingPongServer(manager, poll_interval=FAST_POLL)

        def target() -> None:
            try:
                server.run(max_requests=max_requests)
            finally:
                manager.close()

        thread = threading.Thread(target=target, daemon=True)
        thread.start()
        return server, thread

    return starter


@pytest.fixture
def run_client() -> Callable[[Path, int, float], tuple[bool, int]]:
    def runner(path: Path, count: int, timeout: float = FAST_TIMEOUT) -> tuple[bool, int]:
        manager = FileManager(path)
        manager.open()
        try:
            client = PingPongClient(
                manager,
                timeout=timeout,
                poll_interval=FAST_POLL,
            )
            ok = client.run(count=count)
            return ok, client.completed
        finally:
            manager.close()

    return runner
