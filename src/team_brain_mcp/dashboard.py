"""Lightweight, zero-dependency usage analytics collector and HTML/SVG dashboard renderer."""

from __future__ import annotations

import html
import json
import re
from bisect import bisect_left
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

STALE_AFTER_DAYS = 90
OPEN_WITHIN = timedelta(minutes=10)  # a search counts as followed up when a document is opened this soon
_OPEN_TOOLS = {"get_chunk", "read_document", "get_related"}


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
) -> dict[str, Any]:
    """Aggregate usage_log.jsonl (+ rotated .1) against the active catalog."""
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
    skill_asked = skill_clear = 0
    vague_tasks: list[tuple[datetime | None, str]] = []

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
                    item_s = str(item).strip().split("#", 1)[0]
                    if item_s.startswith("knowledge_base/"):
                        doc_counts[item_s] += 1
                        shown_counts[item_s] += 1

        doc_id = str(entry.get("doc_id") or "").strip()
        if doc_id:
            if doc_id.startswith("knowledge_base/"):
                doc_counts[doc_id] += 1
                opened.add(doc_id)
            elif doc_id.startswith("skills/"):
                skill_counts[Path(doc_id).stem] += 1

        chunk_id = str(entry.get("chunk_id") or "").strip()
        if chunk_id:
            base_doc = chunk_id.split("#", 1)[0]
            if base_doc.startswith("knowledge_base/"):
                doc_counts[base_doc] += 1
                opened.add(base_doc)
            elif base_doc.startswith("skills/"):
                skill_counts[Path(base_doc).stem] += 1

        if tool == "get_skill":
            picked = entry.get("picked")
            names = [str(n).strip() for n in (picked if isinstance(picked, list) else [picked or ""]) if str(n).strip()]
            result = entry.get("result")  # missing in logs of older versions
            if result:
                skill_asked += 1
                skill_clear += result == "loaded"
            if result in (None, "loaded"):
                skill_counts.update(names[:1])  # the rest were only candidates
            else:
                vague_tasks.append((dt, str(entry.get("task") or "").strip()))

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
        if str(i.get("doc_id")) not in doc_counts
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
        "catalog_skills_count": len(skill_items),
        "prev_calls": prev_calls,
        "unread_docs_count": len(unused_docs),
        "unused_docs": unused_docs,
        "folders": [
            {"name": n, "used": u, "total": t}
            for n, (u, t) in sorted(folders.items(), key=lambda kv: (kv[1][0] / kv[1][1], kv[0]))
        ],
        "unused_skills": [n for n in skill_names if n not in skill_counts],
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
    "check": "M4 13l5 5L20 7",
    "layers": "M12 3l9 5-9 5-9-5zM3 13l9 5 9-5",
    "hidden": "M3 3l18 18M10 6.2A9 9 0 0 1 21 12a12 12 0 0 1-2.5 3.2M6 8a12 12 0 0 0-3 4c2 4 5 6 9 6 1.3 0 2.5-.3 3.6-.8",
    "ask": "M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18zM9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .8-1 1.7M12 17v.2",
    "sleep": "M20 14A8 8 0 1 1 10 4a6.5 6.5 0 0 0 10 10z",
}
_LAYOUT_GROUP = "Công cụ layout"
# Share of calls: a fixed colour slot per group, so changing the period never repaints a tool.
_TOOL_GROUPS = (
    ("search_knowledge", ("search_knowledge", "search_code_examples")),
    ("get_chunk", ("get_chunk",)),
    ("get_skill", ("get_skill",)),
    ("get_related", ("get_related",)),
    ("read_document", ("read_document",)),
    ("list_catalog", ("list_catalog",)),
    (_LAYOUT_GROUP, ("layout_decode", "layout_encode", "layout_lint", "gen_registration_sql", "find_layout_examples")),
    ("Đề xuất", ("propose_knowledge", "my_knowledge_requests", "review_knowledge")),
)
# Retired names still found in old logs, and the tool only the keeper has.
_NOT_EXPECTED = {"search_code_examples", "find_layout_examples", "review_knowledge"}
_WEEKDAYS = ("T2", "T3", "T4", "T5", "T6", "T7", "CN")
_NO_DATA = '<p class="empty">Chưa có dữ liệu trong khoảng thời gian này.</p>'


def _icon(name: str) -> str:
    return f'<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="{_ICONS[name]}" /></svg>'


