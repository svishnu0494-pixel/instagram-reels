"""The presenter in the corner of a Reel: Vishnu's own photo when there is one, else an original cartoon.

Original cartoon presenter ("Vishnu's buddy") drawn as SVG, animated by mouth flaps synced to the voice."""
import array
import base64
import struct
import subprocess
from pathlib import Path

OUTLINE = "#1b1b1b"
SKIN = "#f3c28b"
HAIR = "#2a1a14"
SHIRT = "#14a38b"


def svg(mouth_open: bool = False, blink: bool = False) -> str:
    sw = 9
    eyes = (
        f'<path d="M222 262 q22 -12 44 0" stroke="{OUTLINE}" stroke-width="{sw}" fill="none" stroke-linecap="round"/>'
        f'<path d="M334 262 q22 -12 44 0" stroke="{OUTLINE}" stroke-width="{sw}" fill="none" stroke-linecap="round"/>'
        if blink else
        f'<ellipse cx="244" cy="258" rx="24" ry="28" fill="#fff" stroke="{OUTLINE}" stroke-width="6"/>'
        f'<ellipse cx="356" cy="258" rx="24" ry="28" fill="#fff" stroke="{OUTLINE}" stroke-width="6"/>'
        f'<circle cx="249" cy="262" r="12" fill="{OUTLINE}"/><circle cx="361" cy="262" r="12" fill="{OUTLINE}"/>'
        f'<circle cx="253" cy="257" r="4" fill="#fff"/><circle cx="365" cy="257" r="4" fill="#fff"/>'
    )
    mouth = (
        f'<path d="M258 338 q42 70 84 0 z" fill="#7a1f1f" stroke="{OUTLINE}" stroke-width="{sw}" stroke-linejoin="round"/>'
        f'<path d="M280 372 q20 -16 40 0 q-20 14 -40 0z" fill="#e8636b"/>'
        if mouth_open else
        f'<path d="M262 340 q38 34 76 0" stroke="{OUTLINE}" stroke-width="{sw}" fill="none" stroke-linecap="round"/>'
    )
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="600" height="720" viewBox="0 0 600 720">
  <!-- body -->
  <path d="M90 720 q0 -170 150 -200 h120 q150 30 150 200 z" fill="{SHIRT}" stroke="{OUTLINE}" stroke-width="{sw}"/>
  <path d="M255 522 l45 60 l45 -60" fill="none" stroke="{OUTLINE}" stroke-width="7" stroke-linejoin="round"/>
  <circle cx="300" cy="615" r="8" fill="{OUTLINE}"/><circle cx="300" cy="660" r="8" fill="{OUTLINE}"/>
  <!-- neck -->
  <rect x="262" y="440" width="76" height="86" fill="{SKIN}" stroke="{OUTLINE}" stroke-width="{sw}"/>
  <!-- ears -->
  <ellipse cx="128" cy="290" rx="30" ry="40" fill="{SKIN}" stroke="{OUTLINE}" stroke-width="{sw}"/>
  <ellipse cx="472" cy="290" rx="30" ry="40" fill="{SKIN}" stroke="{OUTLINE}" stroke-width="{sw}"/>
  <!-- head -->
  <path d="M132 260 q0 -170 168 -170 q168 0 168 170 q0 210 -168 210 q-168 0 -168 -210z" fill="{SKIN}" stroke="{OUTLINE}" stroke-width="{sw}"/>
  <!-- hair -->
  <path d="M126 250 q-14 -190 174 -192 q150 -2 180 120 q8 40 -6 72 q-30 -70 -90 -86 q-40 30 -120 20 q-70 -8 -98 30 q-26 20 -40 36z" fill="{HAIR}" stroke="{OUTLINE}" stroke-width="{sw}" stroke-linejoin="round"/>
  <!-- brows -->
  <path d="M214 214 q30 -18 60 -4" stroke="{HAIR}" stroke-width="12" fill="none" stroke-linecap="round"/>
  <path d="M326 210 q30 -14 60 4" stroke="{HAIR}" stroke-width="12" fill="none" stroke-linecap="round"/>
  {eyes}
  <!-- glasses -->
  <circle cx="244" cy="260" r="46" fill="none" stroke="{OUTLINE}" stroke-width="8"/>
  <circle cx="356" cy="260" r="46" fill="none" stroke="{OUTLINE}" stroke-width="8"/>
  <path d="M290 256 q10 -8 20 0" stroke="{OUTLINE}" stroke-width="8" fill="none"/>
  <!-- nose, cheeks -->
  <path d="M300 280 q-12 28 4 34" stroke="#b9875a" stroke-width="7" fill="none" stroke-linecap="round"/>
  <circle cx="200" cy="330" r="20" fill="#f29a8e" opacity="0.6"/><circle cx="400" cy="330" r="20" fill="#f29a8e" opacity="0.6"/>
  {mouth}
