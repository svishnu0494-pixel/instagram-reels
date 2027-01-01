# Instagram Reels pipeline

Python + ffmpeg pipeline that posts 5 Telugu Reels a day from GitHub Actions, then cross-posts to YouTube and Facebook.
README.md is partly out of date (it still describes the first English version); trust `config.yaml` and `main.py`.

## Save tokens
- Reply in short plain sentences: result first, no recap of steps. Keep warnings, numbers and questions complete.
- Never print these whole: `state/history.json` (128 KB), `main.py`, `config.yaml`. Use `grep -n`, then read only those lines.
- Never print videos, images or full workflow logs. For a failed run, read only the failed step and `tail` it.
- Read one relevant file, not the whole repo. The map below says which.
- Make small edits, not whole-file rewrites. Batch related changes into one push: every push to a PR runs a full test build
  that uses about 20 of the 50 Unsplash calls allowed per hour (a 403 there is quota, not a bug).
- Don't add Claude scheduled tasks for posting. `slot-clock.yml` starts the slots for free.

## Where things are
| Slot (IST) | Kind | Code or content |
|---|---|---|
| 8 AM | devotional | `reels/devotional.py`, `reels/panchangam.py`, clips in `devotional_cache/<date>/` |
| 10 AM | retro 90s | `retro_queue/NNN-name/` (oldest unposted goes next) |
| 2 PM | family, Instagram + Facebook, not YouTube (`family_on_youtube`) | `family_queue/NNN-name/` (cast and rules in its README) |
| 5 PM | facts, YouTube + Facebook, never Instagram (`facts_youtube_only`, `facts_on_facebook`) | a temple question from `facts_ready/YYYY-MM-DD.json` if there is one (approved pictures in `devotional_cache/facts-<date>/NN.jpg`), else `reels/facts.py` (unique + true checks), `facts_*` in `config.yaml` |
| 7 PM | live fact, YouTube + Facebook, never Instagram (`facts_live_slots`) | `reels/facts.py`; ignores `facts_ready/`. A Short Vishnu filmed himself goes first: draft release `private-reel-YYYY-MM-DD-HH` (`reels/private_reel.py`) |
| 8 PM | story part | `story_clips/<series>/` |
| Sunday 12 PM | best of the week (automatic top 3) | `reels/weekly.py`, `sunday_slots` in `config.yaml` |
| Sunday 12 PM | stats review: private draft release + issue with the link | `reels/review.py` (logs are public: never print numbers) |
| any | one-off Reel | `special_queue/YYYY-MM-DD-HH/` replaces that slot once |

- YouTube-only full stories (by hand, not a slot): `youtube_queue/NNN-name/`, `reels/youtube_story.py`, workflow kind `youtube-story`.
- Slots: `SLOTS` in `main.py`; which ones run: `enabled_slots` in `config.yaml`.
- Rendering `reels/render.py`; queue Reels `scripts/family_render.py`; voice `reels/voice.py`; sound `reels/sfx.py`.
- First comment under each Reel: `reels/first_comment.py`, texts in `first_comment` in `config.yaml`; long videos: "comment" and "playlist" in their `story.json`.
- Music (Vishnu, 1 Jan): a new original piece for EVERY video, mood changing with each scene, never the built-in tunes again. New piece under a finished Reel: `scripts/new_music.py`.
- Posting: `reels/instagram.py`, `reels/youtube.py`, `reels/facebook.py`, `reels/crosspost.py`.
- Run by hand: workflow `post-reel.yml`, inputs `kind` and `dry_run` (keep `dry_run` true unless a real post is wanted).

## Rules
- The repo is public: never commit keys, personal details or photos of real people.
- Story parts use real video clips, never still photos. Check that the video matches the story and the voice is in sync.
- No market or business Reels.
- Original ideas only: never a story many channels already posted (well-known Tenali-type tales). Search first; for a known god or
  temple use a fresh angle.
- Every video: open on the strangest moment as a question under 8 words, answer it only at the end, add a small surprise every
  5-8 seconds, end with a twist or feeling. Never invent facts for suspense.
- Before any new script: check it against `reference-checklist.md` in project memory (lessons from the reference Reels) and name the ones used.
- Don't edit `state/` by hand; the workflow commits it.