def _render_trend(series: list[dict[str, Any]]) -> str:
    """Area chart; the peak and the last day carry a label, the others show theirs on hover."""
    if not series:
        return _NO_DATA
    width, height, left, top, base = 1100, 250, 34, 30, 214
    counts = [int(p["count"]) for p in series]
    days = [f'{p["date"][8:]}/{p["date"][5:7]}' for p in series]
    peak = max(counts) or 1
    slot = (width - left) / len(series)
    points = [(left + slot * (i + 0.5), base - c / peak * (base - top)) for i, c in enumerate(counts)]
    line = "L".join(f"{x:.1f} {y:.1f}" for x, y in points)
    marks: list[str] = []
    for i, (x, y) in enumerate(points):
        shown = " on" if i in (counts.index(max(counts)), len(counts) - 1) else ""
        marks.append(
            f'<g class="day{shown}" data-tip="{html.escape(days[i])}: {counts[i]} lượt">'
            f'<rect x="{x - slot / 2:.1f}" y="0" width="{slot:.1f}" height="{base}" fill="transparent" />'
            f'<line class="cross" x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{base}" />'
            f'<circle class="dot" cx="{x:.1f}" cy="{y:.1f}" r="6" />'
            f'<text class="val" x="{x:.1f}" y="{y - 13:.1f}" text-anchor="middle">{counts[i]}</text></g>'
            f'<text class="axis" x="{x:.1f}" y="{height - 10}" text-anchor="middle">{html.escape(days[i])}</text>'
        )
    ticks = sorted({0, round(peak / 2), peak})
    grid = "".join(
        f'<line class="grid" x1="{left}" y1="{(y := base - t / peak * (base - top)):.1f}" x2="{width}" y2="{y:.1f}" />'
        f'<text class="axis" x="{left - 8}" y="{y + 4:.1f}" text-anchor="end">{t}</text>'
        for t in ticks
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
        return _NO_DATA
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
            f'<span class="q">{html.escape(label)}</span><b>{count}</b><span class="share">{share:.0%}</span></li>'
        )
        start += share
    return (
        '<div class="donut"><svg viewBox="0 0 200 200" role="img" aria-label="Tỷ trọng lượt gọi theo công cụ">'
        f'<g transform="rotate(-90 100 100)">{"".join(arcs)}</g>'
        f'<text class="total" x="100" y="106" text-anchor="middle">{total}</text>'
        '<text class="axis" x="100" y="126" text-anchor="middle">lượt gọi</text></svg>'
        f'<ul class="legend">{"".join(legend)}</ul></div>'
    )


def _render_heatmap(hourly: list[list[int]]) -> str:
    """Weekday x hour, one hue: the stronger the colour, the more calls."""
    peak = max((c for row in hourly for c in row), default=0)
    if not peak:
        return _NO_DATA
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


def _render_bars(items: list[dict[str, Any]], label_key: str, sub_key: str = "", style: str = "") -> str:
    """Horizontal bars; style "pin" draws a thin stem with a dot at its end."""
    if not items:
        return _NO_DATA
    peak = max(int(item.get("count") or 0) for item in items) or 1
    rows: list[str] = []
    for item in items:
        label = html.escape(str(item.get(label_key) or ""))
        sub = html.escape(str(item.get(sub_key) or "")) if sub_key else ""
        cnt = int(item.get("count") or 0)
        rows.append(
            f'<div class="meter-row"><div class="meter-head"><span class="label" title="{label}">{label}</span>'
            f'<span class="num">{cnt}</span></div>'
            + (f'<span class="sub">{sub}</span>' if sub else "")
            + f'<div class="track {style}"><div class="fill" style="width:{max(3.0, cnt / peak * 100):.1f}%"></div></div></div>'
        )
    return "".join(rows)


def _render_list(rows: list[tuple[str, str, str]], empty: str) -> str:
    if not rows:
        return f'<p class="empty">{empty}</p>'
    esc = html.escape
    return '<ul class="list">' + "".join(
        f'<li><span class="q" title="{esc(tip)}">{esc(text)}</span><span class="pill">{esc(badge)}</span></li>'
        for text, tip, badge in rows
    ) + "</ul>"


def _render_folders(folders: list[dict[str, Any]]) -> str:
    """Used part of each folder, the least used first."""
    if not folders:
        return _NO_DATA
    return "".join(
        f'<div class="meter-row" data-tip="{html.escape(f["name"])}: {f["used"]} đã dùng, {f["total"] - f["used"]} chưa dùng">'
        f'<div class="meter-head"><span class="label">{html.escape(f["name"])}</span>'
        f'<span class="num">{f["used"]}/{f["total"]} <span class="share">{f["used"] / f["total"]:.0%}</span></span></div>'
        f'<div class="track"><div class="fill" style="width:{f["used"] / f["total"] * 100:.1f}%"></div></div></div>'
        for f in folders
    )


def _render_chips(title: str, names: list[str], empty: str) -> str:
    body = "".join(f"<li>{html.escape(n)}</li>" for n in names)
    return f'<h3>{title} <span class="pill">{len(names)}</span></h3>' + (
        f'<ul class="chips">{body}</ul>' if names else f'<p class="empty">{empty}</p>'
    )


