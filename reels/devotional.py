"""8 AM devotional Reel: a short mythology story, a Telugu-region temple fact, or a seasonal special
(Ayyappa Mandala season, Dhanurmasam, Vaikunta Ekadasi), opened with today's computed panchangam and
closed with the day's mantra. The shloka in the caption comes from a fixed, checked list (never written
by the model), and the panchangam is computed (reels/panchangam.py), never generated.

Visuals: free Cloudflare FLUX devotional paintings (fixed iconography per deity), slow camera moves,
floating diya lights; Unsplash temple/diya photos if drawing fails."""
from datetime import date

from . import panchangam, state

STYLE = ("divine 3D devotional art, glowing golden light, soft god rays, rich saturated colours, ornate South Indian "
         "temple details, serene and respectful, cinematic, highly detailed, no text, no letters")

# Iconography kept fixed so every picture of a deity is traditional and respectful.
DEITIES = {
    "surya": {"of": "సూర్య భగవానుని", "te": "సూర్య భగవానుడు", "mantra": "ఓం సూర్యాయ నమః",
              "look": "Lord Surya the Sun God, golden radiant skin, holding two lotuses, riding a golden chariot drawn by seven white horses, blazing sun halo"},
    "shiva": {"of": "శివుని", "te": "శివుడు", "mantra": "ఓం నమః శివాయ",
              "look": "Lord Shiva in meditation, blue-grey skin smeared with ash, matted hair with a crescent moon and the river Ganga, third eye, cobra around the neck, rudraksha beads, trident with a damaru, tiger skin, Mount Kailash"},
    "hanuman": {"of": "హనుమంతుని", "te": "హనుమంతుడు", "mantra": "జై శ్రీరామ్, జై హనుమాన్",
                "look": "Lord Hanuman, strong divine monkey god with an orange-red face, golden crown and ornaments, holding a golden mace, devoted and powerful"},
    "ganesha": {"of": "గణపతి", "te": "గణపతి", "mantra": "ఓం గం గణపతయే నమః",
                "look": "Lord Ganesha, elephant head with one broken tusk, pot belly, four arms holding a modak, goad and noose, red and gold silk, small mouse at his feet"},
    "guru": {"of": "గురువుల", "te": "గురువులు", "mantra": "ఓం శ్రీ గురుభ్యో నమః",
             "look": "Lord Dattatreya with three heads, six arms, saffron robes, standing under a fig tree with a cow and four dogs"},
    "lakshmi": {"of": "లక్ష్మీదేవి", "te": "లక్ష్మీదేవి", "mantra": "ఓం శ్రీ మహాలక్ష్మ్యై నమః",
                "look": "Goddess Lakshmi seated on a pink lotus, red silk saree with gold border, four arms, gold coins flowing from one hand, two white elephants with water pots"},
    "venkateswara": {"of": "శ్రీ వేంకటేశ్వర స్వామి", "te": "శ్రీ వేంకటేశ్వర స్వామి", "mantra": "ఓం నమో వేంకటేశాయ",
                     "look": "Lord Venkateswara of Tirumala, dark blue skin, tall golden crown, white namam covering the eyes, conch and discus in upper hands, rich gold jewellery and flower garlands"},
    "vishnu": {"of": "శ్రీ మహావిష్ణువు", "te": "శ్రీ మహావిష్ణువు", "mantra": "ఓం నమో నారాయణాయ",
               "look": "Lord Vishnu, blue skin, golden crown, four arms holding conch, discus, mace and lotus, yellow silk, reclining on the coiled serpent Adisesha"},
    "krishna": {"of": "శ్రీకృష్ణుని", "te": "శ్రీకృష్ణుడు", "mantra": "హరే కృష్ణ",
                "look": "Lord Krishna, blue skin, peacock feather in his crown, playing a flute, yellow silk dhoti, cows nearby"},
    "narasimha": {"of": "నరసింహ స్వామి", "te": "శ్రీ లక్ష్మీ నరసింహ స్వామి", "mantra": "ఓం నమో నారసింహాయ",
                  "look": "Lord Narasimha with a lion face and a human body, golden mane, four arms, seated calmly with Goddess Lakshmi"},
    "rama": {"of": "శ్రీరాముని", "te": "శ్రీరాముడు", "mantra": "శ్రీరామ జయరామ జయజయ రామ",
             "look": "Lord Rama with green-blue skin, holding a bow, golden crown, with Sita and Lakshmana"},
    "ayyappa": {"of": "అయ్యప్ప స్వామి", "te": "అయ్యప్ప స్వామి", "mantra": "స్వామియే శరణం అయ్యప్ప",
                "look": "Lord Ayyappa, a youthful celibate yogi with warm golden-brown human skin (not blue), black hair tied up under a small golden crown, "
                        "seated cross-legged with a cloth yoga band (yogapatta) around his raised knees, right hand in chin mudra, "
                        "saffron silk and flower garlands, small golden shrine on a forest hill at Sabarimala, oil lamps"},
    "durga": {"of": "దుర్గమ్మ", "te": "కనకదుర్గమ్మ", "mantra": "ఓం శ్రీ దుర్గాయై నమః",
              "look": "Goddess Durga with eight arms holding weapons, red saree, golden crown, riding a lion"},
    "saraswati": {"of": "సరస్వతీదేవి", "te": "సరస్వతీదేవి", "mantra": "ఓం శ్రీ సరస్వత్యై నమః",
                  "look": "Goddess Saraswati in a white saree playing the veena, seated on a white lotus, white swan beside her"},
    "andal": {"of": "గోదాదేవి", "te": "గోదాదేవి (ఆండాళ్)", "mantra": "ఓం నమో నారాయణాయ",
              "look": "Goddess Andal (Goda Devi) with her hair tied in a side knot, green silk saree, holding a parrot, garland of flowers, temple tower behind"},
}

