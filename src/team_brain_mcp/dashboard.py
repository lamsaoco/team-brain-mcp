"""Lightweight, zero-dependency usage analytics collector and HTML/SVG dashboard renderer."""

from __future__ import annotations

import html
import json
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

STALE_AFTER_DAYS = 90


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


def collect_stats(
    data_dir: Path,
    log_path: Path | None,
    days: int = 30,
    catalog: list[dict[str, Any]] | None = None,
    pending_contrib: int = 0,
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

    tool_counts: Counter[str] = Counter()
    day_counts: Counter[str] = Counter()
    doc_counts: Counter[str] = Counter()
    skill_counts: Counter[str] = Counter()
    zero_hit_counter: Counter[str] = Counter()
    search_total = 0
    zero_hit_count = 0

    for dt, entry in filtered:
        tool = str(entry.get("tool") or "").strip()
        if not tool:
            continue
        tool_counts[tool] += 1
        if dt is not None:
            day_counts[dt.strftime("%Y-%m-%d")] += 1

        if tool == "search_knowledge":
            search_total += 1
            hits = entry.get("hits")
            if isinstance(hits, int) and hits == 0:
                zero_hit_count += 1
                q = str(entry.get("query") or "").strip()
                if q:
                    zero_hit_counter[q] += 1
            top = entry.get("top")
            if isinstance(top, list):
                for item in top:
                    item_s = str(item).strip().split("#", 1)[0]
                    if item_s.startswith("knowledge_base/"):
                        doc_counts[item_s] += 1

        doc_id = str(entry.get("doc_id") or "").strip()
        if doc_id:
            if doc_id.startswith("knowledge_base/"):
                doc_counts[doc_id] += 1
            elif doc_id.startswith("skills/"):
                skill_counts[Path(doc_id).stem] += 1

        chunk_id = str(entry.get("chunk_id") or "").strip()
        if chunk_id:
            base_doc = chunk_id.split("#", 1)[0]
            if base_doc.startswith("knowledge_base/"):
                doc_counts[base_doc] += 1
            elif base_doc.startswith("skills/"):
                skill_counts[Path(base_doc).stem] += 1

        if tool == "get_skill":
            picked = entry.get("picked")
            if isinstance(picked, list):
                for name in picked:
                    if str(name).strip():
                        skill_counts[str(name).strip()] += 1
            elif isinstance(picked, str) and picked.strip():
                skill_counts[picked.strip()] += 1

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
    for item in kb_items:
        verified = _parse_date(item.get("last_verified"))
        if verified is None:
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

    accessed_docs = set(doc_counts.keys())
    unread_docs_count = sum(1 for item in kb_items if str(item.get("doc_id")) not in accessed_docs)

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
        "unread_docs_count": unread_docs_count,
        "pending_contrib": int(pending_contrib),
        "daily_series": daily_series,
        "tools": tools,
        "hot_docs": [
            {"doc_id": d, "title": title_by_doc.get(d, ""), "count": c}
            for d, c in doc_counts.most_common(12)
        ],
        "hot_skills": [{"name": s, "count": c} for s, c in skill_counts.most_common(10)],
        "zero_hit_queries": [{"query": q, "count": c} for q, c in zero_hit_counter.most_common(12)],
        "stale_docs": stale_docs[:15],
    }


