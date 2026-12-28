"""Deterministic BRAVO 10R2 layout helpers: ZIP decode/encode, lint, registration SQL, example search.

No database access. Only the helpers under "local files" touch the disk; the server calls them
for a local stdio user only, never on the shared LAN server.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import io
import os
import re
import textwrap
import xml.dom.minidom as minidom
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

LANGS = ("Vietnamese", "English", "Japanese", "Chinese", "Korean")
ZIP_ENTRY = "Xml"  # verified on live layouts: exactly one deflated entry named "Xml"
_BOM = "﻿"
_MAX_ITEMS = 50

# screen type -> (dllname = classname, default ctorargs or None when the caller must choose)
SCREEN_TYPES: dict[str, tuple[str, str | None]] = {
    "explorer": ("DataExplorer", None),
    "editor": ("DataEditor", None),
    "report": ("Reporter", ""),
    "uspcaller": ("Reporter", "Mode=UspCaller;"),
    "wizard": ("Wizard", ""),
    "dashboard": ("Dashboard", ""),
}
TEXT_KEYS = ("vi", "en", "fr", "ja", "zh", "ko")
LAYOUT_KINDS = {
    "datasource": "datasources",
    "form": "forms",
    "report": "reports",
    "explorer": "explorers",
    "mainwindow": "mainwindow",
    "wizard": "wizards",
    "dashboard": "dashboards",
    "mobile": "mobile",
    "portal": "portal",
}


# --------------------------------------------------------------------------- text normalisation


def _normalize(text: str) -> str:
    """Drop BOM and turn CRLF / CR-CR-LF into LF."""
    return text.lstrip(_BOM).replace("\r\r\n", "\n").replace("\r\n", "\n")


def minify_xml(text: str) -> str:
    """Remove indentation between tags, keep comments and every whitespace-only value.

    Only whitespace that contains a line break is treated as formatting, so a value such as
    `<Separator> </Separator>` survives.
    """
    parts = re.split(r"(<!--.*?-->)", _normalize(text), flags=re.S)
    out = []
    for part in parts:
        if part.startswith("<!--"):
            out.append(part)
        else:
            out.append(re.sub(r">[ \t]*\n\s*<", "><", part))
    joined = "".join(out).strip()
    joined = re.sub(r">[ \t]*\n\s*(<!--)", r">\1", joined)
    return re.sub(r"(-->)[ \t]*\n\s*<", r"\1<", joined)


def pretty_xml(text: str) -> str:
    """Tab-indented XML, LF line endings, no BOM, `"` kept as-is inside text values."""
    src = minify_xml(text)
    had_decl = src.startswith("<?xml")
    pretty = minidom.parseString(src.encode("utf-8")).toprettyxml(indent="\t")
    # Input is minified, so minidom adds no blank lines; any blank line left belongs to a text value.
    lines = pretty.rstrip("\n").split("\n")
    if lines and lines[0].startswith("<?xml"):
        lines = lines[1:]
        if had_decl:  # keep the original declaration verbatim (minidom rewrites it)
            lines.insert(0, src[: src.index("?>") + 2])
    body = "\n".join(lines) + "\n"
    # minidom escapes " in text nodes; BRAVO expressions such as Format:"N0"; read better raw.
    return re.sub(r">([^<]*)<", lambda m: ">" + m.group(1).replace("&quot;", '"') + "<", body)


# --------------------------------------------------------------------------- local files

_MAX_FILE_BYTES = 20 * 1024 * 1024
# A base64 ZIP or a \\x hex ZIP inside any text, e.g. a query result saved by the AI app.
# PostgreSQL wraps base64 at 76 characters, so line breaks (also escaped as \\n) are part of it.
_PAYLOAD_RE = re.compile(r"UEsDB(?:[A-Za-z0-9+/=]|\\+[nr]|\s)+|\\+x504b0304[0-9a-fA-F]+")


def _absolute(path: str) -> Path:
    p = Path(path.strip()).expanduser()
    if not p.is_absolute():
        raise ValueError(f"'{path}' is not an absolute path.")
    return p


def read_text_file(path: str) -> str:
    """Read a local text file unchanged (BOM and line endings are kept, lint reports them)."""
    p = _absolute(path)
    if not p.is_file():
        raise ValueError(f"File not found: {p}")
    if p.stat().st_size > _MAX_FILE_BYTES:
        raise ValueError(f"File is larger than {_MAX_FILE_BYTES // 1024 // 1024} MB: {p}")
    return p.read_bytes().decode("utf-8")


def check_new_file(path: str, suffixes: tuple[str, ...], overwrite: bool = False) -> Path:
    """Validate an output path: absolute, expected extension, existing folder, no silent overwrite."""
    p = _absolute(path)
    if p.suffix.lower() not in suffixes:
        raise ValueError(f"Output file must end with {' or '.join(suffixes)}: {p}")
    if not p.parent.is_dir():
        raise ValueError(f"Folder does not exist: {p.parent}")
    if p.exists() and not overwrite:
        raise ValueError(f"File already exists: {p}. Choose another name, or pass overwrite=True to replace it.")
    return p


def write_text_file(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def extract_payloads(text: str) -> list[tuple[str, str]]:
    """Find every b00layoutdata value in a saved query result: [(value, its row without the values)].

    Rows look like {'id': 1, 'b64': '...'} or ["EDIT_HD", 0, "Layout1", "..."], possibly escaped.
    """
    values: list[str] = []

    def _take(m: re.Match[str]) -> str:
        raw = m.group(0)
        if raw.startswith("\\"):
            values.append("\\x" + raw.lstrip("\\")[1:])
        else:
            values.append(re.sub(r"\\+[nr]|\s", "", raw))
        return "\0"

    parts = _PAYLOAD_RE.sub(_take, text).split("\0")
    found = []
    for i, value in enumerate(values):
        before = "[...]".join(parts[max(0, i - 3) : i + 1])[-400:].replace("[...]", "\0")
        after = "[...]".join(parts[i + 1 : i + 5])[:400].replace("[...]", "\0")
        before = re.split(r"[{\[]", before)[-1]
        after = re.split(r"[}\]]", after)[0]
        row = f"{before}<this layout>{after}".replace("\0", "<other layout>")
        row = re.sub(r"\s+", " ", re.sub(r"\\+(?=[\"'])", "", row)).strip()
        found.append((value, row if len(row) <= 300 else row[:299] + "…"))
    return found


# --------------------------------------------------------------------------- decode / encode


def _payload_bytes(data: str) -> bytes:
    s = data.strip().strip("'\"")
    if s.startswith("\\x") or s.startswith("0x"):
        return bytes.fromhex(s[2:])
    try:
        return base64.b64decode(re.sub(r"\s+", "", s), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("Input is neither base64 nor \\x hex bytea.") from exc


def decode_layout(data: str, pretty: bool = True) -> dict[str, Any]:
    """Decode a b00layoutdata value (base64 or \\x hex) into readable XML."""
    zip_bytes = _payload_bytes(data)
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        names = zf.namelist()
        if not names:
            raise ValueError("ZIP archive is empty.")
        raw = zf.read(names[0])
    warnings = []
    if names != [ZIP_ENTRY]:
        warnings.append(f"ZIP entries {names}; live layouts use exactly one entry named '{ZIP_ENTRY}'.")
    text = raw.decode("utf-8")
    if text.startswith(_BOM):
        warnings.append("XML starts with a UTF-8 BOM.")
    xml = pretty_xml(text) if pretty else _normalize(text)
    return {
        "zip_entry": names[0],
        "zip_bytes": len(zip_bytes),
        "zip_md5": hashlib.md5(zip_bytes).hexdigest(),
        "xml_bytes": len(raw),
        "warnings": warnings,
        "xml": xml,
    }


def encode_layout(xml: str) -> dict[str, Any]:
    """Minify XML and pack it the way live layouts are stored; verifies the round trip."""
    minified = minify_xml(xml)
    try:
        ET.fromstring(minified.encode("utf-8"))
    except ET.ParseError as exc:
        raise ValueError(f"XML is not well-formed: {exc}") from exc
    data = minified.encode("utf-8")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(ZIP_ENTRY, data)
    zip_bytes = buf.getvalue()
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        if zf.read(ZIP_ENTRY) != data:
            raise RuntimeError("Round-trip check failed.")
    return {
        "base64": base64.b64encode(zip_bytes).decode("ascii"),
        "zip_bytes": len(zip_bytes),
        "zip_md5": hashlib.md5(zip_bytes).hexdigest(),
        "xml_bytes": len(data),
    }


# --------------------------------------------------------------------------- lint


def _line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _walk(el: ET.Element, path: str):
    yield el, path
    for child in el:
        yield from _walk(child, f"{path}/{child.tag}")


def _is_datasource(root: ET.Element) -> bool:
    return root.find("TableCollection") is not None or root.find("Command") is not None


def lint_layout(xml: str, datasource_xml: str | None = None) -> dict[str, Any]:
    """Check a layout against BRAVO rules; errors block deployment, warnings need a look."""
    errors: list[str] = []
    warnings: list[str] = []
    if xml.startswith(_BOM):
        warnings.append("BOM at start of file (layout_encode strips it).")
    if "\r\r\n" in xml:
        warnings.append("Contains \\r\\r\\n (blank-line doubling from a Windows write); save with newline='\\n'.")
    text = _normalize(xml)

    for m in re.finditer(r"-->\s*<!--", text):
        warnings.append(
            f"Line {_line_of(text, m.start())}: two comments in a row; the Layout Designer drops the second one "
            "on save. Merge them into one <!-- ... --> block."
        )
    quot = [m for m in re.finditer(r">[^<]*&quot;[^<]*<", text)]
    if quot:
        warnings.append(
            f"&quot; inside text values ({len(quot)} place(s), first at line {_line_of(text, quot[0].start())}); "
            'write " directly, e.g. Format:"N0";'
        )

    try:
        root = ET.fromstring(text.encode("utf-8"))
    except ET.ParseError as exc:
        return {"ok": False, "errors": [f"XML is not well-formed: {exc}"], "warnings": warnings}

    kind = "datasource" if _is_datasource(root) else "layout"
    missing_lang = 0
    dup = 0
    for el, path in _walk(root, root.tag):
        tags = [c.tag for c in el]
        for tag, n in Counter(tags).items():
            if n > 1:
                dup += 1
                if dup <= _MAX_ITEMS:
                    errors.append(f"{path}: <{tag}> appears {n} times under the same parent (BRAVO keys nodes by name).")
        if "Vietnamese" in tags:
            missing = [lang for lang in LANGS if lang not in tags]
            if missing:
                missing_lang += 1
                if missing_lang <= _MAX_ITEMS:
                    warnings.append(f"{path}: missing language(s) {', '.join(missing)}.")
    if missing_lang > _MAX_ITEMS:
        warnings.append(f"... {missing_lang - _MAX_ITEMS} more nodes missing languages.")

    summary: dict[str, Any] = {"kind": kind}
    if kind == "datasource":
        summary["validators"] = [
            {
                "name": val.tag,
                "class": val.findtext("ClassName", default=""),
                "source": val.findtext("SourceColumn", default=""),
            }
            for group in root.iter("Validators")
            for val in group
        ][:_MAX_ITEMS]
        summary["allow_nulls_false"] = [
            el.findtext("DataMember", default="") or el.tag
            for el in root.iter()
            if el.findtext("AllowNulls", default="").strip().lower() == "false"
        ][:_MAX_ITEMS]

    if datasource_xml:
        try:
            ds_root = ET.fromstring(_normalize(datasource_xml).encode("utf-8"))
        except ET.ParseError as exc:
            errors.append(f"datasource_xml is not well-formed: {exc}")
        else:
            defined = {e.tag for e in ds_root.iter()}
            unknown = sorted(
                {child.tag for ex in root.iter("Execute") for child in ex if child.tag not in defined}
            )
            for name in unknown:
                warnings.append(
                    f"<Execute> calls <{name} /> but no node with that name exists in the <DataSource> "
                    "(fine only if it comes from a shared template)."
                )

    return {"ok": not errors, "errors": errors, "warnings": warnings, "summary": summary}


# --------------------------------------------------------------------------- registration SQL


def _q(value: str) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def _check_key(key: str) -> None:
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", key or ""):
        raise ValueError("command_key must start with a letter and contain only letters, digits and _.")


def _istemplate_for(layoutname: str) -> int:
    if layoutname == "<DataSource>":
        return 3
    if layoutname == "Layout1":
        return 0
    return 4


def _b64_literal(b64: str) -> str:
    return "\n".join(textwrap.wrap(b64, 120))


def _header(title: str, purpose: list[str], author: str | None) -> str:
    stamp = datetime.now().strftime("%d/%m/%Y")
    who = f" {author}" if author else ""
    lines = ["-- " + "=" * 76, f"-- {title}"]
    lines += [f"-- {p}" for p in purpose]
    lines += [f"-- {stamp}{who}: Sinh bởi team-brain-mcp gen_registration_sql.", "-- " + "=" * 76]
    return "\n".join(lines)


_SEARCH_PATH = (
    "-- Default cột timestamp gọi uuid_generate_v4() (extension ở schema public).\n"
    "SET LOCAL search_path = dbo, public;"
)


def build_registration_sql(
    command_key: str,
    screen_type: str | None = None,
    texts: dict[str, str] | None = None,
    parent_id: int = 1592,
    ctorargs: str | None = None,
    module_id: int | None = None,
    custom_flags: int = 32768,
    category_flags: int = 1,
    layouts: list[dict[str, Any]] | None = None,
    user_id: int | None = None,
    register_command: bool = True,
    author: str | None = None,
) -> dict[str, Any]:
    """Build UP/REVERT scripts for a NEW function: b00command (+ b00module1) and new layouts."""
    _check_key(command_key)
    files: dict[str, str] = {}
    warnings: list[str] = []
    key = _q(command_key)

    if register_command:
        if screen_type not in SCREEN_TYPES:
            raise ValueError(f"screen_type must be one of {sorted(SCREEN_TYPES)}.")
        dll, default_args = SCREEN_TYPES[screen_type]
        if ctorargs is None:
            if default_args is None:
                raise ValueError(
                    f"screen_type '{screen_type}' needs explicit ctorargs, e.g. "
                    "'TemplateName=DataExplorerNoGroup;', 'TemplateName=Voucher;', "
                    "'TemplateName=CatEditor;', 'TemplateName=VoucherEditor;'."
                )
            ctorargs = default_args
        texts = texts or {}
        missing = [k for k in TEXT_KEYS if not str(texts.get(k, "")).strip()]
        if missing:
            raise ValueError(f"texts is missing {missing}; give all of {list(TEXT_KEYS)}.")

        module_sql = ""
        module_revert = ""
        if module_id is not None:
            module_sql = f"""
