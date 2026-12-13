# Auto-posting faceless Reels (facts and motivation)

Every run: Claude writes a hook-first 30-second script → ElevenLabs records the voiceover →
Pixabay supplies matching vertical stock footage → ffmpeg renders a 1080×1920 video with
animated captions (and optional licensed music) → the official Instagram Graph API publishes it.
GitHub Actions runs it twice a day, and `state/history.json` stops topics repeating.

## What makes the reels built to spread
- Hook in the first line (shown in yellow), one idea per line, payoff, then a comment-bait question.
- Fast cuts (a new shot every line) with a slow push-in so nothing is static.
- Big centred captions, since most people watch muted.
- 20–40 s length, 5 targeted hashtags, rotating content pillars (`config.yaml`).
- Facts must be true and sourced (sources saved in each `script.json`).

## One-time setup (about 30 minutes)

### 1. Instagram account (you have to do this part)
1. In the Instagram app: **Settings → Account type and tools → Switch to professional account** (Creator or Business).
2. Link it to a Facebook Page: Instagram **Settings → Accounts Center → Accounts → Add Facebook account**, then connect the Page.
3. Go to **developers.facebook.com → My Apps → Create app** (type *Business*). Add the **Instagram** product (“API setup with Facebook login”).
4. In **Graph API Explorer**, pick your app, add the permissions
   `instagram_basic, instagram_content_publish, pages_show_list, pages_read_engagement, business_management`, and generate a token.
5. Get your Instagram user id: call `me/accounts?fields=instagram_business_account` in the Explorer. The `instagram_business_account.id` is `IG_USER_ID`.
6. Use a token that does not expire: in **Meta Business Suite → Settings → Users → System users**, create a system user, assign the app and the Instagram account to it, and generate a token with the permissions above. (A Graph Explorer token expires in 1 hour; a long-lived user token lasts 60 days.)
7. While the app is in Development mode it can post to accounts that have a role on the app, which covers your own account.

### 2. API keys
| Secret | Where |
|---|---|
| `ANTHROPIC_API_KEY` | console.anthropic.com → API keys (locally you can run `ant auth login` instead) |
| `PIXABAY_API_KEY` | Sign up free at pixabay.com, then copy your key from pixabay.com/api/docs (footage is free for commercial use) |
| `PEXELS_API_KEY` (optional) | pexels.com/api, an alternative footage source; new keys are paused right now |
| `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID` | elevenlabs.io; use a paid plan so you have a commercial licence; pick a voice and copy its id |
| `IG_USER_ID`, `IG_ACCESS_TOKEN` | from step 1 |

### 3. Try it locally
```bash
pip install -r requirements.txt     # also needs ffmpeg installed
cp .env.example .env                # fill in the keys
python main.py make --demo          # offline test, no keys needed
python main.py make                 # a real reel in output/, not posted
python main.py check                # confirms Instagram access and quota
python main.py post output/<folder> # posts the reel you reviewed
```

### 4. Turn on auto-posting
1. Push this folder to a **private** GitHub repo.
2. Repo **Settings → Secrets and variables → Actions**: add the secrets above (Pexels is optional).
3. **Actions → Post a Reel → Run workflow** with *dry run* ticked, download the artifact and watch it.
4. Then it posts on its own at 8 AM (markets), 11 AM, 2 PM, 5 PM, 8 PM (story part) and 10 PM IST. GitHub sometimes starts scheduled runs late or skips them, so each slot is tried three times (about 8 min before, 22 min after and 52 min after); `python main.py scheduled` posts once per slot and skips the rest.
5. Language: Telugu (scripts, ElevenLabs `eleven_v3` voice, on-screen captions, post caption). Every reel ends with a share / comment / follow line, banner and caption text (`cta_*` in `config.yaml`). If ElevenLabs fails, e.g. credits run out, the reel is voiced with the free Microsoft Telugu voice so the post still goes out.

## Rules this follows
- Uses only the official Content Publishing API (limit: 100 API posts per 24 h; we post 2).
- Footage from Pixabay (or Pexels), voice from a licensed TTS, music only from `music/` that you own or license.
  Instagram's in-app music library can't be added via the API.
- Avoid posting low-effort duplicates: Instagram demotes unoriginal and repetitive content, so keep pillars varied and review a few reels each week.

## Tuning
Everything lives in `config.yaml`: niche, pillars, length, voice, caption style, hashtag count, posting options.

## Windows setup (this folder)

- Python packages live in `.venv`; ffmpeg is bundled in `tools/ffmpeg/bin` and added to PATH automatically.
- Run commands with the venv's Python, from this folder:
  `.\.venv\Scripts\python.exe main.py check` and `.\.venv\Scripts\python.exe main.py make`
- Visuals come from Unsplash photos (`footage_provider: unsplash`), turned into vertical clips with a slow pan/zoom.
  Each used photo triggers Unsplash's download endpoint, photographers are credited in the caption,
  and UTM-tagged credit links go to `footage_credits.txt`. Demo-mode Unsplash apps allow 50 requests/hour
  (about 2 per line, so a few Reels an hour); apply for production in the Unsplash dashboard to raise it.
- `make --sample --voice edge` renders the built-in sample script with the free test voice (no Claude/ElevenLabs needed).

## Editing tools (installed 2026-12-12)

Open PowerShell and run `. D:\Claude\Instagram\tools\env.ps1` first; it puts these on PATH for that window:
- **ffmpeg 9.1** (`tools\ffmpeg\bin`) and **Node.js 26 LTS** (`tools\node`, with npm/npx)
- **Whisper** (OpenAI Whisper, CPU): `whisper video.mp4 --model base --language en --output_format srt --fp16 False`
- **yt-dlp**: `yt-dlp <url>` (only for videos you own or have rights to)
- **Remotion** project in `remotion\` (Reels caption template): `cd remotion; npm run dev`
- **HyperFrames** (HeyGen HTML-to-video) skills in `.claude\skills` for Claude Code; CLI via `npx hyperframes`

## Cross-posting to YouTube Shorts and Facebook

Every Reel that goes to Instagram is then uploaded to YouTube (as a Short) and the Facebook Page.
These steps run after Instagram and never stop an Instagram post if they fail.

- **Facebook**: uses the Page linked to the Instagram account, found with `IG_ACCESS_TOKEN`.
  The token needs `pages_show_list`, `pages_read_engagement` and `pages_manage_posts`.
  Reels over 90 s go to the Page as a normal video.
- **YouTube**: run `scripts/youtube_auth.py <client_secret.json>` once on the PC; it saves
  `YT_CLIENT_ID`, `YT_CLIENT_SECRET` and `YT_REFRESH_TOKEN` as repo secrets with `gh`.
  YouTube keeps API uploads private until the Google Cloud project passes the free
  YouTube API audit (https://support.google.com/youtube/contact/yt_api_form).
- Check the setup without posting: Actions → Post a Reel → kind `cross-check`.
