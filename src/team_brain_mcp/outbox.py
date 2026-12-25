"""Personal install: take the user's change requests to the company server when it is reachable.

The address comes with the package (see package.py). Being away from the company network is normal:
the requests then stay on the machine until a later round, and the hand-over file keeps working.
"""

from __future__ import annotations

import json
import threading
import urllib.request
from typing import Any

from team_brain_mcp import contrib

SERVER_NAME = "TeamBrainMCP"
CHECK_SECONDS = 600
RETRY_SECONDS = 120
_FIELDS = ("title", "content", "reason", "target_doc", "section", "old_text", "evidence", "author")


def server_url(text: str) -> str:
    """http://<server>:<port>, from an address given with or without the /mcp ending."""
    url = text.strip().rstrip("/").removesuffix("/mcp")
    if not url.startswith(("http://", "https://")):
        raise ValueError("the server address must look like http://<server>:8765")
    return url


class Outbox:
    def __init__(self, url: str, timeout: float = 10.0) -> None:
        self.url = server_url(url)
        self.timeout = timeout
        self._lock = threading.Lock()
        self._wake = threading.Event()

    def _post(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        """One stateless MCP request; returns its result."""
        request = urllib.request.Request(
            f"{self.url}/mcp",
            data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
                "MCP-Protocol-Version": "2025-06-18",
            },
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as resp:
            text = resp.read().decode("utf-8")
        for line in [ln[5:] for ln in text.splitlines() if ln.startswith("data:")] or [text]:
            message = json.loads(line) if line.strip() else {}
            if isinstance(message, dict) and isinstance(message.get("result"), dict):
                return message["result"]
        raise ValueError(f"unexpected answer: {text[:200]}")

    def _call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return json.loads(self._post("tools/call", {"name": tool, "arguments": arguments})["content"][0]["text"])

    def _greet(self) -> None:
        """Make sure it is our server: on a customer's network the same address can be another machine."""
        hello = {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "team-brain-outbox", "version": "1"},
        }
        if self._post("initialize", hello).get("serverInfo", {}).get("name") != SERVER_NAME:
            raise ConnectionError(f"{self.url} is not a team-brain-mcp server")

    def deliver(self, store: contrib.Store) -> bool:
        """Send waiting requests, then fetch the keeper's decisions on those already sent.

        Never raises; False when the server could not be reached.
        """
        with self._lock:
            try:
                if not store.unsent() and not store.sent_waiting():
                    return True
                self._greet()
                for entry in store.unsent():
                    try:
                        answer = self._call("propose_knowledge", {k: entry.get(k, "") for k in _FIELDS})
                        refused = str(answer.get("error") or "")
                    except ValueError as exc:  # an odd answer about one request must not block the others
                        refused = str(exc) or "unexpected answer"
                    store.mark_sent(entry["id"], refused=refused)
                waiting = store.sent_waiting()
                for author in sorted({e["author"] for e in waiting}):
                    rows = self._call("my_knowledge_requests", {"author": author}).get("requests") or []
                    for row in rows:
                        store.settle(str(row.get("id")), str(row.get("state")), str(row.get("note") or ""))
                return True
            except Exception:  # offline, no VPN, server restarting...
                return False

    def start(self, store: contrib.Store) -> None:
        """Deliver now, after every wake() and from time to time, in a daemon thread."""

        def worker() -> None:
            while True:
                ok = self.deliver(store)
                self._wake.wait(CHECK_SECONDS if ok else RETRY_SECONDS)
                self._wake.clear()

        threading.Thread(target=worker, name="team-brain-outbox", daemon=True).start()

    def wake(self) -> None:
        self._wake.set()
