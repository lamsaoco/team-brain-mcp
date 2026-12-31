"""Lightweight, zero-dependency usage analytics collector and HTML/SVG dashboard renderer."""

from __future__ import annotations

import html
import json
import math
import os
import re
from bisect import bisect_left
from collections import Counter
from collections.abc import Collection
from datetime import date, datetime, timedelta
from importlib import metadata
from pathlib import Path
from urllib.parse import quote

from . import look_art
from typing import Any, Callable

STALE_AFTER_DAYS = 90
OPEN_WITHIN = timedelta(minutes=10)  # a search counts as followed up when a document is opened this soon
SWITCHED_WITHIN = timedelta(minutes=3)  # another skill called by name this soon: the one picked was wrong
_OPEN_TOOLS = {"get_chunk", "read_document"}


def _read_log_entries(log_path: Path | None) -> list[dict[str, Any]]:
    if log_path is None:
        return []
    candidates = [log_path.with_name(f"{log_path.name}.1"), log_path]
    entries: list[dict[str, Any]] = []
    for path in candidates:
        if not path.is_file():
            continue
        try:
            with path.open("r", encoding="utf-8", errors="replace") as fh:
                for raw in fh:
                    line = raw.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(obj, dict) and obj.get("tool"):
                        entries.append(obj)
        except OSError:
            continue
    return entries


def _parse_ts(raw: Any) -> datetime | None:
    if not raw:
        return None
    text = str(raw).strip()
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _parse_date(raw: Any) -> date | None:
    if not raw:
        return None
    text = str(raw).strip()[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _verified_date(data_dir: Path, item: dict[str, Any]) -> date | None:
    """last_verified of a document; the search index does not keep it, so read the head of the file."""
    if item.get("last_verified"):
        return _parse_date(item["last_verified"])
    try:
        with (data_dir / str(item.get("doc_id"))).open("r", encoding="utf-8-sig", errors="replace") as fh:
            found = re.search(r"^last_verified:\s*['\"]?(\d{4}-\d{2}-\d{2})", fh.read(4000), re.MULTILINE)
    except OSError:
        return None
    return _parse_date(found.group(1)) if found else None


def _doc_resolver(catalog: list[dict[str, Any]]) -> Callable[[Any], str]:
    """Full doc_id for what the log holds: agents also open documents by file name, with or without .md."""
    by_stem: dict[str, set[str]] = {}
    for item in catalog:
        doc_id = str(item.get("doc_id"))
        by_stem.setdefault(Path(doc_id).stem, set()).add(doc_id)

    def resolve(raw: Any) -> str:
        text = str(raw or "").strip().split("#", 1)[0]
        if not text or text.startswith(("knowledge_base/", "skills/")):
            return text
        found = by_stem.get(text.rsplit("/", 1)[-1].removesuffix(".md"), set())
        return next(iter(found)) if len(found) == 1 else text

    return resolve


def _by_name(entry: dict[str, Any], names: list[str]) -> bool:
    """The agent asked for the skill by its name, so nothing had to be picked."""
    return bool(names) and names[0].lower() in str(entry.get("task") or "").lower()


def _latest_first(rows: list[tuple[datetime | None, str]], limit: int = 15) -> list[dict[str, str]]:
    """Distinct texts, the most recent first."""
    seen: dict[str, str] = {}
    for dt, text in reversed(rows):
        if text and text not in seen:
            seen[text] = dt.strftime("%d/%m") if dt else ""
    return [{"text": t, "day": d} for t, d in list(seen.items())[:limit]]


def collect_stats(
    data_dir: Path,
    log_path: Path | None,
    days: int = 30,
    catalog: list[dict[str, Any]] | None = None,
    pending_contrib: int = 0,
    layout_tools: bool = True,
    route: Callable[[str], str] | None = None,
    listings: Collection[str] = (),
) -> dict[str, Any]:
    """Aggregate usage_log.jsonl (+ rotated .1) against the active catalog.

    route: the skill a task is given today ("" = no clear one). Old picks are judged again with it, so that
    a fixed skill leaves the list of things to adjust. listings: lookup documents, not counted as unused.
    """
    raw_entries = _read_log_entries(log_path)
    parsed: list[tuple[datetime | None, dict[str, Any]]] = [(_parse_ts(e.get("ts")), e) for e in raw_entries]

    # Anchor window on the latest log timestamp if logs are ahead/behind system clock, else today.
    now = datetime.now()
    timestamps = [dt for dt, _ in parsed if dt is not None]
    anchor = max([now, *timestamps]) if timestamps else now

    cutoff = (anchor - timedelta(days=days)) if days > 0 else None
    filtered: list[tuple[datetime | None, dict[str, Any]]] = []
    for dt, entry in parsed:
        if cutoff is not None and dt is not None and dt < cutoff:
            continue
        filtered.append((dt, entry))

    # Same length of time just before, only when the log goes back that far.
    prev_calls = None
    if cutoff is not None and timestamps and min(timestamps) <= cutoff - timedelta(days=days):
        prev_calls = sum(1 for dt in timestamps if cutoff - timedelta(days=days) <= dt < cutoff)

    tool_counts: Counter[str] = Counter()
    day_counts: Counter[str] = Counter()
    hourly = [[0] * 24 for _ in range(7)]  # [Monday..Sunday][hour]
    doc_counts: Counter[str] = Counter()
    skill_counts: Counter[str] = Counter()
    zero_hit_counter: Counter[str] = Counter()
    search_total = 0
    zero_hit_count = 0
    shown_counts: Counter[str] = Counter()  # in the first 3 results of a search
    opened: set[str] = set()
    open_times = sorted(dt for dt, e in filtered if dt is not None and e.get("tool") in _OPEN_TOOLS)
    not_opened: list[tuple[datetime | None, str]] = []
    skill_asked = skill_clear = skill_named = 0
    vague_tasks: list[tuple[datetime | None, str]] = []
    skill_picks: list[dict[str, Any]] = []
    resolve = _doc_resolver(catalog or [])
    top_since = min((dt for dt, e in parsed if dt is not None and e.get("top")), default=None)

    def picked_names(entry: dict[str, Any]) -> list[str]:
        picked = entry.get("picked")
        return [str(n).strip() for n in (picked if isinstance(picked, list) else [picked or ""]) if str(n).strip()]

    named_calls = [
        (dt, names[0])
        for dt, e in filtered
        if dt is not None and e.get("tool") == "get_skill" and _by_name(e, names := picked_names(e))
    ]

    for dt, entry in filtered:
        tool = str(entry.get("tool") or "").strip()
        if not tool:
            continue
        tool_counts[tool] += 1
        if dt is not None:
            day_counts[dt.strftime("%Y-%m-%d")] += 1
            hourly[dt.weekday()][dt.hour] += 1

        if tool == "search_knowledge":
            search_total += 1
            hits = entry.get("hits")
            if isinstance(hits, int) and hits == 0:
                zero_hit_count += 1
                q = str(entry.get("query") or "").strip()
                if q:
                    zero_hit_counter[q] += 1
            if dt is not None and hits != 0:
                at = bisect_left(open_times, dt)
                if at == len(open_times) or open_times[at] - dt > OPEN_WITHIN:
                    not_opened.append((dt, str(entry.get("query") or "").strip()))
            top = entry.get("top")
            if isinstance(top, list):
                for item in top:
                    item_s = resolve(item)
                    if item_s.startswith("knowledge_base/"):
                        doc_counts[item_s] += 1
                        shown_counts[item_s] += 1

        for raw in (entry.get("doc_id"), entry.get("chunk_id")):
            doc_id = resolve(raw)
            if doc_id.startswith("knowledge_base/"):
                doc_counts[doc_id] += 1
                opened.add(doc_id)
            elif doc_id.startswith("skills/"):
                skill_counts[Path(doc_id).stem] += 1

        if tool == "get_skill":
            names = picked_names(entry)
            result = entry.get("result")  # missing in logs of older versions
            task = str(entry.get("task") or "").strip()
            by_name = _by_name(entry, names)
            instead = ""
            if result and by_name:
                skill_named += 1
            elif result:
                skill_asked += 1
                if result == "loaded" and names:
                    instead = next(
                        (n for at, n in named_calls if dt is not None and n != names[0] and timedelta(0) <= at - dt <= SWITCHED_WITHIN),
                        "",
                    )
                now_picked = route(task) if route and task else (names[0] if result == "loaded" and names else "")
                fixed = bool(instead) and now_picked == instead
                if result == "loaded" and names:
                    skill_clear += fixed or not instead
                elif now_picked:
                    skill_clear += 1
                else:
                    vague_tasks.append((dt, task))
                if now_picked or instead:
                    was = names[0] if result == "loaded" and names else ""
                    skill_picks.append(
                        {
                            "text": task,
                            "skill": now_picked or was,
                            "was": was if was != now_picked else "",
                            "instead": "" if fixed else instead,
                            "day": dt.strftime("%d/%m") if dt else "",
                        }
                    )
            if (result in (None, "loaded")) and not instead:
                skill_counts.update(names[:1])  # the rest were only candidates

    total_calls = sum(tool_counts.values())
    tools = [
        {"name": name, "count": cnt, "pct": round((cnt / total_calls) * 100, 1) if total_calls else 0.0}
        for name, cnt in tool_counts.most_common()
    ]

    # Build 14-day daily trend ending at anchor date.
    anchor_date = anchor.date()
    daily_series = []
    for offset in range(13, -1, -1):
        d = (anchor_date - timedelta(days=offset)).isoformat()
        daily_series.append({"date": d, "count": int(day_counts.get(d, 0))})

    cat_items = catalog or []
    kb_items = [item for item in cat_items if item.get("category") == "knowledge_base"]
    skill_items = [item for item in cat_items if item.get("category") == "skills"]
    title_by_doc = {str(item.get("doc_id")): str(item.get("title") or "") for item in kb_items}

    today = date.today()
    stale_docs: list[dict[str, Any]] = []
    undated = 0
    for item in kb_items:
        verified = _verified_date(data_dir, item)
        if verified is None:
            undated += 1
            continue
        age = (today - verified).days
        if age > STALE_AFTER_DAYS:
            stale_docs.append(
                {
                    "doc_id": str(item.get("doc_id")),
                    "title": str(item.get("title") or ""),
                    "last_verified": verified.isoformat(),
                    "age_days": age,
                }
            )
    stale_docs.sort(key=lambda x: x["age_days"], reverse=True)

    unused_docs = [
        {"doc_id": str(i.get("doc_id")), "title": str(i.get("title") or "")}
        for i in kb_items
        if str(i.get("doc_id")) not in doc_counts and str(i.get("doc_id")) not in listings
    ]
    folders: dict[str, list[int]] = {}
    for item in kb_items:
        parts = str(item.get("doc_id")).split("/")
        row = folders.setdefault(parts[1] if len(parts) > 2 else "(gốc)", [0, 0])
        row[0] += str(item.get("doc_id")) in doc_counts
        row[1] += 1
    skill_names = [Path(str(i.get("doc_id"))).stem for i in skill_items]
    known_tools = [n for label, names in _TOOL_GROUPS for n in names if layout_tools or label != _LAYOUT_GROUP]

    hit_rate_pct = round(((search_total - zero_hit_count) / search_total) * 100, 1) if search_total else 100.0

    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "data_dir": str(data_dir),
        "days": days,
        "total_calls": total_calls,
        "unique_days": len(day_counts),
        "search_total": search_total,
        "zero_hit_count": zero_hit_count,
        "hit_rate_pct": hit_rate_pct,
        "catalog_kb_count": len(kb_items),
        "listings_count": sum(1 for i in kb_items if str(i.get("doc_id")) in listings),
        "catalog_skills_count": len(skill_items),
        "prev_calls": prev_calls,
        "unread_docs_count": len(unused_docs),
        "unused_docs": unused_docs,
        "opened_docs_count": sum(1 for i in kb_items if str(i.get("doc_id")) in opened and str(i.get("doc_id")) not in listings),
        # Results of a search are in the log only from this day on; "" when that covers the whole period.
        "shown_since": top_since.strftime("%d/%m/%Y")
        if top_since and any(dt is not None and dt.date() < top_since.date() for dt, _ in filtered)
        else "",
        "folders": [
            {"name": n, "used": u, "total": t}
            for n, (u, t) in sorted(folders.items(), key=lambda kv: (kv[1][0] / kv[1][1], kv[0]))
        ],
        "unused_skills": [n for n in skill_names if n not in skill_counts],
        "unused_skill_titles": {
            n: str(i.get("title") or "") for n, i in zip(skill_names, skill_items) if n not in skill_counts
        },
        "unused_tools": [n for n in known_tools if n not in tool_counts and n not in _NOT_EXPECTED],
        "shown_not_opened": [
            {"doc_id": d, "title": title_by_doc.get(d, ""), "count": c}
            for d, c in shown_counts.most_common()
            if d not in opened
        ][:10],
        "not_opened_count": len(not_opened),
        "not_opened": _latest_first(not_opened),
        "skill_asked": skill_asked,
        "skill_clear": skill_clear,
        "skill_named": skill_named,
        "skill_switched": sum(1 for p in skill_picks if p["instead"]),
        "skill_picks": skill_picks[::-1][:15],
        "vague_tasks": _latest_first(vague_tasks),
        "undated_docs_count": undated,
        "stale_docs_count": len(stale_docs),
        "pending_contrib": int(pending_contrib),
        "daily_series": daily_series,
        "hourly": hourly,
        "tools": tools,
        "hot_docs": [
            {"doc_id": d, "title": title_by_doc.get(d, ""), "count": c}
            for d, c in doc_counts.most_common(12)
        ],
        "hot_skills": [{"name": s, "count": c} for s, c in skill_counts.most_common(10)],
        "zero_hit_queries": [{"query": q, "count": c} for q, c in zero_hit_counter.most_common(12)],
        "stale_docs": stale_docs[:15],
    }


# Looks of the page. "calm" is the default: neutral surfaces, one accent, colour kept for data and status.
# Each look has its own light and dark set of the same variables.
_SERIES_LIGHT = "--s0:#7d7891;--s1:#257de0;--s2:#f47230;--s3:#00b894;--s4:#f2a600;--s5:#ee7fac;--s6:#008a17;--s7:#6a4ce2;--s8:#ec4647;"
_SERIES_DARK = "--s0:#8d86a8;--s1:#338ced;--s2:#e76624;--s3:#00a888;--s4:#d28e05;--s5:#e24d8b;--s6:#0aac23;--s7:#9887ef;--s8:#eb6263;"


