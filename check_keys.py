import os, sys, json, datetime
sys.path.insert(0, r"D:\Claude\Instagram")
from dotenv import load_dotenv
import requests
load_dotenv(r"D:\Claude\Instagram\.env")
E = os.environ.get

def show(name, fn):
    try:
        print(name, "->", fn())
    except Exception as e:
        print(name, "-> ERROR", str(e)[:400])

def ig_debug():
    t = E("IG_ACCESS_TOKEN")
    r = requests.get("https://graph.facebook.com/v27.0/debug_token", params={"input_token": t, "access_token": t}, timeout=30).json()
    d = r.get("data", r)
    out = {k: d.get(k) for k in ("type", "application", "is_valid", "scopes", "error")}
    for k in ("expires_at", "data_access_expires_at"):
        v = d.get(k)
        out[k] = v if not v else datetime.datetime.fromtimestamp(v, datetime.timezone.utc).isoformat()
    return json.dumps(out)

def page():
    r = requests.get(f"https://graph.facebook.com/v27.0/{E('PAGE_ID')}", params={"fields": "name,instagram_business_account", "access_token": E("IG_ACCESS_TOKEN")}, timeout=30).json()
    return json.dumps(r)[:300]

def unsplash():
    r = requests.get("https://api.unsplash.com/search/photos", params={"query": "ocean", "per_page": 1}, headers={"Authorization": f"Client-ID {E('UNSPLASH_ACCESS_KEY')}", "Accept-Version": "v1"}, timeout=30)
    return f"{r.status_code} rate-limit remaining {r.headers.get('X-Ratelimit-Remaining')}/{r.headers.get('X-Ratelimit-Limit')}"

def eleven():
    r = requests.get(f"https://api.elevenlabs.io/v1/voices/{E('ELEVENLABS_VOICE_ID')}", headers={"xi-api-key": E("ELEVENLABS_API_KEY")}, timeout=30)
    u = requests.get("https://api.elevenlabs.io/v1/user/subscription", headers={"xi-api-key": E("ELEVENLABS_API_KEY")}, timeout=30)
    uj = u.json() if u.ok else {}
    return f"voice {r.status_code} {r.json().get('name') if r.ok else r.text[:200]}; sub {u.status_code} tier={uj.get('tier')} chars {uj.get('character_count')}/{uj.get('character_limit')} {'' if u.ok else u.text[:200]}"

def claude():
    import anthropic
    c = anthropic.Anthropic()
    m = c.messages.create(model="claude-haiku-5-5", max_tokens=10, messages=[{"role": "user", "content": "Say ok"}])
    return "ok: " + m.content[0].text

for n, f in [("IG debug_token", ig_debug), ("FB page", page), ("Unsplash", unsplash), ("ElevenLabs", eleven), ("Anthropic", claude)]:
    show(n, f)
