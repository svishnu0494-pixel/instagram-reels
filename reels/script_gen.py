"""Writes a short, hook-first Reel script with Claude."""
import json

import anthropic

SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "description": "Internal title, under 8 words"},
        "hook": {"type": "string", "description": "First line spoken, under 12 words, creates curiosity in the first 2 seconds"},
        "lines": {
            "type": "array",
            "description": "Every spoken line in order, starting with the hook and ending with the payoff. Do NOT add a share/comment/follow line: it is appended automatically.",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "One spoken sentence, under 18 words"},
                    "highlight": {"type": "string", "description": "The single most important word or number in this line, copied exactly as written in text (shown big and yellow on screen). Empty string if none."},
                    "footage_query": {"type": "string", "description": "2-4 word stock-photo search query IN ENGLISH that visually matches this line, e.g. 'galaxy stars night'"},
                },
                "required": ["text", "highlight", "footage_query"],
                "additionalProperties": False,
            },
        },
        "cover_title": {"type": "string", "description": "Bold thumbnail headline in the reel's language, 2-5 words, curiosity-driven (shown big on the Reel's cover)"},
        "caption": {"type": "string", "description": "Instagram caption in the reel's language: 1-2 punchy sentences plus a question that invites comments. No hashtags."},
        "hashtags": {"type": "array", "items": {"type": "string"}, "description": "Relevant hashtags without the # sign, written in English letters (e.g. telugu, telugufacts)"},
        "sources": {"type": "array", "items": {"type": "string"}, "description": "Where the fact can be verified (publication or institution)"},
    },
    "required": ["title", "cover_title", "hook", "lines", "caption", "hashtags", "sources"],
    "additionalProperties": False,
}

SYSTEM = """You write faceless short-form video scripts for Instagram Reels.
What makes these reels perform:
- The first line is a pattern-interrupt hook that makes the viewer need the payoff ("You've been breathing wrong your whole life.").
- Every line earns the next one; no filler, no greetings, no "in this video".
- Plain spoken language, short sentences, one idea per line.
- End on a satisfying payoff. The share/comment/follow call to action is added after your last line automatically, so do not write one.
- Loopable endings that flow back into the hook are a bonus.
Rules you must follow:
- Only state facts that are true and well documented. If a popular "fact" is a myth, do not use it. Give real sources.
- No medical, financial or legal advice framed as instructions; no fear-mongering or misleading clickbait.
- Nothing that infringes on anyone's copyright or trademark; do not quote song lyrics or long passages.
- Respect Instagram's Community Guidelines."""


def _wps(cfg: dict) -> float:
    """Spoken words per second (Telugu words are long, so fewer per second than English)."""
    return 2.6 if cfg.get("language", "English").lower() == "english" else 1.7


def _lang(cfg: dict) -> str:
    """Language instructions added to every script request."""
    lang = cfg.get("language", "English")
    if lang.lower() == "english":
        return "Language: English."
    return (f"Language: write every spoken line, the hook, and the caption in {lang}. "
            f"{cfg.get('language_style', '')} "
            "Keep footage_query and hashtags in English letters. Title can be English.")


def _ask(cfg: dict, system: str, prompt: str, schema: dict) -> dict:
    """Free Gemini first; Claude (cheapest model) only if Gemini fails and Anthropic credits remain."""
    if cfg.get("script_provider", "gemini") == "gemini":
        from .config import env
        from .gemini import ask_json
        if env("GEMINI_API_KEY", required=False):
            try:
                return ask_json(cfg.get("gemini_model", "gemini-3.8-flash"), system, prompt, schema)
            except Exception as e:
                print(f"WARNING: Gemini failed ({e}); trying Claude.")
        else:
            print("WARNING: GEMINI_API_KEY not set; using Claude.")
    return _ask_claude(cfg, system, prompt, schema)