def _render_svg_trend(series: list[dict[str, Any]]) -> str:
    if not series:
        return '<p class="empty">Chưa có dữ liệu theo ngày.</p>'
    width, height = 640, 150
    pad_l, pad_r, pad_t, pad_b = 12, 12, 18, 28
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    max_val = max((int(p["count"]) for p in series), default=0) or 1
    n = len(series)
    slot = plot_w / n
    bar_w = max(8.0, slot * 0.62)

    bars: list[str] = []
    for i, pt in enumerate(series):
        cnt = int(pt["count"])
        bh = (cnt / max_val) * plot_h if cnt > 0 else 2.0
        x = pad_l + i * slot + (slot - bar_w) / 2
        y = pad_t + plot_h - bh
        d_short = pt["date"][5:]  # MM-DD
        cls = "bar" if cnt > 0 else "bar-zero"
        bars.append(
            f'<g><title>{html.escape(pt["date"])}: {cnt} lượt</title>'
            f'<rect class="{cls}" x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="4" />'
            f'<text class="axis" x="{x + bar_w / 2:.1f}" y="{height - 8}" text-anchor="middle">{html.escape(d_short)}</text>'
            + (
                f'<text class="val" x="{x + bar_w / 2:.1f}" y="{max(11.0, y - 4):.1f}" text-anchor="middle">{cnt}</text>'
                if cnt > 0
                else ""
            )
            + "</g>"
        )

    return (
        f'<svg class="trend" viewBox="0 0 {width} {height}" width="100%" height="{height}" role="img" '
        f'aria-label="Xu hướng truy cập 14 ngày">'
        f'<defs><linearGradient id="barGrad" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="var(--accent)" />'
        f'<stop offset="100%" stop-color="var(--accent-2)" />'
        f'</linearGradient></defs>'
        f'<line class="grid" x1="{pad_l}" y1="{pad_t + plot_h}" x2="{width - pad_r}" y2="{pad_t + plot_h}" />'
        + "".join(bars)
        + "</svg>"
    )


