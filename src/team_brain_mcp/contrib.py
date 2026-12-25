"""Change requests for the knowledge base: anybody may propose, only the keeper merges.

One file per request (`pending/<id>.md`: YAML front matter + the proposed Markdown), so requests never
conflict and stay readable. The same store serves both ways of running the server:

- personal (stdio): requests stay on the user's machine; `hand_over` gathers them in one file
  `KINH_NGHIEM_<user>_<machine>.md` to send to the keeper, who imports it.
- shared (HTTP/LAN): requests land in `<data dir>/_contrib/` on the server, the keeper's queue.

Nothing here touches knowledge_base/ or skills/ except `accept`, which backs the old file up first.
"""

from __future__ import annotations

import datetime as dt
import getpass
import hashlib
import json
import os
import platform
import re
import threading
from pathlib import Path
from typing import Any

import yaml

from team_brain_mcp.indexer import normalize_vi

HAND_OVER_PREFIX = "KINH_NGHIEM_"
STATES = ("pending", "accepted", "rejected")
MAX_CONTENT = 60_000
MAX_PENDING = 500
REMIND_DAYS = 7

_BEGIN = "<!-- request:begin -->"
_END = "<!-- request:end -->"
_FIELDS = ("title", "kind", "target_doc", "section", "reason", "evidence", "author", "created", "old_text")
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
_ID = re.compile(r"[a-z0-9_]{1,60}_[0-9a-f]{10}")
_TARGET = re.compile(r"(?:knowledge_base|skills)(?:/[A-Za-z0-9_-]+)+\.md")
_lock = threading.RLock()

_SECRETS = [
    (re.compile(r"(://[^\s:/@]+:)[^\s@]+@"), r"\1***@"),
    (re.compile(r"(?i)\b(bearer\s+)[\w.~+/-]{8,}=*"), r"\1***"),
    (re.compile(r"\beyJ[\w-]{8,}\.[\w-]+(?:\.[\w-]+)?"), "***"),
    (
        re.compile(
            r"(?i)\b(password|passwd|pwd|secret|api[_-]?key|access[_-]?token|mật khẩu|mat khau)"
            r"(\s*(?:[:=]|là)\s*)(?!\*\*\*)[^\s,;'\"]+"
        ),
        r"\1\2***",
    ),
]


def mask(text: str) -> str:
    """Hide passwords, tokens and connection-string credentials."""
    for pattern, replacement in _SECRETS:
        text = pattern.sub(replacement, text)
    return text


def who() -> str:
    """'<user>@<machine>' of this process; KB_USER names the person on a shared account."""

    def safe(value: str) -> str:
        return re.sub(r"[^\w.-]+", "_", value).strip("_.")

    user = os.environ.get("KB_USER", "").strip()
    if not user:
        try:
            user = getpass.getuser()
        except Exception:  # no account name on this system
            user = ""
    return f"{safe(user) or 'user'}@{safe(platform.node()) or 'machine'}"


