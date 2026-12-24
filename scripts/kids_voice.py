"""TEMPORARY (never merge): voices the story with free Microsoft voices, a different one per character."""
import subprocess
from concurrent.futures import ThreadPoolExecutor
from scripts.kids_story import LINES
ROLE = {"N": ("te-IN-ShrutiNeural", "-4%", "+8Hz"), "M": ("te-IN-ShrutiNeural", "+6%", "+55Hz"),
        "C": ("te-IN-MohanNeural", "-6%", "-14Hz"), "W": ("te-IN-ShrutiNeural", "+0%", "-22Hz")}
# line -> who says which part; every other line is the narrator
PARTS = {
    1: ["C:ఫ్రెండ్, నీ గుండె నాకు కావాలి!", "N:అంది మొసలి. నది మధ్యలో, కోతి ఒక్కసారి వణికిపోయింది!"],
    4: ["M:ఆకలిగా ఉందా మామా? ఇదిగో, తియ్యటి నేరేడు పండ్లు!", "N:అంటూ, కోతి పండ్లు విసిరింది."],
    5: ["N:పండు నోట్లో పడగానే, మొసలి కళ్లు మెరిశాయి.", "C:అబ్బ! ఇంత తియ్యగా ఉందా!"],
    10: ["N:ఒక సాయంత్రం చింటూ అన్నాడు.", "M:మామా, ఈ పండ్లు అత్తకి కూడా తీసుకెళ్లు!"],
    13: ["N:ఒక పండు తినగానే, ఆమె కళ్లు పెద్దవయ్యాయి.", "W:అబ్బబ్బ! ఎంత తీపి!"],
    15: ["W:" + LINES[14][1]], 16: ["W:" + LINES[15][1]],
    17: ["N:మొసలి మామ అదిరిపోయాడు.", "C:అయ్యో! చింటూ నా ప్రాణ స్నేహితుడు! నేను అలా చేయలేను!"],
    18: ["W:అయితే నేను అన్నం తినను, నీతో మాట్లాడను!", "N:అని ఆమె అలిగి పడుకుంది."],
    22: ["C:చింటూ! మీ అత్త నిన్ను భోజనానికి పిలిచింది!", "N:అన్నాడు మొసలి మామ."],
    23: ["M:" + LINES[22][1]], 24: ["C:" + LINES[23][1]],
    28: ["M:మామా, ఎందుకు అలా ఉన్నావు?", "N:అని చింటూ అడిగాడు."],
    30: ["M:" + LINES[29][1]], 31: ["C:" + LINES[30][1]], 35: ["M:" + LINES[34][1]],
    36: ["C:ఏంటి! గుండెని చెట్టు మీద పెడతారా?", "N:అని మొసలి మామ ఆశ్చర్యపోయాడు."],
    37: ["M:" + LINES[36][1]], 38: ["M:" + LINES[37][1]],
    41: ["M:హోయ్!", "N:ఒక్క గెంతులో, చింటూ చెట్టు పైకి ఎక్కేశాడు!"],
    42: ["C:చింటూ, గుండె తీసుకున్నావా?", "N:అని మొసలి మామ కింద నుంచి అడిగాడు."],
    43: ["M:" + LINES[42][1]],
    44: ["M:నిన్ను నమ్మిన స్నేహితుడినే మోసం చేస్తావా మామా?", "N:అని చింటూ బాధగా అడిగాడు."],
}
TRIM = "silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse"


def voice(out, cfg):
    from reels.voice import _edge
    def one(n):
        segs = []
        for j, p in enumerate(PARTS.get(n) or ["N:" + LINES[n - 1][1]]):
            v, rate, pitch = ROLE[p[0]]
            raw = _edge(p[2:], out.parent / f"e{n:02d}-{j}.mp3", {**cfg, "edge_voice": v, "edge_rate": rate, "edge_pitch": pitch})
            segs.append(raw)
        inp = [x for s in segs for x in ("-i", str(s))]
        f = "".join(f"[{i}:a]aresample=44100,{TRIM},loudnorm=I=-16:TP=-2,aresample=44100,apad=pad_dur={0.18 if i + 1 < len(segs) else 0}[s{i}];" for i in range(len(segs)))
        f += "".join(f"[s{i}]" for i in range(len(segs))) + f"concat=n={len(segs)}:v=0:a=1[a]"
        subprocess.run(["ffmpeg", "-y", "-v", "error", *inp, "-filter_complex", f, "-map", "[a]", "-b:a", "160k", str(out / f"v{n:02d}.mp3")], check=True)
    def safe(n):
        for k in range(3):
            try:
                return one(n)
            except Exception as e:
                print("VOICE", n, str(e)[:200])
    with ThreadPoolExecutor(4) as e:
        list(e.map(safe, range(1, len(LINES) + 1)))