# Weekday (Python weekday(): Monday = 0) -> deity of the day in Telugu tradition.
WEEKDAY_DEITY = {0: "shiva", 1: "hanuman", 2: "ganesha", 3: "guru", 4: "lakshmi", 5: "venkateswara", 6: "surya"}

# Shlokas for the caption: well-known verses, text fixed here and checked; meanings in simple Telugu.
SHLOKAS = {
    "surya": ("జపాకుసుమ సంకాశం కాశ్యపేయం మహాద్యుతిమ్ ।\nతమోఽరిం సర్వపాపఘ్నం ప్రణతోఽస్మి దివాకరమ్ ॥",
              "మందార పువ్వు వంటి ఎర్రని కాంతి గలవాడు, కశ్యపుని కుమారుడు, చీకటిని పోగొట్టి అన్ని పాపాలను నశింపజేసే సూర్యభగవానునికి నమస్కారం."),
    "shiva": ("కర్పూరగౌరం కరుణావతారం సంసారసారం భుజగేంద్రహారమ్ ।\nసదా వసంతం హృదయారవిందే భవం భవానీసహితం నమామి ॥",
              "కర్పూరంలా తెల్లని వాడు, కరుణకు రూపం, సర్పరాజును హారంగా ధరించినవాడు, ఎప్పుడూ హృదయ కమలంలో నివసించే శివునికి పార్వతీ సహితంగా నమస్కారం."),
    "hanuman": ("మనోజవం మారుతతుల్యవేగం జితేంద్రియం బుద్ధిమతాం వరిష్ఠమ్ ।\nవాతాత్మజం వానరయూథముఖ్యం శ్రీరామదూతం శరణం ప్రపద్యే ॥",
                "మనసు అంత వేగం గలవాడు, ఇంద్రియాలను జయించినవాడు, బుద్ధిమంతులలో శ్రేష్ఠుడు, వాయుపుత్రుడు అయిన శ్రీరామదూత హనుమంతుని శరణు వేడుతున్నాను."),
    "ganesha": ("వక్రతుండ మహాకాయ సూర్యకోటి సమప్రభ ।\nనిర్విఘ్నం కురు మే దేవ సర్వకార్యేషు సర్వదా ॥",
                "వంకర తొండం, పెద్ద శరీరం, కోటి సూర్యుల కాంతి గల గణపతీ, నేను చేసే అన్ని పనుల్లో ఎప్పుడూ ఆటంకాలు లేకుండా చూడు."),
    "guru": ("గురుర్బ్రహ్మా గురుర్విష్ణుః గురుర్దేవో మహేశ్వరః ।\nగురుః సాక్షాత్ పరబ్రహ్మ తస్మై శ్రీ గురవే నమః ॥",
             "గురువే బ్రహ్మ, గురువే విష్ణువు, గురువే మహేశ్వరుడు, గురువే సాక్షాత్ పరబ్రహ్మ. అటువంటి గురువుకు నమస్కారం."),
    "lakshmi": ("నమస్తేఽస్తు మహామాయే శ్రీపీఠే సురపూజితే ।\nశంఖచక్రగదాహస్తే మహాలక్ష్మి నమోఽస్తు తే ॥",
                "శ్రీపీఠంపై కొలువై, దేవతలచే పూజలందుకునే, శంఖ చక్ర గదలు ధరించిన మహాలక్ష్మీ, నీకు నమస్కారం."),
    "venkateswara": ("శ్రియః కాంతాయ కల్యాణనిధయే నిధయేఽర్థినామ్ ।\nశ్రీవేంకటనివాసాయ శ్రీనివాసాయ మంగళమ్ ॥",
                     "లక్ష్మీదేవి ప్రియుడు, శుభాలకు నిధి, కోరి వచ్చినవారికి నిధి వంటివాడు, వేంకటాద్రిపై కొలువైన శ్రీనివాసునికి మంగళం."),
    "ayyappa": ("భూతనాథ సదానంద సర్వభూత దయాపర ।\nరక్ష రక్ష మహాబాహో శాస్త్రే తుభ్యం నమో నమః ॥",
                "భూతగణాలకు నాథుడా, ఎప్పుడూ ఆనందమయుడా, అన్ని జీవులపై దయ చూపేవాడా, మమ్మల్ని రక్షించు. శాస్తా, నీకు నమస్కారం."),
    "vishnu": ("శాంతాకారం భుజగశయనం పద్మనాభం సురేశం\nవిశ్వాధారం గగనసదృశం మేఘవర్ణం శుభాంగమ్ ।\nలక్ష్మీకాంతం కమలనయనం యోగిభిర్ధ్యానగమ్యం\nవందే విష్ణుం భవభయహరం సర్వలోకైకనాథమ్ ॥",
               "ప్రశాంత రూపుడు, ఆదిశేషునిపై శయనించేవాడు, విశ్వానికి ఆధారం, మేఘవర్ణుడు, లక్ష్మీపతి, సంసార భయాన్ని పోగొట్టే, అన్ని లోకాలకు ఒకే నాథుడైన విష్ణువుకు నమస్కారం."),
}
SHLOKA_FOR = {"krishna": "vishnu", "narasimha": "vishnu", "rama": "vishnu", "andal": "vishnu",
              "durga": "lakshmi", "saraswati": "ganesha"}

