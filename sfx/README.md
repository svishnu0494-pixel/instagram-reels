# Sound effects

Made once with [earshot](https://github.com/Leonxlnx/earshot) (MIT; the sounds it renders belong to whoever makes them),
so the GitHub Actions run needs no extra install. `reels/sfx.py` mixes them under the voice; turn them off with
`sound_effects: false` in config.yaml, or change `sfx_volume`.

| file | earshot request | used for |
|---|---|---|
| hit.wav | "a deep cinematic impact hit" | first moment of the Reel |
| whoosh_1..3.wav | "three variations of a soft fast whoosh" (-20 LUFS) | every picture change |
| pop.wav | "a soft pop" | highlighted key word |
| ding.wav | "a bright notification ding" | closing share / comment / follow line |

## Story background sounds

Made once with [sfxwright](https://github.com/m4bwav/sfxwright) (MIT, `sfx.py synth`, no AI model), looped
seamlessly with `sfx.py loop` and levelled to -26 dB. `add_ambience` in `reels/sfx.py` puts one quiet bed under
every story Reel and adds accents on lines that mention them. Turn off with `story_ambience: false`, or change
`story_ambience_volume`.

| file | sfxwright recipe | used for |
|---|---|---|
| ambience_night.wav | `wind` (gentle, brown) + `cricket` | stories that mention night, darkness or the moon |
| ambience_fire.wav | `fire --param crackle=5` + low `wind` | stories that mention lamps, fire or torches |
| ambience_day.wav | `wind` (gentle, brown) | every other story |
| door_creak.wav | `creak --param hz=300` | a line that mentions a door (max 2 per Reel) |
| footsteps.wav | `footstep` (gravel, sneak) x4, `sequence` | a line about walking or sneaking (max 2 per Reel) |
