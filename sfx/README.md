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