INSERT INTO dbo.b00module1 (
    parentid, moduleid, builtinorder, commandkey, text, description, classname, isactive, active
)
SELECT
    -1,
    {int(module_id)},
    COALESCE((SELECT MAX(builtinorder) + 1 FROM dbo.b00module1 WHERE moduleid = {int(module_id)}), 1),
    {key},
    {_q(texts['vi'])},
    '',
    {_q(dll)},
    TRUE,
    1
WHERE NOT EXISTS (
    SELECT 1 FROM dbo.b00module1 WHERE commandkey = {key}
);
"""
            module_revert = f"DELETE FROM dbo.b00module1 WHERE commandkey = {key};\n"

        up_cmd_header = _header(
            f"UP_COMMAND_{command_key}.sql",
            [f"Purpose : Khai báo chức năng mới '{command_key}' ({screen_type}) vào dbo.b00command"
             + (" và dbo.b00module1." if module_id is not None else "."),
             "Phân quyền do quản trị tự cấu hình trên phần mềm, không chèn bằng script."],
            author,
        )
        revert_cmd_header = _header(
            f"REVERT_COMMAND_{command_key}.sql", [f"Purpose : Hoàn tác UP_COMMAND_{command_key}.sql"], author
        )
        files[f"UP_COMMAND_{command_key}.sql"] = f"""{up_cmd_header}