def _quiet(
    dark: bool, bg: str, card: str, text: str, muted: str, accent: str, second: str = "", third: str = "", extra: str = ""
) -> str:
    """A flat look with one to three accents; green and amber only mean good and needs attention.

    ``extra`` gives a look its character: --head (font of the titles), --glow-1..4 (tints of the page).
    """
    good, warn = ("#34c78a", "#f0a63a") if dark else ("#0b7a53", "#a85507")
    accents = {"violet": accent, "blue": second or accent, "pink": third or accent}
    ends = {"violet": accents["blue"], "blue": accents["pink"], "pink": accent}
    hues = "".join(f"--{hue}-1:{colour};--{hue}-2:{ends[hue]};" for hue, colour in accents.items())
    ink = "255,255,255" if dark else "20,20,30"
    return (
        f"color-scheme:{'dark' if dark else 'light'};--bg:{bg};--card:{card};--surface:{card};--text:{text};--muted:{muted};"
        f"--title:{text};--icon:{bg if dark else '#fff'};--rim:{'rgba(255,255,255,.16)' if dark else '#fff'};--bar:{bg}e6;--tab:{'rgba(255,255,255,.17)' if dark else card};--line:rgba({ink},{.11 if dark else .17});--seg-bg:rgba({ink},{.07 if dark else .10});--shadow:0 1px 3px rgba(0,0,0,.12);{hues}"
        f"--green-1:{good};--green-2:{good};--amber-1:{warn};--amber-2:{warn};" + (_SERIES_DARK if dark else _SERIES_LIGHT) + extra
    )


# Fonts that come with Windows and have Vietnamese letters: nothing is downloaded.
_BOOK = '--head:"Palatino Linotype",Palatino,Georgia,serif;'
_CLASSIC = "--head:Cambria,Georgia,serif;"
_MONO = '--head:"Cascadia Code",Consolas,ui-monospace,monospace;'

_BOLD = '--head:"Segoe UI Black","Arial Black",sans-serif;'
_SPORT = "--head:Bahnschrift,\"Segoe UI\",sans-serif;"


def _glow(*colours: str) -> str:
    return "".join(f"--glow-{n}:{colour};" for n, colour in enumerate(colours, 1))


# Colours of quiet, forest, art and sweet start from the MIT palettes Nord, Everforest, Rosé Pine and Catppuccin,
# with stronger text and darker light pages.
_LOOKS = {
    "calm": (
        "Tối giản",
        _quiet(False, "#e3e5ea", "#f8f9fb", "#17181c", "#4a4d59", "#4338ca"),
        _quiet(True, "#0f0f11", "#19191c", "#f4f4f5", "#a6a6b0", "#8f90fa"),
    ),
    "ocean": (
        "Biển xanh",
        _quiet(False, "#d3e4e9", "#f4fafb", "#0a2730", "#38545d", "#0b6580", "#1d5fa8", "#0a7468"),
        _quiet(True, "#06171d", "#0d242c", "#e8f6f9", "#9dbbc3", "#2bb9d1", "#6aa8f5", "#3ed3b4"),
    ),
    "quiet": (
        "Trầm lặng",
        _quiet(False, "#d8dee9", "#eff2f7", "#2e3440", "#4c566a", "#446a96", "#5b5f95", "#3a7186"),
        _quiet(True, "#242933", "#2e3440", "#eceff4", "#b4bdcc", "#88c0d0", "#a9a5dc", "#81a1c1"),
    ),
    "forest": (
        "Thiên nhiên",
        _quiet(False, "#dce3d0", "#f6f8ee", "#26332a", "#485646", "#4a6b1f", "#2d6f63", "#8a5a1c"),
        _quiet(True, "#1e2620", "#2a342d", "#e9e6d3", "#b3b9a3", "#a7c080", "#83c092", "#dbbc7f"),
    ),
    "cozy": (
        "Ấm áp",
        _quiet(False, "#e8dccd", "#fbf5ec", "#38261b", "#66503f", "#a2431f", "#7d5a1a", "#9b3a4a"),
        _quiet(True, "#1f1712", "#2c211a", "#f6ebdf", "#c9b5a2", "#e8956b", "#dcb46a", "#e08a8a"),
    ),
    "art": (
        "Nghệ thuật",
        _quiet(
            False, "#ece2d8", "#fffaf3", "#3b3556", "#5f5a78", "#73538f", "#286983", "#a94a64",
            _BOOK + _glow("rgba(144,122,169,.34)", "rgba(234,157,52,.26)", "rgba(86,148,159,.30)", "rgba(215,130,126,.34)"),
        ),
        _quiet(
            True, "#191724", "#1f1d2e", "#e0def4", "#aaa6c3", "#c4a7e7", "#9ccfd8", "#eb8fa9",
            _BOOK + _glow("rgba(196,167,231,.20)", "rgba(246,193,119,.12)", "rgba(49,116,143,.30)", "rgba(235,111,146,.16)"),
        ),
    ),
    "elegant": (
        "Thanh lịch",
        _quiet(False, "#dfdcd3", "#faf8f2", "#1b2438", "#4c5263", "#7a5a12", "#24406e", "#24406e", _CLASSIC),
        _quiet(True, "#0c1220", "#151d2f", "#f3eee0", "#b1b5c2", "#d6b25e", "#8fb0e6", "#8fb0e6", _CLASSIC),
    ),
    "tech": (
        "Công nghệ",
        _quiet(False, "#d5dcda", "#f1f5f3", "#0e1f1a", "#3f524c", "#0a6b4b", "#0b6076", "#5a4bb0", _MONO),
        _quiet(True, "#050a08", "#0c1512", "#d9fbe9", "#8fb3a3", "#2ee59d", "#38d0f0", "#a99bff", _MONO),
    ),
    "sweet": (
        "Ngọt ngào",
        _quiet(
            False, "#f0d6e0", "#fff5f8", "#41233a", "#6b4a60", "#ad2c6c", "#7a3fc0", "#b3363f",
            _glow("rgba(245,169,205,.55)", "rgba(203,166,247,.45)", "rgba(250,200,170,.45)", "rgba(245,169,205,.40)"),
        ),
        _quiet(
            True, "#1e1520", "#2b1f2f", "#f9e8f2", "#cdb2c6", "#f5a9d0", "#cba6f7", "#f38ba8",
            _glow("rgba(245,169,208,.18)", "rgba(203,166,247,.18)", "rgba(243,139,168,.12)", "rgba(203,166,247,.12)"),
        ),
    ),
    "energy": (
        "Năng động",
        _quiet(
            False, "#e4e2de", "#fbfaf8", "#1a1614", "#514a45", "#c2370a", "#1d4ed8", "#be185d",
            "--violet-2:#be185d;--blue-2:#0369a1;--pink-2:#c2370a;"
            + _glow("rgba(251,146,60,.50)", "rgba(244,63,94,.28)", "rgba(59,130,246,.28)", "rgba(250,204,21,.34)"),
        ),
        _quiet(
            True, "#100d0c", "#1c1816", "#fff7f0", "#c4b6ac", "#ff8a4c", "#60a5fa", "#fb7199",
            "--violet-2:#fb7199;--blue-2:#22d3ee;--pink-2:#ff8a4c;"
            + _glow("rgba(234,88,12,.42)", "rgba(225,29,72,.30)", "rgba(37,99,235,.28)", "rgba(202,138,4,.22)"),
        ),
    ),
    # Named after the series they pay tribute to; the fan art is drawn in look_art, nothing is copied.
    "manga": (
        "Manga",
        _quiet(False, "#e4e4e2", "#ffffff", "#111111", "#474747", "#c1121f", "#33415c", "#b5400b", _BOLD),
        _quiet(True, "#121212", "#1d1d1d", "#f5f5f5", "#bcbcbc", "#ff5a67", "#9fb4dc", "#ffa05c", _BOLD),
    ),
    "ninja": (
        "Naruto",
        _quiet(False, "#ecdcc0", "#fff8e8", "#22263a", "#50506a", "#b8450a", "#24407c", "#3f6b22", _CLASSIC),
        _quiet(True, "#12172a", "#1b2238", "#fdf0dc", "#b9bccf", "#ff9238", "#7fa8f5", "#93c866", _CLASSIC),
    ),
    "pirate": (
        "One Piece",
        _quiet(False, "#c9dfe6", "#f8ecd0", "#33200f", "#5f4a32", "#ad1f28", "#17597f", "#8a5a10", _CLASSIC),
        _quiet(True, "#0b2130", "#2a2118", "#f7e8c8", "#cbb893", "#f2685f", "#6cbbe6", "#edbb4d", _CLASSIC),
    ),
    "ghoul": (
        "Tokyo Ghoul",
        _quiet(False, "#d9d7da", "#f4f2f3", "#1b1418", "#524850", "#a30f27", "#5a4460", "#74304a", _BOOK),
        _quiet(
            True, "#0b080a", "#161114", "#f3e9ec", "#b9a6ad", "#ff4d63", "#c79ad0", "#e87a98",
            _BOOK + _glow("rgba(150,10,35,.38)", "transparent", "rgba(110,8,28,.42)", "rgba(60,10,40,.40)"),
        ),
    ),
    "dragon": (
        "Dragon Ball",
        _quiet(
            False, "#cfe0f2", "#fffaf0", "#1a2340", "#48506c", "#b84a00", "#1a4fb0", "#8f5f00",
            _BOLD + _glow("rgba(255,196,60,.55)", "rgba(255,140,40,.35)", "rgba(80,150,255,.35)", "rgba(255,210,90,.40)"),
        ),
        _quiet(
            True, "#0b1230", "#141d42", "#fff5e0", "#b6bddb", "#ff9a2e", "#6aa9ff", "#ffcf4a",
            _BOLD + _glow("rgba(255,150,20,.34)", "rgba(40,110,255,.32)", "rgba(255,190,40,.22)", "rgba(40,90,230,.34)"),
        ),
    ),
    "football": (
        "Bóng đá",
        _quiet(False, "#c5dfc3", "#fbfdf9", "#12261a", "#40543f", "#14693a", "#1c4aa6", "#ad1a2e", _SPORT),
        _quiet(True, "#0a2415", "#11301f", "#f1faf0", "#abc7ae", "#57d684", "#82b1ff", "#ff8290", _SPORT),
    ),
    "vivid": (
        "Rực rỡ",
        "color-scheme: light; --bar: rgba(233,225,253,.78); --tab: linear-gradient(120deg, #7c3aed, #c026d3); --tab-text: #fff; --bg: #ddd3fa; --title: #6d28d9; --icon: #ffffff; --surface: #ffffff;"
        " --s0: #7d7891; --s1: #257de0; --s2: #f47230; --s3: #00b894; --s4: #f2a600; --s5: #ee7fac; --s6: #008a17; --s7: #6a4ce2; --s8: #ec4647;"
        " --glow-1: rgba(167,139,250,.75); --glow-2: rgba(249,168,212,.85); --glow-3: rgba(103,232,249,.70); --glow-4: rgba(253,186,116,.55);"
        " --card: rgba(250,247,255,.80); --text: #1e1638; --muted: #453d60;"
        " --line: rgba(76,29,149,.20); --shadow: 0 14px 36px -18px rgba(76,29,149,.35);"
        " --violet-1: #7c3aed; --violet-2: #db2777; --blue-1: #2563eb; --blue-2: #0891b2;"
        " --pink-1: #db2777; --pink-2: #ea580c; --green-1: #059669; --green-2: #4d9a0b;"
        " --amber-1: #c2620a; --amber-2: #e11d48; --seg-bg: rgba(76,29,149,.08);",
        "color-scheme: dark; --bar: rgba(26,14,62,.78); --tab: linear-gradient(120deg, #7c3aed, #c026d3); --tab-text: #fff; --bg: #140a33; --title: #e9e1ff; --icon: #1a0f3d; --surface: #1c1245;"
        " --s0: #8d86a8; --s1: #338ced; --s2: #e76624; --s3: #00a888; --s4: #d28e05; --s5: #e24d8b; --s6: #0aac23; --s7: #9887ef; --s8: #eb6263;"
        " --glow-1: rgba(124,58,237,.75); --glow-2: rgba(219,39,119,.60); --glow-3: rgba(8,145,178,.60); --glow-4: rgba(79,70,229,.65);"
        " --card: rgba(20,12,48,.70); --text: #f8f6ff; --muted: #cfc8ea;"
        " --line: rgba(196,181,253,.16); --shadow: 0 14px 40px -16px rgba(0,0,0,.75);"
        " --violet-1: #a78bfa; --violet-2: #f472b6; --blue-1: #60a5fa; --blue-2: #22d3ee;"
        " --pink-1: #f472b6; --pink-2: #fb923c; --green-1: #34d399; --green-2: #a3e635;"
        " --amber-1: #fbbf24; --amber-2: #fb7185; --seg-bg: rgba(196,181,253,.12);",
    ),
}


# Drawing behind the page and on the number cards, used as a mask: the look gives the colour.
# (drawing, width and height of its box, how it is laid out, strength on the page)
_HEART = "M20 34C6 24 4 12 12 9c4-1 7 2 8 5 1-3 4-6 8-5 8 3 6 15-8 25z"
_PINE = "l-34 70h16l-30 60h18l-34 66h128l-34-66h18l-30-60h16z"
_WIDE = "0 100% / cover no-repeat"
_FULL = "center / cover no-repeat"


def _orb(cx: int, cy: int, radius: int, stars: int) -> str:
    """A ball with star-shaped holes."""
    disc = f"M{cx - radius} {cy}a{radius} {radius} 0 1 0 {radius * 2} 0a{radius} {radius} 0 1 0 {-radius * 2} 0z"
    spots = [(0.0, 0.0)] if stars == 1 else [(math.sin(i / stars * math.tau) * 0.45, -math.cos(i / stars * math.tau) * 0.45) for i in range(stars)]
    return disc + "".join(look_art.star(cx + x * radius, cy + y * radius, radius * 0.27) for x, y in spots)