</svg>'''


def render_frames(out_dir: Path, width: int) -> dict[str, Path]:
    """PNG frames for each mouth/eye state at the given width."""
    out_dir.mkdir(parents=True, exist_ok=True)
    frames = {}
    for name, kw in {"closed": {}, "open": {"mouth_open": True}, "blink": {"blink": True}}.items():
        src = out_dir / f"mascot_{name}.svg"
        src.write_text(svg(**kw), encoding="utf-8")
        png = out_dir / f"mascot_{name}.png"
        subprocess.run(["rsvg-convert", "-w", str(width), "-o", str(png), str(src)], check=True)
        frames[name] = png
    return frames


def photo_frames(photo: Path, out_dir: Path, width: int, levels: int = 6) -> list[Path]:
    """The real photo (a cut-out PNG), unchanged: only its size breathes a little and sound bars move with the voice."""
    out_dir.mkdir(parents=True, exist_ok=True)
    data = photo.read_bytes()
    pw, ph = struct.unpack(">II", data[16:24])
    W, H = 600, round(600 * ph / pw)
    href = "data:image/png;base64," + base64.b64encode(data).decode()
    shape = (0.35, 0.6, 0.85, 1.0, 0.7, 0.95, 0.55, 0.8, 0.4)
    frames = []
    for n in range(levels):
        loud = n / (levels - 1)
        s = 0.97 + 0.03 * loud  # grows from the bottom edge
        bars = "".join(f'<rect x="{165 + i * 31}" y="{H - 50 - (8 + 50 * loud * k) / 2:.1f}" width="17" '
                       f'height="{8 + 50 * loud * k:.1f}" rx="8" fill="#ffd400"/>' for i, k in enumerate(shape))
        src = out_dir / f"photo_{n}.svg"
        src.write_text(f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
<image x="{W * (1 - s) / 2:.1f}" y="{H * (1 - s):.1f}" width="{W * s:.1f}" height="{H * s:.1f}" href="{href}" xlink:href="{href}"/>
<rect x="135" y="{H - 92}" width="330" height="84" rx="42" fill="#000" opacity="0.72"/>{bars}</svg>''', encoding="utf-8")
        png = out_dir / f"photo_{n}.png"
        subprocess.run(["rsvg-convert", "--unlimited", "-w", str(width), "-o", str(png), str(src)], check=True)
        frames.append(png)
    return frames


def _loudness(audio: Path, step: float) -> list[float]:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(audio), "-ac", "1", "-ar", "8000",
                          "-f", "s16le", "-"], check=True, capture_output=True).stdout
    samples = array.array("h", raw)
    n = max(1, int(8000 * step))
    return [(sum(x * x for x in samples[i:i + n]) / n) ** 0.5 for i in range(0, len(samples), n)]


def build_track(audio: Path, work: Path, width: int, fps: int, photo: Path | None = None) -> Path:
    """A transparent video of the presenter talking in time with the voice track."""
    frames = photo_frames(photo, work / "mascot", width) if photo else render_frames(work / "mascot", width)
    step = 0.1
    levels = _loudness(audio, step)
    peak = max(levels) or 1.0
    states, last = [], "closed"
    if photo:
        smooth = 0.0
        for lv in levels:
            smooth = 0.4 * smooth + 0.6 * min(1.0, 1.4 * lv / peak)
            states.append(round(smooth * (len(frames) - 1)))
    for i, lv in enumerate([] if photo else levels):
        talking = lv > 0.12 * peak
        if talking:
            state = "open" if last != "open" else "closed"  # flap while speaking
        else:
            state = "blink" if i % 40 == 39 else "closed"
        states.append(state)
        last = state
    lines = []
    for s in states:
        lines += [f"file '{frames[s].resolve()}'", f"duration {step}"]
    lines.append(f"file '{frames[states[-1]].resolve()}'")
    lst = work / "mascot.txt"
    lst.write_text("\n".join(lines) + "\n", encoding="utf-8")
    out = work / "mascot.mov"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-vf", f"fps={fps},format=rgba", "-c:v", "qtrle", str(out)], check=True)
    return out