BEGIN;
{_SEARCH_PATH}

INSERT INTO dbo.b00command (
    parentid, isgroup, commandkey,
    text, text_english, text_french, text_japanese, text_chinese, text_korean, text_custom,
    dllname, classname, ctorargs, methodname, invokeargs, commandtype,
    defaultenabledstate, image, commandclass, altercommandclass,
    customflags, categoryflags, isactive
)
SELECT
    {int(parent_id)}, FALSE, {key},
    {_q(texts['vi'])},
    {_q(texts['en'])},
    {_q(texts['fr'])},
    {_q(texts['ja'])},
    {_q(texts['zh'])},
    {_q(texts['ko'])},
    '',
    {_q(dll)}, {_q(dll)}, {_q(ctorargs)}, 'Show', '', '',
    TRUE, '', '', '',
    {int(custom_flags)}, {int(category_flags)}, TRUE
WHERE NOT EXISTS (
    SELECT 1 FROM dbo.b00command WHERE commandkey = {key}
);
{module_sql}
COMMIT;

-- Kiểm tra
SELECT commandkey, parentid, dllname, classname, ctorargs, methodname, defaultenabledstate, isactive
FROM dbo.b00command WHERE commandkey = {key};
"""
        files[f"REVERT_COMMAND_{command_key}.sql"] = f"""{revert_cmd_header}