def _render_bars(items: list[dict[str, Any]], label_key: str, max_count: int, sub_key: str = "") -> str:
    if not items:
        return '<p class="empty">Chưa có dữ liệu trong khoảng thời gian này.</p>'
    rows: list[str] = []
    denom = max_count or 1
    for item in items:
        label = html.escape(str(item.get(label_key) or ""))
        sub = html.escape(str(item.get(sub_key) or "")) if sub_key else ""
        cnt = int(item.get("count") or 0)
        pct = max(3.0, min(100.0, (cnt / denom) * 100))
        sub_html = f'<span class="sub">{sub}</span>' if sub else ""
        rows.append(
            f'<div class="meter-row">'
            f'  <div class="meter-head"><span class="label" title="{label}">{label}</span><span class="num">{cnt}</span></div>'
            f'  {sub_html}'
            f'  <div class="track"><div class="fill" style="width:{pct:.1f}%"></div></div>'
            f'</div>'
        )
    return "".join(rows)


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

    tools = stats.get("tools") or []
    hot_docs = stats.get("hot_docs") or []
    hot_skills = stats.get("hot_skills") or []
    zero_hits = stats.get("zero_hit_queries") or []
    stale_docs = stats.get("stale_docs") or []

    def _tab(label: str, value: int) -> str:
        active = "active" if days == value else ""
        return f'<button type="button" class="tab {active}" data-days="{value}">{label}</button>'

    home_link = '<a class="btn" href="/">Hướng dẫn cài</a>' if host else ""
    windows_payload = {str(int(k)): v for k, v in (all_windows or {days: stats}).items()}
    embedded_json = (
        json.dumps(windows_payload, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )

    zero_html = (
        '<ul class="list">'
        + "".join(
            f'<li><span class="q">{esc(str(z["query"]))}</span><span class="pill warn">{int(z["count"])}</span></li>'
            for z in zero_hits
        )
        + "</ul>"
        if zero_hits
        else '<p class="empty">Tuyệt vời — không có câu hỏi nào bị trượt kết quả!</p>'
    )

    stale_html = (
        '<ul class="list">'
        + "".join(
            f'<li><span class="q" title="{esc(str(s["doc_id"]))}">{esc(Path(str(s["doc_id"])).name)}</span>'
            f'<span class="pill muted">{int(s["age_days"])} ngày</span></li>'
            for s in stale_docs
        )
        + "</ul>"
        if stale_docs
        else '<p class="empty">Mọi tài liệu có ngày kiểm chứng đều còn mới (&le; 90 ngày).</p>'
    )

    return f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Team Brain MCP — Thống kê sử dụng</title>
<style>
  :root, :root[data-theme="light"] {{
    --bg: #f8fafc; --bg-glow-1: rgba(79,70,229,.08); --bg-glow-2: rgba(6,182,212,.07);
    --card: #ffffff; --text: #0f172a; --muted: #64748b;
    --line: rgba(15,23,42,.08); --shadow: 0 1px 2px rgba(15,23,42,.04), 0 8px 24px -12px rgba(15,23,42,.10);
    --accent: #4f46e5; --accent-2: #06b6d4; --accent-soft: rgba(79,70,229,.10);
    --ok: #059669; --sky: #0284c7; --warn: #d97706; --warn-bg: rgba(217,119,6,.12);
    --seg-bg: rgba(15,23,42,.05);
  }}
  @media (prefers-color-scheme: dark) {{
    :root:not([data-theme="light"]) {{
      --bg: #090d16; --bg-glow-1: rgba(99,102,241,.18); --bg-glow-2: rgba(34,211,238,.12);
      --card: #111827; --text: #f1f5f9; --muted: #94a3b8;
      --line: rgba(148,163,184,.14); --shadow: 0 1px 2px rgba(0,0,0,.35), 0 10px 30px -12px rgba(0,0,0,.6);
      --accent: #818cf8; --accent-2: #22d3ee; --accent-soft: rgba(129,140,248,.16);
      --ok: #34d399; --sky: #38bdf8; --warn: #fbbf24; --warn-bg: rgba(251,191,36,.15);
      --seg-bg: rgba(148,163,184,.12);
    }}
  }}
  :root[data-theme="dark"] {{
    --bg: #090d16; --bg-glow-1: rgba(99,102,241,.18); --bg-glow-2: rgba(34,211,238,.12);
    --card: #111827; --text: #f1f5f9; --muted: #94a3b8;
    --line: rgba(148,163,184,.14); --shadow: 0 1px 2px rgba(0,0,0,.35), 0 10px 30px -12px rgba(0,0,0,.6);
    --accent: #818cf8; --accent-2: #22d3ee; --accent-soft: rgba(129,140,248,.16);
    --ok: #34d399; --sky: #38bdf8; --warn: #fbbf24; --warn-bg: rgba(251,191,36,.15);
    --seg-bg: rgba(148,163,184,.12);
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; min-height: 100vh;
    font: 14px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif;
    background:
      radial-gradient(900px 420px at 8% -6%, var(--bg-glow-1), transparent 65%),
      radial-gradient(800px 380px at 92% -4%, var(--bg-glow-2), transparent 65%),
      var(--bg);
    color: var(--text);
  }}
  .wrap {{ max-width: 1140px; margin: 0 auto; padding: 28px 18px 44px; }}
  header {{ display: flex; flex-wrap: wrap; gap: 14px; align-items: center; justify-content: space-between; margin-bottom: 22px; }}
  h1 {{
    margin: 0; font-size: 22px; font-weight: 700; letter-spacing: -0.025em;
    background: linear-gradient(95deg, var(--text), var(--accent));
    -webkit-background-clip: text; background-clip: text; color: transparent;
  }}
  .meta {{ color: var(--muted); font-size: 12px; margin-top: 3px; }}
  .actions {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
  .seg {{ display: inline-flex; padding: 3px; border-radius: 10px; background: var(--seg-bg); border: 1px solid var(--line); gap: 2px; }}
  .tab {{
    font: inherit; font-size: 12px; font-weight: 500; padding: 5px 11px;
    border-radius: 7px; border: none; background: transparent; color: var(--muted);
    cursor: pointer; transition: all .15s ease;
  }}
  .tab:hover {{ color: var(--text); }}
  .tab.active {{
    background: linear-gradient(135deg, var(--accent), var(--accent-2));
    color: #fff; font-weight: 600; box-shadow: 0 2px 10px -2px var(--accent);
  }}
  .btn {{
    text-decoration: none; font: inherit; font-size: 12px; font-weight: 500; padding: 6px 12px;
    border-radius: 9px; border: 1px solid var(--line); background: var(--card); color: var(--text);
    cursor: pointer; box-shadow: 0 1px 2px rgba(0,0,0,.04); transition: all .15s ease;
  }}
  .btn:hover {{ border-color: var(--accent); color: var(--accent); }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 14px; margin-bottom: 16px; }}
  .card {{
    background: var(--card); border: 1px solid var(--line); border-radius: 14px; padding: 18px;
    box-shadow: var(--shadow); transition: transform .15s ease, border-color .15s ease;
  }}
  .card:hover {{ border-color: rgba(129,140,248,.35); }}
  .kpi {{ position: relative; overflow: hidden; }}
  .kpi::before {{ content: ""; position: absolute; inset: 0 0 auto 0; height: 3px; background: var(--accent); }}
  .kpi.indigo::before {{ background: linear-gradient(90deg, var(--accent), var(--accent-2)); }}
  .kpi.emerald::before {{ background: var(--ok); }}
  .kpi.sky::before {{ background: var(--sky); }}
  .kpi.amber::before {{ background: var(--warn); }}
  .kpi-label {{ color: var(--muted); font-size: 12px; font-weight: 500; }}
  .kpi-val {{ font-size: 28px; font-weight: 700; margin: 6px 0 2px; letter-spacing: -0.03em; font-variant-numeric: tabular-nums; }}
  .kpi-sub {{ color: var(--muted); font-size: 12px; }}
  h2 {{ margin: 0 0 14px; font-size: 14px; font-weight: 600; letter-spacing: -0.01em; }}
  .grid2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 14px; margin-top: 14px; }}
  .trend .grid {{ stroke: var(--line); stroke-width: 1; }}
  .trend .bar {{ fill: url(#barGrad); }}
  .trend .bar-zero {{ fill: var(--line); }}
  .trend .axis {{ fill: var(--muted); font-size: 10px; }}
  .trend .val {{ fill: var(--text); font-size: 10px; font-weight: 600; }}
  .meter-row {{ margin-bottom: 11px; }}
  .meter-head {{ display: flex; justify-content: space-between; gap: 12px; font-size: 13px; }}
  .label {{ overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 12px; }}
  .sub {{ display: block; color: var(--muted); font-size: 11px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
  .num {{ font-weight: 600; font-variant-numeric: tabular-nums; }}
  .track {{ height: 7px; border-radius: 99px; background: var(--accent-soft); margin-top: 5px; overflow: hidden; }}
  .fill {{ height: 100%; border-radius: 99px; background: linear-gradient(90deg, var(--accent), var(--accent-2)); }}
  .list {{ list-style: none; padding: 0; margin: 0; }}
  .list li {{ display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 8px 0; border-bottom: 1px solid var(--line); font-size: 13px; }}
  .list li:last-child {{ border-bottom: none; }}
  .q {{ overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
  .pill {{ font-size: 11px; font-weight: 600; padding: 2px 9px; border-radius: 99px; flex-shrink: 0; }}
  .pill.warn {{ background: var(--warn-bg); color: var(--warn); }}
  .pill.muted {{ background: var(--accent-soft); color: var(--accent); }}
  .empty {{ color: var(--muted); font-size: 13px; margin: 4px 0; }}
  footer {{ margin-top: 24px; text-align: center; color: var(--muted); font-size: 12px; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>Team Brain MCP — Thống kê sử dụng</h1>
      <div class="meta">{subtitle} · Cập nhật: {esc(str(stats.get("generated_at") or ""))}</div>
    </div>
    <div class="actions">
      <div class="seg">
        {_tab("7 ngày", 7)}
        {_tab("30 ngày", 30)}
        {_tab("Tất cả", 0)}
      </div>
      <button type="button" class="btn" id="btn-json">Tải JSON</button>
      <button type="button" class="btn" id="btn-theme" title="Đổi giao diện Sáng / Tối">🌓</button>
      {home_link}
    </div>
  </header>

  <section class="kpis">
    <div class="card kpi indigo">
      <div class="kpi-label">Tổng lượt gọi tool</div>
      <div class="kpi-val" id="kpi-calls">{int(stats.get("total_calls", 0))}</div>
      <div class="kpi-sub" id="kpi-days">Trên {int(stats.get("unique_days", 0))} ngày có hoạt động</div>
    </div>
    <div class="card kpi emerald">
      <div class="kpi-label">Tỷ lệ tìm thấy (Search Hit Rate)</div>
      <div class="kpi-val" id="kpi-hit" style="color:var(--ok)">{stats.get("hit_rate_pct", 100.0)}%</div>
      <div class="kpi-sub" id="kpi-search-sub">{int(stats.get("search_total", 0))} lượt tìm · {int(stats.get("zero_hit_count", 0))} trắng tay</div>
    </div>
    <div class="card kpi sky">
      <div class="kpi-label">Kho tri thức &amp; Skills</div>
      <div class="kpi-val" id="kpi-kb" style="color:var(--sky)">{int(stats.get("catalog_kb_count", 0))} <span style="font-size:15px;font-weight:500;color:var(--muted)">/ {int(stats.get("catalog_skills_count", 0))} skills</span></div>
      <div class="kpi-sub" id="kpi-unread">{int(stats.get("unread_docs_count", 0))} tài liệu chưa được mở trong kỳ</div>
    </div>
    <div class="card kpi amber">
      <div class="kpi-label">Cần bảo trì</div>
      <div class="kpi-val" id="kpi-pending" style="color:var(--warn)">{int(stats.get("pending_contrib", 0))} <span style="font-size:15px;font-weight:500;color:var(--muted)">đề xuất chờ</span></div>
      <div class="kpi-sub" id="kpi-stale">{len(stale_docs)} tài liệu quá hạn kiểm chứng (&gt;90 ngày)</div>
    </div>
  </section>

  <section class="card">
    <h2>Xu hướng lượt gọi 14 ngày gần nhất</h2>
    <div id="trend-box">{_render_svg_trend(stats.get("daily_series") or [])}</div>
  </section>

  <div class="grid2">
    <section class="card">
      <h2>Top Tools được gọi nhiều nhất</h2>
      <div id="tools-box">{_render_bars(tools[:12], "name", max((int(t["count"]) for t in tools[:12]), default=0))}</div>
    </section>
    <section class="card">
      <h2>Câu hỏi trắng tay (Zero-hit)</h2>
      <div id="zero-box">{zero_html}</div>
    </section>
  </div>

  <div class="grid2">
    <section class="card">
      <h2>Top tài liệu KB nóng nhất (Ưu tiên bảo trì)</h2>
      <div id="docs-box">{_render_bars(hot_docs, "doc_id", max((int(d["count"]) for d in hot_docs), default=0), sub_key="title")}</div>
    </section>
    <section class="card">
      <h2>Top Skills được áp dụng</h2>
      <div id="skills-box">{_render_bars(hot_skills, "name", max((int(s["count"]) for s in hot_skills), default=0))}</div>
    </section>
  </div>

  <div class="grid2">
    <section class="card">
      <h2>Tài liệu quá hạn kiểm chứng (&gt; 90 ngày)</h2>
      <div id="stale-box">{stale_html}</div>
    </section>
    <section class="card">
      <h2>Gợi ý bảo hành nhanh</h2>
      <ul class="list">
        <li><span>Kiểm tra nhóm <b>Zero-hit</b> trước để bổ sung từ đồng nghĩa hoặc tài liệu còn thiếu.</span></li>
        <li><span>Rà soát lại DB đối với <b>Top 10 tài liệu KB nóng nhất</b> định kỳ mỗi tháng.</span></li>
        <li><span>Nếu có tool ít được gọi, xem lại mô tả tool và <code>INSTRUCTIONS.md</code>.</span></li>
      </ul>
    </section>
  </div>

  <footer>team-brain-mcp · Zero-dependency local analytics · Không lưu nội dung hội thoại hay dữ liệu nhạy cảm</footer>
</div>
<script id="tb-data" type="application/json">{embedded_json}</script>
<script>
(function () {{
  var data = JSON.parse(document.getElementById("tb-data").textContent || "{{}}");
  var currentDays = "{days}";
  function esc(s) {{
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {{
      return {{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[c];
    }});
  }}
  function renderBars(items, labelKey, subKey) {{
    if (!items || !items.length) return '<p class="empty">Chưa có dữ liệu trong khoảng thời gian này.</p>';
    var max = items.reduce(function (m, it) {{ return Math.max(m, it.count || 0); }}, 0) || 1;
    return items.map(function (it) {{
      var lbl = esc(it[labelKey] || "");
      var sub = subKey && it[subKey] ? '<span class="sub">' + esc(it[subKey]) + '</span>' : "";
      var cnt = it.count || 0;
      var pct = Math.max(3, Math.min(100, (cnt / max) * 100)).toFixed(1);
      return '<div class="meter-row"><div class="meter-head"><span class="label" title="' + lbl + '">' + lbl +
        '</span><span class="num">' + cnt + '</span></div>' + sub +
        '<div class="track"><div class="fill" style="width:' + pct + '%"></div></div></div>';
    }}).join("");
  }}
  function renderTrend(series) {{
    if (!series || !series.length) return '<p class="empty">Chưa có dữ liệu theo ngày.</p>';
    var w = 640, h = 150, pl = 12, pr = 12, pt = 18, pb = 28;
    var pw = w - pl - pr, ph = h - pt - pb;
    var max = series.reduce(function (m, p) {{ return Math.max(m, p.count || 0); }}, 0) || 1;
    var slot = pw / series.length, bw = Math.max(8, slot * 0.62);
    var out = '<svg class="trend" viewBox="0 0 ' + w + ' ' + h + '" width="100%" height="' + h + '">';
    out += '<defs><linearGradient id="barGrad" x1="0" y1="0" x2="0" y2="1">' +
      '<stop offset="0%" stop-color="var(--accent)" /><stop offset="100%" stop-color="var(--accent-2)" /></linearGradient></defs>';
    out += '<line class="grid" x1="' + pl + '" y1="' + (pt + ph) + '" x2="' + (w - pr) + '" y2="' + (pt + ph) + '" />';
    series.forEach(function (p, i) {{
      var cnt = p.count || 0, bh = cnt > 0 ? (cnt / max) * ph : 2;
      var x = pl + i * slot + (slot - bw) / 2, y = pt + ph - bh;
      out += '<g><title>' + esc(p.date) + ': ' + cnt + ' lượt</title>' +
        '<rect class="' + (cnt > 0 ? "bar" : "bar-zero") + '" x="' + x.toFixed(1) + '" y="' + y.toFixed(1) +
        '" width="' + bw.toFixed(1) + '" height="' + bh.toFixed(1) + '" rx="4" />' +
        '<text class="axis" x="' + (x + bw / 2).toFixed(1) + '" y="' + (h - 8) + '" text-anchor="middle">' + esc(p.date.slice(5)) + '</text>' +
        (cnt > 0 ? '<text class="val" x="' + (x + bw / 2).toFixed(1) + '" y="' + Math.max(11, y - 4).toFixed(1) + '" text-anchor="middle">' + cnt + '</text>' : '') +
        '</g>';
    }});
    return out + '</svg>';
  }}
  function renderView(d) {{
    var s = data[String(d)];
    if (!s) return;
    currentDays = String(d);
    document.querySelectorAll(".tab[data-days]").forEach(function (btn) {{
      btn.classList.toggle("active", btn.getAttribute("data-days") === currentDays);
    }});
    document.getElementById("kpi-calls").textContent = s.total_calls;
    document.getElementById("kpi-days").textContent = "Trên " + s.unique_days + " ngày có hoạt động";
    document.getElementById("kpi-hit").textContent = s.hit_rate_pct + "%";
    document.getElementById("kpi-search-sub").textContent = s.search_total + " lượt tìm · " + s.zero_hit_count + " trắng tay";
    document.getElementById("kpi-kb").innerHTML = s.catalog_kb_count + ' <span style="font-size:15px;font-weight:500;color:var(--muted)">/ ' + s.catalog_skills_count + ' skills</span>';
    document.getElementById("kpi-unread").textContent = s.unread_docs_count + " tài liệu chưa được mở trong kỳ";
    document.getElementById("kpi-pending").innerHTML = s.pending_contrib + ' <span style="font-size:15px;font-weight:500;color:var(--muted)">đề xuất chờ</span>';
    document.getElementById("kpi-stale").textContent = (s.stale_docs || []).length + " tài liệu quá hạn kiểm chứng (>90 ngày)";
    document.getElementById("trend-box").innerHTML = renderTrend(s.daily_series);
    document.getElementById("tools-box").innerHTML = renderBars((s.tools || []).slice(0, 12), "name", "");
    document.getElementById("docs-box").innerHTML = renderBars(s.hot_docs || [], "doc_id", "title");
    document.getElementById("skills-box").innerHTML = renderBars(s.hot_skills || [], "name", "");
    var zh = s.zero_hit_queries || [];
    document.getElementById("zero-box").innerHTML = zh.length
      ? '<ul class="list">' + zh.map(function (z) {{ return '<li><span class="q">' + esc(z.query) + '</span><span class="pill warn">' + z.count + '</span></li>'; }}).join("") + '</ul>'
      : '<p class="empty">Tuyệt vời — không có câu hỏi nào bị trượt kết quả!</p>';
    var st = s.stale_docs || [];
    document.getElementById("stale-box").innerHTML = st.length
      ? '<ul class="list">' + st.map(function (x) {{
          var name = String(x.doc_id || "").split("/").pop();
          return '<li><span class="q" title="' + esc(x.doc_id) + '">' + esc(name) + '</span><span class="pill muted">' + x.age_days + ' ngày</span></li>';
        }}).join("") + '</ul>'
      : '<p class="empty">Mọi tài liệu có ngày kiểm chứng đều còn mới (&le; 90 ngày).</p>';
    if (location.protocol.indexOf("http") === 0 && history.replaceState) {{
      history.replaceState(null, "", "/stats?days=" + currentDays);
    }}
  }}
  document.querySelectorAll(".tab[data-days]").forEach(function (btn) {{
    btn.addEventListener("click", function () {{ renderView(btn.getAttribute("data-days")); }});
  }});
  document.getElementById("btn-json").addEventListener("click", function () {{
    var s = data[currentDays] || {{}};
    var blob = new Blob([JSON.stringify(s, null, 2)], {{ type: "application/json;charset=utf-8" }});
    var a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "team-brain-stats-" + (currentDays === "0" ? "all" : currentDays + "d") + ".json";
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () {{ URL.revokeObjectURL(a.href); }}, 1000);
  }});
  var root = document.documentElement;
  var themeBtn = document.getElementById("btn-theme");
  function setThemeIcon() {{
    var cur = root.getAttribute("data-theme") || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    themeBtn.textContent = cur === "dark" ? "☀️" : "🌙";
  }}
  try {{
    var saved = localStorage.getItem("tb-theme");
    if (saved === "dark" || saved === "light") root.setAttribute("data-theme", saved);
  }} catch (e) {{}}
  setThemeIcon();
  themeBtn.addEventListener("click", function () {{
    var cur = root.getAttribute("data-theme") || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    var next = cur === "dark" ? "light" : "dark";
    root.setAttribute("data-theme", next);
    try {{ localStorage.setItem("tb-theme", next); }} catch (e) {{}}
    setThemeIcon();
  }});
}})();
</script>
</body>
</html>
"""
