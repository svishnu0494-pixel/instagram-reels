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
            "description": "Every spoken line in order, starting with the hook and ending with a call to action",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "One spoken sentence, under 18 words"},
                    "footage_query": {"type": "string", "description": "2-4 word stock-video search query that visually matches this line, e.g. 'galaxy stars night'"},
                },
                "required": ["text", "footage_query"],
                "additionalProperties": False,
            },
        },
        "caption": {"type": "string", "description": "Instagram caption: 1-2 punchy sentences plus a question that invites comments. No hashtags."},
        "hashtags": {"type": "array", "items": {"type": "string"}, "description": "Relevant hashtags without the # sign"},
        "sources": {"type": "array", "items": {"type": "string"}, "description": "Where the fact can be verified (publication or institution)"},
    },
    "required": ["title", "hook", "lines", "caption", "hashtags", "sources"],
    "additionalProperties": False,
}

SYSTEM = """You write faceless short-form video scripts for Instagram Reels.
What makes these reels perform:
- The first line is a pattern-interrupt hook that makes the viewer need the payoff ("You've been breathing wrong your whole life.").
- Every line earns the next one; no filler, no greetings, no "in this video".
- Plain spoken English, short sentences, one idea per line.
- A satisfying payoff near the end, then a short call to action (follow for more, or a question to comment on).
- Loopable endings that flow back into the hook are a bonus.
Rules you must follow:
- Only state facts that are true and well documented. If a popular "fact" is a myth, do not use it. Give real sources.
- No medical, financial or legal advice framed as instructions; no fear-mongering or misleading clickbait.
- Nothing that infringes on anyone's copyright or trademark; do not quote song lyrics or long passages.
- Respect Instagram's Community Guidelines."""


def _ask(cfg: dict, system: str, prompt: str, schema: dict) -> dict:
    client = anthropic.Anthropic()
    response = client.beta.messages.create(
        model=cfg["claude_model"],
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=system,
        output_config={"effort": cfg.get("effort", "medium"),
                       "format": {"type": "json_schema", "schema": schema}},
        messages=[{"role": "user", "content": prompt}],
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("Claude declined this request; try again.")
    text = next(b.text for b in response.content if b.type == "text")
    return json.loads(text)


def generate_script(cfg: dict, pillar: str, avoid_titles: list[str]) -> dict:
    words = int(cfg["target_seconds"] * 2.6)  # ~2.6 spoken words per second
    avoid = "\n".join(f"- {t}" for t in avoid_titles) or "(none yet)"
    prompt = (
        f"Channel niche: {cfg['niche']}\n"
        f"Audience: {cfg['audience']}\n"
        f"Language: {cfg['language']}\n"
        f"Today's content pillar: {pillar}\n"
        f"Length: about {words} spoken words ({cfg['target_seconds']} seconds), 7-11 lines.\n"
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
        "moral": {"type": "string", "description": "The lesson the whole story builds to"},
        "characters": {"type": "string", "description": "Main characters with names and one-line descriptions"},
        "parts": {
            "type": "array",
            "description": "One entry per daily part, in order",
            "items": {"type": "object",
                      "properties": {"summary": {"type": "string", "description": "What happens in this part, 2-3 sentences, ending on a hook"}},
                      "required": ["summary"], "additionalProperties": False},
        },
    },
    "required": ["title", "moral", "characters", "parts"],
    "additionalProperties": False,
}

STORY_SYSTEM = """You write serialized moral and motivational stories told as faceless Instagram Reels,
one short part per day. The stories are original (not retellings of copyrighted works), warm, and
inspiring: perseverance, kindness, honesty, discipline, gratitude, courage. Settings can be Indian or
universal. Each part must work for someone who only sees that part, while rewarding daily followers.
Respect Instagram's Community Guidelines."""


