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
        "youtube_title": {"type": "string", "description": "YouTube title, at most 80 characters: a complete Telugu curiosity hook of 3-7 words, then ' | ' and 2-5 plain English search words naming the subject (e.g. 'Srirangam Temple Story Telugu'). True to the video, no hashtags"},
        "caption": {"type": "string", "description": "Instagram caption in the reel's language: 1-2 punchy sentences plus a question that invites comments. No hashtags."},
        "hashtags": {"type": "array", "items": {"type": "string"}, "description": "Relevant hashtags without the # sign, written in English letters (e.g. telugu, telugufacts)"},
        "sources": {"type": "array", "items": {"type": "string"}, "description": "Where the fact can be verified (publication or institution)"},
    },
    "required": ["title", "cover_title", "youtube_title", "hook", "lines", "caption", "hashtags", "sources"],
    "additionalProperties": False,
}

SYSTEM = """You write faceless short-form video scripts for Instagram Reels.
What makes these reels perform:
- The first line is a pattern-interrupt hook that makes the viewer need the payoff ("You've been breathing wrong your whole life.").
- The first line is under 8 words and opens on the most surprising, funny or dramatic moment itself. Never open with a date, a greeting, a title or background: half the viewers decide in the first second.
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
    """Free Gemini first, then free FreeLLMAPI (if running), then Claude (cheapest model) if credits remain."""
    if cfg.get("script_provider", "gemini") == "gemini":
        from .config import env
        from .gemini import ask_json
        if env("GEMINI_API_KEY", required=False):
            models = [cfg.get("gemini_model", "gemini-3.8-flash"), cfg.get("gemini_backup_model", "gemini-3.5-flash-lite")]
            for model in dict.fromkeys(m for m in models if m):  # the smaller model often answers when the main one is overloaded
                try:
                    return ask_json(model, system, prompt, schema)
                except Exception as e:
                    print(f"WARNING: Gemini {model} failed ({str(e)[:300]}); trying the next free option.")
        else:
            print("WARNING: GEMINI_API_KEY not set; trying the free backup.")
    from . import freellm
    if freellm.available():
        try:
            return freellm.ask_json(cfg.get("freellm_model", "auto:smart"), system, prompt, schema)
        except Exception as e:
            print(f"WARNING: FreeLLMAPI failed ({e}); trying Claude.")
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
        + (f"Length: about {words} spoken words ({cfg['target_seconds']} seconds), 5-7 short lines. Hard limit: "
           f"{cfg.get('max_seconds', 40) - 8} seconds spoken.\n"
           "Format: a 'did you know?' Reel. The first line is the single most shocking true fact, said in under 8 "
           "words, so the viewer stops scrolling in the first 2 seconds. Then 3-5 fast lines that prove it with one "
           "surprising detail each. The last line asks the viewer a short question to answer in the comments, or "
           "tells them who to send this to (e.g. 'a friend who loves history'). Pick facts Telugu viewers will want "
           "to send to friends; Telugu/Indian angles are a bonus.\n"
           if cfg.get("_facts") else
           f"Length: about {words} spoken words ({cfg['target_seconds']} seconds), 8-12 lines. Hard limit: {cfg.get('max_seconds', 85) - 15} seconds spoken.\n")
        + f"Give exactly {cfg['hashtag_count']} hashtags, mixing niche and broad.\n"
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
        what = (f"Plan a new original story, with its own moral, told in {min_parts} to {max_parts} daily parts. "
                "It must be a brand-new idea, not a retelling of a folk tale, epic, film or story other channels post. "
                "Part 1 opens one strange question that is answered only in the last part, with a twist nobody expects; "
                "every part adds a new clue or surprise. Use Telugu village, family or old-kingdom settings. "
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
        "- The first spoken line drops straight into the most dramatic or funny moment, in under 8 words, and then says "
        f"\"Part {part}.\" (in the reel's language). Never start with the part number"
        + ("; the next line sets up the story." if part == 1 else "; the next line recaps what happened so far.") + "\n"
        + ("- End by stating the moral in one memorable line.\n" if last else
           "- End on a cliffhanger: the last line is a sudden twist or an unanswered question that makes viewers "
           "need the next part (the 'follow for the next part' line is added automatically).\n")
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
MARKET_SYSTEM = """You write a 10 AM market Reel for Indian viewers: how the market actually opened today and how the
first 45 minutes went, using live numbers.
Strict rules:
- Report only the numbers given to you; never invent or estimate a figure. Say the time the numbers are from
  (e.g. "at 9:55 AM").
