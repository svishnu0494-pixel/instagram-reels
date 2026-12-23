"""Market numbers straight from Yahoo Finance's public chart feed: no AI, no key, no quota.

Backup for the 10 AM market Reel when Gemini's web search is refused (22 and 23 Dec: error 429). It has index,
sector, mover, VIX, crude and rupee numbers. It has no MCX gold, retail gold, FII/DII flows or news reasons, so
those stay null and the script skips them; gold and silver come as international dollar prices instead.
"""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

IST = ZoneInfo("Asia/Kolkata")
HOSTS = ("query1.finance.yahoo.com", "query2.finance.yahoo.com")
SECTORS = {"Nifty Bank": "^NSEBANK", "Nifty IT": "^CNXIT", "Nifty Auto": "^CNXAUTO", "Nifty Pharma": "^CNXPHARMA",
           "Nifty FMCG": "^CNXFMCG", "Nifty Metal": "^CNXMETAL", "Nifty Realty": "^CNXREALTY",
           "Nifty Energy": "^CNXENERGY", "Nifty PSU Bank": "^CNXPSUBANK", "Nifty Media": "^CNXMEDIA"}
# Large NSE companies (index membership changes twice a year, so the Reel calls them big stocks, not Nifty 50).
STOCKS = {"Reliance": "RELIANCE", "HDFC Bank": "HDFCBANK", "ICICI Bank": "ICICIBANK", "SBI": "SBIN",
          "Axis Bank": "AXISBANK", "Kotak Bank": "KOTAKBANK", "TCS": "TCS", "Infosys": "INFY", "Wipro": "WIPRO",
          "HCL Tech": "HCLTECH", "Tech Mahindra": "TECHM", "Airtel": "BHARTIARTL", "ITC": "ITC",
          "Hindustan Unilever": "HINDUNILVR", "Nestle India": "NESTLEIND", "L&T": "LT", "Maruti": "MARUTI",
          "Mahindra": "M&M", "Bajaj Auto": "BAJAJ-AUTO", "Eicher Motors": "EICHERMOT", "Hero MotoCorp": "HEROMOTOCO",
          "Bajaj Finance": "BAJFINANCE", "Bajaj Finserv": "BAJAJFINSV", "Shriram Finance": "SHRIRAMFIN",
          "HDFC Life": "HDFCLIFE", "SBI Life": "SBILIFE", "Jio Financial": "JIOFIN", "Sun Pharma": "SUNPHARMA",
          "Cipla": "CIPLA", "Dr Reddy's": "DRREDDY", "Apollo Hospitals": "APOLLOHOSP", "Titan": "TITAN",
          "Trent": "TRENT", "Asian Paints": "ASIANPAINT", "UltraTech Cement": "ULTRACEMCO", "Grasim": "GRASIM",
          "Tata Steel": "TATASTEEL", "JSW Steel": "JSWSTEEL", "Hindalco": "HINDALCO", "Coal India": "COALINDIA",
          "ONGC": "ONGC", "NTPC": "NTPC", "Power Grid": "POWERGRID", "Adani Ports": "ADANIPORTS",
          "Adani Enterprises": "ADANIENT", "Bharat Electronics": "BEL", "Tata Consumer": "TATACONSUM",
          "IndiGo": "INDIGO"}


def _quote(symbol: str) -> dict | None:
    """Latest price, previous close, open and time for one symbol; None if Yahoo has nothing usable."""
    for host in HOSTS:
        try:
            r = requests.get(f"https://{host}/v8/finance/chart/{requests.utils.quote(symbol)}",
                             params={"range": "1d", "interval": "5m"}, timeout=15,
                             headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            res = r.json()["chart"]["result"][0]
            meta = res["meta"]
            price, prev = meta["regularMarketPrice"], meta.get("chartPreviousClose") or meta["previousClose"]
            opens = [o for o in (res["indicators"]["quote"][0].get("open") or []) if o]
            return {"price": round(price, 2), "prev": round(prev, 2), "open": round(opens[0], 2) if opens else None,
                    "pct": round(100 * (price - prev) / prev, 2),
                    "at": datetime.fromtimestamp(meta["regularMarketTime"], IST)}
        except (requests.RequestException, KeyError, IndexError, TypeError, ValueError, ZeroDivisionError):
            continue
    return None


def market_json() -> str:
    """Today's numbers in the same JSON shape as the web-search lookup. Raises if today's index levels are missing."""
    now = datetime.now(IST)
    symbols = ["^NSEI", "^BSESN", "^INDIAVIX", "BZ=F", "INR=X", "GC=F", "SI=F", *SECTORS.values(),
               *(f"{s}.NS" for s in STOCKS.values())]
    with ThreadPoolExecutor(6) as pool:
        quotes = dict(zip(symbols, pool.map(_quote, symbols)))

    def today(symbol: str) -> dict | None:  # Indian symbols must have traded today, or it is yesterday's number
        q = quotes.get(symbol)
        return q if q and q["at"].date() == now.date() else None

    nifty, sensex = today("^NSEI"), today("^BSESN")
    if not nifty or not sensex:
        raise RuntimeError("no Nifty/Sensex level from today (market holiday, or the feed is down)")

    def index(q: dict) -> dict:
        return {"prev_close": q["prev"], "prev_date": None, "open": q["open"], "close": q["price"], "change_pct": q["pct"]}

    def field(q: dict | None, key: str):
        return q[key] if q else None

    stocks = sorted(({"name": n, "change_pct": q["pct"], "reason": None}
                     for n, s in STOCKS.items() if (q := today(f"{s}.NS"))), key=lambda x: x["change_pct"], reverse=True)
    data = {
        "as_of_ist": f"{nifty['at']:%I:%M %p}".lstrip("0"), "nifty": index(nifty), "sensex": index(sensex),
        "sectors": [{"name": n, "change_pct": q["pct"]} for n, s in SECTORS.items() if (q := today(s))],
        "gainers": [s for s in stocks if s["change_pct"] > 0][:3],
        "losers": [s for s in reversed(stocks) if s["change_pct"] < 0][:3],
        "volume_movers": [], "advances": None, "declines": None, "india_vix_pct": field(today("^INDIAVIX"), "pct"),
        "fii_net_cr": None, "dii_net_cr": None, "brent_usd": field(quotes["BZ=F"], "price"),
        "usd_inr": field(quotes["INR=X"], "price"), "key_events_today": [],
        "mcx_gold_10g_inr": None, "mcx_gold_change_inr": None, "mcx_silver_kg_inr": None, "mcx_silver_change_inr": None,
        "mcx_time_ist": None, "gold_24k_10g_inr": None, "gold_22k_10g_inr": None, "gold_source": None,
        "intl_gold_usd_per_ounce": field(quotes["GC=F"], "price"), "intl_gold_change_pct": field(quotes["GC=F"], "pct"),
        "intl_silver_usd_per_ounce": field(quotes["SI=F"], "price"), "intl_silver_change_pct": field(quotes["SI=F"], "pct"),
        "notes": "Gainers and losers are among big NSE companies, not the whole market.", "sources": ["Yahoo Finance"],
    }
    return json.dumps(data, ensure_ascii=False)