def _review(s: dict[str, Any]) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """What goes well and what to adjust: (finding, meaning or next step)."""

    def num(key: str) -> int:
        return int(s.get(key) or 0)

    good: list[tuple[str, str]] = []
    bad: list[tuple[str, str]] = []
    calls, prev = num("total_calls"), s.get("prev_calls")
    if prev:
        change = (calls - prev) / prev
        if change >= 0.1:
            good.append((f"Lượt gọi tăng {change:.0%}", f"{prev} → {calls} so với kỳ trước"))
        elif change <= -0.2:
            bad.append((f"Lượt gọi giảm {-change:.0%}", f"{prev} → {calls} so với kỳ trước. Hỏi lại mọi người có gặp trở ngại không"))
    searches, missed, unopened = num("search_total"), num("zero_hit_count"), num("not_opened_count")
    if missed:
        bad.append((f"{missed} lượt tìm không ra kết quả", "Thêm từ đồng nghĩa vào synonyms.yaml hoặc viết tài liệu còn thiếu"))
    elif searches:
        good.append(("Lượt tìm nào cũng có kết quả", "Chưa chắc kết quả đã đúng, xem thêm mục tìm xong không mở"))
    if searches:
        share = unopened / searches
        if share >= 0.4:
            bad.append((f"{share:.0%} lượt tìm xong không mở tài liệu nào", "Đọc các câu bên dưới: đoạn trích đã đủ, hay kết quả lạc đề?"))
        else:
            good.append((f"{1 - share:.0%} lượt tìm dẫn tới mở tài liệu", "Kết quả tìm kiếm có ích"))
    asked = num("skill_asked")
    if asked:
        share = num("skill_clear") / asked
        if share >= 0.8:
            good.append((f"{share:.0%} lượt hỏi skill chọn được ngay", f'{num("skill_clear")}/{asked} lượt'))
        else:
            bad.append((f"{1 - share:.0%} lượt hỏi skill không khớp rõ", "Bổ sung when_to_use, keywords của skill, hoặc viết skill mới"))
    if unused := s.get("unused_skills"):
        bad.append((f'{len(unused)}/{num("catalog_skills_count")} skill chưa ai dùng', "Sửa when_to_use cho sát lời người dùng, hoặc gộp, bỏ bớt"))
    elif num("catalog_skills_count"):
        good.append(("Skill nào cũng được dùng", ""))
    total, idle = num("catalog_kb_count"), num("unread_docs_count")
    if total:
        used = 1 - idle / total
        if used >= 0.6:
            good.append((f"{used:.0%} tài liệu được dùng tới", f"{total - idle}/{total} tài liệu"))
        else:
            bad.append((f"{idle}/{total} tài liệu chưa dùng tới", "Xem lại từ khóa, tiêu đề; nội dung không ai cần thì gộp hoặc bỏ"))
        if num("stale_docs_count"):
            bad.append((f'{num("stale_docs_count")} tài liệu quá {STALE_AFTER_DAYS} ngày chưa kiểm chứng', "Đối chiếu lại, ưu tiên tài liệu đang được dùng nhiều"))
        if num("undated_docs_count"):
            bad.append((f'{num("undated_docs_count")} tài liệu thiếu ngày kiểm chứng', "Kiểm lại rồi ghi last_verified"))
        if not num("stale_docs_count") and not num("undated_docs_count"):
            good.append((f"Cả {total} tài liệu đã kiểm chứng trong {STALE_AFTER_DAYS} ngày", ""))
    if num("pending_contrib"):
        bad.append((f'{num("pending_contrib")} đề xuất đang chờ duyệt', "Nhờ AI: “Có đề xuất nào chờ duyệt không?”"))
    if tools := s.get("unused_tools"):
        bad.append((f"{len(tools)} công cụ chưa được gọi", "Xem lại INSTRUCTIONS.md; công cụ ít dịp dùng thì bỏ qua"))
    return good, bad


def _render_review(rows: list[tuple[str, str]], icon: str, empty: str) -> str:
    if not rows:
        return f'<p class="empty">{empty}</p>'
    esc = html.escape
    return '<ul class="review">' + "".join(
        f"<li>{_icon(icon)}<div><b>{esc(what)}</b>" + (f"<span>{esc(note)}</span>" if note else "") + "</div></li>"
        for what, note in rows
    ) + "</ul>"


def _render_kpis(s: dict[str, Any]) -> str:
    def card(hue: str, label: str, value: str, sub: str, corner: str) -> str:
        return (
            f'<div class="card kpi {hue}">{corner}<div class="kpi-label">{label}</div>'
            f'<div class="kpi-val">{value}</div><div class="kpi-sub">{sub}</div></div>'
        )

    def num(key: str) -> int:
        return int(s.get(key) or 0)

    prev = s.get("prev_calls")
    change = f' · {"▲" if num("total_calls") >= prev else "▼"} {abs(num("total_calls") - prev) / prev:.0%} so với kỳ trước' if prev else ""
    rate = float(s.get("hit_rate_pct", 100.0))
    ring = f'<div class="ring" style="--p:{rate}" aria-hidden="true"></div>'
    return (
        card("violet", "Tổng lượt gọi tool", str(num("total_calls")), f'Trên {num("unique_days")} ngày có hoạt động{change}', _icon("pulse"))
        + card("green", "Tỷ lệ tìm thấy", f"{rate:g}%", f'{num("search_total")} lượt tìm · {num("zero_hit_count")} trắng tay', ring)
        + card("blue", "Kho tri thức &amp; Skills",
               f'{num("catalog_kb_count")} <span class="unit">/ {num("catalog_skills_count")} skills</span>',
               f'{num("unread_docs_count")} tài liệu chưa dùng tới trong kỳ', _icon("book"))
        + card("amber", "Cần bảo trì", f'{num("pending_contrib")} <span class="unit">đề xuất chờ</span>',
               f'{num("stale_docs_count")} tài liệu quá hạn kiểm chứng (&gt;90 ngày)', _icon("alert"))
    )