BEGIN;

{module_revert}DELETE FROM dbo.b00command WHERE commandkey = {key};

COMMIT;
"""

    layout_info: list[dict[str, Any]] = []
    if layouts:
        if user_id is None:
            raise ValueError("user_id (createdby / modifiedby of b00layout) is required when layouts are given.")
        names = [str(item.get("layoutname", "")).strip() for item in layouts]
        if any(not n for n in names) or len(set(names)) != len(names):
            raise ValueError("Each layout needs a unique, non-empty layoutname ('<DataSource>', 'Layout1', ...).")
        rows = []
        for item, name in zip(layouts, names):
            xml = str(item.get("xml", ""))
            lint = lint_layout(xml)
            if lint["errors"]:
                raise ValueError(f"Layout '{name}' failed lint: {lint['errors']}")
            warnings += [f"{name}: {w}" for w in lint["warnings"]]
            ist = int(item["istemplate"]) if item.get("istemplate") is not None else _istemplate_for(name)
            enc = encode_layout(xml)
            layout_info.append(
                {"layoutname": name, "istemplate": ist, "xml_bytes": enc["xml_bytes"],
                 "zip_bytes": enc["zip_bytes"], "zip_md5": enc["zip_md5"]}
            )
            rows.append(
                f"    -- {name} (xml {enc['xml_bytes']} bytes -> zip {enc['zip_bytes']} bytes, md5 {enc['zip_md5']})\n"
                f"    ({ist}, {_q(name)}, decode('\n{_b64_literal(enc['base64'])}', 'base64'))"
            )
        tmp = "tmp_" + command_key.lower()[:40] + "_layout"
        name_list = ", ".join(_q(n) for n in names)
        up_layout_header = _header(
            f"UP_LAYOUT_{command_key}.sql",
            [f"Purpose : Nạp {len(rows)} layout MỚI của '{command_key}' vào dbo.b00layout + dbo.b00layoutdata.",
             "Định dạng: ZIP 1 entry 'Xml', nén deflate, XML UTF-8 không BOM, đã minify.",
             "Chỉ dùng cho layout chưa có. Sửa layout có sẵn thì bàn giao *_Original.xml + *_New.xml,",
             "không sinh script UPDATE.",
             "Chạy lại được: đã có dòng b00layout thì giữ nguyên, chỉ cập nhật layoutdata."],
            author,
        )
        revert_layout_header = _header(
            f"REVERT_LAYOUT_{command_key}.sql",
            [f"Purpose : Hoàn tác UP_LAYOUT_{command_key}.sql (chỉ xóa các layout script này thêm)."],
            author,
        )
        values_sql = ",\n".join(rows)
        files[f"UP_LAYOUT_{command_key}.sql"] = f"""{up_layout_header}
