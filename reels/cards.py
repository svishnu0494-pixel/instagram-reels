"""On-screen info cards for the market Reel (gold, silver, indices, and a bar chart of today's moves).
Drawn as SVG and rasterised with rsvg-convert, so Telugu text is shaped properly."""
import subprocess
from html import escape
from pathlib import Path

FONT = "Noto Sans Telugu, Noto Sans, DejaVu Sans, sans-serif"
UP, DOWN, FLAT = "#22c55e", "#ef4444", "#e5e7eb"


def _num(v):
    try:
        return float(str(v).replace(",", "").replace("₹", "").strip())
    except (TypeError, ValueError):
        return None


def inr(v: float) -> str:
    """Indian digit grouping: 128500 -> 1,28,500."""
    s = f"{abs(round(v)):d}"
    head, tail = s[:-3], s[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ("-" if v < 0 else "") + "₹" + ",".join(groups + [tail]) if groups else ("-" if v < 0 else "") + "₹" + tail


def _arrow(change):
    if change is None:
        return "", FLAT
    return ("▲ " if change > 0 else "▼ " if change < 0 else "", UP if change > 0 else DOWN if change < 0 else FLAT)


def _panel(w: int, h: int, accent: str, body: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
            f'<rect x="6" y="6" width="{w - 12}" height="{h - 12}" rx="36" fill="#0b1020" fill-opacity="0.82" '
            f'stroke="{accent}" stroke-width="8"/>{body}</svg>')


def _text(x, y, txt, size, color="#fff", weight="bold", anchor="middle"):
    return (f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
            f'fill="{color}" text-anchor="{anchor}">{escape(txt)}</text>')


def _price_card(title: str, rows: list[tuple[str, float | None]], change: float | None, unit_note: str, accent: str) -> str:
    w, h = 940, 300 + 150 * len(rows)
    body = _text(w / 2, 110, title, 64, accent)
    y = 230
    for label, value in rows:
        body += _text(70, y, label, 50, "#cbd5e1", "bold", "start")
        body += _text(w - 70, y, inr(value) if value is not None else "-", 76, "#fff", "bold", "end")
        y += 150
    arrow, color = _arrow(change)
    if change is not None and round(change) == 0:
        body += _text(w / 2, y - 10, "నిన్నటితో పోలిస్తే మార్పు లేదు", 50, FLAT)
    elif change is not None:
        body += _text(w / 2, y - 10, f"{arrow}{inr(abs(change))} {unit_note}", 50, color)
    return _panel(w, h, accent, body)


def _indices_card(m: dict) -> str:
    w, h = 940, 560
    body = _text(w / 2, 110, "స్టాక్ మార్కెట్", 64, "#60a5fa")
    y = 240
    for key, label in (("nifty", "నిఫ్టీ 50"), ("sensex", "సెన్సెక్స్")):
        d = m.get(key) or {}
        close, pct = _num(d.get("close")), _num(d.get("change_pct"))
        arrow, color = _arrow(pct)
        body += _text(70, y, label, 54, "#cbd5e1", "bold", "start")
        body += _text(w - 70, y, f"{close:,.0f}" if close is not None else "-", 70, "#fff", "bold", "end")
        if pct is not None:
            body += _text(w - 70, y + 66, f"{arrow}{abs(pct):.2f}%", 48, color, "bold", "end")
        y += 170
    return _panel(w, h, "#60a5fa", body)


def _summary_chart(m: dict) -> str:
    items = []
    for key, label in (("nifty", "నిఫ్టీ"), ("sensex", "సెన్సెక్స్")):
        items.append((label, _num((m.get(key) or {}).get("change_pct"))))
    mcx = m.get("mcx_gold_10g_inr") is not None
    pairs = ((("mcx_gold_10g_inr", "mcx_gold_change_inr", "బంగారం"), ("mcx_silver_kg_inr", "mcx_silver_change_inr", "వెండి"))
             if mcx else (("gold_24k_10g_inr", "gold_change_inr", "బంగారం"), ("silver_kg_inr", "silver_change_inr", "వెండి")))
    for price, change, label in pairs:
        p, c = _num(m.get(price)), _num(m.get(change))
        items.append((label, 100 * c / (p - c) if p and c is not None and p - c else None))
    items = [(l, v) for l, v in items if v is not None]
    if not items:
        return ""
    w, row = 940, 120
    h = 190 + row * len(items)
    biggest = max(abs(v) for _, v in items) or 1
    mid, half = 540, 190
    body = _text(w / 2, 100, "ఈరోజు మార్పు (%)", 60, "#facc15")
    body += f'<line x1="{mid}" y1="140" x2="{mid}" y2="{h - 40}" stroke="#94a3b8" stroke-width="4"/>'
    y = 170
    for label, v in items:
        length = max(8, half * abs(v) / biggest)
        color = UP if v >= 0 else DOWN
        x = mid if v >= 0 else mid - length
        body += _text(60, y + 62, label, 48, "#fff", "bold", "start")
        body += f'<rect x="{x:.0f}" y="{y + 20}" width="{length:.0f}" height="64" rx="12" fill="{color}"/>'
        tx = mid + length + 14 if v >= 0 else mid - length - 14
        body += _text(tx, y + 66, f"{v:+.2f}%", 40, color, "bold", "start" if v >= 0 else "end")
        y += row
    return _panel(w, h, "#facc15", body)


def _sectors_chart(m: dict) -> str:
    """Top 3 gaining and top 3 losing sectors, as bars (live % change)."""
    rows = [(str(x.get("name", "")).replace("Nifty ", "").strip(), _num(x.get("change_pct")))
            for x in (m.get("sectors") or []) if isinstance(x, dict)]
    rows = sorted([r for r in rows if r[0] and r[1] is not None], key=lambda r: r[1], reverse=True)
    if len(rows) > 6:
        rows = rows[:3] + rows[-3:]
    if not rows:
        return ""
    w, row = 940, 110
    h = 190 + row * len(rows)
    biggest = max(abs(v) for _, v in rows) or 1
    mid, half = 560, 200
    body = _text(w / 2, 100, "రంగాల వారీగా మార్పు (%)", 56, "#a78bfa")
    body += f'<line x1="{mid}" y1="140" x2="{mid}" y2="{h - 40}" stroke="#94a3b8" stroke-width="4"/>'
    y = 165
    for label, v in rows:
        length = max(8, half * abs(v) / biggest)
        color = UP if v >= 0 else DOWN
        x = mid if v >= 0 else mid - length
        body += _text(50, y + 58, label[:12], 44, "#fff", "bold", "start")
        body += f'<rect x="{x:.0f}" y="{y + 18}" width="{length:.0f}" height="58" rx="12" fill="{color}"/>'
        tx = mid + length + 12 if v >= 0 else mid - length - 12
        body += _text(tx, y + 60, f"{v:+.2f}%", 38, color, "bold", "start" if v >= 0 else "end")
        y += row
    return _panel(w, h, "#a78bfa", body)


def _scoreboard(m: dict) -> str:
    c = m["cricket"]
    w, h = 940, 700
    body = _text(w / 2, 105, c["title"], 54, "#38bdf8")
    y = 250
    for name, score, overs, win in c["teams"]:
        body += _text(70, y, name, 58, "#fff" if win else "#cbd5e1", "bold", "start")
        body += _text(w - 70, y, score, 76, UP if win else "#fff", "bold", "end")
        body += _text(w - 70, y + 56, overs, 38, "#94a3b8", "bold", "end")
        y += 160
    body += _text(w / 2, y + 10, c["result"], 50, "#facc15")
    body += _text(w / 2, y + 80, c.get("result2", ""), 46, "#e5e7eb")
    return _panel(w, h, "#38bdf8", body)


def _batters(m: dict) -> str:
    rows = m["cricket"]["batters"]
    w, row = 940, 120
    h = 190 + row * len(rows)
    biggest = max(r[1] for r in rows)
    body = _text(w / 2, 100, m["cricket"]["batters_title"], 56, "#facc15")
    y = 170
    for label, runs, balls in rows:
        length = max(8, 330 * runs / biggest)
        body += _text(50, y + 62, label, 46, "#fff", "bold", "start")
        body += f'<rect x="330" y="{y + 20}" width="{length:.0f}" height="64" rx="12" fill="{UP}"/>'
        body += _text(330 + length + 14, y + 66, f"{runs} ({balls})", 40, UP, "bold", "start")
        y += row
    return _panel(w, h, "#facc15", body)


def card_svg(kind: str, m: dict) -> str:
    if kind == "gold":
        if m.get("mcx_gold_10g_inr") is not None:  # live MCX price + its change; retail rates as price only
            return _price_card("బంగారం ధర (10 గ్రాములు)", [("MCX", _num(m.get("mcx_gold_10g_inr"))),
                                                         ("24K", _num(m.get("gold_24k_10g_inr"))),
                                                         ("22K", _num(m.get("gold_22k_10g_inr")))],
                               _num(m.get("mcx_gold_change_inr")), "MCX, నిన్నటితో పోలిస్తే", "#facc15")
        return _price_card("బంగారం ధర (10 గ్రాములు)", [("24K", _num(m.get("gold_24k_10g_inr"))),
                                                     ("22K", _num(m.get("gold_22k_10g_inr")))],
                           _num(m.get("gold_change_inr")), "నిన్నటితో పోలిస్తే", "#facc15")
    if kind == "silver":
        if m.get("mcx_silver_kg_inr") is not None:
            return _price_card("వెండి ధర (1 కేజీ)", [("MCX", _num(m.get("mcx_silver_kg_inr")))],
                               _num(m.get("mcx_silver_change_inr")), "MCX, నిన్నటితో పోలిస్తే", "#cbd5e1")
        return _price_card("వెండి ధర (1 కేజీ)", [("వెండి", _num(m.get("silver_kg_inr")))],
                           _num(m.get("silver_change_inr")), "నిన్నటితో పోలిస్తే", "#cbd5e1")
    if kind == "indices":
        return _indices_card(m)
    if kind == "summary":
        return _summary_chart(m)
    if kind == "scoreboard":
        return _scoreboard(m)
    if kind == "batters":
        return _batters(m)
    if kind == "sectors":
        return _sectors_chart(m)
    return ""


def render_card(kind: str, market: dict, out: Path, width: int) -> Path | None:
    if not market or kind in (None, "", "none"):
        return None
    try:
        src = card_svg(kind, market)
    except Exception as e:  # bad numbers: show the photo without a card rather than fail the post
        print(f"WARNING: could not draw {kind} card: {e}")
        return None
    if not src:
        return None
    svg = out.with_suffix(".svg")
    svg.write_text(src, encoding="utf-8")
    subprocess.run(["rsvg-convert", "-w", str(width), "-o", str(out), str(svg)], check=True)
    return out