def _render_sections(s: dict[str, Any]) -> dict[str, str]:
    """Everything that depends on the period, by element id. The page swaps these when the period changes."""
    good, bad = _review(s)
    undated = int(s.get("undated_docs_count") or 0)
    return {
        "kpis": _render_kpis(s),
        "good-box": _render_review(good, "check", "Chưa đủ số liệu trong kỳ này."),
        "bad-box": _render_review(bad, "alert", "Chưa thấy điểm nào cần chỉnh."),
        "folders-box": _render_folders(s.get("folders") or []),
        "unused-docs-box": _render_list(
            [(str(d["title"] or d["doc_id"]), str(d["doc_id"]), str(d["doc_id"]).split("/")[-2]) for d in s.get("unused_docs") or []],
            "Tài liệu nào cũng đã được dùng tới.",
        ),
        "unused-box": _render_chips("Skill", s.get("unused_skills") or [], "Skill nào cũng được dùng.")
        + _render_chips("Công cụ", s.get("unused_tools") or [], "Công cụ nào cũng được gọi."),
        "skipped-box": _render_bars(s.get("shown_not_opened") or [], "doc_id", "title"),
        "not-opened-box": _render_list(
            [(q["text"], q["text"], q["day"]) for q in s.get("not_opened") or []], "Lượt tìm nào cũng dẫn tới mở tài liệu."
        ),
        "vague-box": _render_list(
            [(t["text"], t["text"], t["day"]) for t in s.get("vague_tasks") or []], "Việc nào cũng khớp rõ một skill."
        ),
        "trend-box": _render_trend(s.get("daily_series") or []),
        "tools-box": _render_donut(s.get("tools") or []),
        "heat-box": _render_heatmap(s.get("hourly") or []),
        "docs-box": _render_bars(s.get("hot_docs") or [], "doc_id", "title"),
        "skills-box": _render_bars(s.get("hot_skills") or [], "name", style="pin"),
        "zero-box": _render_list(
            [(str(z["query"]), str(z["query"]), str(z["count"])) for z in s.get("zero_hit_queries") or []],
            "Tuyệt vời — không có câu hỏi nào bị trượt kết quả!",
        ),
        "stale-box": _render_list(
            [(Path(str(d["doc_id"])).name, str(d["doc_id"]), f'{d["age_days"]} ngày') for d in s.get("stale_docs") or []],
            f"{undated} tài liệu chưa ghi ngày kiểm chứng, còn lại đều trong 90 ngày."
            if undated
            else "Mọi tài liệu đều đã kiểm chứng trong 90 ngày.",
        ),
    }