def generate_series_plan(cfg: dict, min_parts: int, max_parts: int, avoid_titles: list[str]) -> dict:
    avoid = "\n".join(f"- {t}" for t in avoid_titles) or "(none yet)"
    prompt = (
        f"Audience: {cfg['audience']}\nLanguage: {cfg['language']}\n"
        f"Plan a new original moral/motivational story told in {min_parts} to {max_parts} daily parts. "
        "Every part except the last ends on a cliffhanger; the last part lands the moral.\n"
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
    secs = cfg.get("series_target_seconds", 40)
    words = int(secs * 2.4)  # calm storyteller pace
    n_lines = f"{max(8, round(secs / 5))}-{max(12, round(secs / 3.8))}"  # ~4-5 s per shot
    last = part == total
    prompt = (
        f"Series: {plan['title']}\nMoral: {plan['moral']}\nCharacters: {plan['characters']}\n"
        f"Full outline:\n{outline}\n\n"
        f"Write the Reel script for PART {part} of {total} only.\n"
        f"- The first spoken line starts with \"Part {part}.\" and is a strong hook"
        + (" that sets up the story." if part == 1 else ", followed by a one-line recap of what happened so far.") + "\n"
        + ("- End by stating the moral in one memorable line, then invite comments.\n" if last else
           f"- End on the cliffhanger, then \"Follow for part {part + 1}.\"\n")
        + f"- About {words} spoken words, {n_lines} lines, told like a warm storyteller with short character dialogue. Language: {cfg['language']}.\n"
        "- footage_query should describe a visual mood or scene (stock photos), not named characters.\n"
        f"- Caption starts with \"{plan['title']} (Part {part}/{total})\". Give exactly {cfg['hashtag_count']} hashtags.\n"
        "- sources: write [\"Original story\"]."
    )
    script = _ask(cfg, STORY_SYSTEM, prompt, SCHEMA)
    script["title"] = f"{plan['title']} part {part}"
    script["series"] = {"title": plan["title"], "part": part, "total": total}
    return script


# ---------------- Morning markets post (live data via Claude web search) ----------------
MARKET_SYSTEM = """You write a daily morning market update as a faceless Instagram Reel for Indian viewers.
Strict rules:
- Report only the numbers given to you; never invent or estimate a figure.
- This is information, not advice: no buy/sell/hold calls, no price targets, no stock tips,
  no predictions presented as certain. Neutral, calm, plain English.
- Say clearly when data is from the previous close (e.g. markets closed on weekends/holidays).
- The last spoken line says: "This is not financial advice. Follow for your daily market update."
Respect Instagram's Community Guidelines."""


def fetch_market_data(cfg: dict, today: str) -> str:
    """Looks up the latest Indian market numbers with Claude's web search tool. Returns JSON text."""
    client = anthropic.Anthropic()
    r = client.messages.create(
        model=cfg["claude_model"], max_tokens=6000,
        tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 8}],
        messages=[{"role": "user", "content": (
            f"Today is {today} (India time). Using web search on reliable financial news sites, find:\n"
            "1. The latest close and daily % change of Nifty 50 and Sensex (say which date the close is from).\n"
            "2. Today's gold price in India (24K per 10 g, INR) and silver price (per kg, INR), plus the change vs yesterday if reported.\n"
            "3. One or two notable market movers or news items from the last trading day (facts only).\n"
            "Cross-check numbers across at least two sources. Reply with JSON only, with keys "
            "nifty, sensex, gold_24k_10g_inr, silver_kg_inr, movers, notes, sources (list of URLs).")}],
    )
    text = [b.text for b in r.content if b.type == "text"]
    if not text:
        raise RuntimeError("Market lookup returned no text.")
    return text[-1].strip().removeprefix("```json").removesuffix("```").strip()


def generate_market_script(cfg: dict, today: str) -> dict:
    data = fetch_market_data(cfg, today)
    prompt = (
        f"Date: {today}\nVerified market data (JSON):\n{data}\n\n"
        "Write today's morning market update Reel: hook first (the most interesting move), then Nifty and Sensex, "
        "then gold and silver prices, then one notable mover, then the closing line. About 35 seconds, 8-11 lines. "
        "Speak numbers the way people say them in India (e.g. 'twenty-five thousand nine hundred', 'one lakh twenty-eight thousand rupees'). "
        "footage_query: generic visuals like 'stock market chart', 'gold bars', 'silver coins', 'mumbai skyline'. "
        f"Caption: a 1-2 line summary with the key numbers, then 'Not financial advice.' Give exactly {cfg['hashtag_count']} hashtags. "
        "sources: the source site names."
    )
    script = _ask(cfg, MARKET_SYSTEM, prompt, SCHEMA)
    script["title"] = f"Market update {today}"
    script["market_data"] = data
    return script
