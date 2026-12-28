"""Hand the knowledge base over as one zip file: the keeper packs it, a colleague installs it.

The keeper decides who gets the file; the server never offers it for download.

- `team-brain-mcp pack`: one zip with the documents and skills, nothing else. The layout export
  (layouts_xml/) is the whole screen design of the product, so it goes in only when asked for.
- `team-brain-mcp install <zip>`: unpacks it into ~/.team-brain-mcp/kb. The same command installs a
  newer edition; it removes only files that an earlier package brought.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import time
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any, Callable

from team_brain_mcp.outbox import server_url
from team_brain_mcp.sync import DATA_SUBDIRS

LAYOUTS = "layouts_xml"
CONTENT = (*DATA_SUBDIRS, LAYOUTS, "INSTRUCTIONS.md", "synonyms.yaml")
INFO_NAME = "kb_package.json"
_INSTALLED = ".installed.json"


def default_folder() -> Path:
    return Path.home() / ".team-brain-mcp" / "kb"


def _has_documents(names: list[str]) -> bool:
    return any(n.endswith(".md") and n.split("/")[0] in DATA_SUBDIRS for n in names)


# -- the keeper's side ---------------------------------------------------------


def pack(root: Path, out_dir: Path, send_to: str = "", layouts: bool = False) -> Path:
    """Write team-brain-kb_<date>.zip with the knowledge base in `root` and return its path."""
    files: dict[str, Path] = {}
    for top in CONTENT:
        if top == LAYOUTS and not layouts:
            continue
        for path in [root / top] if (root / top).is_file() else sorted((root / top).rglob("*")):
            rel = path.relative_to(root)
            if path.is_file() and not any(part.startswith(".") for part in rel.parts):
                files[rel.as_posix()] = path
    if not _has_documents(list(files)):
        raise ValueError(f"no documents in {root}: give --data-dir <folder with knowledge_base/ and skills/>")
    now = dt.datetime.now()
    info = {"packed_at": now.isoformat(timespec="seconds"), "send_to": server_url(send_to) if send_to else ""}
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"team-brain-kb_{now:%Y%m%d}.zip"
    tmp = out.with_suffix(".tmp")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as zf:
            zf.writestr(INFO_NAME, json.dumps(info, indent=1))
            for name, path in files.items():
                zf.write(path, name)
        tmp.replace(out)
    finally:
        tmp.unlink(missing_ok=True)
    return out


# -- the colleague's side --------------------------------------------------------


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def read_info(folder: Path) -> dict[str, str]:
    """Edition date and request address of an installed package; {} for any other data folder."""
    info = _load_json(folder / INFO_NAME)
    return {k: str(v) for k, v in info.items()} if isinstance(info, dict) else {}


def _members(zf: zipfile.ZipFile) -> dict[str, zipfile.ZipInfo]:
    """The knowledge base files of a zip by relative path; anything else in it is ignored."""
    entries = [(PurePosixPath(i.filename.replace("\\", "/")), i) for i in zf.infolist() if not i.is_dir()]
    tops = {path.parts[0] for path, _ in entries}
    # A folder zipped by hand has that one folder around everything.
    inner = 1 if len(tops) == 1 and not tops & set(CONTENT) else 0
    found: dict[str, zipfile.ZipInfo] = {}
    for path, info in entries:
        parts = path.parts[inner:]
        if not parts or parts[0] not in (*CONTENT, INFO_NAME):
            continue
        if any(part == ".." or ":" in part for part in parts):
            raise ValueError(f"file zip có đường dẫn không an toàn: {info.filename!r}")
        if not any(part.startswith(".") for part in parts):
            found["/".join(parts)] = info
    return found


def newest() -> Path | None:
    """The latest package saved on this computer, so that nobody has to type a path."""
    places = {Path.home() / "Downloads", Path.home() / "Desktop", Path.cwd()}
    files = [path for place in places for path in place.glob("team-brain-kb_*.zip")]
    return max(files, key=lambda path: path.stat().st_mtime, default=None)


def _patiently(action: Callable[[], Any]) -> None:
    """Windows refuses to replace a file that a running server is reading: wait a moment."""
    for attempt in range(10):
        try:
            action()
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.3)


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_bytes(data)
        _patiently(lambda: tmp.replace(path))
    finally:
        tmp.unlink(missing_ok=True)


def install(source: Path, folder: Path | None = None) -> dict[str, Any]:
    """Unpack a package, for the first time or over an older edition. Raises ValueError/OSError."""
    folder = folder or default_folder()
    try:
        zf = zipfile.ZipFile(source)
    except zipfile.BadZipFile as exc:
        raise ValueError(f"{source} không phải file zip, hoặc tải về bị hỏng") from exc
    with zf:
        members = _members(zf)
        if not _has_documents(list(members)):
            raise ValueError(f"{source} không phải file kho: bên trong không có tài liệu knowledge_base/ hay skills/")
        recorded = _load_json(folder / _INSTALLED)
        before = {str(name) for name in recorded} if isinstance(recorded, list) else set()
        # Until the end the list covers both editions, so an interrupted run can simply be repeated.
        _write(folder / _INSTALLED, json.dumps(sorted(before | set(members))).encode("utf-8"))
        gone = [name for name in before - set(members) if (folder / name).is_file()]
        for name in gone:
            _patiently((folder / name).unlink)
        changed = 0
        for name, info in members.items():
            path, data = folder / name, zf.read(info)
            if not (path.is_file() and path.stat().st_size == len(data) and path.read_bytes() == data):
                _write(path, data)
                changed += 1
        _write(folder / _INSTALLED, json.dumps(sorted(members)).encode("utf-8"))
    return {"folder": folder, "changed": changed, "removed": len(gone), **read_info(folder)}
