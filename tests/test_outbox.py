"""Change requests of a personal install travel to the company server by themselves."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from team_brain_mcp import contrib, package, server
from team_brain_mcp.outbox import Outbox, server_url

ENTRY = {
    "title": "Bẫy khóa sổ", "content": "Phải kiểm khóa sổ trước.", "reason": "thiếu", "kind": "add",
    "target_doc": "knowledge_base/standards/sample_rules.md", "author": "an@may1",
}


@pytest.fixture()
def port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture()
def store(tmp_path: Path) -> contrib.Store:
    return contrib.Store(tmp_path / "contrib")


def test_requests_reach_the_queue_and_decisions_come_back(port: int, store: contrib.Store, tmp_path: Path) -> None:
    root = tmp_path / "server"
    doc = root / "knowledge_base/standards/sample_rules.md"
    doc.parent.mkdir(parents=True)
    doc.write_text("# Quy tắc mẫu\n\n## 1. Phần đầu\n\nGiá trị cũ là 10.\n", encoding="utf-8")
    good, _ = store.add(ENTRY)
    bad, _ = store.add(ENTRY | {"title": "Sai mục", "content": "abc", "section": "Không có mục này"})
    box = Outbox(f"http://127.0.0.1:{port}/mcp")
    assert box.deliver(store) is False and len(store.unsent()) == 2  # away from the company network

    env = {k: v for k, v in os.environ.items() if not k.startswith("KB_")} | {"KB_USAGE_LOG": "0"}
    proc = subprocess.Popen(
        [sys.executable, "-m", "team_brain_mcp.server", "--transport", "streamable-http", "--port", str(port),
         "--data-dir", str(root), "--sync-interval", "0"],
        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(150):
            if box.deliver(store):
                break
            time.sleep(0.1)
        queue = contrib.Store(root / "_contrib")
        assert [e["id"] for e in queue.load("pending")] == [good]
        assert queue.get(good)["author"] == "an@may1"
        assert not store.unsent() and list(store.refused()) == [bad] and store.get(good)["state"] == "pending"

        queue.accept(good, root, "đúng")
        assert box.deliver(store)
        assert store.get(good)["state"] == "accepted" and store.get(good)["note"] == "đúng"
    finally:
        proc.terminate()
        proc.wait(10)


def test_nothing_is_sent_to_another_machine_at_that_address(store: contrib.Store) -> None:
    bodies: list[bytes] = []

    class Portal(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            bodies.append(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"<html>Dang nhap Wi-Fi</html>")

        def log_message(self, *args: object) -> None:
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Portal)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        store.add(ENTRY)
        assert Outbox(f"http://127.0.0.1:{httpd.server_port}").deliver(store) is False
        assert len(store.unsent()) == 1 and not store.refused()
        assert len(bodies) == 1 and b"initialize" in bodies[0] and "khóa".encode() not in bodies[0]
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_no_request_no_traffic_and_only_personal_installs_send(
    store: contrib.Store, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert Outbox("http://127.0.0.1:1").deliver(store) is True  # nothing waiting: the network is not touched
    assert server_url(" http://may-chu:8765/mcp/ ") == "http://may-chu:8765"

    (tmp_path / package.INFO_NAME).write_text('{"send_to": "http://127.0.0.1:1"}', encoding="utf-8")
    monkeypatch.setenv("KB_CONTRIB_DIR", str(tmp_path / "contrib"))
    monkeypatch.setattr(Outbox, "start", lambda self, store: None)
    monkeypatch.setattr(server, "_outbox", None)
    for shared, keeper, expected in ((False, False, True), (True, False, False), (False, True, False)):
        monkeypatch.setattr(server, "_shared_mode", shared)
        monkeypatch.setattr(server, "_keeper_mode", keeper)
        server._configure_outbox(tmp_path)
        assert (server._outbox is not None) is expected