-- Trước khi chạy: kiểm tra sequence không thấp hơn MAX(id) của bảng
-- SELECT (SELECT MAX(id) FROM dbo.b00layout) AS max_id, last_value FROM dbo.b00layout_id_seq;
BEGIN;
{_SEARCH_PATH}

CREATE TEMP TABLE {tmp} (
    istemplate SMALLINT     NOT NULL,
    layoutname VARCHAR(128) NOT NULL,
    layoutdata BYTEA        NOT NULL
) ON COMMIT DROP;

INSERT INTO {tmp} (istemplate, layoutname, layoutdata)
VALUES
{values_sql};

DO $$
DECLARE r RECORD;
BEGIN
    FOR r IN SELECT l.id, l.layoutname FROM dbo.b00layout l JOIN {tmp} t
             ON l.formname = {key} AND l.layoutname = t.layoutname
    LOOP
        RAISE NOTICE 'Layout % (id %) đã có: sẽ ghi đè layoutdata (chỉ đúng khi chạy lại script này).',
            r.layoutname, r.id;
    END LOOP;
END $$;

INSERT INTO dbo.b00layout (istemplate, formname, layoutname, isactive, createdby, modifiedby)
SELECT t.istemplate, {key}, t.layoutname, TRUE, {int(user_id)}, {int(user_id)}
FROM {tmp} t
WHERE NOT EXISTS (
    SELECT 1 FROM dbo.b00layout l
    WHERE l.formname = {key} AND l.layoutname = t.layoutname
);