# Topics: (id, deity, kind, what the Reel is about, in English for the writer). Only well-known,
# well-documented stories and temple facts; the writer is told to keep to the traditional account.
TOPICS = [
    # mythology stories
    ("ganesha-race", "ganesha", "story", "Ganesha and Kartikeya's race around the world: Ganesha circles his parents Shiva and Parvati"),
    ("hanuman-sun", "hanuman", "story", "Baby Hanuman leaps to swallow the sun thinking it is a fruit (how he got the name Hanuman)"),
    ("hanuman-sanjeevani", "hanuman", "story", "Hanuman carries the whole Sanjeevani mountain to save Lakshmana (Ramayana, Yuddha Kanda)"),
    ("markandeya", "shiva", "story", "Young Markandeya hugs the Shiva linga and Shiva defeats Yama to save him"),
    ("neelakantha", "shiva", "story", "Shiva drinks the Halahala poison during the churning of the ocean and becomes Neelakantha"),
    ("kannappa", "shiva", "story", "Bhakta Kannappa, the hunter who offered his own eyes to Shiva at Srikalahasti"),
    ("gajendra", "vishnu", "story", "Gajendra Moksham: Vishnu rushes to save the elephant king from the crocodile (Pothana's Bhagavatam)"),
    ("prahlada", "narasimha", "story", "Prahlada's devotion and Lord Narasimha appearing from the pillar"),
    ("kubera-loan", "venkateswara", "story", "Srinivasa borrows from Kubera for his marriage with Padmavati, and why devotees offer to the hundi"),
    ("kuchela", "krishna", "story", "Kuchela (Sudama) brings a handful of beaten rice to his friend Krishna"),
    ("lakshmi-ocean", "lakshmi", "story", "Goddess Lakshmi rises from the churning of the ocean and chooses Vishnu"),
    ("dhruva", "vishnu", "story", "Young Dhruva's penance and how he became the Pole Star (Dhruva Nakshatra)"),
    # Telugu-region temple facts
    ("tirumala-hair", "venkateswara", "temple", "Why devotees offer their hair at Tirumala (the traditional Neeladevi story) and Tirumala facts"),
    ("tirumala-silathoranam", "venkateswara", "temple", "Silathoranam at Tirumala: a rare natural rock arch, a National Geological Monument"),
    ("srisailam", "shiva", "temple", "Srisailam: Mallikarjuna Jyotirlinga and Bhramaramba Shakti Peetha at one place"),
    ("lepakshi", "shiva", "temple", "Lepakshi Veerabhadra temple: the hanging pillar, the giant monolithic Nandi, and the Jatayu 'Le Pakshi' legend"),
    ("srikalahasti", "shiva", "temple", "Srikalahasti: the Vayu linga of the Pancha Bhoota Sthalas, named after a spider, a snake and an elephant"),
    ("simhachalam", "narasimha", "temple", "Simhachalam: Varaha Lakshmi Narasimha covered in sandalwood paste, Nijaroopa darshan only on Akshaya Tritiya"),
    ("bhadrachalam", "rama", "temple", "Bhadrachalam and Bhakta Ramadasu (Kancherla Gopanna), who built the temple and was jailed for it"),
    ("ramappa", "shiva", "temple", "Ramappa temple, a UNESCO World Heritage Site (2021), named after its sculptor, with bricks light enough to float"),
    ("basara", "saraswati", "temple", "Basara Gnana Saraswati temple on the Godavari and the Aksharabhyasam tradition"),
    ("ahobilam", "narasimha", "temple", "Ahobilam: the nine Narasimha temples (Nava Narasimha) in the Nallamala hills"),
    ("kanakadurga", "durga", "temple", "Kanaka Durga temple on Indrakeeladri, Vijayawada, where Arjuna did penance for the Pashupatastra"),
    ("arasavalli", "surya", "temple", "Arasavalli Sun temple near Srikakulam, where the sun's first rays touch the deity on certain days of the year"),
]
AYYAPPA = [
    ("ayyappa-birth", "ayyappa", "season", "The birth of Ayyappa (Hariharaputra, son of Shiva and Mohini), found by King Rajasekhara of Pandalam as Manikandan"),
    ("ayyappa-tiger", "ayyappa", "season", "Manikandan goes to the forest to bring tigress milk for the Pandalam queen and returns riding a tiger"),
    ("ayyappa-mandala", "ayyappa", "season", "The 41-day Ayyappa Mandala deeksha: black clothes, mala, barefoot, simple food, calling everyone 'Swamy', and what each rule means"),
    ("ayyappa-18-steps", "ayyappa", "season", "The 18 holy steps (Pathinettam Padi) at Sabarimala: only devotees with the Irumudi climb them, and the meanings traditionally given to the 18 steps"),
    ("ayyappa-irumudi", "ayyappa", "season", "The Irumudi kettu: the two-part bundle every Sabarimala pilgrim carries on the head, and the ghee-filled coconut for the abhishekam"),
    ("ayyappa-vavar", "ayyappa", "season", "Vavar Swamy, Ayyappa's companion, and the Vavar shrine at Erumeli and Sabarimala: a symbol of harmony"),
    ("ayyappa-makara", "ayyappa", "season", "Makaravilakku and the Makara Jyothi on Makara Sankranti at Sabarimala, and the Thiruvabharanam procession from Pandalam"),
]
DHANURMASAM = [
    ("dhanurmasam-what", "vishnu", "season", "What Dhanurmasam is (the month the Sun is in Dhanus), why early-morning worship and muggulu matter in this month"),
    ("andal-tiruppavai", "andal", "season", "Goda Devi (Andal) and her 30 Tiruppavai pasurams, sung every morning of Dhanurmasam; at Tirumala Tiruppavai replaces Suprabhatam this month"),
    ("goda-kalyanam", "andal", "season", "Goda Devi's love for Lord Ranganatha and the Goda Kalyanam celebrated on Bhogi"),
]
VAIKUNTA = ("vaikunta-ekadasi", "vishnu", "season", "Vaikunta (Mukkoti) Ekadasi: why the Vaikunta Dwaram (northern gate) opens in Vishnu temples today, and Uttara Dwara darshan at Tirumala")