def _ask_claude(cfg: dict, system: str, prompt: str, schema: dict) -> dict:
    client = anthropic.Anthropic()
    response = client.beta.messages.create(
        model=cfg["claude_model"],
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=system,
        output_config=({"format": {"type": "json_schema", "schema": schema}} if "haiku" in cfg["claude_model"] else
                       {"effort": cfg.get("effort", "medium"), "format": {"type": "json_schema", "schema": schema}}),
        messages=[{"role": "user", "content": prompt}],
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("Claude declined this request; try again.")
    text = next(b.text for b in response.content if b.type == "text")
    return json.loads(text)


def generate_script(cfg: dict, pillar: str, avoid_titles: list[str]) -> dict:
    words = int(cfg["target_seconds"] * _wps(cfg))
    avoid = "\n".join(f"- {t}" for t in avoid_titles) or "(none yet)"
    prompt = (
        f"Channel niche: {cfg['niche']}\n"
        f"Audience: {cfg['audience']}\n"
        f"{_lang(cfg)}\n"
        f"Today's content pillar: {pillar}\n"
        f"Length: about {words} spoken words ({cfg['target_seconds']} seconds), 8-12 lines. Hard limit: {cfg.get('max_seconds', 85) - 15} seconds spoken.\n"
        f"Give exactly {cfg['hashtag_count']} hashtags, mixing niche and broad.\n"
        f"Do not repeat any of these recent topics:\n{avoid}\n\n"
        "Write one Reel script."
    )
    script = _ask(cfg, SYSTEM, prompt, SCHEMA)
    if not script["lines"]:
        raise RuntimeError("Script came back with no lines.")
    return script


# ---------------- Story series (one part a day) ----------------
PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "description": "Series title, under 6 words"},
        "title_en": {"type": "string", "description": "The series title in English"},
        "moral": {"type": "string", "description": "The lesson the whole story builds to"},
        "characters": {"type": "string", "description": "Main characters with names and one-line descriptions"},
        "parts": {
            "type": "array",
            "description": "One entry per daily part, in order",
            "items": {"type": "object",
                      "properties": {"summary": {"type": "string", "description": "What happens in this part, 2-3 sentences, ending on a hook"},
                                     "summary_en": {"type": "string", "description": "The same summary in English, 1-2 sentences"}},
                      "required": ["summary", "summary_en"], "additionalProperties": False},
        },
    },
    "required": ["title", "title_en", "moral", "characters", "parts"],
    "additionalProperties": False,
}

STORY_SYSTEM = """You tell serialized stories as faceless Instagram Reels, one short part per day, for a Telugu audience.
When a traditional folk-tale source is given (e.g. Tenali Ramakrishna, Paramanandayya Sishyula Kathalu), retell
the well-known traditional tales faithfully in your own words, keeping their wit, humour and moral; do not invent
facts about real historical people beyond the traditional tales, and do not copy any modern book, film or TV
adaptation. Otherwise write original, warm, inspiring stories. Each part must work for someone who only sees that
part, while rewarding daily followers. Respect Instagram's Community Guidelines."""


def generate_series_plan(cfg: dict, min_parts: int, max_parts: int, avoid_titles: list[str]) -> dict:
    avoid = "\n".join(f"- {t}" for t in avoid_titles) or "(none yet)"
    sources = cfg.get("series_sources") or []
    if sources:  # rotate through the chosen folk-tale collections
        source = sources[len(avoid_titles) % len(sources)]
        what = (f"Plan a new series retelling traditional tales from: {source}. Pick one well-known tale (or a few "
                f"connected well-known tales) and tell it in {min_parts} to {max_parts} daily parts. Each part has a "
                "clear scene and a funny or clever moment; every part except the last ends with a hook that makes "
                "viewers want the next part; the last part lands the moral. The series title should name the hero "
                "(e.g. 'Tenali Ramakrishna: ...'). ")
    else:
        what = (f"Plan a new original moral/motivational story told in {min_parts} to {max_parts} daily parts. "
                "Every part except the last ends on a cliffhanger; the last part lands the moral. ")
    prompt = (
        f"Audience: {cfg['audience']}\n{_lang(cfg)}\n{what}\n"
        f"Do not reuse these earlier series:\n{avoid}"
    )
    plan = _ask(cfg, STORY_SYSTEM, prompt, PLAN_SCHEMA)
    plan["parts"] = plan["parts"][:max_parts]
    if len(plan["parts"]) < min_parts:
        raise RuntimeError("Story plan came back too short.")
    return plan