_SHIP = "h190q-6 44-36 62H36Q6 374 0 330zm88-4V100h8v226zm12-196q74 34 66 104h-66zm-16 14q-70 34-62 90h62zm4-44h40l-12 11 12 11h-40z"
_ROOF = "v-86h-34l34-34v-34h-22l62-46 62 46h-22v34l34 34h-34v86z"
_SCENES = {
    "quiet": (
        '<path opacity=".4" d="M0 210L130 90l110 100L420 40l190 170L790 80l170 150 180-130 300 170v230H0z"/>'
        '<path opacity=".6" d="M0 290l170-110 150 100 210-130 230 150 200-120 220 130 260-100v290H0z"/>'
        '<path d="M0 370l220-80 260 70 260-90 300 90 400-70v210H0z"/>',
        (1440, 500), _WIDE, 26,
    ),
    "ocean": (
        '<path opacity=".4" d="M0 150c120-70 240-70 360 0s240 70 360 0 240-70 360 0 240 70 360 0v350H0z"/>'
        '<path opacity=".6" d="M0 260c100 60 260 60 380 0s230-60 350 0 250 60 370 0 220-60 340 0v240H0z"/>'
        '<path d="M0 370c120-50 240-50 360 0s240 50 360 0 240-50 360 0 240 50 360 0v130H0z"/>',
        (1440, 500), _WIDE, 28,
    ),
    "forest": (
        '<path opacity=".45" d="M0 330C300 230 500 300 760 260s460-40 680 30v210H0z'
        + "".join(f"M{x} {y}{_PINE}" for x, y in ((150, 90), (330, 110), (610, 80), (880, 100), (1180, 90), (1360, 120)))
        + '"/><path d="M0 430c260-60 520-20 760-30s460-30 680 10v90H0z'
        + "".join(f"M{x} {y}{_PINE}" for x, y in ((60, 210), (240, 240), (480, 220), (740, 230), (1040, 210), (1280, 230)))
        + '"/>',
        (1440, 500), _WIDE, 28,
    ),
    "cozy": (
        '<circle opacity=".3" cx="150" cy="250" r="210"/><circle opacity=".5" cx="150" cy="250" r="140"/><circle cx="150" cy="250" r="80"/>'
        '<path opacity=".6" d="M0 350c240-110 460-60 700-20s480-60 740 0v170H0z"/><path d="M0 430c300-70 560 10 800-20s440-30 640 10v80H0z"/>',
        (1440, 500), _WIDE, 26,
    ),
    "art": (
        '<path d="M40 420c-60-120 40-150 30-240S190 60 200 170s-60 110 0 190-100 170-160 60z"/>'
        '<path opacity=".6" d="M330 90c60-70 150-10 120 60s70 90 20 150-150 10-140-60-60-90 0-150zM1130 330c90-90 190-40 180 50s-110 130-190 70-50-60 10-120z"/>'
        '<path fill="none" stroke="#000" stroke-width="22" stroke-linecap="round" d="M560 420c40-120 90 40 140-70s90 60 140-60 80 40 120-50M900 120c50-60 100 30 160-20s90 30 150-40"/>'
        '<circle opacity=".7" cx="760" cy="130" r="58"/>',
        (1440, 500), _WIDE, 30,
    ),
    "elegant": (
        '<g fill="none" stroke="#000" stroke-width="1.4">'
        + "".join(f'<circle cx="{x}" cy="{y}" r="{r}"/>' for x, y in ((40, 80), (0, 40), (80, 40)) for r in (12, 21, 30, 39))
        + "</g>",
        (80, 80), "0 0 / 80px", 16,
    ),
    "tech": (
        '<path fill="none" stroke="#000" d="M0 .5h120M.5 0v120M0 40.5h120M0 80.5h120M40.5 0v120M80.5 0v120" opacity=".5"/>'
        '<path fill="none" stroke="#000" stroke-width="2" d="M20 0v26l18 18h30l16 16v60"/><circle cx="20" cy="26" r="4"/><circle cx="84" cy="60" r="4"/>',
        (120, 120), "0 0 / 120px", 18,
    ),
    "sweet": (
        f'<path d="{_HEART}"/><path opacity=".6" transform="translate(74 62) rotate(-16) scale(.8)" d="{_HEART}"/>'
        '<circle cx="92" cy="24" r="6"/><circle opacity=".6" cx="24" cy="88" r="9"/><circle opacity=".5" cx="62" cy="52" r="4"/>',
        (120, 120), "0 0 / 120px", 20,
    ),
    "energy": (
        '<path d="M40 0h26L0 66V40zM160 40v26l-94 94H40z"/><path opacity=".5" d="M100 0h10L0 110v-10zM160 100v10l-50 50h-10z"/>',
        (160, 160), "0 0 / 160px", 14,
    ),
    "manga": (
        '<path d="'
        + "".join(
            f"M{look_art.polar(720, 450, 470 + k * 37 % 11 * 24, k / 64)}L{look_art.polar(720, 450, 1100, k / 64 - 0.0032)}L{look_art.polar(720, 450, 1100, k / 64 + 0.0032)}z"
            for k in range(64)
        )
        + '"/>',
        (1440, 900), _FULL, 20,
    ),
    "ninja": (
        f'<path fill="none" stroke="#000" stroke-width="15" stroke-linecap="round" opacity=".7" d="{look_art.spiral(115, 170, 4, 24)}"/>'
        f'<path opacity=".8" fill-rule="evenodd" d="{look_art.star(330, 90, 54, 4, .3)}{look_art.star(330, 90, 10, 12, 1)}{look_art.star(1240, 120, 70, 4, .3)}{look_art.star(1240, 120, 13, 12, 1)}{look_art.star(800, 60, 40, 4, .3)}"/>'
        '<path opacity=".6" d="M0 420c260-70 480-40 720-60s480-40 720 20v120H0z"/><path d="'
        + "".join(f"M{x} 500{_ROOF}" for x in (30, 250, 520, 860, 1090, 1310))
        + '"/>',
        (1440, 500), _WIDE, 26,
    ),
    "pirate": (
        '<circle opacity=".35" cx="1150" cy="190" r="110"/>'
        f'<path d="M20 330{_SHIP}M1060 330{_SHIP}"/>'
        '<path fill="none" stroke="#000" stroke-width="6" stroke-linecap="round" d="M300 90q22-24 40 0 18-24 40 0M430 150q16-18 30 0 14-18 30 0"/>'
        '<path opacity=".6" d="M0 370c100-40 200-40 300 0s200 40 300 0 200-40 300 0 200 40 300 0 160-40 240-10v140H0z"/>'
        '<path d="M0 430c90-34 180-34 270 0s180 34 270 0 180-34 270 0 180 34 270 0 180-34 360 0v70H0z"/>',
        (1440, 500), _WIDE, 28,
    ),
    "ghoul": (
        '<path d="M0 500C70 400-30 300 50 210c40-46 80-50 110-140 10 110-60 150-60 220s90 110 40 210z"/>'
        '<path opacity=".7" d="M120 500c80-90 20-170 90-240 40-40 70-40 110-110-6 100-70 130-76 190s60 90 16 160zM1440 500c-90-90 10-190-70-290-40-50-90-60-130-160-6 120 70 170 66 250s-90 110-46 200z"/>'
        '<path opacity=".5" d="M1230 500c-80-80-10-150-80-220-40-40-80-40-120-100 4 90 70 120 70 180s-60 80-20 140z"/>'
        '<path fill="none" stroke="#000" stroke-width="4" d="M420 0l40 90-30 50 60 80-20 70 50 60M460 90l70 20M490 220l80-10 40 50M860 0l-30 70 50 60-20 90 60 50M880 130l80-20 30 40"/>',
        (1440, 500), _WIDE, 30,
    ),
    "dragon": (
        '<path fill-rule="evenodd" d="'
        + _orb(105, 130, 78, 4) + _orb(330, 70, 40, 1) + _orb(560, 150, 48, 2) + _orb(820, 60, 44, 3) + _orb(1080, 140, 54, 5) + _orb(1330, 90, 70, 7)
        + '"/><path opacity=".7" d="M250 170l-50 90h34l-26 80 80-110h-36l34-60zM1230 200l-44 80h30l-22 70 70-96h-32l30-54z"/>'
        '<path opacity=".8" d="M0 500v-80a60 60 0 0 1 90-50 80 80 0 0 1 150 10 60 60 0 0 1 110 30 90 90 0 0 1 170-20 70 70 0 0 1 120 20 80 80 0 0 1 150-10 70 70 0 0 1 130 10 90 90 0 0 1 170-10 60 60 0 0 1 110 10 80 80 0 0 1 150-10 60 60 0 0 1 90 40v60z"/>',
        (1440, 500), _WIDE, 28,
    ),
    "football": (
        '<path opacity=".4" d="' + "".join(f"M{x} 0h120v900H{x}z" for x in range(0, 1440, 240)) + '"/>'
        '<g fill="none" stroke="#000" stroke-width="7"><path d="M30 30h1380v840H30zM720 30v840M30 230h190v440H30M1410 230h-190v440h190M30 340h80v220H30M1410 340h-80v220h80M220 370a100 100 0 0 1 0 160M1220 370a100 100 0 0 0 0 160"/>'
        '<circle cx="720" cy="450" r="130"/></g><circle cx="720" cy="450" r="10"/>',
        (1440, 900), _FULL, 24,
    ),
    "vivid": ('<circle fill="none" stroke="#000" stroke-width="26" cx="250" cy="90" r="120"/>', (300, 100), "right / cover no-repeat", 0),
}

# Gradients of the four number cards, as four pairs. White text needs 4.5:1 on all of them.
_CARDS = {
    "quiet": "#3b5276 #46678e #35627a #3b6b80 #4c566a #5b6784 #4a4f7c #5c6096",
    "ocean": "#0b5a7d #0b6f8a #0a656e #0a746e #1d4f91 #1f66a8 #125e6b #146b62",
    "forest": "#3f6212 #48720f #166534 #1c7040 #704410 #875617 #115e59 #166b62",
    "cozy": "#8f3010 #ab4218 #714310 #85560e #872a3b #a03a48 #6b4226 #7d5036",
    "art": "#6d3f8f #983a70 #1f6175 #33659a #9c3a49 #a6481c #5b4a9c #813c88",
    "elegant": "#1b2a4a #2c4373 #57410f #6f5519 #273043 #3e4a63 #3a2547 #5a3a63",
    "tech": "#04100b #0a2219 #04100b #0a2219 #04100b #0a2219 #04100b #0a2219",
    "sweet": "#a02e69 #ad397e #6d3caf #8448b8 #a0364a #ae4344 #465bb0 #6256b6",
    "energy": "#b03208 #be185d #1d4ed8 #0369a1 #be123c #a21caf #6d28d9 #1d4ed8",
    "manga": "#141414 #303030 #141414 #303030 #141414 #303030 #141414 #303030",
    "ninja": "#a83a08 #a8480a #1e3a6e #2a4c8a #8a1f1f #a02c2c #2f5d2a #37652f",
    "pirate": "#a31621 #ab2a2a #14507a #1b5f8a #704410 #7f5216 #54290f #734020",
    "ghoul": "#3a0610 #7a0e1e #1c1a20 #3a3440 #5c0a18 #8e1226 #241a22 #55202e",
    "dragon": "#a33a00 #a84400 #1746a2 #1f58b6 #795000 #7f5709 #a3162a #a92a2a",
    "football": "#0f5f34 #146839 #1a3f95 #2350ad #a3122a #ab203a #5a2a82 #6a3a92",
    "vivid": "#6d28d9 #b521c8 #047857 #0f727e #1d4ed8 #0c6d87 #be185d #b83c0c",
}


def _style_vars(look: str) -> str:
    """Variables of a look that are the same in light and dark: its scene, number cards and selected button."""
    if look not in _SCENES:
        return ""
    drawing, (width, height), fit, strength = _SCENES[look]

    def url(box: str, content: str) -> str:
        return f'url("data:image/svg+xml,{quote(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}">{content}</svg>')}")'

    cards = _CARDS[look].split()
    hue = "blue" if look == "pirate" else "violet"  # the sea
    return (
        f"--scene:{url(f'0 0 {width} {height}', drawing)};--scene-fit:{fit};"
        f"--scene-ink:color-mix(in srgb, var(--{hue}-1) {strength}%, transparent);"
        + ("" if fit == _WIDE else "--scene-h:100vh;")
        + "".join(f"--k{n}:{colour};" for n, colour in enumerate(cards, 1))
        + (f"--art:{url(look_art.BOX, look_art.ART[look])};--poster:{url(look_art.POSTER_BOX, look_art.POSTERS[look])};" if look in look_art.ART else "")
        + f"--tab:linear-gradient(120deg,{cards[0]},{cards[1]});--tab-text:#fff;"
    )


def _theme_css() -> str:
    rules = []
    for look, (_, light, dark) in _LOOKS.items():
        root = f':root[data-style="{look}"]'
        rules += [
            f"  {root} {{ {light} }}",
            f'  @media (prefers-color-scheme: dark) {{ {root}:not([data-theme="light"]) {{ {dark} }} }}',
            f'  {root}[data-theme="dark"] {{ {dark} }}',
            f"  {root}:root {{ {_style_vars(look)} }}",  # last word over the light and dark sets
        ]
    drawn = ", ".join(f'[data-style="{look}"]' for look in look_art.ART)
    rules += [
        # the emblem stands for the logo, the poster fills the room under the side menu
        f"  :is({drawn}) .brand .tile {{ width: 48px; height: 48px; border-radius: 0; background: var(--art) center / contain no-repeat; box-shadow: none; }}",
        f"  :is({drawn}) .brand .tile .ico {{ display: none; }}",
        f'  @media (min-width: 961px) and (min-height: 610px) {{ :is({drawn}) nav::after {{ content: ""; aspect-ratio: 2 / 3; margin-top: 10px; background: var(--poster) center / contain no-repeat; }} }}',
    ]
    return "\n".join(rules)


# The list of the look picker, by the kind of person each group suits.
_LOOK_GROUPS = (
    ("Nhẹ nhàng", ("calm", "quiet", "ocean", "forest", "cozy")),
    ("Cá tính", ("art", "elegant", "tech", "sweet")),
    ("Sôi nổi", ("energy", "vivid")),
    ("Anime, manga", ("manga", "ninja", "pirate", "ghoul", "dragon")),
    ("Thể thao", ("football",)),
)

_ICONS = {
    "brain": "M12 5a3 3 0 0 0-5.5 1A3.5 3.5 0 0 0 4 11a3.5 3.5 0 0 0 1.5 5.5A3.2 3.2 0 0 0 12 18zM12 5a3 3 0 0 1 5.5 1A3.5 3.5 0 0 1 20 11"
    "a3.5 3.5 0 0 1-1.5 5.5A3.2 3.2 0 0 1 12 18zM8 10.5c1 0 2 .5 2 1.8M16 10.5c-1 0-2 .5-2 1.8",
    "pulse": "M3 12h4l3-8 4 16 3-8h4",
    "book": "M4 19V5a2 2 0 0 1 2-2h14v14H6a2 2 0 0 0 0 4h14M8 8h8",
    "alert": "M12 4l9 16H3zM12 10v4M12 17v.2",
    "trend": "M3 17l6-6 4 4 8-8M15 7h6v6",
    "pie": "M11 4a8.5 8.5 0 1 0 9 9h-9zM15 3.5A8.5 8.5 0 0 1 20.5 9H15z",
    "clock": "M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18zM12 7v5l3 2",
    "doc": "M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6",
    "bolt": "M13 3L5 14h6l-1 7 8-11h-6z",
    "miss": "M10 3a7 7 0 1 0 0 14a7 7 0 0 0 0-14zM15 15l6 6M8 8l4 4M12 8l-4 4",
    "calendar": "M4 6h16v14H4zM4 10h16M8 3v4M16 3v4",
    "gauge": "M4 4h7v9H4zM13 4h7v5h-7zM13 11h7v9h-7zM4 15h7v5H4z",
    "plug": "M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4",
    "target": "M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18zM12 8a4 4 0 1 0 0 8a4 4 0 0 0 0-8z",
    "download": "M12 4v11M7 10l5 5 5-5M5 20h14",
    "auto": "M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18zM12 3v18M12 8h6.5M12 12h9M12 16h6.5",
    "sun": "M12 8a4 4 0 1 0 0 8a4 4 0 0 0 0-8zM12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.4 1.4M17.6 17.6L19 19M5 19l1.4-1.4M17.6 6.4L19 5",
    "moon": "M20 14A8 8 0 1 1 10 4a6.5 6.5 0 0 0 10 10z",
    "check": "M4 13l5 5L20 7",
    "layers": "M12 3l9 5-9 5-9-5zM3 13l9 5 9-5",
    "hidden": "M3 3l18 18M10 6.2A9 9 0 0 1 21 12a12 12 0 0 1-2.5 3.2M6 8a12 12 0 0 0-3 4c2 4 5 6 9 6 1.3 0 2.5-.3 3.6-.8",
    "ask": "M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18zM9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .8-1 1.7M12 17v.2",
    "sleep": "M4 7h8l-8 10h8M15 4h5l-5 6h5",
}
_LAYOUT_GROUP = "Công cụ layout"
# Share of calls: a fixed colour slot per group, so changing the period never repaints a tool.
_TOOL_GROUPS = (
    ("search_knowledge", ("search_knowledge", "search_code_examples")),
    ("get_chunk", ("get_chunk",)),
    ("get_skill", ("get_skill",)),
    ("read_document", ("read_document",)),
    ("list_catalog", ("list_catalog",)),
    (_LAYOUT_GROUP, ("layout_decode", "layout_encode", "layout_lint", "gen_registration_sql", "find_layout_examples")),
    ("Đề xuất", ("propose_knowledge", "my_knowledge_requests", "review_knowledge")),
)
# Retired names still found in old logs, and the tool only the keeper has.
_NOT_EXPECTED = {"search_code_examples", "find_layout_examples", "review_knowledge"}
# Called only when the occasion comes up: listed when unused, but nothing to adjust.
_OCCASIONAL = {"gen_registration_sql", "propose_knowledge", "my_knowledge_requests"}
_TOOL_PURPOSE = {
    "search_knowledge": "tìm trong kho",
    "get_chunk": "đọc một mục",
    "get_skill": "chọn quy trình cho việc cần làm",
    "read_document": "đọc cả tài liệu",
    "list_catalog": "xem danh mục kho",
    "layout_decode": "mở layout ra XML",
    "layout_encode": "đóng gói XML thành layout",
    "layout_lint": "kiểm lỗi layout",
    "gen_registration_sql": "sinh script đăng ký chức năng",
    "propose_knowledge": "gửi đề xuất bổ sung kho",
    "my_knowledge_requests": "xem kết quả duyệt đề xuất",
}
_WEEKDAYS = ("T2", "T3", "T4", "T5", "T6", "T7", "CN")
_FIRST_ROWS = 7
_GOOD = {"opened": 0.6, "docs": 0.6, "skills": 0.8}  # from here on a share counts as good
_NAV = (
    ("overview", "gauge", "Tổng quan"),
    ("activity", "pulse", "Hoạt động"),
    ("docs", "doc", "Tài liệu"),
    ("skills", "bolt", "Skill và công cụ"),
    ("questions", "ask", "Câu hỏi"),
)