- Describe what IS happening (opened higher, slipped, recovered), never what WILL happen. No predictions.
- Sectors and stocks are reported as data: what is moving and by how much, with the reason only if the news gives one.
- No buy/sell/hold calls, no "good for trading", no price targets, no tips (SEBI rules on unregistered advice). Frame
  movers as "what's moving", never "what to buy". Calm, plain language.
- The last spoken line says this is information only, not financial advice.
Respect Instagram's Community Guidelines."""


CARD_KINDS = ["none", "summary", "indices", "sectors", "gold", "silver"]


def _market_schema() -> dict:
    import copy
    schema = copy.deepcopy(SCHEMA)
    item = schema["properties"]["lines"]["items"]
    item["properties"]["card"] = {
        "type": "string", "enum": CARD_KINDS,
        "description": "On-screen info card for this line: summary = bar chart of today's % moves (use on the hook), "
                       "indices = Nifty/Sensex card, sectors = bar chart of sector % moves, gold = India gold price card, silver = India silver price card, none = photo only",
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
            f"Today is {today} (India time). The Indian market opened at 9:15 AM IST. Using web search on live market "
            "blogs and reliable financial news sites (prefer pages updated in the last 30 minutes), find:\n"
            "1. Nifty 50 and Sensex: the previous close (with its date), today's opening level, and the latest level with "
            "its IST time and % change vs the previous close.\n"
            "2. Sector performance right now: the NSE sector indices (Nifty Bank, IT, Auto, Pharma, FMCG, Metal, Realty, "
            "Energy, PSU Bank, Media...) with their % change.\n"
            "3. Biggest movers so far today: top 3 Nifty 50 gainers and top 3 losers with % change, and stocks with unusually "
            "high volume, with the news reason if reported.\n"
            "4. Market breadth (advances vs declines) and India VIX change if available; FII/DII net flows of the last "
            "session in crore rupees; Brent crude and USD/INR now; any key event later today (data releases etc.).\n"
            "5. Gold and silver: the LIVE MCX gold futures price (per 10 g, INR) and MCX silver futures price (per kg, INR) "
            "right now, each with its change in rupees vs the previous MCX close and the IST time. Also today's retail "
            "24K and 22K gold price per 10 g from ONE site (name it in gold_source), price only.\n"
            "Use only today's live data for 1-3, the most recent update you can find (else null). If sources disagree on "
            "a figure (e.g. the gold change), use null rather than guess. Cross-check across at least two sources. Reply with JSON only, "
            "exactly these keys (numbers as plain numbers, null if not found; \"close\" means the latest level now): "
            "{\"as_of_ist\": \"e.g. 9:58 AM\", "
            "\"nifty\": {\"prev_close\": n, \"prev_date\": \"...\", \"open\": n, \"close\": n, \"change_pct\": n}, "
            "\"sensex\": {\"prev_close\": n, \"prev_date\": \"...\", \"open\": n, \"close\": n, \"change_pct\": n}, "
            "\"sectors\": [{\"name\": \"Nifty IT\", \"change_pct\": n}], "
            "\"gainers\": [{\"name\": \"...\", \"change_pct\": n, \"reason\": \"...\"}], "
            "\"losers\": [{\"name\": \"...\", \"change_pct\": n, \"reason\": \"...\"}], "
            "\"volume_movers\": [{\"name\": \"...\", \"change_pct\": n, \"note\": \"...\"}], "
            "\"advances\": n, \"declines\": n, \"india_vix_pct\": n, \"fii_net_cr\": n, \"dii_net_cr\": n, "
            "\"brent_usd\": n, \"usd_inr\": n, \"key_events_today\": [\"...\"], "
            "\"mcx_gold_10g_inr\": n, \"mcx_gold_change_inr\": n, \"mcx_silver_kg_inr\": n, \"mcx_silver_change_inr\": n, "
            "\"mcx_time_ist\": \"...\", \"gold_24k_10g_inr\": n, \"gold_22k_10g_inr\": n, \"gold_source\": \"...\", \"notes\": \"...\", \"sources\": [\"url\"]}")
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
            print("WARNING: every Gemini model failed for the market lookup; trying Yahoo Finance's price feed.")
    try:
        from .market_feed import market_json
        data = market_json()
        print("::notice title=Market numbers from Yahoo Finance::Gemini web search was not available")
        return data
    except Exception as e:
        print(f"WARNING: Yahoo Finance market numbers failed ({str(e)[:300]}); trying Claude.")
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


