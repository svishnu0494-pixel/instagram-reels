# 2 PM family Reels (Chinni and family)

Made ahead in Google Flow (project "Chinni's 3D Family Co…", Vishnu's PC Chrome), rendered with
`scripts/family_render.py`, one folder per Reel: `NNN-name/reel.mp4` + `caption.txt`.
The 2 PM slot posts the oldest folder not yet posted. Empty queue = no 2 PM post that day.

Faces (Vishnu, 26 Dec): add the pictures in `cast/` (chinni, amma, nanna, thatha, ammamma) as reference pictures to EVERY clip.
Words alone change the faces from clip to clip. Compare every shot with `cast/` before a preview.

Cast (keep identical in every prompt): CHINNI (new look from episode 005, Vishnu 16 Dec) 2-year-old Telugu girl, stylised 3D cartoon,
round face, big dark eyes, thick dark eyebrows, two fluffy curly hair puffs (space buns) high on her head
with soft wavy curls at the sides, small black crescent-moon bindi with a dot, tiny gold stud earrings,
one thin gold bangle, black-bead bracelet, dusty rose-pink party frock with a smocked bodice, big satin
rose on one shoulder and a wide flared skirt with sparkly flower prints (episodes 001-004 used pigtails
and a yellow langa); THATHA 68, grey hair, thick grey moustache, round gold-rimmed glasses, white kurta
and dhoti; AMMA ~28, green cotton saree, long braid with jasmine; NANNA ~30, short beard, light blue shirt.
Style: warm 3D animated family film look, cozy South Indian Telugu home, no text.
Look (Vishnu, 29 Dec): put this line in every clip prompt: "soft key light, soft shadows, natural skin glow, detailed cloth and
wall textures, warm glow on lamps, light dust in the air, shallow depth of field, filmic colour". Add only what the shot needs:
sunset or night sky outdoors, reflections on a wet floor or street, moving leaves, curtain or water. Two or three extras at most,
too many words confuse the model. These are prompt words, not 3D program settings.
Dialogue (Vishnu, 23 Dec): the characters must talk, not only music. Flow speaks Telugu with lip sync: one short line per 4 s shot,
in quotes in Telugu script, "only X speaks, exactly this line, once". Avoid the word చెయ్ (it came out garbled). Have every line
transcribed before rendering, then use `--talk lines.txt` for subtitles and quiet music.
8 shots x 4 s (~32 s Reel, Vishnu 19 Dec; 001-006 used 4 shots), 360p Omni Flash (32 credits). Flow often keeps props on characters between shots:
say explicitly who is or is NOT wearing/holding the prop in every shot, and check stills before rendering.

What works (stats of 22 Dec): episode 002, Chinni pranking sleeping Nanna, got 15,061 Instagram views and only 22% skipped it;
the other episodes got 181 to 1,459. So prefer pranks and mischief on a family member. Shot 1 is the funniest moment already
happening (no walking in, no empty room), and the last shot is the family member's reaction. The on-screen end line names
who to send it to (e.g. "మీ నాన్నకి పంపండి"). Captions carry at most 5 hashtags.
Add to the shot 1 prompt: "The first frame already shows the funny moment happening, faces large and close, a clear movement
within the first second, no slow reveal, no fade in." Every shot has one clear action and changes angle or distance from the
shot before it. If a shot drags, trim it: shorter is better than slow.

Mix (Vishnu, 14 Dec): alternate family fun episodes and 90s nostalgia episodes (Nanna/Thatha remember their
childhood: cassettes, Doordarshan, rotary phone, summer at ammamma's, school games). Flashback shots get
`--vintage N,M`.

Posted: 001 Chinni steals Thatha's glasses (14 Dec, by hand), 002 Nanna bindi (15 Dec), 003 90s cassette (16 Dec), 004 muggu (17 Dec), 005 ice candy (18 Dec), 006 Thatha yoga (19 Dec).

- Every queue folder (family and retro) also gets `cover.jpg` (1080x1920, close face, 2-4 big Telugu words inside the middle
  3:4 area, used on Instagram and YouTube) and `youtube_title.txt` (Telugu hook, then `|` and English search words).