INSERT INTO dbo.b00layoutdata (id, layoutdata)
SELECT l.id, t.layoutdata
FROM {tmp} t
JOIN dbo.b00layout l ON l.formname = {key} AND l.layoutname = t.layoutname
ON CONFLICT (id) DO UPDATE SET layoutdata = EXCLUDED.layoutdata;

UPDATE dbo.b00layout l
SET modifiedby = {int(user_id)}, modifiedat = (now() AT TIME ZONE 'utc')
FROM {tmp} t
WHERE l.formname = {key} AND l.layoutname = t.layoutname
  AND l.istemplate = t.istemplate;

COMMIT;

-- Kiểm tra: {len(rows)} dòng; zip_bytes và zip_md5 phải khớp comment ở trên
SELECT l.id, l.istemplate, l.layoutname, l.isactive,
       octet_length(d.layoutdata) AS zip_bytes, md5(d.layoutdata) AS zip_md5
FROM dbo.b00layout l
LEFT JOIN dbo.b00layoutdata d ON d.id = l.id
WHERE l.formname = {key}
ORDER BY l.istemplate DESC, l.id;
"""
        files[f"REVERT_LAYOUT_{command_key}.sql"] = f"""{revert_layout_header}
BEGIN;

DELETE FROM dbo.b00layoutdata
WHERE id IN (
    SELECT id FROM dbo.b00layout
    WHERE formname = {key} AND layoutname IN ({name_list})
);

DELETE FROM dbo.b00layout
WHERE formname = {key} AND layoutname IN ({name_list});