def _version() -> str:
    try:
        return metadata.version("team-brain-mcp")
    except metadata.PackageNotFoundError:
        return "?"


def _icon(name: str) -> str:
    return f'<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="{_ICONS[name]}" /></svg>'


def _render_trend(series: list[dict[str, Any]]) -> str:
    """Area chart; the peak and the last day carry a label, the others show theirs on hover."""
    if not series:
        return ""
    width, height, left, top, base = 760, 270, 34, 28, 236
    counts = [int(p["count"]) for p in series]
    days = [f'{p["date"][8:]}/{p["date"][5:7]}' for p in series]
    # Axis on round numbers: 1, 2 or 5 times a power of ten per step, at most 5 steps.
    step = next(m * 10**e for e in range(9) for m in (1, 2, 5) if m * 10**e * 5 >= max(counts))
    peak = max(step, -(-max(counts) // step) * step)
    slot = (width - left) / len(series)
    points = [(left + slot * (i + 0.5), base - c / peak * (base - top)) for i, c in enumerate(counts)]
    line = "L".join(f"{x:.1f} {y:.1f}" for x, y in points)
    marks: list[str] = []
    for i, (x, y) in enumerate(points):
        shown = " on" if i in (counts.index(max(counts)), len(counts) - 1) else ""
        marks.append(
            f'<g class="day{shown}" data-tip="{html.escape(days[i])}: {_n(counts[i])} lượt">'
            f'<rect x="{x - slot / 2:.1f}" y="0" width="{slot:.1f}" height="{base}" fill="transparent" />'
            f'<line class="cross" x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{base}" />'
            f'<circle class="dot" cx="{x:.1f}" cy="{y:.1f}" r="6" />'
            f'<text class="val" x="{x:.1f}" y="{y - 13:.1f}" text-anchor="middle">{_n(counts[i])}</text></g>'
            f'<text class="axis{" alt" if (len(points) - i) % 2 == 0 else ""}" x="{x:.1f}" y="{height - 10}" text-anchor="middle">{html.escape(days[i])}</text>'
        )
    grid = "".join(
        f'<line class="grid" x1="{left}" y1="{(y := base - t / peak * (base - top)):.1f}" x2="{width}" y2="{y:.1f}" />'
        f'<text class="axis" x="{left - 8}" y="{y + 4:.1f}" text-anchor="end">{_n(t)}</text>'
        for t in range(0, peak + 1, step)
    )
    label = html.escape("Lượt gọi theo ngày: " + ", ".join(f"{d} {c}" for d, c in zip(days, counts)))
    return (
        f'<svg class="trend" viewBox="0 0 {width} {height}" width="100%" role="img" aria-label="{label}">'
        '<defs><linearGradient id="areaFill" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0%" stop-color="var(--violet-1)" stop-opacity=".55" />'
        '<stop offset="100%" stop-color="var(--violet-1)" stop-opacity=".04" /></linearGradient>'
        '<linearGradient id="lineStroke" x1="0" y1="0" x2="1" y2="0">'
        '<stop offset="0%" stop-color="var(--violet-1)" /><stop offset="100%" stop-color="var(--violet-2)" />'
        "</linearGradient></defs>"
        f'{grid}<path class="area" d="M{points[0][0]:.1f} {base}L{line}L{points[-1][0]:.1f} {base}z" />'
        f'<path class="line" d="M{line}" />{"".join(marks)}</svg>'
    )


def _render_donut(tools: list[dict[str, Any]]) -> str:
    """Share of calls per tool group, with name, count and share in the legend."""
    left = {str(t["name"]): int(t["count"]) for t in tools}
    total = sum(left.values())
    if not total:
        return ""
    groups: list[tuple[str, int, str, list[str]]] = []
    for slot, (label, names) in enumerate(_TOOL_GROUPS, 1):
        used = [n for n in names if n in left]
        if count := sum(left.pop(n) for n in used):
            groups.append((label, count, f"var(--s{slot})", used))
    if left:
        groups.append(("Khác", sum(left.values()), "var(--s0)", list(left)))
    around, start = 2 * 3.14159265 * 70, 0.0
    arcs, legend = [], []
    for label, count, color, used in groups:
        share = count / total
        gap = 3 if len(groups) > 1 else 0
        tip = html.escape(f"{label}: {count} lượt ({share:.0%})")
        arcs.append(
            f'<circle class="arc" data-tip="{tip}" cx="100" cy="100" r="70" style="stroke:{color}" '
            f'stroke-dasharray="{max(1.5, share * around - gap):.2f} {around:.2f}" stroke-dashoffset="{-start * around:.2f}" />'
        )
        legend.append(
            f'<li title="{html.escape(", ".join(used))}"><i style="background:{color}"></i>'
            f'<span class="cut">{html.escape(label)}</span><b>{_n(count)}</b><span class="share">{share:.0%}</span></li>'
        )
        start += share
    return (
        '<div class="donut"><svg viewBox="0 0 200 200" role="img" aria-label="Tỷ trọng lượt gọi theo công cụ">'
        f'<g transform="rotate(-90 100 100)">{"".join(arcs)}</g>'
        f'<text class="total" x="100" y="106" text-anchor="middle">{_n(total)}</text>'
        '<text class="axis" x="100" y="126" text-anchor="middle">lượt gọi</text></svg>'
        f'<ul class="legend">{"".join(legend)}</ul></div>'
    )


def _render_heatmap(hourly: list[list[int]]) -> str:
    """Weekday x hour, one hue: the stronger the colour, the more calls."""
    peak = max((c for row in hourly for c in row), default=0)
    if not peak:
        return ""
    cell, left = 21, 30
    cells = [
        f'<rect class="{"cell" if c else "cell none"}" x="{left + h * cell}" y="{d * 27}" width="{cell - 3}" height="24" rx="5"'
        + (f' style="fill-opacity:{0.22 + 0.78 * c / peak:.2f}"' if c else "")
        + f' data-tip="{_WEEKDAYS[d]}, {h}h–{h + 1}h: {c} lượt" />'
        for d, row in enumerate(hourly)
        for h, c in enumerate(row)
    ]
    days = "".join(f'<text class="axis" x="0" y="{d * 27 + 16}">{name}</text>' for d, name in enumerate(_WEEKDAYS))
    hours = "".join(f'<text class="axis" x="{left + h * cell}" y="206">{h}h</text>' for h in range(0, 24, 3))
    scale = "".join(f'<i style="opacity:{o}"></i>' for o in (0.22, 0.42, 0.61, 0.81, 1))
    return (
        f'<svg class="heat" viewBox="0 0 {left + 24 * cell} 212" width="100%" role="img" '
        f'aria-label="Lượt gọi theo thứ và giờ">{"".join(cells)}{days}{hours}</svg>'
        f'<div class="scale">Ít {scale} Nhiều (cao nhất {peak} lượt)</div>'
    )


def _n(value: Any) -> str:
    """1234 -> 1.234"""
    return f"{int(value or 0):,}".replace(",", ".")


def _pct(share: float) -> str:
    return f"{share * 100:.0f}%"


def _short(doc_id: Any) -> str:
    return str(doc_id or "").removeprefix("knowledge_base/").removeprefix("skills/")


def _more(rows: list[str], tag: str, cls: str) -> str:
    """The first rows, the others behind a click: no scroll box inside the page."""
    out = f'<{tag} class="{cls}">{"".join(rows[:_FIRST_ROWS])}</{tag}>'
    if rest := rows[_FIRST_ROWS:]:
        out += f'<details><summary>Xem thêm {len(rest)}</summary><{tag} class="{cls}">{"".join(rest)}</{tag}></details>'
    return out


def _render_bars(items: list[dict[str, Any]], label_key: str, sub_key: str = "", style: str = "") -> str:
    """Ranking bars. The title leads when there is one, the path is secondary. "pin": a stem with a dot."""
    if not items:
        return ""
    peak = max(int(item.get("count") or 0) for item in items) or 1
    rows: list[str] = []
    for item in items:
        key = html.escape(_short(item.get(label_key)))
        title = html.escape(str(item.get(sub_key) or "")) if sub_key else ""
        cnt = int(item.get("count") or 0)
        rows.append(
            f'<li><div class="row"><span class="cut{"" if title else " code"}" title="{title or key}">{title or key}</span><b>{_n(cnt)}</b></div>'
            + (f'<div class="path cut" title="{key}">{key}</div>' if title else "")
            + f'<div class="bar {style}"><i style="width:{max(2.0, cnt / peak * 100):.1f}%"></i></div></li>'
        )
    return _more(rows, "ol", "bars")


def _render_list(rows: list[tuple[str, str, str]]) -> str:
    esc = html.escape
    return _more(
        [f'<li><span class="cut" title="{esc(tip)}">{esc(text)}</span><span class="pill">{esc(badge)}</span></li>' for text, tip, badge in rows],
        "ul",
        "list",
    ) if rows else ""


def _render_folders(folders: list[dict[str, Any]]) -> str:
    """Used part of each folder, the least used first."""
    rows = [
        f'<li data-tip="{html.escape(f["name"])}: {f["used"]} đã dùng, {f["total"] - f["used"]} chưa dùng">'
        f'<div class="row"><span class="cut code">{html.escape(f["name"])}</span>'
        f'<span><b>{f["used"]}</b>/{f["total"]} <span class="share">{_pct(f["used"] / f["total"])}</span></span></div>'
        f'<div class="bar track"><i style="width:{f["used"] / f["total"] * 100:.1f}%"></i></div></li>'
        for f in folders
    ]
    return _more(rows, "ul", "bars") if rows else ""


def _render_unused(s: dict[str, Any]) -> str:
    groups = [
        ("Skill", s.get("unused_skills") or [], s.get("unused_skill_titles") or {}),
        ("Công cụ", s.get("unused_tools") or [], _TOOL_PURPOSE),
    ]
    return "".join(
        f'<h4>{title} <span class="pill">{len(names)}</span></h4>'
        + _more(
            [
                f'<li class="named"><span class="code">{html.escape(n)}</span><span class="path">{html.escape(about.get(n, ""))}</span></li>'
                for n in names
            ],
            "ul",
            "list",
        )
        for title, names, about in groups
        if names
    )


def _rates(s: dict[str, Any]) -> dict[str, float | None]:
    """The three shares the page judges by; None without data."""

    def share(part: float, whole: Any) -> float | None:
        return part / int(whole) if whole else None

    searches = int(s.get("search_total") or 0)
    docs = int(s.get("catalog_kb_count") or 0) - int(s.get("listings_count") or 0)
    return {
        "opened": share(searches - int(s.get("not_opened_count") or 0), searches),
        "docs": share(docs - int(s.get("unread_docs_count") or 0), docs),
        "skills": share(int(s.get("skill_clear") or 0), s.get("skill_asked")),
    }


def _review(s: dict[str, Any]) -> tuple[list[tuple[str, str, str]], list[tuple[str, str, str]]]:
    """What goes well and what to adjust: (finding, meaning or next step, section with the detail)."""

    def num(key: str) -> int:
        return int(s.get(key) or 0)

    good: list[tuple[str, str, str]] = []
    bad: list[tuple[str, str, str]] = []
    rates = _rates(s)
    calls, prev = num("total_calls"), s.get("prev_calls")
    if (rate := rates["opened"]) is not None:
        if rate < _GOOD["opened"]:
            bad.append((f"{_pct(1 - rate)} lượt tìm xong không mở tài liệu qua MCP", "Đọc các câu đã hỏi: kết quả lạc đề, hay AI đọc thẳng file trong kho? Dashboard không thấy cách đọc sau", "questions"))
        else:
            good.append((f"{_pct(rate)} lượt tìm dẫn tới mở tài liệu", "Kết quả tìm kiếm có ích", "questions"))
    if missed := num("zero_hit_count"):
        bad.append((f"{missed} lượt tìm không ra kết quả", "Thêm từ đồng nghĩa vào synonyms.yaml hoặc viết tài liệu còn thiếu", "questions"))
    total, idle = num("catalog_kb_count"), num("unread_docs_count")
    readable = total - num("listings_count")
    if (rate := rates["docs"]) is not None:
        if rate < _GOOD["docs"]:
            bad.append((f"{idle}/{readable} tài liệu chưa dùng tới", "Mảng chưa có việc thì để yên; mảng đang làm mà không ai dùng thì xem lại từ khóa, tiêu đề", "docs"))
        else:
            good.append((f"{_pct(rate)} tài liệu được dùng tới", f"{readable - idle}/{readable} tài liệu", "docs"))
        if stale := num("stale_docs_count"):
            bad.append((f"{stale} tài liệu quá {STALE_AFTER_DAYS} ngày chưa kiểm chứng", "Đối chiếu lại, ưu tiên tài liệu đang được dùng nhiều", "docs"))
        if undated := num("undated_docs_count"):
            bad.append((f"{undated} tài liệu thiếu ngày kiểm chứng", "Kiểm lại rồi ghi last_verified", "docs"))
        if not stale and not undated:
            good.append((f"Cả {total} tài liệu đã kiểm chứng trong {STALE_AFTER_DAYS} ngày", "", "docs"))
    if (rate := rates["skills"]) is not None:
        asked = f'{num("skill_clear")}/{num("skill_asked")} lượt. Chọn được chưa chắc là đúng, xem lại danh sách'
        if rate < _GOOD["skills"]:
            bad.append((f"{_pct(1 - rate)} lượt mô tả việc chưa ra đúng skill", "Bổ sung when_to_use, keywords của skill, hoặc viết skill mới", "questions"))
        else:
            good.append((f"{_pct(rate)} lượt mô tả việc ra ngay một skill", asked, "questions"))
    if switched := num("skill_switched"):
        bad.append((f"{switched} lượt nạp skill xong phải đổi skill khác", "Skill nạp đầu tiên có thể bị chọn nhầm: sửa when_to_use, keywords", "questions"))
    if unused := s.get("unused_skills"):
        bad.append((f'{len(unused)}/{num("catalog_skills_count")} skill chưa ai dùng', "Sửa when_to_use cho sát lời người dùng, hoặc gộp, bỏ bớt", "skills"))
    elif num("catalog_skills_count"):
        good.append((f'Cả {num("catalog_skills_count")} skill đều được dùng', "", "skills"))
    if tools := [n for n in s.get("unused_tools") or [] if n not in _OCCASIONAL]:
        bad.append((f"{len(tools)} công cụ chưa được gọi: {', '.join(tools)}", "Xem lại INSTRUCTIONS.md và chỗ các công cụ khác nhắc tới nó", "skills"))
    if pending := num("pending_contrib"):
        bad.append((f"{pending} đề xuất đang chờ duyệt", "Nhờ AI: “Có đề xuất nào chờ duyệt không?”", ""))
    if prev:
        change = (calls - prev) / prev
        if change >= 0.1:
            good.append((f"Lượt gọi tăng {_pct(change)}", f"{_n(prev)} → {_n(calls)} so với kỳ trước", "activity"))
        elif change <= -0.2:
            bad.append((f"Lượt gọi giảm {_pct(-change)}", f"{_n(prev)} → {_n(calls)} so với kỳ trước. Hỏi lại mọi người có gặp trở ngại không", "activity"))
    return good, bad


def _render_review(rows: list[tuple[str, str, str]], icon: str) -> str:
    esc = html.escape
    return '<ul class="review">' + "".join(
        f"<li>{_icon(icon)}<div><b>{esc(what)}</b>" + (f"<p>{esc(note)}</p>" if note else "") + "</div>"
        + (f'<a href="#{where}" aria-label="Xem chi tiết: {esc(what)}">Xem</a>' if where else "") + "</li>"
        for what, note, where in rows
    ) + "</ul>"


def _render_kpis(s: dict[str, Any]) -> str:
    def num(key: str) -> int:
        return int(s.get(key) or 0)

    def card(hue: str, where: str, label: str, value: str, sub: str, corner: str) -> str:
        return (
            f'<a class="card kpi {hue}" href="#{where}"><span class="kpi-label">{_icon("alert") if hue == "amber" else ""}{label}</span>'
            f'<strong>{value}</strong><span class="kpi-sub">{sub}</span>{corner}</a>'
        )

    def rate_card(key: str, where: str, label: str, sub: str) -> str:
        rate = _rates(s)[key]
        if rate is None:
            return card("violet", where, label, "–", "Chưa có số liệu", "")
        ring = f'<span class="ring" style="--p:{rate * 100:.1f}" aria-hidden="true"></span>'
        return card("green" if rate >= _GOOD[key] else "amber", where, label, _pct(rate), sub, ring)

    calls, prev = num("total_calls"), s.get("prev_calls")
    pace = f'{"▲" if calls >= prev else "▼"} {_pct(abs(calls - prev) / prev)} so với kỳ trước' if prev else f'{num("unique_days")} ngày có hoạt động'
    listed, idle = num("listings_count"), num("unread_docs_count")
    docs = num("catalog_kb_count") - listed
    aside = f" · không tính {listed} danh mục tra cứu" if listed else ""
    return (
        '<div class="kpis">'
        + card("violet", "activity", "Lượt gọi", _n(calls), pace, _icon("pulse"))
        + rate_card("opened", "questions", "Tìm xong mở tài liệu qua MCP", f'{_n(num("search_total"))} lượt tìm')
        + rate_card("docs", "docs", "Tài liệu được dùng tới", f'{docs - idle}/{docs} tài liệu · {num("opened_docs_count")} đã mở, còn lại chỉ hiện ra{aside}')
        + rate_card("skills", "questions", "Mô tả việc, ra ngay skill", f'{num("skill_clear")}/{num("skill_asked")} lượt, chấm theo skill hiện tại · không tính {num("skill_named")} lượt gọi đúng tên')
        + "</div>"
    )


def _grid(panels: list[tuple[str, str, str, str, str, str]], spans: tuple[int, ...] = ()) -> str:
    """Panels (hue, icon, title, note, body, text when there is nothing) on 12 columns.

    A panel without a body shrinks to one line under the others, which then share its room.
    """
    full = [p for p in panels if p[4]]
    if len(spans) != len(full):
        spans = {1: (12,), 2: (6, 6), 3: (4, 4, 4), 4: (6, 6, 6, 6), 5: (6, 6, 4, 4, 4)}.get(len(full), (6,) * len(full))
    cards = "".join(
        f'<section class="card {hue} w{span}"><h3><span class="tile">{_icon(icon)}</span>{title}</h3>'
        + (f'<p class="note">{note}</p>' if note else "")
        + f"{body}</section>"
        for span, (hue, icon, title, note, body, _) in zip(spans, full)
    )
    nothing = "".join(f"<li>{_icon('check')}{text}</li>" for *_, body, text in panels if not body)
    return (f'<div class="grid12">{cards}</div>' if cards else "") + (f'<ul class="nothing green">{nothing}</ul>' if nothing else "")


def _render_sections(s: dict[str, Any]) -> dict[str, str]:
    """Everything that depends on the period, by element id. The page swaps these when the period changes."""
    good, bad = _review(s)
    undated = int(s.get("undated_docs_count") or 0)
    counts = Counter(where for _, _, where in bad)
    no_data = "Chưa có số liệu trong kỳ này"

    def head(title: str, note: str) -> str:
        return f'<div class="head"><h2>{title}</h2><p>{note}</p></div>'

    return {
        "nav-box": "".join(
            f'<a href="#{key}">{_icon(icon)}<span>{title}</span>'
            + (f'<em data-tip="{n} điểm cần điều chỉnh{"" if key == "overview" else " ở phần này"}">{_icon("alert")}{n}</em>' if (n := len(bad) if key == "overview" else counts[key]) else "")
            + "</a>"
            for key, icon, title in _NAV
        ),
        "overview": _render_kpis(s)
        + _grid(
            [
                ("amber", "alert", "Cần điều chỉnh", "", _render_review(bad, "alert") if bad else "", "Chưa thấy điểm nào cần điều chỉnh"),
                ("green", "check", "Đang tốt", "", _render_review(good, "check") if good else "", no_data),
            ],
            (7, 5),
        ),
        "activity": head("Hoạt động", "Kho được dùng nhiều hay ít, vào lúc nào.")
        + _grid(
            [
                ("violet", "trend", "Xu hướng lượt gọi 14 ngày gần nhất", "", _render_trend(s.get("daily_series") or []), no_data),
                ("cyan", "clock", "Giờ dùng trong tuần", "", _render_heatmap(s.get("hourly") or []), no_data),
            ],
            (7, 5),
        ),
        "docs": head("Tài liệu", "Tài liệu nào có ích, tài liệu nào đang nằm yên.")
        + _grid(
            [
                ("pink", "doc", "Được dùng nhiều nhất", "Ưu tiên kiểm chứng lại nhóm này: sai một chỗ là nhiều người bị ảnh hưởng.",
                 _render_bars(s.get("hot_docs") or [], "doc_id", "title"), "Chưa có tài liệu nào được dùng trong kỳ này"),
                ("blue", "hidden", "Hay hiện ra nhưng không ai mở", "Có thể tiêu đề chưa rõ, hoặc tài liệu lọt vào nhầm câu hỏi.",
                 _render_bars(s.get("shown_not_opened") or [], "doc_id", "title"), "Tài liệu nào hiện ra cũng có người mở"),
                ("violet", "layers", "Mức dùng theo thư mục", "Số tài liệu đã dùng trên tổng số, ít nhất ở trên.",
                 _render_folders(s.get("folders") or []), "Kho chưa có tài liệu"),
                ("amber", "sleep", "Chưa dùng tới", "Chưa ai mở, cũng chưa lọt vào 3 kết quả đầu của lượt tìm nào."
                 + (f' Không kể {s["listings_count"]} danh mục tra cứu: chúng được xếp cuối có chủ ý.' if s.get("listings_count") else "")
                 + (f' Kết quả tìm chỉ được ghi từ {html.escape(str(s["shown_since"]))}, trước đó chỉ tính tài liệu được mở.' if s.get("shown_since") else ""),
                 _render_list([(str(d["title"] or _short(d["doc_id"])), _short(d["doc_id"]), str(d["doc_id"]).split("/")[-2]) for d in s.get("unused_docs") or []]),
                 "Tài liệu nào cũng đã được dùng tới"),
                ("amber", "calendar", f"Quá {STALE_AFTER_DAYS} ngày chưa kiểm chứng", "",
                 _render_list([(Path(str(d["doc_id"])).name, _short(d["doc_id"]), f'{d["age_days"]} ngày') for d in s.get("stale_docs") or []]),
                 f"{undated} tài liệu chưa ghi ngày kiểm chứng, số còn lại đều trong {STALE_AFTER_DAYS} ngày" if undated
                 else f"Tài liệu nào cũng đã kiểm chứng trong {STALE_AFTER_DAYS} ngày"),
            ]
        ),
        "skills": head("Skill và công cụ", "AI đang làm việc qua những đường nào.")
        + _grid(
            [
                ("green", "bolt", "Skill được dùng nhiều nhất", "", _render_bars(s.get("hot_skills") or [], "name", style="pin"), "Chưa có skill nào được dùng trong kỳ này"),
                ("blue", "pie", "Tỷ trọng công cụ", "", _render_donut(s.get("tools") or []), no_data),
                ("amber", "plug", "Chưa dùng tới", "", _render_unused(s), "Skill và công cụ nào cũng đã được dùng"),
            ]
        ),
        "questions": head("Câu hỏi", "Chỗ người dùng tìm mà có thể chưa được đáp ứng.")
        + _grid(
            [
                ("cyan", "ask", "Tìm xong không mở tài liệu qua MCP", "Không mở gì trong 10 phút sau đó, gần nhất ở trên. AI đọc thẳng file trong kho thì vẫn nằm ở đây.",
                 _render_list([(q["text"], q["text"], q["day"]) for q in s.get("not_opened") or []]), "Lượt tìm nào cũng dẫn tới mở tài liệu"),
                ("violet", "target", "Việc chưa khớp rõ skill nào", "Gợi ý cho skill nên viết thêm, hoặc nên sửa when_to_use.",
                 _render_list([(t["text"], t["text"], t["day"]) for t in s.get("vague_tasks") or []]), "Việc nào cũng khớp rõ một skill"),
                ("green", "bolt", "Skill đã chọn cho từng việc", "Theo bộ skill hiện tại. Đọc lướt xem có chọn nhầm không: máy không tự biết skill nào đúng.",
                 _render_list([(p["text"], f'{p["day"]} · {p["text"]}', p["skill"] + (f', đổi sang {p["instead"]}' if p["instead"] else f', trước là {p["was"]}' if p.get("was") else "")) for p in s.get("skill_picks") or []]), "Chưa có việc nào được tự chọn skill"),
                ("amber", "miss", "Câu hỏi trắng tay", "Tìm mà không ra kết quả nào. Ít khi xảy ra: kết quả lạc đề không nằm ở đây.",
                 _render_list([(str(z["query"]), str(z["query"]), f'{z["count"]} lần') for z in s.get("zero_hit_queries") or []]), "Không có câu hỏi trắng tay"),
            ]
        ),
    }


def render_dashboard_html(
    stats: dict[str, Any],
    host: str = "",
    all_windows: dict[int, dict[str, Any]] | None = None,
) -> str:
    """Render a self-contained, responsive, offline-safe HTML/SVG analytics dashboard."""
    days = int(stats.get("days", 30))
    esc = html.escape
    subtitle = f"Máy chủ: {esc(host)}" if host else esc(str(stats.get("data_dir") or ""))
    part = _render_sections(stats)
    windows_payload = {
        str(int(k)): {"stats": v, "html": _render_sections(v)} for k, v in (all_windows or {days: stats}).items()
    }
    embedded_json = (
        json.dumps(windows_payload, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    tabs = "".join(
        f'<button type="button" data-days="{value}" aria-pressed="{str(days == value).lower()}">{label}</button>'
        for label, value in (("7 ngày", 7), ("30 ngày", 30), ("Tất cả", 0))
    )
    home_link = f'<a class="btn" href="/">{_icon("book")}Hướng dẫn cài</a>' if host else ""
    looks = "".join(
        f'<optgroup label="{group}">'
        + "".join(f'<option value="{key}">{_LOOKS[key][0]}</option>' for key in keys)
        + "</optgroup>"
        for group, keys in _LOOK_GROUPS
    )
    sections = "".join(f'<div class="part" id="{key}">{part[key]}</div>' for key, _, _ in _NAV)
    theme_icons = json.dumps({"auto": _icon("auto"), "light": _icon("sun"), "dark": _icon("moon")})

    return f"""<!doctype html>
<html lang="vi" data-style="calm">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Team Brain MCP — Thống kê sử dụng</title>
<style>
{_theme_css()}
{_CSS}</style>
<script>
  // Before the first paint, so that the chosen look does not flash.
  try {{
    var look = localStorage.getItem("tb-style"), theme = localStorage.getItem("tb-theme");
    if ({json.dumps(list(_LOOKS))}.indexOf(look) >= 0) document.documentElement.setAttribute("data-style", look);
    if (theme === "light" || theme === "dark") document.documentElement.setAttribute("data-theme", theme);
  }} catch (e) {{}}
</script>
</head>
<body>
<header>
  <div class="brand violet">
    <span class="tile">{_icon("brain")}</span>
    <div><h1>Team Brain MCP</h1><p>Thống kê sử dụng · cập nhật {esc(str(stats.get("generated_at") or ""))}</p></div>
  </div>
  <div class="actions">
    <div class="seg" role="group" aria-label="Kỳ thống kê">{tabs}</div>
    <select class="btn" id="look" aria-label="Phong cách giao diện">{looks}</select>
    <button type="button" class="btn" id="btn-theme" title="Đổi giữa: tự động theo máy, sáng, tối">{_icon("auto")}<span>Tự động</span></button>
    <button type="button" class="btn" id="btn-json" aria-label="Tải JSON" title="Tải số liệu của kỳ đang xem">{_icon("download")}<span>JSON</span></button>
    {home_link}
  </div>
</header>
<div class="shell">
  <nav id="nav-box" aria-label="Các phần của trang">{part["nav-box"]}</nav>
  <main>{sections}
    <footer>{subtitle}<br>Nhật ký có lưu câu tra cứu, không lưu hội thoại · bản {_version()}</footer>
  </main>
</div>
<div id="tip" role="status"></div>
<script id="tb-data" type="application/json">{embedded_json}</script>
<script>var THEME_ICONS = {theme_icons}, DAYS = "{days}";
{_JS}</script>
</body>
</html>
"""


# No external file, font or library: the page must open offline.
_CSS = """
  /* One hue per panel: --c1 leads, --c2 ends its gradient. Flat looks give both the same colour. */
  .violet { --c1: var(--violet-1); --c2: var(--violet-2); }
  .blue { --c1: var(--blue-1); --c2: var(--blue-2); }
  .cyan { --c1: var(--blue-2); --c2: var(--blue-1); }
  .pink { --c1: var(--pink-1); --c2: var(--pink-2); }
  .green { --c1: var(--green-1); --c2: var(--green-2); }
  .amber { --c1: var(--amber-1); --c2: var(--amber-2); }
  * { box-sizing: border-box; }
  h1, h2, h3, h4, p, ul, ol { margin: 0; padding: 0; }
  ul, ol { list-style: none; }
  a { color: inherit; }
  /* Sizes: 12 captions, 13 notes, 14 text, 16 panel titles, 20 section titles, 34 key numbers. Weights: 400, 600, 700. */
  body {
    margin: 0; min-height: 100vh; color: var(--text); background: var(--bg);
    font: 14px/1.5 "Segoe UI Variable Text", "Segoe UI", system-ui, -apple-system, Roboto, "Helvetica Neue", Arial, sans-serif;
  }
  body::before {
    content: ""; position: fixed; inset: -12%; z-index: -1; pointer-events: none;
    background:
      radial-gradient(48% 52% at 14% 14%, var(--glow-1, transparent), transparent 72%),
      radial-gradient(46% 50% at 88% 16%, var(--glow-2, transparent), transparent 72%),
      radial-gradient(50% 52% at 84% 86%, var(--glow-3, transparent), transparent 72%),
      radial-gradient(48% 50% at 12% 88%, var(--glow-4, transparent), transparent 72%);
  }
  .ico { flex: none; width: 18px; height: 18px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
  .tile { flex: none; display: grid; place-items: center; width: 32px; height: 32px; border-radius: 10px; color: var(--icon); background: linear-gradient(135deg, var(--c1), var(--c2)); }
  .cut { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .code { font-family: "Cascadia Code", Consolas, ui-monospace, monospace; font-size: 13px; }
  :focus-visible { outline: 2px solid var(--violet-1); outline-offset: 2px; }

  header {
    position: sticky; top: 0; z-index: 5; display: flex; flex-wrap: wrap; gap: 10px 20px; align-items: center; justify-content: space-between;
    padding: 12px max(20px, calc((100% - 1560px) / 2 + 20px)); background: var(--bar); border-bottom: 1px solid var(--line);
    -webkit-backdrop-filter: blur(16px); backdrop-filter: blur(16px);
  }
  .brand { display: flex; align-items: center; gap: 12px; }
  .brand .tile { width: 40px; height: 40px; border-radius: 12px; }
  .brand .ico { width: 26px; height: 26px; stroke-width: 1.7; }
  h1, h2, h3 { font-family: var(--head, inherit); }
  h1 { font-size: 18px; line-height: 1.3; font-weight: 700; color: var(--title); }
  .brand p { color: var(--muted); font-size: 12px; }
  .actions { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .seg { display: inline-flex; padding: 3px; border-radius: 10px; background: var(--seg-bg); }
  .seg button { font: inherit; font-size: 13px; font-weight: 600; padding: 5px 12px; border: 0; border-radius: 8px; background: transparent; color: var(--muted); cursor: pointer; }
  .seg button:hover { color: var(--text); }
  .seg button[aria-pressed="true"] { background: var(--tab); color: var(--tab-text, var(--text)); box-shadow: 0 1px 3px rgba(0,0,0,.2); }
  .btn { display: inline-flex; align-items: center; gap: 6px; height: 36px; padding: 0 11px; border-radius: 10px; border: 1px solid var(--line); background: var(--surface); color: var(--text); font: inherit; font-size: 13px; font-weight: 600; text-decoration: none; cursor: pointer; }
  .btn:hover { border-color: var(--violet-1); }
  .btn .ico { width: 16px; height: 16px; }

  .shell { display: grid; grid-template-columns: 200px minmax(0, 1fr); gap: 24px; max-width: 1560px; margin: 0 auto; padding: 20px; }
  nav { position: sticky; top: 85px; align-self: start; display: grid; gap: 4px; }
  nav a { display: flex; align-items: center; gap: 10px; padding: 9px 11px; border-radius: 10px; color: var(--muted); font-weight: 600; text-decoration: none; white-space: nowrap; }
  nav a:hover { color: var(--text); background: var(--seg-bg); }
  nav a[aria-current] { color: var(--text); background: var(--card); box-shadow: var(--shadow); }
  nav { scrollbar-width: none; }
  nav a[aria-current] .ico { color: var(--violet-1); }
  nav em { margin-left: auto; min-width: 20px; padding: 0 6px; border-radius: 99px; text-align: center; font: 700 12px/20px inherit; font-style: normal; font-size: 12px; line-height: 20px; color: var(--text); background: color-mix(in srgb, var(--amber-1) 30%, transparent); }
  nav em .ico { width: 12px; height: 12px; margin-right: 3px; vertical-align: -1px; color: inherit; }

  main { container-type: inline-size; min-width: 0; }
  .part { scroll-margin-top: 85px; }
  .part + .part { margin-top: 32px; }
  .head { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 12px; margin-bottom: 12px; }
  h2 { font-size: 20px; line-height: 1.3; font-weight: 700; }
  .head p, .note { color: var(--muted); font-size: 13px; }
  .grid12 { display: grid; grid-template-columns: repeat(12, minmax(0, 1fr)); gap: 16px; }
  .w4 { grid-column: span 4; } .w5 { grid-column: span 5; } .w6 { grid-column: span 6; } .w7 { grid-column: span 7; } .w12 { grid-column: span 12; }
  .card { min-width: 0; padding: 18px; border: 1px solid var(--line); border-radius: 14px; background: var(--card); box-shadow: var(--shadow); }
  h3 { display: flex; align-items: center; gap: 10px; margin-bottom: 14px; font-size: 16px; line-height: 1.3; font-weight: 700; }
  .note { margin: -6px 0 12px; }
  h4 { margin: 0 0 8px; font-size: 14px; font-weight: 600; }
  .nothing { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
  .nothing li { display: flex; align-items: center; gap: 7px; padding: 6px 12px; border: 1px solid var(--line); border-radius: 99px; background: var(--card); font-size: 13px; }
  .nothing .ico { width: 15px; height: 15px; color: var(--c1); }

  .kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; margin-bottom: 16px; }
  .kpi { position: relative; display: grid; align-content: start; text-decoration: none; }
  .kpi:hover { border-color: var(--c1); }
  .kpi-label { padding-right: 46px; color: var(--muted); font-size: 13px; font-weight: 600; }
  .kpi strong { margin: 4px 0; font-size: 34px; line-height: 1.2; font-weight: 700; letter-spacing: -.02em; }
  .kpi-sub { color: var(--muted); font-size: 13px; }
  .kpi > .ico { position: absolute; right: 18px; top: 18px; width: 28px; height: 28px; color: var(--c1); }
  .ring { position: absolute; right: 18px; top: 18px; width: 40px; height: 40px; border-radius: 50%;
    background: conic-gradient(var(--ring, var(--c1)) calc(var(--p) * 1%), color-mix(in srgb, var(--ring, var(--c1)) 22%, transparent) 0);
    -webkit-mask: radial-gradient(circle, transparent 13px, #000 14px); mask: radial-gradient(circle, transparent 13px, #000 14px); }

  .review { display: grid; gap: 12px; }
  .review li { display: flex; gap: 10px; }
  .review .ico { margin-top: 2px; color: var(--c1); }
  .review div { flex: 1; min-width: 0; }
  .review b { font-weight: 600; }
  .review p { color: var(--muted); font-size: 13px; }
  .review a { align-self: start; padding: 1px 9px; border-radius: 8px; color: var(--muted); font-size: 13px; font-weight: 600; }
  .review a:hover { color: var(--text); background: var(--seg-bg); }

  .bars { display: grid; grid-template-columns: minmax(0, 1fr); gap: 11px; }
  .row { display: flex; justify-content: space-between; gap: 12px; }
  .path { color: var(--muted); font-size: 12px; }
  .share { display: inline-block; width: 38px; text-align: right; color: var(--muted); }
  .row, .legend { font-variant-numeric: tabular-nums; }
  .bar { height: 8px; margin-top: 4px; border-radius: 4px; }
  .bar i { display: block; height: 100%; border-radius: 4px; background: linear-gradient(90deg, var(--c1), var(--c2)); }
  .track { background: var(--seg-bg); }
  .pin { height: 12px; }
  .pin i { position: relative; border-radius: 0; background: linear-gradient(90deg, var(--c1), var(--c2)) center / 100% 3px no-repeat; }
  .pin i::after { content: ""; position: absolute; right: 0; top: 0; width: 12px; height: 12px; border-radius: 50%; background: var(--c2); }
  .list li { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 7px 0; border-bottom: 1px solid var(--line); }
  .list li:last-child { border-bottom: 0; }
  .pill { flex: none; padding: 1px 9px; border-radius: 99px; font-size: 12px; font-weight: 600; background: color-mix(in srgb, var(--c1) 22%, transparent); }
  .list li.named { display: block; }
  .named .code { display: block; overflow-wrap: anywhere; }
  .list + h4, details + h4 { margin-top: 18px; }
  summary { margin-top: 8px; padding: 6px 0; color: var(--muted); font-size: 13px; font-weight: 600; cursor: pointer; }
  summary:hover { color: var(--text); }
  details[open] summary { margin-bottom: 4px; }

  .trend, .heat { display: block; overflow: visible; }
  .grid { stroke: var(--line); }
  .axis { fill: var(--muted); font-size: 12px; }
  .val { fill: var(--text); font-size: 14px; font-weight: 700; }
  .area { fill: url(#areaFill); }
  .line { fill: none; stroke: url(#lineStroke); stroke-width: 2.5; stroke-linejoin: round; stroke-linecap: round; }
  .cross { stroke: var(--muted); stroke-dasharray: 3 4; }
  .dot { fill: var(--violet-2); stroke: var(--surface); stroke-width: 2; }
  .day .cross, .day .dot, .day .val { opacity: 0; }
  .day.on .dot, .day.on .val, .day:hover > * { opacity: 1; }
  .donut { display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: 16px 22px; }
  .donut svg { flex: 0 0 176px; } .donut .axis { font-size: 14px; }
  .arc { fill: none; stroke-width: 34; }
  .arc:hover { stroke-width: 40; }
  .total { fill: var(--text); font-size: 32px; font-weight: 700; }
  .legend { flex: 1 1 220px; min-width: 0; }
  .legend li { display: flex; align-items: center; gap: 9px; padding: 3px 0; }
  .legend i { flex: none; width: 12px; height: 12px; border-radius: 4px; }
  .legend .cut { flex: 1; }
  .cell { fill: var(--c1); }
  .cell.none { fill: var(--seg-bg); }
  .cell:hover { stroke: var(--text); stroke-width: 2; }
  .scale { display: flex; align-items: center; gap: 4px; margin-top: 8px; color: var(--muted); font-size: 12px; }
  .scale i { width: 16px; height: 12px; border-radius: 4px; background: var(--c1); }
  #tip { position: fixed; left: 0; top: 0; z-index: 9; pointer-events: none; opacity: 0; padding: 5px 10px; border-radius: 8px; background: var(--text); color: var(--surface); font-size: 13px; font-weight: 600; white-space: nowrap; }
  footer { margin-top: 28px; color: var(--muted); font-size: 12px; overflow-wrap: anywhere; }

  /* Room is measured on the content, not on the screen: the side menu takes its share. */
  @container (max-width: 1040px) { .w4, .w5, .w6, .w7 { grid-column: span 6; } .grid12 > .card:has(.trend, .heat) { grid-column: span 12; } .heat { max-width: 760px; } .w4:last-child:nth-child(odd), .w5:last-child:nth-child(odd) { grid-column: span 12; } .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  @container (max-width: 700px) {
    .grid12 > .card { grid-column: span 12; }
    .trend .axis { font-size: 22px; } .trend .val { font-size: 25px; } .trend .alt { display: none; } .heat .axis { font-size: 15px; }
  }
  @container (max-width: 420px) { .kpis { grid-template-columns: minmax(0, 1fr); } }
  @media (max-width: 960px) {
    header { position: static; padding: 12px 16px; } #btn-json span { display: none; }
    .shell { display: block; padding: 0 16px 20px; }
    nav { top: 0; z-index: 5; display: flex; overflow-x: auto; margin: 0 -16px 16px; padding: 8px 16px; background: var(--bar); border-bottom: 1px solid var(--line); -webkit-backdrop-filter: blur(16px); backdrop-filter: blur(16px); }
    .part { scroll-margin-top: 70px; }
  }
  @media print { nav, .actions { display: none; } .shell { display: block; } header { position: static; } .card { break-inside: avoid; box-shadow: none; } }

  /* "calm" stays plain. Every other look is a style of its own: scene behind the page, frame of the panels,
     number cards, icon tiles, titles and shape of the chart marks. */
  [data-style="calm"] .tile { background: color-mix(in srgb, var(--c1) 14%, transparent); color: var(--c1); }
  body::after {
    content: ""; position: fixed; inset: auto 0 0; height: var(--scene-h, 52vh); z-index: -1; pointer-events: none; background: var(--scene-ink, transparent);
    -webkit-mask: var(--scene, none) var(--scene-fit); mask: var(--scene, none) var(--scene-fit);
  }
  .card { position: relative; }
  :where(:root:not([data-style="calm"])) .card { background: color-mix(in srgb, var(--card) 92%, transparent); }
  :where(:root:not([data-style="calm"])) nav a[aria-current] { background: var(--tab); color: #fff; }
  :where(:root:not([data-style="calm"])) nav a[aria-current] :is(.ico, em) { color: #fff; }
  :where(:root:not([data-style="calm"])) nav a[aria-current] em { background: rgba(0,0,0,.28); }
  :where(:root:not([data-style="calm"])) .kpi { --ring: #fff; isolation: isolate; border-color: transparent; color: #fff; background: linear-gradient(130deg, var(--k-from), var(--k-to)); box-shadow: 0 16px 30px -18px var(--k-from); }
  :where(:root:not([data-style="calm"])) .kpi :is(.kpi-label, .kpi-sub, .ico) { color: #fff; }
  :where(:root:not([data-style="calm"])) .kpi::before { content: ""; position: absolute; inset: 0; z-index: -1; border-radius: inherit; background: rgba(255,255,255,.10); -webkit-mask: var(--scene, none) var(--scene-fit); mask: var(--scene, none) var(--scene-fit); }
  /* Text that sits on the page itself gets a plate, so the scene never runs behind letters. */
  :where(:root:not([data-style="calm"], [data-style="vivid"])) :is(.head, .nothing li, footer) { width: fit-content; max-width: 100%; padding: 4px 12px; border-radius: 8px; background: color-mix(in srgb, var(--bg) 90%, transparent); }
  @media (min-width: 961px) { :where(:root:not([data-style="calm"], [data-style="vivid"])) nav { padding: 8px; border-radius: 14px; background: color-mix(in srgb, var(--bg) 90%, transparent); } }
  .kpi:nth-child(1) { --k-from: var(--k1); --k-to: var(--k2); } .kpi:nth-child(2) { --k-from: var(--k3); --k-to: var(--k4); }
  .kpi:nth-child(3) { --k-from: var(--k5); --k-to: var(--k6); } .kpi:nth-child(4) { --k-from: var(--k7); --k-to: var(--k8); }
  .kpi-label .ico { width: 14px; height: 14px; margin-right: 5px; vertical-align: -2px; }

  /* Mist and mountains: frosted panels, thin strokes. */
  [data-style="quiet"] .card { border-radius: 16px; -webkit-backdrop-filter: blur(14px); backdrop-filter: blur(14px); }
  [data-style="quiet"] .tile { border-radius: 50%; }
  [data-style="quiet"] :is(h1, h2, h3) { font-weight: 600; letter-spacing: .01em; }
  [data-style="quiet"] .bar:not(.pin) { height: 4px; }
  [data-style="quiet"] .line { stroke-width: 1.8; } [data-style="quiet"] .arc { stroke-width: 20; }

  /* Waves: drop-shaped tiles, round panels, round marks. */
  [data-style="ocean"] .card { border-radius: 24px 24px 24px 6px; }
  [data-style="ocean"] .tile { border-radius: 50% 50% 50% 6px; }
  [data-style="ocean"] .bar:not(.pin) { height: 10px; } [data-style="ocean"] .bar i { border-radius: 99px; }
  [data-style="ocean"] .cell { rx: 9px; } [data-style="ocean"] :is(.legend, .scale) i { border-radius: 50%; }

  /* Pine wood: leaf-shaped everything. */
  [data-style="forest"] .card { border-radius: 30px 6px 30px 6px; }
  [data-style="forest"] :is(.tile, .btn, nav a) { border-radius: 14px 3px 14px 3px; }
  [data-style="forest"] .bar:not(.pin) { height: 11px; } [data-style="forest"] .bar:not(.pin) i { border-radius: 0 11px 0 11px; }
  [data-style="forest"] .cell { rx: 7px; } [data-style="forest"] .legend i { border-radius: 0 7px 0 7px; }

  /* Sunset and patchwork: stitched panels, woven bars. */
  [data-style="cozy"] .card { border-radius: 22px; }
  [data-style="cozy"] .card::after { content: ""; position: absolute; inset: 6px; border: 1.5px dashed color-mix(in srgb, var(--violet-1) 42%, transparent); border-radius: 17px; pointer-events: none; }
  [data-style="cozy"] .kpi::after { border-color: rgba(255,255,255,.45); }
  [data-style="cozy"] .tile { border-radius: 12px; outline: 1.5px dashed var(--c1); outline-offset: 2px; }
  [data-style="cozy"] h3 { gap: 14px; }
  [data-style="cozy"] .bar:not(.pin) { height: 11px; } [data-style="cozy"] .bar:not(.pin) i { border-radius: 6px; background: repeating-linear-gradient(60deg, var(--c1) 0 7px, color-mix(in srgb, var(--c1) 72%, var(--card)) 7px 10px); }

  /* Paper cut-outs: hand-drawn frames with an ink shadow, brushed titles and bars. */
  [data-style="art"] .card { padding: 20px 24px; border: 2px solid var(--text); border-radius: 130px 14px 110px 14px / 14px 110px 14px 130px; box-shadow: 5px 6px 0 color-mix(in srgb, var(--violet-1) 45%, transparent); }
  [data-style="art"] .card:nth-child(even) { border-radius: 14px 110px 14px 130px / 130px 14px 110px 14px; box-shadow: 5px 6px 0 color-mix(in srgb, var(--pink-1) 45%, transparent); }
  [data-style="art"] .kpi { border-color: var(--text); }
  [data-style="art"] .tile { border-radius: 58% 42% 38% 62% / 45% 58% 42% 55%; }
  [data-style="art"] :is(h1, h2, h3) { font-style: italic; }
  [data-style="art"] h2 { padding: 0 10px 2px 4px; background: linear-gradient(100deg, transparent 1%, color-mix(in srgb, var(--pink-1) 42%, transparent) 4% 92%, transparent 99%) 0 100% / 100% 30% no-repeat; }
  [data-style="art"] .bar:not(.pin) { height: 12px; } [data-style="art"] .bar:not(.pin) i { border-radius: 60% 12px 30% 14px / 90% 40% 70% 50%; }
  [data-style="art"] .cell { rx: 50%; } [data-style="art"] :is(.legend, .scale) i { border-radius: 58% 42% 38% 62% / 45% 58% 42% 55%; }
  [data-style="art"] .line { stroke-width: 4; }

  /* Art deco: gold double frame, diamond tiles, fine lines. */
  [data-style="elegant"] .card { border: 1px solid var(--violet-1); border-radius: 2px; }
  [data-style="elegant"] .card::after { content: ""; position: absolute; inset: 5px; border: 1px solid color-mix(in srgb, var(--violet-1) 45%, transparent); pointer-events: none; }
  [data-style="elegant"] .kpi { border-color: #d6b25e; } [data-style="elegant"] .kpi::after { border-color: rgba(214,178,94,.6); }
  [data-style="elegant"] .kpi strong { font-family: var(--head); font-weight: 400; font-size: 38px; }
  [data-style="elegant"] :is(.tile, .btn, nav, .seg, .seg button, nav a, .pill) { border-radius: 2px; }
  [data-style="elegant"] h3 .tile { width: 26px; height: 26px; margin: 4px 6px 4px 4px; transform: rotate(45deg); } [data-style="elegant"] h3 .tile .ico { width: 15px; height: 15px; transform: rotate(-45deg); }
  [data-style="elegant"] h3 { padding-bottom: 8px; border-bottom: 1px solid color-mix(in srgb, var(--violet-1) 45%, transparent); letter-spacing: .02em; }
  [data-style="elegant"] .head { width: auto; border-radius: 0; border-bottom: 3px double var(--violet-1); padding-bottom: 6px; }
  [data-style="elegant"] .bar:not(.pin) { height: 5px; } [data-style="elegant"] .bar i { border-radius: 0; }
  [data-style="elegant"] .cell { rx: 0; } [data-style="elegant"] :is(.legend, .scale) i { border-radius: 0; transform: rotate(45deg) scale(.8); }
  [data-style="elegant"] .line { stroke-width: 1.6; } [data-style="elegant"] .arc { stroke-width: 16; }

  /* Terminal: dark read-outs with corner brackets, segmented bars, prompt before the titles. */
  [data-style="tech"] .card { border-radius: 2px; box-shadow: 0 0 22px -8px color-mix(in srgb, var(--violet-1) 60%, transparent); }
  [data-style="tech"] .card::after { content: ""; position: absolute; inset: -1px; pointer-events: none; --b: var(--violet-1);
    background: linear-gradient(var(--b) 0 0) 0 0 / 16px 2px, linear-gradient(var(--b) 0 0) 0 0 / 2px 16px, linear-gradient(var(--b) 0 0) 100% 0 / 16px 2px, linear-gradient(var(--b) 0 0) 100% 0 / 2px 16px,
      linear-gradient(var(--b) 0 0) 0 100% / 16px 2px, linear-gradient(var(--b) 0 0) 0 100% / 2px 16px, linear-gradient(var(--b) 0 0) 100% 100% / 16px 2px, linear-gradient(var(--b) 0 0) 100% 100% / 2px 16px; background-repeat: no-repeat; }
  [data-style="tech"] .kpi { --ring: #2ee59d; } [data-style="tech"] .kpi::after { --b: #2ee59d; }
  [data-style="tech"] .kpi strong { font-family: var(--head); color: #2ee59d; text-shadow: 0 0 16px rgba(46,229,157,.55); }
  [data-style="tech"] :is(.tile, .btn, nav, .seg, .seg button, nav a, .pill) { border-radius: 2px; }
  [data-style="tech"] h3 .tile { background: transparent; color: var(--c1); border: 1px solid var(--c1); }
  [data-style="tech"] :is(.seg button[aria-pressed="true"], nav a[aria-current]) { box-shadow: inset 0 0 0 1px #2ee59d; }
  [data-style="tech"] h2::before { content: "> "; color: var(--violet-1); }
  [data-style="tech"] .bar:not(.pin) { height: 10px; } [data-style="tech"] .bar:not(.pin) i { border-radius: 0; -webkit-mask: repeating-linear-gradient(90deg, #000 0 7px, transparent 7px 10px); mask: repeating-linear-gradient(90deg, #000 0 7px, transparent 7px 10px); }
  [data-style="tech"] .cell { rx: 0; } [data-style="tech"] :is(.legend, .scale) i { border-radius: 0; } [data-style="tech"] .line { stroke-linejoin: miter; stroke-width: 2; }

  /* Candy: puffy panels with a white rim, round tiles, striped sticks. */
  [data-style="sweet"] .card { border: 3px solid var(--rim); border-radius: 30px; box-shadow: 0 12px 26px -14px var(--violet-1); }
  [data-style="sweet"] .kpi { border-color: rgba(255,255,255,.75); }
  [data-style="sweet"] :is(.tile, .btn, .seg, .seg button, nav a) { border-radius: 99px; }
  [data-style="sweet"] .head { border: 2px solid var(--rim); border-radius: 26px; }
  @media (min-width: 961px) { [data-style="sweet"] nav { border: 2px solid var(--rim); border-radius: 26px; } }
  [data-style="sweet"] .bar:not(.pin) { height: 13px; } [data-style="sweet"] .bar:not(.pin) i { border-radius: 99px; background: repeating-linear-gradient(120deg, var(--c1) 0 10px, color-mix(in srgb, var(--c1) 62%, #fff) 10px 18px); }
  [data-style="sweet"] .cell { rx: 50%; } [data-style="sweet"] :is(.legend, .scale) i { border-radius: 50%; } [data-style="sweet"] .line { stroke-width: 4; }

  /* Sport: cut corners, slanted tiles and bars, bold italic capitals. */
  [data-style="energy"] .card { border-radius: 0; border-left: 5px solid var(--c1, var(--violet-1)); clip-path: polygon(0 0, calc(100% - 20px) 0, 100% 20px, 100% 100%, 20px 100%, 0 calc(100% - 20px)); }
  [data-style="energy"] .kpi { border-color: transparent; border-left-color: #facc15; outline-offset: -6px; }
  [data-style="energy"] .kpi strong { font-size: 40px; font-weight: 800; font-style: italic; }
  [data-style="energy"] :is(h1, h2, h3) { font-weight: 800; font-style: italic; text-transform: uppercase; }
  [data-style="energy"] h3 { font-size: 15px; }
  [data-style="energy"] h3 .tile { border-radius: 4px; transform: skewX(-14deg); }
  [data-style="energy"] :is(.btn, nav, .head, .seg, .seg button, nav a) { border-radius: 3px; }
  [data-style="energy"] nav a[aria-current] { transform: skewX(-8deg); }
  [data-style="energy"] .bar:not(.pin) { height: 11px; padding-left: 3px; } [data-style="energy"] .bar:not(.pin) i { border-radius: 2px; clip-path: polygon(5px 0, 100% 0, calc(100% - 5px) 100%, 0 100%); }
  [data-style="energy"] .cell { rx: 2px; } [data-style="energy"] .line { stroke-width: 4; stroke-linejoin: miter; } [data-style="energy"] .arc { stroke-width: 42; }

  /* Manga page: ink frames with a hard shadow, screentone dots, speed lines, inverted section titles. */
  [data-style="manga"] body::before { inset: 0; opacity: .13; background: radial-gradient(var(--text) 1.3px, transparent 1.8px) 0 0 / 9px 9px; }
  [data-style="manga"] .card { border: 3px solid var(--text); border-radius: 3px; box-shadow: 6px 6px 0 var(--text); }
  [data-style="manga"] .kpi { border-color: var(--text); box-shadow: 6px 6px 0 var(--violet-1); }
  [data-style="manga"] .kpi strong { font-family: var(--head); font-size: 40px; font-style: italic; }
  [data-style="manga"] h2 { padding: 2px 16px; background: var(--text); color: var(--bg); transform: skewX(-10deg); text-transform: uppercase; }
  [data-style="manga"] :is(.tile, .btn, nav, .seg, .seg button, nav a) { border-radius: 2px; } [data-style="manga"] .btn { border: 2px solid var(--text); }
  [data-style="manga"] h3 .tile { border: 2px solid var(--text); transform: rotate(-6deg); }
  [data-style="manga"] .bar:not(.pin) { height: 13px; } [data-style="manga"] .bar:not(.pin) i { border: 2px solid var(--text); border-radius: 0; background: radial-gradient(var(--text) 1px, transparent 1.5px) 0 0 / 5px 5px, var(--c1); }
  [data-style="manga"] .cell { rx: 1px; } [data-style="manga"] :is(.legend, .scale) i { border-radius: 0; } [data-style="manga"] .line { stroke-width: 4; stroke-linejoin: miter; }

  /* Ninja: panels are unrolled scrolls, round seals for icons, kunai-shaped bars. */
  [data-style="ninja"] .grid12 > .card { padding: 24px 20px; border-width: 0 1px; border-radius: 4px; }
  [data-style="ninja"] .grid12 > .card::before, [data-style="ninja"] .grid12 > .card::after { content: ""; position: absolute; left: -5px; right: -5px; height: 9px; border-radius: 9px; background: linear-gradient(90deg, var(--blue-1) 0 14px, var(--violet-1) 14px calc(100% - 14px), var(--blue-1) calc(100% - 14px)); box-shadow: 0 2px 4px rgba(0,0,0,.3); }
  [data-style="ninja"] .grid12 > .card::before { top: -4px; } [data-style="ninja"] .grid12 > .card::after { bottom: -4px; }
  [data-style="ninja"] .kpi { border-radius: 8px; } [data-style="ninja"] .kpi::after { content: ""; position: absolute; inset: 6px; pointer-events: none; border-radius: 5px; border: 1px solid rgba(255,255,255,.28);
    background: radial-gradient(circle, rgba(255,255,255,.75) 2px, transparent 2.6px) 0 100% / 12px 12px no-repeat, radial-gradient(circle, rgba(255,255,255,.75) 2px, transparent 2.6px) 100% 100% / 12px 12px no-repeat; }
  [data-style="ninja"] h3 .tile { border-radius: 50%; box-shadow: 0 0 0 2px var(--card), 0 0 0 4px var(--c1); } [data-style="ninja"] h3 { gap: 14px; }
  [data-style="ninja"] h2 { padding-left: 12px; border-left: 6px solid var(--violet-1); }
  [data-style="ninja"] .bar:not(.pin) { height: 12px; } [data-style="ninja"] .bar:not(.pin) i { min-width: 16px; border-radius: 0; clip-path: polygon(0 30%, calc(100% - 14px) 30%, calc(100% - 14px) 0, 100% 50%, calc(100% - 14px) 100%, calc(100% - 14px) 70%, 0 70%); }
  [data-style="ninja"] .line { stroke-width: 3; }

  /* Pirates: wanted posters nailed to the deck, plank cards, rope bars. */
  [data-style="pirate"] .card { border: 2px solid color-mix(in srgb, var(--text) 55%, transparent); border-radius: 3px; }
  [data-style="pirate"] .grid12 > .card { padding: 24px; box-shadow: inset 0 0 38px color-mix(in srgb, var(--pink-1) 20%, transparent), var(--shadow); }
  [data-style="pirate"] .grid12 > .card::before { content: ""; position: absolute; left: 50%; top: 7px; width: 9px; height: 9px; margin-left: -5px; border-radius: 50%; background: radial-gradient(circle at 35% 30%, #fff, #8a8f98 45%, #3b3f46); }
  [data-style="pirate"] .grid12 > .card::after { content: ""; position: absolute; inset: 5px; border: 1px solid color-mix(in srgb, var(--text) 30%, transparent); pointer-events: none; }
  [data-style="pirate"] .kpi { border-color: rgba(0,0,0,.35); } [data-style="pirate"] .kpi::after { content: ""; position: absolute; inset: 0; pointer-events: none; background: repeating-linear-gradient(0deg, transparent 0 30px, rgba(0,0,0,.28) 30px 32px); z-index: -1; }
  [data-style="pirate"] .kpi strong { font-family: var(--head); }
  [data-style="pirate"] h3 .tile { border-radius: 50%; border: 2px dashed var(--card); outline: 2px solid var(--c1); outline-offset: -1px; }
  [data-style="pirate"] :is(h2, h3) { text-transform: uppercase; letter-spacing: .04em; } [data-style="pirate"] h3 { font-size: 15px; }
  [data-style="pirate"] :is(.btn, nav, .seg, .seg button, nav a) { border-radius: 4px; }
  [data-style="pirate"] .bar:not(.pin) { height: 10px; } [data-style="pirate"] .bar:not(.pin) i { border-radius: 5px; background: repeating-linear-gradient(115deg, var(--c1) 0 8px, color-mix(in srgb, var(--c1) 55%, #000) 8px 10px); }

  /* Night of the ghouls: slashed panels, blood-red edge, torn bars. */
  [data-style="ghoul"] .card { border-radius: 0; border-top: 2px solid var(--violet-1); clip-path: polygon(0 0, 100% 0, 100% calc(100% - 26px), calc(100% - 40px) 100%, 0 100%); }
  [data-style="ghoul"] .kpi { border-top-color: #ff3b52; outline-offset: -6px; }
  [data-style="ghoul"] .card::after { content: ""; position: absolute; right: -2px; bottom: 7px; width: 54px; height: 2px; transform: rotate(-33deg); background: var(--violet-1); }
  [data-style="ghoul"] .kpi strong { font-family: var(--head); font-size: 38px; text-shadow: 2px 0 rgba(255,59,82,.75), -2px 0 rgba(120,190,255,.35); }
  [data-style="ghoul"] :is(h1, h2) { text-shadow: 1.5px 0 color-mix(in srgb, var(--violet-1) 70%, transparent); }
  [data-style="ghoul"] h3 .tile { border-radius: 0; clip-path: polygon(50% 0, 100% 25%, 100% 75%, 50% 100%, 0 75%, 0 25%); }
  [data-style="ghoul"] :is(.btn, nav, .seg, .seg button, nav a, .head, .pill) { border-radius: 0; }
  [data-style="ghoul"] .bar:not(.pin) { height: 10px; } [data-style="ghoul"] .bar:not(.pin) i { border-radius: 0; clip-path: polygon(0 0, 100% 0, calc(100% - 5px) 25%, calc(100% - 1px) 45%, calc(100% - 9px) 65%, calc(100% - 4px) 80%, calc(100% - 13px) 100%, 0 100%); }
  [data-style="ghoul"] .cell { rx: 0; } [data-style="ghoul"] :is(.legend, .scale) i { border-radius: 0; } [data-style="ghoul"] .line { stroke-linejoin: miter; }

  /* Dragon and star balls: glossy orbs, aura around the panels, energy beams. */
  [data-style="dragon"] .card { border: 2px solid var(--violet-1); border-radius: 20px; box-shadow: 0 0 0 3px var(--card), 0 0 0 5px color-mix(in srgb, var(--blue-1) 70%, transparent); }
  [data-style="dragon"] .kpi { border-color: #ffc53d; box-shadow: 0 0 24px -4px var(--k-to); }
  [data-style="dragon"] .kpi strong { font-family: var(--head); font-size: 40px; font-style: italic; text-shadow: 2px 2px 0 rgba(0,0,0,.35); }
  [data-style="dragon"] .tile { border-radius: 50%; background: radial-gradient(circle at 32% 26%, rgba(255,255,255,.85) 0 7%, transparent 30%), linear-gradient(135deg, var(--c1), var(--c1)); box-shadow: inset -3px -4px 6px rgba(0,0,0,.28); }
  [data-style="dragon"] :is(h1, h2) { font-style: italic; } [data-style="dragon"] h2 { color: color-mix(in srgb, var(--violet-1) 78%, var(--text)); }
  [data-style="dragon"] .bar:not(.pin) { height: 10px; } [data-style="dragon"] .bar:not(.pin) i { border-radius: 2px 99px 99px 2px; background: radial-gradient(circle at calc(100% - 5px) 50%, #fff 0 3px, transparent 7px), linear-gradient(90deg, transparent, var(--c1) 45%, var(--c2)); }
  [data-style="dragon"] .cell { rx: 50%; } [data-style="dragon"] :is(.legend, .scale) i { border-radius: 50%; } [data-style="dragon"] .line { stroke-width: 4; }

  /* Football: pitch behind, shirt-striped cards, scoreboard figures, a ball at the end of each bar. */
  [data-style="football"] .card { border-radius: 10px; border-top: 5px solid var(--c1, var(--violet-1)); }
  [data-style="football"] .kpi { border-top-color: #fff; } [data-style="football"] .kpi::after { content: ""; position: absolute; inset: 0; z-index: -2; background: repeating-linear-gradient(90deg, transparent 0 26px, rgba(0,0,0,.20) 26px 52px); }
  [data-style="football"] .kpi strong { font-family: var(--head); font-size: 42px; letter-spacing: .02em; }
  [data-style="football"] h3 .tile { border-radius: 0; clip-path: polygon(50% 0, 100% 38%, 81% 100%, 19% 100%, 0 38%); width: 36px; height: 36px; } [data-style="football"] h3 .tile .ico { width: 16px; height: 16px; margin-top: 4px; }
  [data-style="football"] :is(h2, h3) { text-transform: uppercase; letter-spacing: .02em; }
  [data-style="football"] .bar:not(.pin) { height: 12px; } [data-style="football"] .bar:not(.pin) i { position: relative; min-width: 14px; border-radius: 6px; background: linear-gradient(90deg, var(--c1), var(--c2)) 0 50% / 100% 6px no-repeat; }
  [data-style="football"] .bar:not(.pin) i::after { content: ""; position: absolute; right: 0; top: 0; width: 12px; height: 12px; border-radius: 50%; border: 1.5px solid #14181c; background: radial-gradient(circle, #14181c 0 2px, #fff 2.6px); }

  /* Glass over moving lights. */
  [data-style="vivid"] .card { border-radius: 18px; -webkit-backdrop-filter: blur(18px) saturate(1.3); backdrop-filter: blur(18px) saturate(1.3); }

  @property --p { syntax: "<number>"; inherits: true; initial-value: 0; }
  @media print { body::before, body::after { display: none; } .card * { animation: none !important; } }

  @media (prefers-reduced-motion: no-preference) {
    html { scroll-behavior: smooth; }
    [data-style="vivid"] body::before { animation: drift 24s ease-in-out infinite alternate; }
    /* Played when a panel comes into view, again after a reload or a change of period. */
    .ring { animation: fill 1.1s cubic-bezier(.2,.7,.2,1) backwards; }
    .bar i { animation: grow .8s cubic-bezier(.2,.7,.2,1) backwards; transform-origin: left; }
    .arc { animation: sweep 1s ease-out backwards; }
    .line, .area { animation: draw 1.1s ease-out backwards; }
    .cell { animation: appear .7s ease-out backwards; }
    .live .card:not(.seen) :is(.ring, .bar i, .arc, .line, .area, .cell) { animation-play-state: paused; }
    @keyframes fill { from { --p: 0; } }
    @keyframes sweep { from { stroke-dasharray: 0 440; } }
    @keyframes draw { from { clip-path: inset(-20px 100% -20px 0); } to { clip-path: inset(-20px -20px -20px 0); } }
    @keyframes appear { from { opacity: 0; } }
    @keyframes drift { from { transform: translate(-3%, -2%); } to { transform: translate(3%, 3%) scale(1.08); } }
    @keyframes grow { from { transform: scaleX(0); } }
  }
"""

_JS = """
(function () {
  var $ = function (id) { return document.getElementById(id); };
  var data = JSON.parse($("tb-data").textContent || "{}"), current = DAYS;
  var root = document.documentElement, web = location.protocol.indexOf("http") === 0;
  function recall(store, key) { try { return window[store].getItem(key); } catch (e) { return null; } }
  function remember(store, key, value) { try { window[store].setItem(key, value); } catch (e) {} }

  // Period
  var tabs = document.querySelectorAll("[data-days]");
  function show(days) {
    if (!data[days]) return;
    current = days;
    tabs.forEach(function (b) { b.setAttribute("aria-pressed", b.dataset.days === days); });
    Object.keys(data[days].html).forEach(function (id) { $(id).innerHTML = data[days].html[id]; });
    mark();
    play();
  }
  tabs.forEach(function (b) {
    b.addEventListener("click", function () {
      show(b.dataset.days);
      remember("sessionStorage", "tb-days", current);
      if (web && history.replaceState) history.replaceState(null, "", "/stats?days=" + current + location.hash);
    });
  });

  // Rings fill, bars grow and numbers count up when their panel comes into view.
  var seen = window.IntersectionObserver && matchMedia("(prefers-reduced-motion: no-preference)").matches && new IntersectionObserver(function (entries) {
    entries.forEach(function (e) {
      if (!e.isIntersecting) return;
      seen.unobserve(e.target);
      e.target.classList.add("seen");
      e.target.querySelectorAll(".kpi strong, .total").forEach(count);
    });
  }, { threshold: 0.15 });
  function count(el) {
    var text = el.textContent, m = /^([\\d.]+)(%?)$/.exec(text), start = performance.now();
    if (!m) return;
    var end = +m[1].replace(/\\./g, "");
    (function step(now) {
      var t = Math.min(1, Math.max(0, now - start) / 1000);
      el.textContent = t < 1 ? Math.round(end * (1 - Math.pow(1 - t, 3))).toLocaleString("vi-VN") + m[2] : text;
      if (t < 1) requestAnimationFrame(step);
    })(start);
    setTimeout(function () { el.textContent = text; }, 1200);  // also right when the tab is in the background
  }
  function play() {
    if (!seen) return;
    seen.disconnect();
    root.classList.add("live");
    document.querySelectorAll(".card").forEach(function (c) { seen.observe(c); });
  }

  // Side menu: mark the section in view. The last one counts once the end of the page is reached.
  var parts = document.querySelectorAll(".part");
  function mark() {
    var now = parts[0];
    parts.forEach(function (p) { if (p.getBoundingClientRect().top < Math.min(260, innerHeight * 0.35)) now = p; });
    if (scrollY > 0 && innerHeight + scrollY >= document.body.scrollHeight - 4) now = parts[parts.length - 1];
    document.querySelectorAll("nav a").forEach(function (a) {
      if (a.hash === "#" + now.id) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current");
    });
  }
  addEventListener("scroll", mark, { passive: true });
  addEventListener("resize", mark);

  // Look, and light / dark. "auto" follows the computer, also when it switches while the page is open.
  var look = $("look"), themeBtn = $("btn-theme"), names = { auto: "Tự động", light: "Sáng", dark: "Tối" }, order = ["auto", "light", "dark"], theme;
  look.value = root.getAttribute("data-style");
  look.addEventListener("change", function () { root.setAttribute("data-style", look.value); remember("localStorage", "tb-style", look.value); });
  function setTheme(next) {
    theme = names[next] ? next : "auto";
    if (theme === "auto") root.removeAttribute("data-theme"); else root.setAttribute("data-theme", theme);
    themeBtn.innerHTML = THEME_ICONS[theme] + "<span>" + names[theme] + "</span>";
  }
  setTheme(recall("localStorage", "tb-theme"));
  themeBtn.addEventListener("click", function () { setTheme(order[(order.indexOf(theme) + 1) % 3]); remember("localStorage", "tb-theme", theme); });

  $("btn-json").addEventListener("click", function () {
    var a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify((data[current] || {}).stats || {}, null, 2)], { type: "application/json;charset=utf-8" }));
    a.download = "team-brain-stats-" + (current === "0" ? "all" : current + "d") + ".json";
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
  });

  var tip = $("tip");
  document.addEventListener("pointermove", function (e) {
    var el = e.target.closest && e.target.closest("[data-tip]");
    tip.style.opacity = el ? 1 : 0;
    if (!el) return;
    tip.textContent = el.dataset.tip;
    tip.style.transform = "translate(" + Math.max(8, Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8)) + "px," + Math.max(8, e.clientY - tip.offsetHeight - 12) + "px)";
  });

  // A tab left open: when the user comes back to it, load the current numbers and the current version.
  var opened = Date.now();
  document.addEventListener("visibilitychange", function () {
    if (document.hidden || Date.now() - opened < 300000) return;
    if (!web) return location.reload();
    fetch(location.href).then(function (r) { if (r.ok) location.reload(); }).catch(function () {});
  });
  var last = recall("sessionStorage", "tb-days");
  if (!web && last && last !== current) show(last); else { mark(); play(); }
})();
"""


def file_path(data_dir: Path) -> Path:
    return data_dir / ".cache" / "dashboard.html"


def write_file(data_dir: Path, get_stats: Callable[[int], dict[str, Any]], days: int = 30) -> Path:
    """Write the page as a file for `stats --open`; the user may keep it open or bookmark it."""
    windows = {d: get_stats(d) for d in {7, 30, 0, days}}
    out = file_path(data_dir)
    out.parent.mkdir(parents=True, exist_ok=True)
    draft = out.with_name(f"{out.name}.{os.getpid()}.tmp")
    draft.write_text(render_dashboard_html(windows[days], host="", all_windows=windows), encoding="utf-8")
    draft.replace(out)
    return out