def _ayyappa_season(sid_sun: float) -> bool:
    """Mandala starts on Vrischika 1 (about 16 Nov) and the pilgrim season runs to Makaravilakku (about 14 Jan)."""
    return 210 <= sid_sun < 272


def pick_topic(p: dict, sid_sun: float, used: list[str], force: str | None = None) -> tuple:
    every = TOPICS + AYYAPPA + DHANURMASAM + [VAIKUNTA]
    if force:
        return next(t for t in every if t[0] == force)
    if any("వైకుంఠ" in o for o in p["observances"]):
        return VAIKUNTA
    season = []
    if _ayyappa_season(sid_sun):
        season += AYYAPPA
    if p.get("dhanurmasam_day"):
        season += DHANURMASAM
    n = len(used)
    pool = season if season and (n % 3 == 2 or (p["weekday_index"] == 5 and _ayyappa_season(sid_sun))) else TOPICS
    if pool is TOPICS:
        kind = "story" if n % 3 == 0 else "temple"
        pool = [t for t in TOPICS if t[2] == kind]
    fresh = [t for t in pool if t[0] not in used] or pool
    today = WEEKDAY_DEITY[p["weekday_index"]]
    fresh.sort(key=lambda t: t[1] != today)  # light touch: today's deity first when there is one
    return fresh[0]


SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "description": "Internal title in English, under 8 words"},
        "cover_title": {"type": "string", "description": "Bold Telugu thumbnail headline, 2-5 words, curiosity-driven"},
        "hook": {"type": "string", "description": "First spoken line, a Telugu curiosity hook under 12 words"},
        "lines": {"type": "array", "description": "Spoken lines in order, starting with the hook. No greeting, no panchangam, "
                  "no closing mantra and no share/follow line: those are added automatically.",
                  "items": {"type": "object", "properties": {
                      "text": {"type": "string", "description": "One spoken Telugu sentence, under 16 words"},
                      "highlight": {"type": "string", "description": "The key word of the line, copied exactly from text, or empty"},
                      "scene": {"type": "string", "description": "In English, under 30 words: the picture for this line (who, doing what, where). "
                                "Use deity names from the list given; describe a respectful devotional scene."},
                  }, "required": ["text", "highlight", "scene"], "additionalProperties": False}},
        "youtube_title": {"type": "string", "description": "YouTube title, at most 80 characters: a complete Telugu curiosity hook of 3-7 words, then ' | ' and 2-5 plain English search words naming the subject (e.g. 'Srirangam Temple Story Telugu'). True to the video, no hashtags"},
        "caption": {"type": "string", "description": "Telugu Instagram caption: 2-3 short lines summing up the story or fact, then a question inviting comments. No hashtags."},
        "hashtags": {"type": "array", "items": {"type": "string"}, "description": "Hashtags in English letters without #"},
        "sources": {"type": "array", "items": {"type": "string"}, "description": "Where this is told or documented (scripture, temple, ASI/UNESCO)"},
    },
    "required": ["title", "cover_title", "youtube_title", "hook", "lines", "caption", "hashtags", "sources"],
    "additionalProperties": False,  # Claude's structured output (the fallback when Gemini's free quota runs out) requires it
}

SYSTEM = """You write short Telugu devotional Reels for a Telugu Instagram page, the kind that go viral in the morning:
a gripping hook, a story or temple secret told with wonder and devotion, and a satisfying payoff.
Rules you must follow:
- Tell only the traditional, widely known account (Puranas, Ramayana, Mahabharata, Pothana Bhagavatam, the temple's own
  sthala purana). Say "puranalu cheptunnayi" / "nammakam" for legends; never present a legend as a scientific fact.
- Temple facts must be true and well documented. No invented numbers, dates, miracles or "scientists can't explain" claims.
- Never invent or quote shlokas, mantras or song lyrics. Never mock or compare religions or deities. No superstition-based fear
  ("share or bad luck"), no promises of wealth or cures.
- Simple, warm spoken Telugu in Telugu script, like a respected Telugu devotional storyteller. Numbers in words.
Picture (scene) rules: peaceful, uplifting devotional images only. Never show a noose, hanging rope, chains, blood, death,
weapons pointed at anyone, or frightening figures; show danger only as a dark shadow or storm clouds and the deity's
protecting golden light. Show each person at their true age (Markandeya, Prahlada, Dhruva and baby Hanuman are children)."""


def _lines_for(text: str, scene: str) -> dict:
    return {"text": text, "highlight": "", "scene": scene}