COMMIT;
"""

    if not files:
        raise ValueError("Nothing to generate: set register_command=True and/or pass layouts.")
    order = [n for n in files if n.startswith("UP_COMMAND")] + [n for n in files if n.startswith("UP_LAYOUT")]
    return {
        "files": files,
        "layouts": layout_info,
        "warnings": warnings,
        "run_order": order,
        "notes": [
            "Prefix the file names with the package's running number (e.g. 10_UP_COMMAND_..., 11_UP_LAYOUT_...).",
            "Run after tables/views/functions; attach the menu by editing MainWindow (deliver *_Original.xml + *_New.xml).",
            "parent_id / custom_flags / category_flags default to the verified sample (FUNC_OTHER, 32768, 1); "
            "copy them from a similar command on the database if needed.",
        ],
    }


# --------------------------------------------------------------------------- example search


def resolve_layouts_dir(extra_roots: list[Path] | None = None) -> Path | None:
    """Locate the exported layouts_xml/ folder."""
    env = os.environ.get("LAYOUTS_XML_DIR", "").strip()
    candidates = [Path(env).expanduser()] if env else []
    data_dir = os.environ.get("KB_DATA_DIR", "").strip()
    if data_dir:
        candidates.append(Path(data_dir).expanduser() / "layouts_xml")
    candidates += [root / "layouts_xml" for root in (extra_roots or [])]
    candidates.append(Path(__file__).resolve().parents[2] / "layouts_xml")
    for cand in candidates:
        if cand.is_dir():
            return cand
    return None


_COMMANDS_CACHE: dict[str, Any] = {}


def _load_commands(base: Path) -> dict[str, dict[str, Any]]:
    path = base / "_metadata" / "b00command.json"
    if not path.is_file():
        return {}
    stamp = (str(path), path.stat().st_mtime)
    if _COMMANDS_CACHE.get("stamp") != stamp:
        import json

        rows = json.loads(path.read_text(encoding="utf-8"))
        _COMMANDS_CACHE["stamp"] = stamp
        _COMMANDS_CACHE["data"] = {str(r.get("commandkey", "")).lower(): r for r in rows}
    return _COMMANDS_CACHE["data"]


def find_examples(
    base: Path,
    query: str = "",
    kind: str | None = None,
    command_filter: str = "",
    regex: bool = False,
    limit: int = 5,
    context: int = 300,
) -> dict[str, Any]:
    """Search the exported layouts for a tag, value or pattern and return counts plus snippets."""
    if not query and not command_filter:
        raise ValueError("Give query and/or command_filter.")
    if kind and kind not in LAYOUT_KINDS:
        raise ValueError(f"kind must be one of {sorted(LAYOUT_KINDS)}.")
    limit = max(1, min(int(limit), 20))
    context = max(50, min(int(context), 2000))
    pattern = re.compile(query if regex else re.escape(query), re.I) if query else None

    commands = _load_commands(base)
    allowed: set[str] | None = None
    if command_filter:
        needle = command_filter.lower()
        allowed = {
            k for k, r in commands.items()
            if needle in " ".join(str(r.get(c, "")) for c in ("commandkey", "dllname", "classname", "ctorargs")).lower()
        }

    folders = [LAYOUT_KINDS[kind]] if kind else list(LAYOUT_KINDS.values())
    by_kind: Counter[str] = Counter()
    hits: list[tuple[int, int, Path, str, list[re.Match[str]], str]] = []
    for folder in folders:
        fdir = base / folder
        if not fdir.is_dir():
            continue
        for path in sorted(fdir.glob("*.xml")):
            cmd_key = path.stem.split("__", 1)[0].lower()
            if allowed is not None and cmd_key not in allowed:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            matches = list(pattern.finditer(text)) if pattern else []
            if pattern and not matches:
                continue
            by_kind[folder] += 1
            hits.append((len(matches), len(text), path, folder, matches[:2], text))

    hits.sort(key=lambda h: (-min(h[0], 3), h[1]))  # files that use it, smallest first
    examples = []
    for count, _size, path, folder, matches, text in hits[:limit]:
        cmd_key = path.stem.split("__", 1)[0].lower()
        cmd = commands.get(cmd_key, {})
        snippets = [
            text[max(0, m.start() - context // 2): m.end() + context // 2].strip() for m in matches
        ] or [text[:context].strip()]
        examples.append(
            {
                "form": path.stem,
                "kind": folder,
                "file": f"{folder}/{path.name}",
                "matches": count,
                "command": {k: cmd.get(k, "") for k in ("dllname", "ctorargs", "text")} if cmd else None,
                "snippets": snippets,
            }
        )
    meta = base / "_metadata" / "b00command.json"
    snapshot = datetime.fromtimestamp(meta.stat().st_mtime).strftime("%Y-%m-%d") if meta.is_file() else "unknown"
    return {
        "snapshot_date": snapshot,
        "files_matched": len(hits),
        "by_kind": dict(by_kind),
        "examples": examples,
        "note": "Export snapshot, not the live DB: confirm on the database before relying on a value.",
    }
