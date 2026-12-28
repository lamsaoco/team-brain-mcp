"""Tests for the deterministic layout tools: decode/encode, lint, registration SQL, example search."""

from __future__ import annotations

import asyncio
import base64
import io
import json
import zipfile
from pathlib import Path

import pytest

from team_brain_mcp import layout_tools as lt
from team_brain_mcp import server

LANG_TEXT = (
    "<Text><Vietnamese>Điều kiện lọc</Vietnamese><English>Filter</English>"
    "<Japanese>フィルター</Japanese><Chinese>筛选</Chinese><Korean>필터</Korean></Text>"
)

DATASOURCE = f"""﻿<root>\r
\t<Command>ufn_Kct_Demo</Command>\r
\t<TableCollection>\r
\t\t<Table1>\r
\t\t\t<Evaluators>\r
\t\t\t\t<OpenVoucherCommand>\r
\t\t\t\t\t<ClassName>BravoCommandKey</ClassName>\r
\t\t\t\t\t<CommandKey>EDIT_{{=DocCode}} PrimaryKeyValue={{=ISNULL(Id,-1)}};</CommandKey>\r
\t\t\t\t</OpenVoucherCommand>\r
\t\t\t</Evaluators>\r
\t\t\t<Validators><NotNull><ClassName>BravoValidator</ClassName><SourceColumn>DocDate</SourceColumn></NotNull></Validators>\r
\t\t</Table1>\r
\t</TableCollection>\r
\t<Separator> </Separator>\r
\t<Format>Format:"N0";</Format>\r
</root>"""