def _repair_json(cfg: dict, text: str) -> str:
    """The web-search answer is sometimes almost-JSON (a missing bracket or comma). Ask for the same data back as
    valid JSON so the cards and charts still get their numbers."""
    msg = ("Rewrite the following as one valid JSON object with exactly the same keys and values. Fix only the JSON "
           "syntax; do not add, drop or change any data. Reply with the JSON only.\n\n" + text)
    try:
        from .config import env
        if cfg.get("script_provider", "gemini") == "gemini" and env("GEMINI_API_KEY", required=False):
            from .gemini import ask_text
            fixed = _strip_fence(ask_text(cfg.get("gemini_model", "gemini-3.8-flash"), msg))
        else:
            raise RuntimeError("no Gemini")
    except Exception:
        r = anthropic.Anthropic().messages.create(model=cfg["claude_model"], max_tokens=6000,
                                                  messages=[{"role": "user", "content": msg}])
        fixed = _strip_fence(next(b.text for b in r.content if b.type == "text"))
    return fixed if _parse_json(fixed) else text


def generate_market_script(cfg: dict, today: str) -> dict:
    data = fetch_market_data(cfg, today)
    if not _parse_json(data):
        print("WARNING: market data was not valid JSON; repairing it.")
        data = _repair_json(cfg, data)
        print("Market data repaired." if _parse_json(data) else "WARNING: could not repair the market data JSON.")
    prompt = (
        f"Date: {today}\nVerified market data (JSON):\n{data}\n\n"
        "Write today's 10 AM market Reel in this order: "
        "1) hook, under 8 words, no date or greeting: the single most surprising move this morning, as a fact from the data "
        "(e.g. 'Nifty opened higher but slipped into the red'; never an index level); "
        "2) THE OPEN: where Nifty and Sensex opened vs the previous close, and where they are now (with the time); "
        "3) SECTORS: the top gaining and top losing sectors with %; "
        "4) WHAT'S MOVING: the biggest gainers and losers and any unusual-volume stock, with % and the news reason if given "
        "(data only, never a trading suggestion); "
        "5) one line of context if given (FII/DII flows, crude, rupee, or a key event later today); "
        "6) gold and silver in one or two lines: the MCX price and its change since yesterday's close (say 'MCX' and the time), "
        "and the retail 24K/22K price per 10 grams as an approximate shop rate; if the MCX and retail prices are null but intl_gold "
        "or intl_silver is given, say that price in dollars per ounce with its % change, clearly as the international price; "
        f"7) the closing line. Skip any item whose data is null. Keep it tight: about {cfg.get('market_target_seconds', 40)} "
        f"seconds, 8-10 short lines, hard limit {cfg.get('market_max_seconds', 50) - 5} seconds. Movers: the top 2 only. "
        "Set card on each line: summary on the hook, indices on the open/now lines, sectors on the sector lines, gold on "
        "gold lines, silver on silver lines, none elsewhere. "
        f"{_lang(cfg)} "
        "Write every number out in words the way people say them in India, in the reel's language (thousand, lakh, rupees). "
        "footage_query must match the line: gold lines 'gold jewellery' or 'gold bars', silver lines 'silver coins' or 'silver bars', "
        "index lines 'stock market chart' or 'mumbai stock exchange', others 'mumbai skyline' or similar. "
        f"Caption: today's open and the level at the time given, the top and bottom sectors, and the biggest movers, in 3-4 short lines with the numbers (digits are fine in the caption), then 'Not financial advice.' Give exactly {cfg['hashtag_count']} hashtags. "
        "sources: the source site names."
    )
    print(f"Market data used:\n{data}")  # kept in the run log so each Reel's numbers can be checked later
    script = _ask(cfg, MARKET_SYSTEM, prompt, _market_schema())
    script["title"] = f"Market update {today}"
    script["market_data"] = data
    script["market"] = _parse_json(data)
    return _exact_numbers(cfg, script)


def _exact_numbers(cfg: dict, script: dict) -> dict:
    """Index levels and the caption come from the data, not from the model (Telugu Reels)."""
    if script.get("market") and cfg.get("language", "").lower() == "telugu":
        from .market_words import apply
        return apply(script)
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
    short = _exact_numbers(cfg, short)
    if cta:
        short["lines"].append(cta)
        short["cta_added"] = True
    return short
