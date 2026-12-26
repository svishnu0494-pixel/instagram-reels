"""TEMPORARY (never merge): public facts about one shared YouTube channel, and a voice test."""
import base64, io, json, subprocess, requests
from reels.config import ROOT, env
from reels import youtube
O = ROOT / "output" / "story"; V = "Qe0iaKdJgNs"
def yt(path, **p):
    r = requests.get("https://www.googleapis.com/youtube/v3/" + path, params=p, headers={"Authorization": "Bearer " + youtube.access_token()}, timeout=30); r.raise_for_status(); return r.json()
def study(cfg):
    from reels.gemini import _post, _text
    v = yt("videos", part="snippet,statistics,contentDetails", id=V)["items"][0]; c = v["snippet"]["channelId"]
    ch = yt("channels", part="snippet,statistics,contentDetails,brandingSettings", id=c)["items"][0]
    ids, tok = [], None
    for _ in range(4):
        d = yt("playlistItems", part="contentDetails", maxResults=50, playlistId=ch["contentDetails"]["relatedPlaylists"]["uploads"], **({"pageToken": tok} if tok else {}))
        ids += [i["contentDetails"]["videoId"] for i in d["items"]]; tok = d.get("nextPageToken")
        if not tok: break
    vs = [x for k in range(0, len(ids), 50) for x in yt("videos", part="snippet,statistics,contentDetails", id=",".join(ids[k:k + 50]))["items"]]
    (O / "channel.json").write_text(json.dumps({"shared": v, "channel": ch, "videos": vs}, ensure_ascii=False), encoding="utf-8")
    top = sorted(vs, key=lambda x: -int(x["statistics"].get("viewCount", 0)))
    for i, x in enumerate([v] + top[:15]):
        t = x["snippet"]["thumbnails"]; u = (t.get("standard") or t.get("high"))["url"]; (O / f"thumb{i:02d}.jpg").write_bytes(requests.get(u, timeout=30).content)
    q = ("Watch this whole video. Reply in English, short factual bullet points: 1) language, topic and story in 5 lines; 2) the first 30 seconds second by second: exact first words (translated), what is on screen; "
         "3) pictures: real footage, AI video, still images with zoom, or drawings? how often does the shot change? 4) voice: one narrator or dialogue, speed, emotion; 5) music and sound effects; 6) on-screen text; "
         "7) how curiosity is held (questions, reveals with timestamps); 8) how it ends and what it asks viewers to do; 9) weak points.")
    done = []
    for x in [v] + top[:3]:
        if x["id"] in done: continue
        done.append(x["id"])
        for m in (cfg["gemini_model"], cfg["gemini_backup_model"]):
            try:
                a = _text(_post(m, {"contents": [{"parts": [{"fileData": {"fileUri": "https://www.youtube.com/watch?v=" + x["id"]}}, {"text": q}]}], "generationConfig": {"mediaResolution": "MEDIA_RESOLUTION_LOW"}}, timeout=400))
                (O / f"watch-{x['id']}.txt").write_text(m + "\n" + a, encoding="utf-8"); break
            except Exception as e: print("WATCH FAILED", x["id"], m, str(e)[:250])
def voice(lines):
    from reels.gemini import _post
    P = "\n\n".join(lines); S = "Read this Telugu story aloud as a warm, dramatic, emotional Telugu storyteller, with natural pace and clear words. Pause two full seconds between paragraphs:\n\n"
    ok = 0
    for n, (who, t) in enumerate((("Puck", S + P), ("Puck", P), ("Charon", S + P))):
        try:
            d = _post("gemini-3.1-flash-tts-preview", {"contents": [{"parts": [{"text": t}]}], "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": who}}}}})
            b = base64.b64decode(d["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", "-", "-b:a", "160k", str(O / f"test{n}-{who}.mp3")], input=b, check=True); print("TTS OK", n, who, len(b) / 48000); ok += 1
            if ok == 1 and n == 0: break
        except Exception as e: print("TTS FAILED", n, who, repr(e)[:200])
def money(cfg):
    from reels.gemini import _post, _text
    q = ("Listen to this whole Telugu video. Reply in English. 1) Translate, close to word for word, everything the speaker says about WHY YouTube turned off or refused monetization: the exact policy name or message shown on screen, dates, numbers, earnings. "
         "2) What did they say they did differently (voice, AI video, editing, reused content)? 3) What do they advise others? 4) Do they plan to appeal or re-apply, and when? 5) Read all on-screen text from YouTube Studio or emails. Say 'not said' when something is not in the video. Add timestamps.")
    for v in ("8hMflPAVAms", "sb3ScnnuGig"):
        for m in (cfg["gemini_model"], cfg["gemini_backup_model"]):
            try:
                a = _text(_post(m, {"contents": [{"parts": [{"fileData": {"fileUri": "https://www.youtube.com/watch?v=" + v}}, {"text": q}]}]}, timeout=400))
                (O / f"money-{v}.txt").write_text(m + "\n" + a, encoding="utf-8"); break
            except Exception as e: print("WATCH FAILED", v, m, str(e)[:250])
def go(cfg, lines):
    O.mkdir(parents=True, exist_ok=True); money(cfg)