def _lf(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _digest(entry: dict[str, Any]) -> str:
    """Same request = same target and text; who sent it and when do not matter."""
    parts = [str(entry.get(k) or "") for k in ("kind", "target_doc", "section", "old_text", "content")]
    return hashlib.sha1("\x00".join(p.strip() for p in parts).encode("utf-8")).hexdigest()[:10]


def _make_id(entry: dict[str, Any]) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", normalize_vi(str(entry["title"]))).strip("_")[:50].strip("_")
    return f"{slug or 'de_xuat'}_{_digest(entry)}"


class _Dumper(yaml.SafeDumper):
    """Multi-line strings as readable `|` blocks."""


_Dumper.add_representer(
    str,
    lambda d, v: d.represent_scalar("tag:yaml.org,2002:str", v, style="|" if "\n" in v else None),
)


def _render(entry: dict[str, Any], extra: dict[str, Any] | None = None) -> str:
    meta = {k: entry[k] for k in _FIELDS if entry.get(k)} | (extra or {})
    head = yaml.dump(meta, Dumper=_Dumper, allow_unicode=True, sort_keys=False, width=10_000)
    return f"---\n{head}---\n\n{entry['content'].strip()}\n"


def _parse(text: str) -> dict[str, Any]:
    """Inverse of _render. Raises ValueError when the text is not a request."""
    m = re.match(r"\s*---\n(.*?)\n---\n(.*)\Z", _lf(text), re.S)
    if not m:
        raise ValueError("no front matter")
    try:
        meta = yaml.safe_load(m.group(1))
    except yaml.YAMLError as exc:
        raise ValueError(f"bad front matter: {str(exc)[:120]}") from exc
    if not isinstance(meta, dict) or not meta.get("title"):
        raise ValueError("no title")
    return {k: str(v) for k, v in meta.items() if v is not None} | {"content": m.group(2).strip()}


def split_sections(text: str) -> list[tuple[int, int, str]]:
    """Headings outside code fences as (line number, level, heading text)."""
    out, fence = [], False
    for n, line in enumerate(text.split("\n")):
        if line.strip().startswith("```"):
            fence = not fence
        elif not fence and (m := _HEADING.match(line)):
            out.append((n, len(m.group(1)), m.group(2)))
    return out


def _find_section(text: str, section: str) -> tuple[int, int]:
    """(level, line number just after the section). Raises ValueError unless exactly one heading matches."""
    wanted = normalize_vi(section.lstrip("# ").strip())
    heads = split_sections(text)
    hits = [i for i, h in enumerate(heads) if normalize_vi(h[2]) == wanted]
    if not hits:
        hits = [i for i, h in enumerate(heads) if normalize_vi(h[2]).startswith(wanted)]
    if len(hits) != 1:
        raise ValueError(f"section '{section}' matches {len(hits)} headings; copy one heading exactly")
    _, level, _ = heads[hits[0]]
    end = next((n for n, lv, _ in heads[hits[0] + 1 :] if lv <= level), len(text.split("\n")))
    return level, end


def merged_text(entry: dict[str, Any], current: str | None) -> str:
    """The target document after applying the request. Raises ValueError when it no longer fits."""
    content = _lf(entry["content"]).strip()
    kind = entry["kind"]
    if kind == "new":
        if current is not None:
            raise ValueError(f"{entry['target_doc']} already exists")
        if content.startswith("---\n"):
            return content + "\n"
        head = {"title": entry["title"], "summary": entry.get("reason") or entry["title"], "source": "manual"}
        front = yaml.safe_dump(head, allow_unicode=True, sort_keys=False, width=10_000)
        return f"---\n{front}---\n\n" + (content if content.startswith("# ") else f"# {entry['title']}\n\n{content}") + "\n"
    if current is None:
        raise ValueError(f"{entry['target_doc']} does not exist")
    text = _lf(current)
    if kind == "fix":
        old = _lf(entry.get("old_text", ""))
        found = text.count(old) if old.strip() else 0
        if found != 1:
            raise ValueError(f"old_text occurs {found} times in {entry['target_doc']}; it must occur exactly once")
        return text.replace(old, content)
    level, end = _find_section(text, entry["section"]) if entry.get("section") else (1, len(text.split("\n")))
    if not content.startswith("#"):
        content = f"{'#' * min(level + 1, 6)} {entry['title']}\n\n{content}"
    lines = text.split("\n")
    before, after = "\n".join(lines[:end]).rstrip("\n"), "\n".join(lines[end:]).lstrip("\n")
    return f"{before}\n\n{content}\n" + (f"\n{after}" if after else "")


class Store:
    """Requests in one folder: pending/, accepted/, rejected/, replaced/ (backups) and state.json."""

    def __init__(self, folder: Path) -> None:
        self.folder = Path(folder)

    # -- files ---------------------------------------------------------------
    def _path(self, state: str, rid: str) -> Path:
        if not _ID.fullmatch(rid):
            raise ValueError(f"'{rid}' is not a request id")
        return self.folder / state / f"{rid}.md"

    @staticmethod
    def _write(path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        tmp.write_bytes(text.encode("utf-8"))
        tmp.replace(path)

    def load(self, *states: str) -> list[dict[str, Any]]:
        out = []
        for state in states or ("pending",):
            for path in sorted((self.folder / state).glob("*.md")):
                try:
                    out.append(_parse(path.read_text(encoding="utf-8-sig")) | {"id": path.stem, "state": state})
                except (OSError, ValueError):
                    continue
        return sorted(out, key=lambda e: str(e.get("created") or ""))

    def get(self, rid: str) -> dict[str, Any] | None:
        for state in STATES:
            path = self._path(state, rid)
            if path.is_file():
                return _parse(path.read_text(encoding="utf-8-sig")) | {"id": rid, "state": state}
        return None

    def _state(self, change: dict[str, Any] | None = None) -> dict[str, Any]:
        path = self.folder / "state.json"
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            state = {}
        if change:
            state.update(change)
            self._write(path, json.dumps(state, ensure_ascii=False, indent=1))
        return state

    # -- the contributor's side ----------------------------------------------
    def add(self, entry: dict[str, Any]) -> tuple[str, str]:
        """Queue a request. Returns (id, state); a request already here keeps its state."""
        entry = {k: mask(_lf(str(entry.get(k) or ""))).strip() for k in (*_FIELDS, "content") if k != "old_text"} | {
            "old_text": _lf(str(entry.get("old_text") or "")).strip("\n")
        }
        if not entry["title"] or not entry["content"] or not entry["reason"]:
            raise ValueError("title, content and reason are required")
        if len(entry["content"]) + len(entry["old_text"]) > MAX_CONTENT:
            raise ValueError(f"request is longer than {MAX_CONTENT} characters; split it")
        if any(mark in entry[k] for mark in (_BEGIN, _END) for k in entry):
            raise ValueError("text contains a reserved marker")
        if entry["kind"] not in ("add", "fix", "new"):
            raise ValueError("kind must be add, fix or new")
        if not _TARGET.fullmatch(entry["target_doc"]):
            raise ValueError("target_doc must look like knowledge_base/<folder>/<file>.md")
        entry["title"] = " ".join(entry["title"].split())[:200]
        entry["created"] = entry["created"] or dt.datetime.now().isoformat(timespec="seconds")
        entry["author"] = entry["author"][:80] or who()
        rid = _make_id(entry)
        with _lock:
            digest = rid.rsplit("_", 1)[1]
            for state in STATES:
                known = next((self.folder / state).glob(f"*_{digest}.md"), None)
                if known:
                    return known.stem, state
            if len(list((self.folder / "pending").glob("*.md"))) >= MAX_PENDING:
                raise ValueError("the queue is full; ask the keeper to review it first")
            self._write(self._path("pending", rid), _render(entry))
        return rid, "pending"

    def hand_over(self, sent: bool = False) -> dict[str, Any]:
        """Write the file to send to the keeper; sent=True records that the user has sent it."""
        with _lock:
            entries = self.load("pending")
            state = self._state()
            known = set(state.get("sent") or [])
            new = [e for e in entries if e["id"] not in known]
            me = who()
            path = self.folder / f"{HAND_OVER_PREFIX}{me.replace('@', '_')}.md"
            now = dt.datetime.now().isoformat(timespec="minutes")
            if entries:
                parts = [
                    f"# Kinh nghiệm và đề xuất sửa kho tri thức của {me}",
                    f"Cập nhật {now.replace('T', ' ')}, {len(entries)} mục. Đọc lướt trước khi gửi; "
                    "sửa hoặc xóa mục nào thì người nhận nhận đúng bản đã sửa.",
                    *(f"{_BEGIN}\n{_render(e)}{_END}" for e in entries),
                ]
                self._write(path, "\n\n".join(parts) + "\n")
            if sent:
                self._state({"sent": sorted(e["id"] for e in entries), "sent_at": now})
            return {
                "file": str(path) if entries else None,
                "entries": len(entries),
                "new": [e["title"] for e in ([] if sent else new)],
                "last_sent": now if sent else state.get("sent_at"),
            }

    def match(self, query: str, limit: int = 2) -> list[dict[str, str]]:
        """The user's own unreviewed notes that cover most of the query."""
        words = {w for w in re.findall(r"\w+", normalize_vi(query)) if len(w) > 2}
        if len(words) < 2:
            return []
        scored = []
        for e in self.load("pending"):
            text = set(re.findall(r"\w+", normalize_vi(f"{e['title']} {e['content']}")))
            head = set(re.findall(r"\w+", normalize_vi(e["title"])))
            cover = len(words & text) / len(words)
            if cover >= 0.6 and words & head:
                scored.append((cover, e))
        scored.sort(key=lambda x: -x[0])
        return [{"id": e["id"], "title": e["title"], "content": e["content"][:600]} for _, e in scored[:limit]]

    def reminder(self, keeper: bool, shared: bool) -> str:
        """Words for the user, at most once a day; '' when nothing is due. Never raises."""
        try:
            today = dt.date.today()
            entries = self.load("pending")
            state = self._state() if entries else {}
            if not entries or shared or state.get("reminded") == today.isoformat():
                return ""
            if keeper:
                words = f"Có {len(entries)} đề xuất sửa kho tri thức đang chờ bạn duyệt. Nói \"duyệt đề xuất\" để xem."
            else:
                known = set(state.get("sent") or [])
                new = [e for e in entries if e["id"] not in known]
                since = max(
                    min((str(e.get("created") or "")[:10] for e in new), default=""), str(state.get("sent_at") or "")[:10]
                )
                if not new or not since or (today - dt.date.fromisoformat(since)).days < REMIND_DAYS:
                    return ""
                words = (
                    f"Bạn có {len(new)} kinh nghiệm chưa gửi về kho gốc. Nói \"xuất file kinh nghiệm\" để lấy file "
                    "gửi cho người quản trị."
                )
            self._state({"reminded": today.isoformat()})
            return words
        except Exception:  # a reminder must never break a search
            return ""

    # -- requests that travel to the company server (see outbox.py) ------------
    def unsent(self) -> list[dict[str, Any]]:
        """Pending requests the server has neither received nor refused."""
        state = self._state()
        skip = set(state.get("sent") or []) | set(state.get("refused") or {})
        return [e for e in self.load("pending") if e["id"] not in skip]

    def sent_waiting(self) -> list[dict[str, Any]]:
        sent = set(self._state().get("sent") or [])
        return [e for e in self.load("pending") if e["id"] in sent and e.get("author")]

    def refused(self) -> dict[str, str]:
        """Requests the server refused, with its reason; they stay here and in the hand-over file."""
        return dict(self._state().get("refused") or {})

    def mark_sent(self, rid: str, refused: str = "") -> None:
        with _lock:
            state = self._state()
            if refused:
                self._state({"refused": dict(state.get("refused") or {}) | {rid: refused[:300]}})
            else:
                now = dt.datetime.now().isoformat(timespec="minutes")
                self._state({"sent": sorted({*(state.get("sent") or []), rid}), "sent_at": now})

    def settle(self, rid: str, state: str, note: str) -> None:
        """Record the keeper's decision on a request sent earlier."""
        with _lock:
            entry = self.get(rid)
            if entry and entry["state"] == "pending" and state in ("accepted", "rejected"):
                self._close(entry, state, note)

    # -- the keeper's side ---------------------------------------------------
    def import_files(self, source: Path) -> dict[str, Any]:
        """Queue the requests of hand-over files (one file or a folder of them)."""
        paths = sorted(source.glob("*.md")) if source.is_dir() else [source]
        out: dict[str, Any] = {"files": 0, "queued": [], "already_known": 0, "unreadable": []}
        for path in paths:
            try:
                blocks = re.findall(
                    re.escape(_BEGIN) + r"\n(.*?)" + re.escape(_END), _lf(path.read_text(encoding="utf-8-sig")), re.S
                )
            except (OSError, UnicodeDecodeError) as exc:
                out["unreadable"].append(f"{path.name}: {type(exc).__name__}")
                continue
            if not blocks:
                if not source.is_dir():
                    out["unreadable"].append(f"{path.name}: no request inside")
                continue
            out["files"] += 1
            for n, block in enumerate(blocks, start=1):
                try:
                    entry = _parse(block)
                    digest = _digest(entry)
                    known = any(next((self.folder / s).glob(f"*_{digest}.md"), None) for s in STATES)
                    rid, _ = self.add(entry)
                except ValueError as exc:
                    out["unreadable"].append(f"{path.name} #{n}: {exc}")
                    continue
                if known:
                    out["already_known"] += 1
                elif rid not in out["queued"]:
                    out["queued"].append(rid)
        return out

    def _close(self, entry: dict[str, Any], state: str, note: str) -> None:
        extra = {"decided": dt.datetime.now().isoformat(timespec="seconds")} | ({"note": mask(note)} if note else {})
        self._write(self._path(state, entry["id"]), _render(entry, extra))
        self._path("pending", entry["id"]).unlink(missing_ok=True)

    def reject(self, rid: str, note: str) -> None:
        with _lock:
            entry = self.get(rid)
            if entry is None or entry["state"] != "pending":
                raise ValueError(f"{rid} is not pending")
            if not note.strip():
                raise ValueError("give the reason in note: the sender reads it")
            self._close(entry, "rejected", note)

    def accept(self, rid: str, data_dir: Path, note: str = "") -> dict[str, Any]:
        """Write the request into its document; the old version is kept in replaced/."""
        with _lock:
            entry = self.get(rid)
            if entry is None or entry["state"] != "pending":
                raise ValueError(f"{rid} is not pending")
            target = target_path(data_dir, entry["target_doc"])
            raw = target.read_bytes().decode("utf-8") if target.is_file() else None
            text = merged_text(entry, raw)
            backup = None
            if raw is not None:
                stamp = dt.datetime.now().strftime("%Y%m%d%H%M%S")
                backup = self.folder / "replaced" / f"{target.stem}_{stamp}_{rid[-10:]}.md"
                self._write(backup, raw)
                if "\r\n" in raw:
                    text = text.replace("\n", "\r\n")
            self._write(target, text)
            self._close(entry, "accepted", note)
            return {"id": rid, "written": str(target), "backup": str(backup) if backup else None}


def target_path(data_dir: Path, target_doc: str) -> Path:
    """Absolute path of a target inside knowledge_base/ or skills/; ValueError for anything else."""
    if not _TARGET.fullmatch(target_doc):
        raise ValueError("target_doc must look like knowledge_base/<folder>/<file>.md")
    root = Path(data_dir).resolve()
    path = (root / target_doc).resolve()
    if not any(path.is_relative_to(root / sub) for sub in ("knowledge_base", "skills")):
        raise ValueError("target_doc points outside the knowledge base")
    return path
