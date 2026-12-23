"""Writes the market Reel's index line and caption from the data itself, in Telugu.

Script models can garble big numbers (23 Dec test build: Nifty 25,350 was spoken as "two thousand five hundred
fifty"), so the index levels are never left to them.
"""
import re

ONES = ["", "ఒకటి", "రెండు", "మూడు", "నాలుగు", "ఐదు", "ఆరు", "ఏడు", "ఎనిమిది", "తొమ్మిది", "పది", "పదకొండు",
        "పన్నెండు", "పదమూడు", "పద్నాలుగు", "పదిహేను", "పదహారు", "పదిహేడు", "పద్దెనిమిది", "పంతొమ్మిది"]
TENS = ["", "", "ఇరవై", "ముప్పై", "నలభై", "యాభై", "అరవై", "డెబ్బై", "ఎనభై", "తొంభై"]


def _under_100(n: int) -> str:
    return ONES[n] if n < 20 else " ".join(w for w in (TENS[n // 10], ONES[n % 10]) if w)


def words(n: int) -> str:
    """25350 -> ఇరవై ఐదు వేల మూడు వందల యాభై (whole numbers, 0 to 99,99,999)."""
    if not 0 <= n < 10_000_000:
        raise ValueError(f"number out of range: {n}")
    if n == 0:
        return "సున్నా"
    out = []
    for size, one, many, many_last in ((100_000, "లక్ష", "లక్షల", "లక్షలు"), (1000, "వెయ్యి", "వేల", "వేలు"),
                                       (100, "వంద", "వందల", "వందలు")):
        count, n = divmod(n, size)
        if count == 1:
            out.append(one if not out or size == 100 else f"ఒక {one}")
        elif count:
            out.append(f"{_under_100(count)} {many if n else many_last}")
    if n:
        out.append(_under_100(n))
    return " ".join(out)


def percent(v: float) -> str:
    """-0.45 -> సున్నా పాయింట్ నాలుగు ఐదు శాతం (the sign is said separately)."""
    whole, dec = f"{abs(v):.2f}".split(".")
    dec = dec.rstrip("0")
    text = words(int(whole))
    if dec:
        text += " పాయింట్ " + " ".join(words(int(d)) for d in dec)
    return text + " శాతం"


def _num(v) -> float | None:
    try:
        return float(str(v).replace(",", "").replace("%", ""))
    except ValueError:
        return None


def index_line(market: dict) -> str | None:
    """'At 10:39 Nifty is at ..., down ... percent. Sensex is at ...' or None without a Nifty level."""
    nifty, sensex = market.get("nifty") or {}, market.get("sensex") or {}
    level, pct, other = _num(nifty.get("close")), _num(nifty.get("change_pct")), _num(sensex.get("close"))
    if not level:
        return None
    text = f"నిఫ్టీ {words(round(level))} వద్ద"
    if pct:
        text += f", {percent(pct)} {'లాభంలో' if pct > 0 else 'నష్టంలో'}"
    text += " ఉంది."
    if other:
        text += f" సెన్సెక్స్ {words(round(other))} వద్ద ఉంది."
    at = re.match(r"\s*(\d{1,2}):(\d{2})", str(market.get("as_of_ist") or ""))
    if at:
        hour, minute = int(at[1]), int(at[2])
        when = f"{words(hour)} గంటల {words(minute)} నిమిషాలకు" if minute else f"{words(hour)} గంటలకు"
        text = f"{when} {text}"
    return text


def _moves(items, n: int = 2) -> str:
    rows = [(i.get("name"), _num(i.get("change_pct"))) for i in items or [] if isinstance(i, dict)]
    return ", ".join(f"{name} {v:+.2f}%" for name, v in rows[:n] if name and v is not None)


def caption(market: dict) -> str:
    lines = []
    levels = []
    for key, name in (("nifty", "నిఫ్టీ"), ("sensex", "సెన్సెక్స్")):
        d = market.get(key) or {}
        level, pct = _num(d.get("close")), _num(d.get("change_pct"))
        if level:
            levels.append(f"{name} {level:,.0f}" + (f" ({pct:+.2f}%)" if pct is not None else ""))
    at = market.get("as_of_ist")
    lines.append("📊 " + " • ".join(levels) + (f" ({at})" if at else ""))
    sectors = sorted((s for s in market.get("sectors") or [] if isinstance(s, dict) and _num(s.get("change_pct")) is not None),
                     key=lambda s: _num(s["change_pct"]), reverse=True)
    if len(sectors) > 1:
        lines.append(f"రంగాలు: {_moves([sectors[0], sectors[-1]])}")
    movers = ", ".join(m for m in (_moves(market.get("gainers"), 1), _moves(market.get("losers"), 1)) if m)
    if movers:
        lines.append(f"స్టాక్స్: {movers}")
    lines.append("Not financial advice.")
    return "\n".join(lines)


def apply(script: dict) -> dict:
    """Puts the code-written index line and caption into the script, in place of the model's."""
    market = script.get("market") or {}
    text = index_line(market)
    if not text:
        return script
    lines = script["lines"]
    at = [i for i, l in enumerate(lines) if i and l.get("card") == "indices"]
    line = dict(lines[at[0]]) if at else {"footage_query": "stock market chart"}
    line.update(text=text, highlight="", card="indices")
    kept = [l for i, l in enumerate(lines) if i not in at]
    script["lines"] = kept[:1] + [line] + kept[1:]
    script["caption"] = caption(market)
    return script