def generate_series_part(cfg: dict, plan: dict, part: int) -> dict:
    total = len(plan["parts"])
    outline = "\n".join(f"Part {i + 1}: {p['summary']}" for i, p in enumerate(plan["parts"]))
    words = int(cfg.get("series_target_seconds", 35) * _wps(cfg))
    n_lines = max(10, round(cfg.get("series_target_seconds", 35) / 5))
    last = part == total
    prompt = (
        f"Series: {plan['title']}\nMoral: {plan['moral']}\nCharacters: {plan['characters']}\n"
        f"Full outline:\n{outline}\n\n"
        f"Write the Reel script for PART {part} of {total} only.\n"
        f"- The first spoken line starts with \"Part {part}.\" (in the reel's language) and is a strong hook"
        + (" that sets up the story." if part == 1 else ", followed by a one-line recap of what happened so far.") + "\n"
        + ("- End by stating the moral in one memorable line.\n" if last else
           "- End on the cliffhanger (the 'follow for the next part' line is added automatically).\n")
        + f"- About {words} spoken words, {n_lines - 2}-{n_lines + 2} lines of about 5 seconds each, with dialogue between "
          f"the characters (under {cfg.get('series_max_seconds', 95) - 10} seconds spoken). {_lang(cfg)}\n"
        "- footage_query should describe a visual mood or scene (stock photos), not named characters; for "
        "Tenali/Paramanandayya tales prefer 'hampi ruins', 'ancient indian palace', 'indian village', 'temple', 'royal court'. These tales are set centuries ago: only old-world scenes (stone, temples, villages, oil lamps), never modern objects or cities.\n"
        f"- Caption starts with \"{plan['title']} (Part {part}/{total})\". Give exactly {cfg['hashtag_count']} hashtags.\n"
        "- sources: write [\"Original story\"]."
    )
    script = _ask(cfg, STORY_SYSTEM, prompt, SCHEMA)
    script["title"] = f"{plan['title']} part {part}"
    script["series"] = {"title": plan["title"], "part": part, "total": total}
    return script


# ---------------- Morning markets post (live data via Claude web search) ----------------
MARKET_SYSTEM = """You write a daily morning market Reel for Indian viewers: what happened in the last session, and what the
early cues suggest for today.
Strict rules:
- Report only the numbers given to you; never invent or estimate a figure.
- The outlook is about cues, never certainty: say what GIFT Nifty, global markets, crude, the rupee and FII flows
  point to ("GIFT Nifty indicates a higher start", "could stay in focus"), with the reason. Never say the market or a stock
  WILL go up or down, and never call it a prediction.
- Always give GIFT Nifty with its number and the time it was seen (e.g. "GIFT Nifty around 26,050 at 7:30 AM, about
  60 points above Friday's close"). If no GIFT Nifty figure from this morning is given, don't talk about the open.
- If the cues disagree (e.g. GIFT Nifty up but crude rising, FIIs selling or Asia weak), say the cues are mixed and
  name both sides; don't pick a direction. Add one short line that the opening can differ from GIFT Nifty's signal.
- No buy/sell/hold calls, no price targets, no stock tips. Calm, plain language.
- Say clearly which date the last close is from (e.g. Friday's close on a Monday).
- The last spoken line says this is information only, not financial advice.
Respect Instagram's Community Guidelines."""


CARD_KINDS = ["none", "summary", "indices", "gold", "silver"]