def collect_all_windows(
    data_dir: Path,
    log_path: Path | None,
    catalog: list[dict[str, Any]] | None = None,
    pending_contrib: int = 0,
    extra_days: int | None = None,
) -> dict[int, dict[str, Any]]:
    """Compute dashboard stats for 7, 30, and 0 (all-time) day windows."""
    keys = [7, 30, 0]
    if extra_days is not None and extra_days not in keys:
        keys.append(extra_days)
    return {
        d: collect_stats(data_dir, log_path, days=d, catalog=catalog, pending_contrib=pending_contrib)
        for d in keys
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

    def _tab(label: str, value: int) -> str:
        active = "active" if days == value else ""
        return f'<button type="button" class="tab {active}" data-days="{value}">{label}</button>'

    def _panel(hue: str, icon: str, title: str, box: str, note: str = "") -> str:
        return (
            f'<section class="card {hue}"><h2><span class="tile">{_icon(icon)}</span>{title}</h2>'
            + (f'<p class="note">{note}</p>' if note else "")
            + f'<div class="scroll" id="{box}">{part[box]}</div></section>'
        )

    home_link = '<a class="btn" href="/">Hướng dẫn cài</a>' if host else ""
    windows_payload = {
        str(int(k)): {"stats": v, "html": _render_sections(v)} for k, v in (all_windows or {days: stats}).items()
    }
    embedded_json = (
        json.dumps(windows_payload, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )

    return f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Team Brain MCP — Thống kê sử dụng</title>
<style>
  :root, :root[data-theme="light"] {{
    color-scheme: light; --bg: #efe9ff; --title: #6d28d9; --icon: #ffffff; --surface: #ffffff;
    --s0: #7d7891; --s1: #257de0; --s2: #f47230; --s3: #00b894; --s4: #f2a600; --s5: #ee7fac; --s6: #008a17; --s7: #6a4ce2; --s8: #ec4647;
    --glow-1: rgba(167,139,250,.75); --glow-2: rgba(249,168,212,.85); --glow-3: rgba(103,232,249,.70); --glow-4: rgba(253,186,116,.55);
    --card: rgba(255,255,255,.80); --text: #1e1638; --muted: #4d4568;
    --line: rgba(76,29,149,.12); --shadow: 0 14px 36px -18px rgba(76,29,149,.35);
    --violet-1: #7c3aed; --violet-2: #db2777; --blue-1: #2563eb; --blue-2: #0891b2;
    --pink-1: #db2777; --pink-2: #ea580c; --green-1: #059669; --green-2: #4d9a0b;
    --amber-1: #c2620a; --amber-2: #e11d48; --seg-bg: rgba(76,29,149,.08);
  }}
  @media (prefers-color-scheme: dark) {{
    :root:not([data-theme="light"]) {{
      color-scheme: dark; --bg: #140a33; --title: #e9e1ff; --icon: #1a0f3d; --surface: #1c1245;
    --s0: #8d86a8; --s1: #338ced; --s2: #e76624; --s3: #00a888; --s4: #d28e05; --s5: #e24d8b; --s6: #0aac23; --s7: #9887ef; --s8: #eb6263;
    --glow-1: rgba(124,58,237,.75); --glow-2: rgba(219,39,119,.60); --glow-3: rgba(8,145,178,.60); --glow-4: rgba(79,70,229,.65);
      --card: rgba(20,12,48,.70); --text: #f8f6ff; --muted: #cfc8ea;
      --line: rgba(196,181,253,.16); --shadow: 0 14px 40px -16px rgba(0,0,0,.75);
      --violet-1: #a78bfa; --violet-2: #f472b6; --blue-1: #60a5fa; --blue-2: #22d3ee;
      --pink-1: #f472b6; --pink-2: #fb923c; --green-1: #34d399; --green-2: #a3e635;
      --amber-1: #fbbf24; --amber-2: #fb7185; --seg-bg: rgba(196,181,253,.12);
    }}
  }}
  :root[data-theme="dark"] {{
    color-scheme: dark; --bg: #140a33; --title: #e9e1ff; --icon: #1a0f3d; --surface: #1c1245;
    --s0: #8d86a8; --s1: #338ced; --s2: #e76624; --s3: #00a888; --s4: #d28e05; --s5: #e24d8b; --s6: #0aac23; --s7: #9887ef; --s8: #eb6263;
    --glow-1: rgba(124,58,237,.75); --glow-2: rgba(219,39,119,.60); --glow-3: rgba(8,145,178,.60); --glow-4: rgba(79,70,229,.65);
    --card: rgba(20,12,48,.70); --text: #f8f6ff; --muted: #cfc8ea;
    --line: rgba(196,181,253,.16); --shadow: 0 14px 40px -16px rgba(0,0,0,.75);
    --violet-1: #a78bfa; --violet-2: #f472b6; --blue-1: #60a5fa; --blue-2: #22d3ee;
    --pink-1: #f472b6; --pink-2: #fb923c; --green-1: #34d399; --green-2: #a3e635;
    --amber-1: #fbbf24; --amber-2: #fb7185; --seg-bg: rgba(196,181,253,.12);
  }}
  /* One hue per section: --c1 leads, --c2 ends its gradient. */
  .violet {{ --c1: var(--violet-1); --c2: var(--violet-2); }}
  .blue {{ --c1: var(--blue-1); --c2: var(--blue-2); }}
  .cyan {{ --c1: var(--blue-2); --c2: var(--blue-1); }}
  .pink {{ --c1: var(--pink-1); --c2: var(--pink-2); }}
  .green {{ --c1: var(--green-1); --c2: var(--green-2); }}
  .amber {{ --c1: var(--amber-1); --c2: var(--amber-2); }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; min-height: 100vh; color: var(--text);
    font: 14px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif;
    background: var(--bg);
  }}
  body::before {{
    content: ""; position: fixed; inset: -12%; z-index: -1; pointer-events: none;
    background:
      radial-gradient(48% 52% at 14% 14%, var(--glow-1), transparent 72%),
      radial-gradient(46% 50% at 88% 16%, var(--glow-2), transparent 72%),
      radial-gradient(50% 52% at 84% 86%, var(--glow-3), transparent 72%),
      radial-gradient(48% 50% at 12% 88%, var(--glow-4), transparent 72%);
  }}
  .wrap {{ max-width: 1180px; margin: 0 auto; padding: 32px 18px 44px; }}
  header {{ display: flex; flex-wrap: wrap; gap: 14px; align-items: center; justify-content: space-between; margin-bottom: 24px; }}
  h1 {{
    margin: 0; font-size: 28px; line-height: 1.25; font-weight: 800; letter-spacing: -0.03em;
    background: linear-gradient(95deg, var(--title), var(--pink-1) 60%, var(--pink-2));
    -webkit-background-clip: text; background-clip: text; color: transparent;
  }}
  .meta {{ color: var(--muted); font-size: 12px; margin-top: 4px; overflow-wrap: anywhere; }}
  .actions {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
  .seg {{ display: inline-flex; padding: 3px; border-radius: 12px; background: var(--seg-bg); gap: 2px; }}
  .tab {{
    font: inherit; font-size: 13px; font-weight: 600; padding: 6px 13px;
    border-radius: 9px; border: none; background: transparent; color: var(--muted); cursor: pointer;
  }}
  .tab:hover {{ color: var(--text); }}
  .tab.active {{ background: linear-gradient(120deg, #7c3aed, #c026d3); color: #fff; box-shadow: 0 6px 16px -6px #a21caf; }}
  .btn {{
    text-decoration: none; font: inherit; font-size: 13px; font-weight: 600; padding: 7px 13px;
    border-radius: 11px; border: 1px solid var(--line); background: var(--card); color: var(--text); cursor: pointer;
  }}
  .btn:hover {{ border-color: var(--violet-1); }}
  .tab:focus-visible, .btn:focus-visible {{ outline: 2px solid var(--violet-1); outline-offset: 2px; }}
  .card {{ background: var(--card); border: 1px solid var(--line); border-radius: 20px; padding: 20px; box-shadow: var(--shadow); min-width: 0; -webkit-backdrop-filter: blur(18px) saturate(1.3); backdrop-filter: blur(18px) saturate(1.3); }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(225px, 1fr)); gap: 16px; margin-bottom: 16px; }}
  .kpi {{ position: relative; overflow: hidden; border: 0; color: #fff; }}
  .kpi::after {{ content: ""; position: absolute; right: -46px; bottom: -70px; width: 170px; height: 170px; border-radius: 50%; border: 26px solid rgba(255,255,255,.10); pointer-events: none; }}
  /* White text needs 4.5:1 on both ends of these gradients. */
  .kpi.violet {{ background: linear-gradient(130deg, #6d28d9, #c026d3); box-shadow: 0 18px 36px -18px #a21caf; }}
  .kpi.green {{ background: linear-gradient(130deg, #047857, #0f7f8c); box-shadow: 0 18px 36px -18px #047857; }}
  .kpi.blue {{ background: linear-gradient(130deg, #4338ca, #0b74d1); box-shadow: 0 18px 36px -18px #1d4ed8; }}
  .kpi.amber {{ background: linear-gradient(130deg, #c2410c, #db2777); box-shadow: 0 18px 36px -18px #db2777; }}
  .kpi-label {{ font-size: 13px; font-weight: 600; }}
  .kpi-val {{ font-size: 38px; line-height: 1.15; font-weight: 800; margin: 8px 0 6px; letter-spacing: -0.03em; }}
  .kpi-sub {{ font-size: 12.5px; }}
  .unit {{ font-size: 15px; font-weight: 600; letter-spacing: 0; }}
  .ring {{
    position: absolute; right: 18px; top: 18px; width: 46px; height: 46px; border-radius: 50%; z-index: 1;
    background: conic-gradient(#fff calc(var(--p) * 1%), rgba(255,255,255,.25) 0);
    -webkit-mask: radial-gradient(circle, transparent 15px, #000 16px); mask: radial-gradient(circle, transparent 15px, #000 16px);
  }}
  h2 {{ display: flex; align-items: center; gap: 10px; margin: 0 0 16px; font-size: 16px; font-weight: 700; letter-spacing: -0.01em; }}
  .ico {{ width: 20px; height: 20px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }}
  .tile {{ flex: none; display: grid; place-items: center; width: 34px; height: 34px; border-radius: 11px; color: var(--icon); background: linear-gradient(135deg, var(--c1), var(--c2)); }}
  .brand {{ display: flex; align-items: center; gap: 14px; }}
  .brand .tile {{ width: 54px; height: 54px; border-radius: 17px; }}
  .brand .ico {{ width: 34px; height: 34px; stroke-width: 1.6; }}
  .kpi > .ico {{ position: absolute; right: 18px; top: 18px; width: 38px; height: 38px; opacity: .85; z-index: 1; }}
  .grid2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(min(340px, 100%), 1fr)); gap: 16px; margin-top: 16px; }}
  #trend-box {{ overflow-x: auto; }}
  .trend {{ display: block; min-width: 900px; }}
  .grid {{ stroke: var(--line); }}
  .axis {{ fill: var(--muted); font-size: 12px; }}
  .val {{ fill: var(--text); font-size: 15px; font-weight: 700; }}
  .area {{ fill: url(#areaFill); }}
  .line {{ fill: none; stroke: url(#lineStroke); stroke-width: 3; stroke-linejoin: round; stroke-linecap: round; }}
  .cross {{ stroke: var(--muted); stroke-dasharray: 3 4; }}
  .dot {{ fill: var(--violet-2); stroke: var(--surface); stroke-width: 2; }}
  .day .cross, .day .dot, .day .val {{ opacity: 0; }}
  .day.on .dot, .day.on .val, .day:hover > * {{ opacity: 1; }}
  .donut {{ display: flex; flex-wrap: wrap; align-items: center; gap: 22px; }}
  .donut svg {{ flex: 0 0 200px; margin: 0 auto; }}
  .arc {{ fill: none; stroke-width: 34; }}
  .arc:hover {{ stroke-width: 40; }}
  .total {{ fill: var(--text); font-size: 32px; font-weight: 800; }}
  .legend {{ flex: 1 1 210px; min-width: 0; list-style: none; margin: 0; padding: 0; }}
  .legend li {{ display: flex; align-items: center; gap: 9px; padding: 4px 0; }}
  .legend i {{ flex: none; width: 12px; height: 12px; border-radius: 4px; }}
  .legend .q {{ flex: 1; }}
  .share {{ width: 40px; text-align: right; color: var(--muted); font-variant-numeric: tabular-nums; }}
  .cell {{ fill: var(--c1); }}
  .cell.none {{ fill: var(--seg-bg); }}
  .cell:hover {{ stroke: var(--text); stroke-width: 2; }}
  .scale {{ display: flex; align-items: center; gap: 4px; margin-top: 8px; color: var(--muted); font-size: 12px; }}
  .scale i {{ width: 16px; height: 12px; border-radius: 4px; background: var(--c1); }}
  #tip {{ position: fixed; left: 0; top: 0; z-index: 9; pointer-events: none; opacity: 0; padding: 6px 11px; border-radius: 9px; background: var(--text); color: var(--surface); font-size: 13px; font-weight: 600; white-space: nowrap; }}
  .meter-row {{ margin-bottom: 13px; }}
  .meter-head {{ display: flex; justify-content: space-between; gap: 12px; font-size: 14px; }}
  .label {{ overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 12.5px; }}
  .sub {{ display: block; color: var(--muted); font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
  .num {{ font-weight: 700; font-variant-numeric: tabular-nums; }}
  .track {{ height: 10px; border-radius: 99px; background: var(--seg-bg); margin-top: 5px; overflow: hidden; }}
  .fill {{ height: 100%; border-radius: 99px; background: linear-gradient(90deg, var(--c1), var(--c2)); }}
  .pin {{ height: 14px; background: linear-gradient(var(--seg-bg), var(--seg-bg)) center / 100% 2px no-repeat; border-radius: 0; }}
  .pin .fill {{ position: relative; border-radius: 0; background: linear-gradient(90deg, var(--c1), var(--c2)) center / 100% 4px no-repeat; }}
  .pin .fill::after {{ content: ""; position: absolute; right: 0; top: 0; width: 14px; height: 14px; border-radius: 50%; background: var(--c2); }}
  .scroll {{ max-height: 420px; overflow-y: auto; }}
  .first {{ margin: 0 0 16px; }}
  .note {{ margin: -8px 0 14px; color: var(--muted); font-size: 13px; }}
  .part {{ display: flex; align-items: center; gap: 10px; margin: 34px 0 0; font-size: 20px; font-weight: 800; letter-spacing: -0.02em; }}
  .part .ico {{ width: 26px; height: 26px; color: var(--c1); }}
  .review {{ list-style: none; margin: 0; padding: 0; display: grid; gap: 12px; }}
  .review li {{ display: flex; gap: 11px; }}
  .review .ico {{ flex: none; margin-top: 1px; color: var(--c1); }}
  .review b {{ display: block; }}
  .review span {{ color: var(--muted); font-size: 13px; }}
  h3 {{ margin: 0 0 9px; font-size: 14px; }}
  .chips + h3, .empty + h3 {{ margin-top: 20px; }}
  .chips {{ list-style: none; display: flex; flex-wrap: wrap; gap: 7px; margin: 0; padding: 0; }}
  .chips li {{ padding: 4px 11px; border-radius: 9px; border: 1px solid var(--line); background: var(--seg-bg); font: 12.5px ui-monospace, Consolas, monospace; }}
  .list {{ list-style: none; padding: 0; margin: 0; }}
  .list li {{ display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 9px 0; border-bottom: 1px solid var(--line); font-size: 14px; }}
  .list li:last-child {{ border-bottom: none; }}
  .q {{ overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
  .pill {{ font-size: 12px; font-weight: 700; padding: 2px 10px; border-radius: 99px; flex-shrink: 0; color: var(--text); background: color-mix(in srgb, var(--c1) 24%, transparent); }}
  .empty {{ color: var(--muted); margin: 4px 0; }}
  footer {{ margin-top: 26px; text-align: center; color: var(--muted); font-size: 12px; }}
  @media (prefers-reduced-motion: no-preference) {{
    .fill {{ animation: grow .7s cubic-bezier(.2,.8,.2,1); transform-origin: left; }}
    .area, .arc, .cell {{ animation: show .7s ease-out; }}
    body::before {{ animation: drift 24s ease-in-out infinite alternate; }}
    @keyframes drift {{ from {{ transform: translate(-3%, -2%); }} to {{ transform: translate(3%, 3%) scale(1.08); }} }}
    @keyframes grow {{ from {{ transform: scaleX(0); }} }}
    @keyframes show {{ from {{ opacity: 0; }} }}
  }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="brand violet">
      <span class="tile">{_icon("brain")}</span>
      <div>
        <h1>Team Brain MCP — Thống kê sử dụng</h1>
        <div class="meta">{subtitle} · Cập nhật: {esc(str(stats.get("generated_at") or ""))}</div>
      </div>
    </div>
    <div class="actions">
      <div class="seg">
        {_tab("7 ngày", 7)}
        {_tab("30 ngày", 30)}
        {_tab("Tất cả", 0)}
      </div>
      <button type="button" class="btn" id="btn-json">Tải JSON</button>
      <button type="button" class="btn" id="btn-theme" title="Đổi giao diện: Tự động theo máy, Sáng, Tối">🌓 Tự động</button>
      {home_link}
    </div>
  </header>

  <section class="kpis" id="kpis">{part["kpis"]}</section>

  <div class="grid2 first">
    {_panel("green", "check", "Đang tốt", "good-box")}
    {_panel("amber", "alert", "Cần điều chỉnh", "bad-box")}
  </div>

  {_panel("violet", "trend", "Xu hướng lượt gọi 14 ngày gần nhất", "trend-box")}
  <div class="grid2">
    {_panel("blue", "pie", "Tỷ trọng công cụ được gọi", "tools-box")}
    {_panel("cyan", "clock", "Kho được dùng vào lúc nào", "heat-box")}
  </div>

  <div class="part green">{_icon("check")}Được dùng nhiều</div>
  <div class="grid2">
    {_panel("pink", "doc", "Top tài liệu KB nóng nhất", "docs-box", "Ưu tiên kiểm chứng lại nhóm này: sai một chỗ là nhiều người bị ảnh hưởng.")}
    {_panel("green", "bolt", "Top Skills được áp dụng", "skills-box")}
  </div>

  <div class="part amber">{_icon("alert")}Chưa được dùng, hoặc dùng chưa trúng</div>
  <div class="grid2">
    {_panel("violet", "layers", "Mỗi thư mục đã dùng được bao nhiêu", "folders-box", "Số tài liệu đã dùng trên tổng số, thư mục ít dùng nhất ở trên.")}
    {_panel("amber", "sleep", "Tài liệu chưa dùng tới", "unused-docs-box", "Chưa ai mở và chưa lọt vào 3 kết quả đầu của lượt tìm nào trong kỳ.")}
  </div>
  <div class="grid2">
    {_panel("pink", "sleep", "Skill và công cụ chưa dùng tới", "unused-box")}
    {_panel("blue", "hidden", "Hay hiện ra nhưng không ai mở", "skipped-box", "Số lần lọt vào 3 kết quả đầu. Có thể tiêu đề chưa rõ, hoặc tài liệu lọt vào nhầm câu hỏi.")}
  </div>
  <div class="grid2">
    {_panel("cyan", "ask", "Tìm xong không mở tài liệu nào", "not-opened-box", "Không mở gì trong 10 phút sau đó, gần nhất ở trên. Có khi đoạn trích đã đủ trả lời.")}
    {_panel("green", "bolt", "Việc chưa khớp rõ skill nào", "vague-box", "Gợi ý cho skill nên viết thêm hoặc nên sửa when_to_use.")}
  </div>
  <div class="grid2">
    {_panel("amber", "miss", "Câu hỏi trắng tay (Zero-hit)", "zero-box")}
    {_panel("amber", "calendar", "Tài liệu quá hạn (&gt; 90 ngày)", "stale-box")}
  </div>

  <footer>team-brain-mcp · Zero-dependency local analytics · Nhật ký có lưu câu tra cứu, không lưu hội thoại</footer>
</div>
<div id="tip" role="status"></div>
<script id="tb-data" type="application/json">{embedded_json}</script>
<script>
(function () {{
  var data = JSON.parse(document.getElementById("tb-data").textContent || "{{}}");
  var currentDays = "{days}";
  var tabs = document.querySelectorAll(".tab[data-days]");
  tabs.forEach(function (btn) {{
    btn.addEventListener("click", function () {{
      var view = data[btn.getAttribute("data-days")];
      if (!view) return;
      currentDays = btn.getAttribute("data-days");
      tabs.forEach(function (b) {{ b.classList.toggle("active", b === btn); }});
      Object.keys(view.html).forEach(function (id) {{ document.getElementById(id).innerHTML = view.html[id]; }});
      if (location.protocol.indexOf("http") === 0 && history.replaceState) {{
        history.replaceState(null, "", "/stats?days=" + currentDays);
      }}
    }});
  }});
  document.getElementById("btn-json").addEventListener("click", function () {{
    var blob = new Blob([JSON.stringify((data[currentDays] || {{}}).stats || {{}}, null, 2)], {{ type: "application/json;charset=utf-8" }});
    var a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "team-brain-stats-" + (currentDays === "0" ? "all" : currentDays + "d") + ".json";
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () {{ URL.revokeObjectURL(a.href); }}, 1000);
  }});

  var tip = document.getElementById("tip");
  document.addEventListener("pointermove", function (e) {{
    var el = e.target.closest && e.target.closest("[data-tip]");
    tip.style.opacity = el ? 1 : 0;
    if (!el) return;
    tip.textContent = el.getAttribute("data-tip");
    var x = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8);
    tip.style.transform = "translate(" + x + "px," + Math.max(8, e.clientY - tip.offsetHeight - 12) + "px)";
  }});

  // "auto" follows the computer, also when it switches while the page is open.
  var themes = {{ auto: "🌓 Tự động", light: "☀️ Sáng", dark: "🌙 Tối" }}, order = ["auto", "light", "dark"];
  var root = document.documentElement, themeBtn = document.getElementById("btn-theme"), theme = "auto";
  function setTheme(next) {{
    theme = themes[next] ? next : "auto";
    if (theme === "auto") root.removeAttribute("data-theme"); else root.setAttribute("data-theme", theme);
    themeBtn.textContent = themes[theme];
  }}
  try {{ setTheme(localStorage.getItem("tb-theme")); }} catch (e) {{ setTheme("auto"); }}
  themeBtn.addEventListener("click", function () {{
    setTheme(order[(order.indexOf(theme) + 1) % 3]);
    try {{ localStorage.setItem("tb-theme", theme); }} catch (e) {{}}
  }});
}})();
</script>
</body>
</html>
"""