def _stored(xml: str) -> str:
    """Base64 of a layout packed like the live DB: one deflated entry 'Xml'."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("Xml", xml.encode("utf-8"))
    return base64.b64encode(buf.getvalue()).decode("ascii")


def test_minify_keeps_comments_and_whitespace_values() -> None:
    out = lt.minify_xml("<a>\n\t<!-- note -->\n\t<b> </b>\n\t<c>x\n\ny</c>\n</a>")
    assert out == "<a><!-- note --><b> </b><c>x\n\ny</c></a>"


def test_decode_pretty_and_encode_round_trip() -> None:
    dec = lt.decode_layout(_stored(lt.minify_xml(DATASOURCE)))
    assert dec["zip_entry"] == "Xml" and dec["warnings"] == []
    xml = dec["xml"]
    assert "\r" not in xml and not xml.startswith("﻿")
    assert 'Format:"N0";' in xml and "&quot;" not in xml
    assert "<Separator> </Separator>" in xml

    enc = lt.encode_layout(xml)
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(enc["base64"]))) as zf:
        assert zf.namelist() == ["Xml"]
        assert zf.read("Xml").decode("utf-8") == lt.minify_xml(DATASOURCE)
    assert lt.decode_layout(enc["base64"])["xml"] == xml


def test_decode_accepts_hex_and_flags_wrong_entry() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("layout.xml", "<root/>")
    dec = lt.decode_layout("\\x" + buf.getvalue().hex())
    assert dec["zip_entry"] == "layout.xml" and dec["warnings"]
    with pytest.raises(ValueError):
        lt.decode_layout("not base64 !!")


def test_lint_reports_errors_and_warnings() -> None:
    layout = (
        "<root><panelParameters><Text><Vietnamese>Lọc</Vietnamese><English>Filter</English></Text>"
        "<!-- a --><!-- b --><Cols/><Cols/></panelParameters>"
        "<Report_0><Content><Execute><OpenVoucherCommand /><MissingEval /></Execute></Content></Report_0>"
        "<Note>x &quot;y&quot;</Note></root>"
    )
    res = lt.lint_layout(layout, datasource_xml=DATASOURCE)
    assert not res["ok"]
    assert any("<Cols> appears 2 times" in e for e in res["errors"])
    text = "\n".join(res["warnings"])
    assert "Japanese, Chinese, Korean" in text
    assert "two comments in a row" in text
    assert "&quot;" in text
    assert "MissingEval" in text and "<OpenVoucherCommand" not in text

    ds = lt.lint_layout(DATASOURCE)
    assert ds["ok"] and ds["summary"]["kind"] == "datasource"
    assert ds["summary"]["validators"] == [{"name": "NotNull", "class": "BravoValidator", "source": "DocDate"}]
    assert any("BOM" in w for w in ds["warnings"])

    broken = lt.lint_layout("<root><a></root>")
    assert not broken["ok"] and "not well-formed" in broken["errors"][0]


def _texts() -> dict[str, str]:
    return {"vi": "Báo cáo 'thử'", "en": "Demo", "fr": "Démo", "ja": "デモ", "zh": "演示", "ko": "데모"}


def test_registration_sql_command_and_layouts() -> None:
    layout1 = f"<root><panelParameters>{LANG_TEXT}</panelParameters></root>"
    res = lt.build_registration_sql(
        "REP05_Demo",
        "uspcaller",
        _texts(),
        module_id=4,
        user_id=7,
        layouts=[{"layoutname": "<DataSource>", "xml": DATASOURCE}, {"layoutname": "Layout1", "xml": layout1}],
    )
    files = res["files"]
    assert res["run_order"] == ["UP_COMMAND_REP05_Demo.sql", "UP_LAYOUT_REP05_Demo.sql"]
    up_cmd = files["UP_COMMAND_REP05_Demo.sql"]
    assert "SET LOCAL search_path = dbo, public;" in up_cmd
    assert "'Reporter', 'Reporter', 'Mode=UspCaller;', 'Show'" in up_cmd
    assert "'Báo cáo ''thử'''" in up_cmd and "INSERT INTO dbo.b00module1" in up_cmd
    assert "DELETE FROM dbo.b00module1" in files["REVERT_COMMAND_REP05_Demo.sql"]

    up_layout = files["UP_LAYOUT_REP05_Demo.sql"]
    assert "(3, '<DataSource>', decode(" in up_layout and "(0, 'Layout1', decode(" in up_layout
    assert "TRUE, 7, 7" in up_layout
    assert "layoutname IN ('<DataSource>', 'Layout1')" in files["REVERT_LAYOUT_REP05_Demo.sql"]
    assert [item["istemplate"] for item in res["layouts"]] == [3, 0]
    assert any("BOM" in w for w in res["warnings"])


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"command_key": "bad-key", "screen_type": "report"}, "command_key"),
        ({"command_key": "A", "screen_type": "explorer", "texts": _texts()}, "ctorargs"),
        ({"command_key": "A", "screen_type": "report", "texts": {"vi": "x"}}, "missing"),
        ({"command_key": "A", "register_command": False, "layouts": [{"layoutname": "Layout1", "xml": "<a/>"}]}, "user_id"),
        (
            {"command_key": "A", "register_command": False, "user_id": 1,
             "layouts": [{"layoutname": "Layout1", "xml": "<a><b/><b/></a>"}]},
            "failed lint",
        ),
    ],
)
def test_registration_sql_rejects_bad_input(kwargs: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        lt.build_registration_sql(**kwargs)


@pytest.fixture()
def layouts_dir(tmp_path: Path) -> Path:
    base = tmp_path / "layouts_xml"
    (base / "_metadata").mkdir(parents=True)
    (base / "datasources").mkdir()
    (base / "reports").mkdir()
    (base / "_metadata" / "b00command.json").write_text(
        json.dumps(
            [
                {"commandkey": "CHUYENSL", "dllname": "Reporter", "ctorargs": "Mode=UspCaller;", "text": "Kết chuyển"},
                {"commandkey": "REP09_BKCT", "dllname": "Reporter", "ctorargs": "", "text": "Bảng kê"},
            ]
        ),
        encoding="utf-8",
    )
    (base / "datasources" / "CHUYENSL.xml").write_text(
        "<root><Command>usp_sys_BalanceTransfer</Command></root>", encoding="utf-8"
    )
    (base / "datasources" / "REP09_BKCT.xml").write_text(
        "<root><Command>ufn_Kct_TransactionListing</Command><OpenVoucherCommand/></root>", encoding="utf-8"
    )
    (base / "reports" / "REP09_BKCT.xml").write_text("<root><panelReporter/></root>", encoding="utf-8")
    (base / "wizards").mkdir()
    (base / "wizards" / "CHUYENSL__Step1.xml").write_text("<root><WizardStep/></root>", encoding="utf-8")
    (base / "mobile").mkdir()
    (base / "mobile" / "EDIT_MobileAttendance__MainLayout_QR.xml").write_text(
        "<root><BravoQRScan/></root>", encoding="utf-8"
    )
    (base / "portal").mkdir()
    (base / "portal" / "EDIT_BizDocPO__Layout1.xml").write_text(
        "<root><BravoExpandingPanel/></root>", encoding="utf-8"
    )
    return base


def test_find_examples_by_query_kind_and_command(layouts_dir: Path) -> None:
    res = lt.find_examples(layouts_dir, query="<Command>")
    assert res["files_matched"] == 2 and res["by_kind"] == {"datasources": 2}

    res = lt.find_examples(layouts_dir, query="ufn_kct", kind="datasource")
    assert [e["form"] for e in res["examples"]] == ["REP09_BKCT"]
    assert res["examples"][0]["command"]["text"] == "Bảng kê"

    res = lt.find_examples(layouts_dir, command_filter="Mode=UspCaller")
    assert {e["form"] for e in res["examples"]} == {"CHUYENSL", "CHUYENSL__Step1"}

    res = lt.find_examples(layouts_dir, query="WizardStep", kind="wizard", command_filter="Mode=UspCaller")
    assert [e["form"] for e in res["examples"]] == ["CHUYENSL__Step1"]
    assert res["examples"][0]["command"]["text"] == "Kết chuyển"

    res = lt.find_examples(layouts_dir, query="BravoQRScan", kind="mobile")
    assert [e["form"] for e in res["examples"]] == ["EDIT_MobileAttendance__MainLayout_QR"]

    res = lt.find_examples(layouts_dir, query="BravoExpandingPanel", kind="portal")
    assert [e["form"] for e in res["examples"]] == ["EDIT_BizDocPO__Layout1"]

    res = lt.find_examples(layouts_dir, query=r"usp_\w+", regex=True)
    assert "usp_sys_BalanceTransfer" in res["examples"][0]["snippets"][0]

    with pytest.raises(ValueError):
        lt.find_examples(layouts_dir)


def test_layout_tools_registered_on_server(layouts_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KB_USAGE_LOG", "0")
    monkeypatch.setenv("LAYOUTS_XML_DIR", str(layouts_dir))

    async def _run() -> None:
        names = {t.name for t in await server.mcp.list_tools()}
        assert {"layout_decode", "layout_encode", "layout_lint", "gen_registration_sql", "find_layout_examples"} <= names

    asyncio.run(_run())
    assert json.loads(server.find_layout_examples(query="panelReporter"))["files_matched"] == 1
    assert "error" in json.loads(server.layout_decode("@@@"))
    assert json.loads(server.layout_lint("<root/>"))["ok"] is True
    assert "error" in json.loads(server.gen_registration_sql(command_key="A", screen_type="nope"))


@pytest.fixture()
def local_server(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KB_USAGE_LOG", "0")
    monkeypatch.setattr(server, "_shared_mode", False)


def _wrapped(b64: str) -> str:
    return "\n".join(b64[i : i + 76] for i in range(0, len(b64), 76))  # like PostgreSQL encode()


@pytest.mark.parametrize("escape", ["real", "repr", "json", "double"])
def test_decode_from_saved_query_result(tmp_path: Path, local_server: None, escape: str) -> None:
    values = [_stored(lt.minify_xml(DATASOURCE)), _stored("<root><b>rn\\n</b></root>")]
    rows = [{"id": i, "b64": _wrapped(v)} for i, v in enumerate(values)]
    text = {
        "real": "\n\n---\n".join(r["b64"] for r in rows),
        "repr": repr(rows),
        "json": json.dumps(rows),
        "double": json.dumps([{"type": "text", "text": repr(rows)}]),
    }[escape]
    saved = tmp_path / "result.txt"
    saved.write_text(text, encoding="utf-8")
    res = json.loads(server.layout_decode(path=str(saved), out_path=str(tmp_path / "A_Original.xml")))
    assert res["count"] == 2
    for i, value in enumerate(values, 1):
        written = tmp_path / f"A_Original_{i}.xml"
        assert written.read_bytes().decode("utf-8") == lt.decode_layout(value)["xml"]
        assert "xml" not in res["layouts"][i - 1]
        if escape != "real":
            assert f"id': {i - 1}" in res["layouts"][i - 1]["row"].replace('"', "'")


def test_payload_rows_name_their_layout() -> None:
    a, b = _stored("<root><a>1</a></root>"), _stored("<root><a>2</a></root>")
    listed = json.dumps(json.dumps({"rows": [["EDIT_A", 0, "Layout1", _wrapped(a)], ["EDIT_B", 3, "<DataSource>", _wrapped(a)]]}))
    found = lt.extract_payloads(listed)
    assert [v for v, _ in found] == [a, a]  # the same content in two rows is kept twice
    assert found[1][1] == '"EDIT_B", 3, "<DataSource>", "<this layout>"'
    pair = repr([{"name": "HRM", "now": a, "last": b}])
    assert [r for _, r in lt.extract_payloads(pair)] == [
        "'name': 'HRM', 'now': '<this layout>', 'last': '<other layout>'",
        "'name': 'HRM', 'now': '<other layout>', 'last': '<this layout>'",
    ]


def test_decode_many_layouts_keeps_the_reply_short(tmp_path: Path, local_server: None) -> None:
    saved = tmp_path / "r.txt"
    rows = [{"formname": f"EDIT_{i}", "b64": _wrapped(_stored(f"<root><a>{i}</a></root>"))} for i in range(30)]
    saved.write_text(repr(rows), encoding="utf-8")
    assert "out_path" in json.loads(server.layout_decode(path=str(saved)))["error"]
    res = json.loads(server.layout_decode(path=str(saved), out_path=str(tmp_path / "x.xml")))
    assert res["count"] == 30 and len(res["layouts"]) == 10
    index = json.loads(Path(res["index_file"]).read_text(encoding="utf-8"))
    assert len(index) == 30 and "EDIT_29" in index[29]["row"]
    assert "<a>29</a>" in Path(index[29]["file"]).read_text(encoding="utf-8")


def test_decode_hex_file_and_no_overwrite(tmp_path: Path, local_server: None) -> None:
    raw = base64.b64decode(_stored("<root><a>1</a></root>"))
    saved, out = tmp_path / "r.txt", tmp_path / "x.xml"
    saved.write_text(json.dumps([{"d": "\\x" + raw.hex()}]), encoding="utf-8")
    assert "file" in json.loads(server.layout_decode(path=str(saved), out_path=str(out)))
    out.write_text("edited", encoding="utf-8")
    assert "already exists" in json.loads(server.layout_decode(path=str(saved), out_path=str(out)))["error"]
    assert out.read_text(encoding="utf-8") == "edited"
    assert "file" in json.loads(server.layout_decode(path=str(saved), out_path=str(out), overwrite=True))


def test_lint_encode_and_registration_from_files(tmp_path: Path, local_server: None) -> None:
    ds = tmp_path / "ds.xml"
    ds.write_text(DATASOURCE, encoding="utf-8", newline="")
    assert json.loads(server.layout_lint(path=str(ds))) == lt.lint_layout(DATASOURCE)
    lay = tmp_path / "lay.xml"
    lay.write_text("<root><Execute>NoSuchCommand</Execute></root>", encoding="utf-8")
    got = json.loads(server.layout_lint(path=str(lay), datasource_path=str(ds)))
    assert got == lt.lint_layout(lay.read_text(encoding="utf-8"), DATASOURCE)

    enc = json.loads(server.layout_encode(path=str(ds), out_path=str(tmp_path / "ds.b64")))
    assert "base64" not in enc
    assert (tmp_path / "ds.b64").read_text(encoding="utf-8") == lt.encode_layout(DATASOURCE)["base64"]

    args = dict(command_key="REP_Demo", register_command=False, user_id=1)
    res = json.loads(
        server.gen_registration_sql(**args, layouts=[{"layoutname": "Layout1", "path": str(ds)}], out_dir=str(tmp_path))
    )
    assert res["files"] and all(Path(f).is_file() for f in res["files"])
    again = server.gen_registration_sql(**args, layouts=[{"layoutname": "Layout1", "path": str(ds)}], out_dir=str(tmp_path))
    assert "already exists" in json.loads(again)["error"]


def test_file_arguments_are_checked(tmp_path: Path, local_server: None) -> None:
    ok = tmp_path / "a.xml"
    ok.write_text("<root/>", encoding="utf-8")
    for bad in (
        server.layout_lint(),
        server.layout_lint("<root/>", path=str(ok)),
        server.layout_lint(path="a.xml"),
        server.layout_lint(path=str(tmp_path / "missing.xml")),
        server.layout_encode(path=str(ok), out_path=str(tmp_path / "x.ps1")),
        server.layout_encode(path=str(ok), out_path=str(tmp_path / "no" / "x.b64")),
    ):
        assert "error" in json.loads(bad)


def test_lan_server_never_touches_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KB_USAGE_LOG", "0")
    monkeypatch.setattr(server, "_shared_mode", True)
    f = tmp_path / "a.xml"
    f.write_text("<root/>", encoding="utf-8")
    p, stored = str(f), _stored("<root/>")
    calls = [
        server.layout_decode(path=p),
        server.layout_decode(stored, out_path=str(tmp_path / "o.xml")),
        server.layout_encode(path=p),
        server.layout_encode("<root/>", out_path=str(tmp_path / "o.b64")),
        server.layout_lint(path=p),
        server.layout_lint("<root/>", datasource_path=p),
        server.gen_registration_sql("REP_A", register_command=False, user_id=1, layouts=[{"layoutname": "Layout1", "path": p}]),
        server.gen_registration_sql(
            "REP_A", register_command=False, user_id=1, layouts=[{"layoutname": "Layout1", "xml": "<root/>"}], out_dir=str(tmp_path)
        ),
    ]
    assert all("your own machine" in json.loads(c)["error"] for c in calls)
    assert [x.name for x in tmp_path.iterdir()] == ["a.xml"]
    assert "xml" in json.loads(server.layout_decode(stored))