def generate_devotional_script(cfg: dict, day: date | None = None, force_topic: str | None = None) -> dict:
    from .script_gen import _ask
    force_topic = force_topic or cfg.get("devotional_topic") or None
    p = panchangam.today(day)
    saved = cache_dir(p["date"]) / "script.json"
    if saved.exists() and (not force_topic or force_topic in saved.read_text(encoding="utf-8")):  # written the evening before (main.py devotional-prep), with Gemini clips
        import json
        print(f"Using the script prepared in {saved}")
        return json.loads(saved.read_text(encoding="utf-8"))
    d = float(panchangam._ed(panchangam.sunrise(date.fromisoformat(p["date"]))))
    sid_sun = panchangam.sid_sun(d)
    used = state.load().get("devotional_used", [])
    tid, deity_key, kind, about = pick_topic(p, sid_sun, used, force_topic)
    deity, day_deity = DEITIES[deity_key], DEITIES[WEEKDAY_DEITY[p["weekday_index"]]]
    secs = cfg.get("devotional_target_seconds", 40)
    prompt = (f"Today's Reel ({kind}): {about}.\n"
              f"Main deity: {deity['te']} (picture description: {deity['look']}).\n"
              f"Length: about {int(secs * 1.7)} spoken words, 4-6 lines, body only (about {secs} seconds).\n"
              "Line 1 is the hook: the most dramatic moment of the story or a gripping question, in under 8 words, that makes people "
              "watch to the end. Its scene must be the most striking picture of the Reel, not a plain temple view. "
              "Keep every line short and moving forward (no slow intro); build to a payoff, end with the meaning in one line.\n"
              f"Give exactly {cfg.get('hashtag_count', 6)} hashtags (mix telugu devotional and broad ones).")
    script = _ask(cfg, SYSTEM, prompt, SCHEMA)
    body = script["lines"]
    # Computed panchangam (never from the model). It comes after the story: a date in the first seconds loses viewers.
    special = ""
    if p["observances"]:
        special = f" ఈరోజు {p['observances'][-1]}."
    opening = f"ఈరోజు {p['weekday']}, {p['month']} {p['paksha']} {p['tithi']}.{special}"  # nakshatram is in the caption
    if p.get("dhanurmasam_day"):
        opening += f" ధనుర్మాసం {p['dhanurmasam_day']}వ రోజు."
    temple = "golden temple gopuram at sunrise with oil lamps and marigold garlands, devotees with folded hands"
    lines = body + [_lines_for(opening, temple)]
    closing_deity = deity if kind == "season" or deity_key == WEEKDAY_DEITY[p["weekday_index"]] else day_deity
    of = closing_deity["of"]
    lines.append({"text": f"{closing_deity['mantra']}! {of} కృప మీ కుటుంబంపై ఉండాలి!",
                  "highlight": "", "scene": f"{closing_deity['look']}, blessing the viewer with a raised palm"})
    for l in lines:
        l["footage_query"] = "hindu temple diya lamp"
        l["scene"] = f"{l['scene']}. {STYLE}"
    sk = SHLOKA_FOR.get(deity_key, deity_key) if (kind == "season" or deity_key == WEEKDAY_DEITY[p["weekday_index"]]) \
        else WEEKDAY_DEITY[p["weekday_index"]]
    verse, meaning = SHLOKAS[sk]
    pan = (f"📅 {p['weekday']} | {p['samvatsara']} నామ సంవత్సరం, {p['month']} మాసం, {p['paksha']} {p['tithi']} "
           f"({p['tithi_end']} వరకు) | {p['nakshatra']} నక్షత్రం ({p['nakshatra_end']} వరకు) | సూర్యోదయం {p['sunrise']} (హైదరాబాద్)")
    if p.get("dhanurmasam_day"):
        pan += f" | ధనుర్మాసం {p['dhanurmasam_day']}వ రోజు"
    script.update({
        "lines": lines,
        "title": f"Devotional {p['date']} {script.get('title', tid)}",
        "caption": f"{script['caption']}\n\n🙏 {verse}\n\nభావం: {meaning}\n\n{pan}",
        "devotional": {"topic": tid, "deity": deity_key, "panchangam": p, "key": p["date"]},
        "cta_line": f"కామెంట్‌లో {closing_deity['mantra']} అని రాసి, ఈ వీడియో మీ అమ్మానాన్నలకు పంపండి!",
        "cta_caption": (f"🙏 కామెంట్‌లో \"{closing_deity['mantra']}\" అని రాయండి. మీ ఆత్మీయులకు Share చేయండి, "
                        "రోజూ ఉదయం భక్తి వీడియోల కోసం @vishnus_talks ని Follow అవ్వండి!"),
        "cta_screen": "అమ్మానాన్నలకు పంపండి",
        "cta_scene": f"{closing_deity['look']}. {STYLE}",
    })
    return script