def _market_schema() -> dict:
    import copy
    schema = copy.deepcopy(SCHEMA)
    item = schema["properties"]["lines"]["items"]
    item["properties"]["card"] = {
        "type": "string", "enum": CARD_KINDS,
        "description": "On-screen info card for this line: summary = bar chart of today's % moves (use on the hook), "
                       "indices = Nifty/Sensex card, gold = India gold price card, silver = India silver price card, none = photo only",
    }
    item["required"] = item["required"] + ["card"]
    return schema


def _parse_json(text: str) -> dict:
    import re
    m = re.search(r"\{.*\}", text, re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except ValueError:
        return {}


def fetch_market_data(cfg: dict, today: str) -> str:
    """Looks up the latest Indian market numbers with a web-search-grounded model. Returns JSON text."""
    question = (
            f"Today is {today} (India time). Using web search on reliable financial news sites, find:\n"
            "1. The latest close and daily % change of Nifty 50 and Sensex (say which date the close is from).\n"
            "2. Today's gold price in India (24K and 22K per 10 g, INR) and silver price (per kg, INR), plus the change in rupees vs yesterday.\n"
            "3. The top 2 Nifty 50 gainers and top 2 losers of the last session with their % change, and why if reported.\n"
            "4. This morning's early cues for Indian markets: GIFT Nifty's latest level THIS MORNING (with the IST time of "
            "that quote; use only a quote from today after 6 AM IST, else null) and what it indicates for Nifty's open "
            "(points and direction vs the last Nifty close), the last close % change of Dow Jones, S&P 500 and Nasdaq, how Asian markets "
            "(Nikkei, Hang Seng) are trading this morning, Brent crude price and change, USD/INR, and FII and DII net buying/"
            "selling in crore rupees for the last session.\n"
            "5. Two or three Indian stocks likely to be in focus today because of fresh news (results, orders, deals, "
            "regulatory news), with the one-line reason.\n"
            "Cross-check numbers across at least two sources. Reply with JSON only, exactly these keys (numbers as plain "
            "numbers, null if not found): {\"nifty\": {\"close\": n, \"change_pct\": n, \"date\": \"...\"}, "
            "\"sensex\": {\"close\": n, \"change_pct\": n, \"date\": \"...\"}, \"gold_24k_10g_inr\": n, "
            "\"gold_22k_10g_inr\": n, \"gold_change_inr\": n, \"silver_kg_inr\": n, \"silver_change_inr\": n, "
            "\"gainers\": [{\"name\": \"...\", \"change_pct\": n}], \"losers\": [{\"name\": \"...\", \"change_pct\": n}], "
            "\"gift_nifty\": {\"level\": n, \"time_ist\": \"e.g. 7:35 AM\", \"indication\": \"e.g. 80 points higher start\"}, "
            "\"key_events_today\": [\"e.g. CPI inflation data at 4 PM\"], "
            "\"us_markets\": {\"dow_pct\": n, \"sp500_pct\": n, \"nasdaq_pct\": n}, \"asia\": \"...\", "
            "\"brent_usd\": n, \"brent_change_pct\": n, \"usd_inr\": n, \"fii_net_cr\": n, \"dii_net_cr\": n, "
            "\"stocks_in_focus\": [{\"name\": \"...\", \"reason\": \"...\"}], "
            "\"movers\": [\"...\"], \"notes\": \"...\", \"sources\": [\"url\"]}")
    if cfg.get("script_provider", "gemini") == "gemini":
        from .config import env
        from .gemini import search
        if env("GEMINI_API_KEY", required=False):
            # Google retires models without warning: try the configured one, then newer free ones.
            models = [cfg.get("gemini_search_model", "gemini-3.5-flash-lite")]
            models += [m for m in cfg.get("gemini_search_fallbacks", ["gemini-3.5-flash-lite", cfg.get("gemini_model")])
                       if m and m not in models]
            for model in models:
                try:
                    return _strip_fence(search(model, question))
                except Exception as e:
                    print(f"WARNING: Gemini market lookup with {model} failed ({str(e)[:300]})")
            print("WARNING: every Gemini model failed for the market lookup; trying Claude.")
    client = anthropic.Anthropic()
    r = client.messages.create(
        model=cfg["claude_model"], max_tokens=6000,
        tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 8}],
        messages=[{"role": "user", "content": question}],
    )
    text = [b.text for b in r.content if b.type == "text"]
    if not text:
        raise RuntimeError("Market lookup returned no text.")
    return _strip_fence(text[-1])


