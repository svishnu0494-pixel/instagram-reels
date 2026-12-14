import os, requests
a, t = os.environ.get("CLOUDFLARE_ACCOUNT_ID", ""), os.environ.get("CLOUDFLARE_API_TOKEN", "")
print("account id length", len(a), "token length", len(t), "hf length", len(os.environ.get("HF_TOKEN", "")))
if t:
    r = requests.get("https://api.cloudflare.com/client/v4/user/tokens/verify", headers={"Authorization": f"Bearer {t}"}, timeout=30)
    print("verify", r.status_code, r.text[:300])
# recheck 1797231988
