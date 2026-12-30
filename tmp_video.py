import json, os, urllib.request, urllib.error
P = ("Watch this Telugu video. In English, list every factual claim the speaker makes about YouTube monetization, AI videos, "
     "demonetization, thresholds, dates, payments and advice, in order, each with its MM:SS time and close to the speaker's wording. "
     "Say when something is the speaker's own experience or opinion. Also give the video length, upload context if shown, any "
     "screenshots or on-screen text shown as proof, and the final conclusion. Do not add facts of your own or correct the speaker.")
body = {"contents": [{"parts": [{"file_data": {"file_uri": "https://www.youtube.com/watch?v=ycGHwq-kgOE"}}, {"text": P}]}],
        "generationConfig": {"mediaResolution": "MEDIA_RESOLUTION_LOW"}}
for m in ("gemini-3.8-flash", "gemini-3.5-flash-lite"):
    r = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
        json.dumps(body).encode(), {"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    try:
        d = json.load(urllib.request.urlopen(r, timeout=220))
        t = "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"])
        print("MODEL", m, d.get("usageMetadata", {}).get("promptTokenCount")); print(t); break
    except urllib.error.HTTPError as e:
        print(m, e.code, e.read()[:400])
    except Exception as e:
        print(m, repr(e)[:300])
else:
    raise SystemExit(1)
