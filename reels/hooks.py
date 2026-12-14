"""Opening-line ("hook") formulas given to the script writer.

Adapted from the hook list in Jake Schincariol's youtube-agent-skill
(https://github.com/Jakeschincariol/youtube-agent-skill, MIT licence), trimmed to the
formulas that work for faceless 9:16 Reels with a voiceover. Formulas that need a
presenter on camera, screenshots or a personal experiment were left out.

Each script gets a small rotating subset, so hooks don't all sound the same.
"""
import random

FACT_HOOKS = [
    ("The Statistic", "a surprising, true number stated flat, then what it means",
     "only with a real, well-documented number; never round up or guess"),
    ("The Mistake", "name an error the viewer is probably making right now",
     "the mistake must be common and checkable in one second"),
    ("Contrarian Flip", "state the common belief, then say why it is wrong",
     "the very next line must give the evidence"),
    ("The Superlative", "the single oldest/biggest/fastest/strangest of something",
     "must be true; name what it beat"),
    ("The Question", "the exact question a curious viewer would type into search",
     "it must be the viewer's question, not a quiz"),
    ("The Warning", "a real cost the viewer is about to pay",
     "the cost must be real and not exaggerated; no fear-mongering"),
    ("The List", "a counted set, with the exact count in the first line",
     "every item must be different in kind"),
    ("The Insider", "how something really works inside a system people use every day",
     "no claims of secret access; only documented facts"),
    ("The Impossible", "something that sounds untrue, then prove it",
     "the proof must start in the very next line"),
    ("The Comparison", "two named things, one clear winner",
     "say the loser out loud"),
    ("The Direct Address", "name the exact viewer in the first few words (e.g. 'If you use UPI every day...')",
     "narrow beats broad"),
    ("The Clock", "bound the payoff in time ('In 40 seconds you'll know why...')",
     "the clock must be true for this Reel's length"),
]

STORY_HOOKS = [
    ("In the Middle", "drop the viewer into the most tense moment of this part, then explain",
     "the moment must really happen in this part"),
    ("The Question", "a question the viewer can only answer by watching this part",
     "answer it by the end of the part, or leave it as the cliffhanger"),
    ("The Impossible", "a situation that sounds impossible for the hero to escape",
     "the hero's clever answer must come in this part or the next"),
    ("The Warning", "someone is about to make a costly mistake",
     "the cost must be real inside the story"),
    ("The Reveal", "promise a specific clever trick will be shown, then show it",
     "show it in this part, not 'later'"),
]

RULES = ("Hook rules: the first line does one job, which is to open a question the viewer can't close without "
         "watching. One idea only. Specific beats big. Never open with a greeting, the channel name or 'in this video'.")


def hook_guide(kind: str = "fact", count: int = 4, seed=None) -> str:
    """A short prompt block with `count` rotating hook formulas for the model to choose from."""
    pool = STORY_HOOKS if kind == "story" else FACT_HOOKS
    picks = random.Random(seed).sample(pool, min(count, len(pool)))
    lines = "\n".join(f"- {name}: {shape} (careful: {fails})" for name, shape, fails in picks)
    return (f"Write the hook (first spoken line) using ONE of these formulas, whichever fits the content best:\n"
            f"{lines}\n{RULES}")