def mark_used(topic: str) -> None:
    data = state.load()
    data.setdefault("devotional_used", []).append(topic)
    state._save(data)


def cache_dir(key: str):
    """devotional_cache/<YYYY-MM-DD>/: the script prepared the evening before + animNN.mp4 clips for its lines."""
    from .config import ROOT
    return ROOT / "devotional_cache" / key


VIDEO_NOTE = ("Cinematic devotional 3D animation, vertical 9:16, warm golden divine light, slow smooth camera move, "
              "gentle natural motion (lamp flames, incense smoke, cloth and flowers moving), reverent and peaceful. "
              "No text, no music, no ropes, no weapons, no violence.")


HOOK_NOTE = ("This is the opening shot of a Reel: the very first frame already shows the most dramatic moment happening, "
             "main figure large and close with a clear expression, one strong movement within the first second, camera "
             "pushing in. No slow reveal, no empty scenery, no fade from black. ")


def prepare(cfg: dict, day: date, topic: str | None = None) -> "Path":
    """Evening job: writes the Reel for `day` now and lists 1-2 video prompts for Gemini (Veo) clips.
    Clips saved as devotional_cache/<day>/animNN.mp4 replace the paintings for those lines at 8 AM."""
    import json
    script = generate_devotional_script(cfg, day, topic)
    d = cache_dir(day.isoformat())
    d.mkdir(parents=True, exist_ok=True)
    (d / "script.json").write_text(json.dumps(script, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = script["lines"]
    n = min(cfg.get("devotional_gemini_clips", 4), len(lines))
    picks = sorted({i * len(lines) // n for i in range(n)})  # one clip per group of lines; it covers the whole group
    md = [f"# Devotional Reel {day.isoformat()}: {script['title']}", "",
          "Make these in the Gemini app (Videos, Portrait 9:16) and save each as the named file in this folder.", ""]
    for i in picks:
        scene = lines[i]["scene"].split(". divine 3D", 1)[0]
        md += [f"## anim{i:02d}.mp4 (line {i + 1}: {lines[i]['text']})", "", f"{scene}. {HOOK_NOTE if i == 0 else ''}{VIDEO_NOTE}", ""]
    (d / "video_prompts.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))
    return d


def fetch_clips(key: str) -> None:
    """devotional_cache/<key>/clips.txt lines "NN https://..." (optional): downloads each to animNN.mp4 once."""
    import requests
    d = cache_dir(key)
    lst = d / "clips.txt"
    if not lst.exists():
        return
    for row in lst.read_text(encoding="utf-8").splitlines():
        parts = row.split(maxsplit=1)
        if len(parts) != 2 or parts[0].startswith("#"):
            continue
        out = d / f"anim{int(parts[0]):02d}.mp4"
        if out.exists():
            continue
        try:
            r = requests.get(parts[1].strip(), timeout=120)
            r.raise_for_status()
            out.write_bytes(r.content)
            print(f"Downloaded animated shot {out.name} ({len(r.content) // 1024} KB)")
        except Exception as e:  # noqa: BLE001
            print(f"WARNING: could not download {out.name}: {e}")


MOTION = ("Gentle divine motion: oil lamp flames flickering, incense smoke drifting, silk cloth and flower garlands swaying, "
          "soft glowing light rays, subtle breathing and blinking, slow cinematic camera push-in. Calm and reverent.")


def animate_scene(img, scene: str, out, cfg: dict):
    """One painting -> a short animated shot (Wan 2.2 image-to-video on a free Hugging Face ZeroGPU Space),
    filling the 9:16 frame; the render slows it gently to the length of its line."""
    import subprocess
    from .animate import animate_image
    raw = out.with_name(out.stem + "_raw.mp4")
    animate_image(img, scene.split(". divine 3D", 1)[0] + ".", raw,
                  {**cfg, "hf_motion": MOTION, "hf_video_seconds": cfg.get("hf_video_seconds", 4)})
    w, h, fps = cfg["width"], cfg["height"], cfg["fps"]
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-vf",
                    f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps={fps},setsar=1",
                    "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(out)], check=True)
    return out