def _strip_fence(text: str) -> str:
    return text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()


def generate_market_script(cfg: dict, today: str) -> dict:
    data = fetch_market_data(cfg, today)
    prompt = (
        f"Date: {today}\nVerified market data (JSON):\n{data}\n\n"
        "Write today's morning market Reel in this order: "
        "1) hook: the single most interesting fact from the last session (not a forecast); "
        "2) LAST SESSION: how Nifty and Sensex closed (with the date), the top gainer and top loser with why; "
        "3) TODAY'S CUES: GIFT Nifty with its number and time and what it indicates for the open, US and Asian markets, "
        "crude and the rupee, FII/DII flows, any key event today; then whether the cues agree or are mixed (as an "
        "indication, not a forecast), and one short line that the open can differ from these signals; "
        "4) STOCKS IN FOCUS: two stocks that could be active today and why; "
        "5) gold (24K and 22K per 10 grams) and silver (per kg) in one or two lines; "
        "6) the closing line. Skip any item whose data is null. About 60 seconds, 11-15 lines, hard limit 80 seconds. "
        "Set card on each line: summary on the hook, indices on the Nifty/Sensex lines, gold on gold lines, silver on silver lines, none elsewhere. "
        f"{_lang(cfg)} "
        "Write every number out in words the way people say them in India, in the reel's language (thousand, lakh, rupees). "
        "footage_query must match the line: gold lines 'gold jewellery' or 'gold bars', silver lines 'silver coins' or 'silver bars', "
        "index lines 'stock market chart' or 'mumbai stock exchange', others 'mumbai skyline' or similar. "
        f"Caption: yesterday's close and today's cue (GIFT Nifty number and time, said as an indication) in 2-3 short lines with the key numbers (digits are fine in the caption), then the stocks in focus, then 'Not financial advice.' Give exactly {cfg['hashtag_count']} hashtags. "
        "sources: the source site names."
    )
    print(f"Market data used:\n{data}")  # kept in the run log so each Reel's numbers can be checked later
    script = _ask(cfg, MARKET_SYSTEM, prompt, _market_schema())
    script["title"] = f"Market update {today}"
    script["market_data"] = data
    script["market"] = _parse_json(data)
    return script


def shorten_script(cfg: dict, script: dict, ratio: float) -> dict:
    """Same Reel, fewer words: keeps hook, key facts, card/highlight fields; drops the auto-added CTA line
    (it's re-added after)."""
    import copy
    cta = script["lines"][-1] if script.get("cta_added") else None
    body = copy.deepcopy(script)
    if cta:
        body["lines"] = body["lines"][:-1]
    words = sum(len(l["text"].split()) for l in body["lines"])
    target = max(25, int(words * ratio))
    schema = _market_schema() if script.get("market") else SCHEMA
    prompt = (f"This Reel script is too long. Rewrite it to about {target} spoken words in total "
              f"(it has {words} now), 5-7 short lines, keeping the hook, the key numbers and facts, and every other field. "
              f"Same language and style. {_lang(cfg)}\nScript JSON:\n{json.dumps(body, ensure_ascii=False)}")
    short = _ask(cfg, MARKET_SYSTEM if script.get("market") else SYSTEM, prompt, schema)
    for k in ("title", "market", "market_data", "series", "photo_credit"):
        if k in script:
            short[k] = script[k]
    if cta:
        short["lines"].append(cta)
        short["cta_added"] = True
    return short
