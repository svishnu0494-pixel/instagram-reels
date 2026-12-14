"""Today's Telugu panchangam, computed (not looked up): weekday, samvatsaram, lunar month, paksha,
tithi, nakshatram and Dhanurmasam, for sunrise at Hyderabad.

Sun and Moon positions come from PyEphem (VSOP87 / ELP lunar theory); nakshatram and the solar month
use the Lahiri (Chitrapaksha) ayanamsa, like the Telugu calendars. Tithi and nakshatram are the ones
running at sunrise (the Telugu rule), with the IST time they end. Months are amavasyant (Telugu)."""
import math
from datetime import date, datetime, timedelta, timezone

import ephem

IST = timezone(timedelta(hours=5, minutes=30))
HYDERABAD = ("17.385", "78.4867")

WEEKDAYS = ["సోమవారం", "మంగళవారం", "బుధవారం", "గురువారం", "శుక్రవారం", "శనివారం", "ఆదివారం"]  # Python weekday()
TITHIS = ["పాడ్యమి", "విదియ", "తదియ", "చవితి", "పంచమి", "షష్ఠి", "సప్తమి", "అష్టమి", "నవమి", "దశమి",
          "ఏకాదశి", "ద్వాదశి", "త్రయోదశి", "చతుర్దశి"]
NAKSHATRAS = ["అశ్విని", "భరణి", "కృత్తిక", "రోహిణి", "మృగశిర", "ఆరుద్ర", "పునర్వసు", "పుష్యమి", "ఆశ్లేష",
              "మఖ", "పుబ్బ", "ఉత్తర", "హస్త", "చిత్త", "స్వాతి", "విశాఖ", "అనూరాధ", "జ్యేష్ఠ", "మూల",
              "పూర్వాషాఢ", "ఉత్తరాషాఢ", "శ్రవణ", "ధనిష్ఠ", "శతభిష", "పూర్వాభాద్ర", "ఉత్తరాభాద్ర", "రేవతి"]
MONTHS = ["చైత్ర", "వైశాఖ", "జ్యేష్ఠ", "ఆషాఢ", "శ్రావణ", "భాద్రపద", "ఆశ్వయుజ", "కార్తీక", "మార్గశిర",
          "పుష్య", "మాఘ", "ఫాల్గుణ"]
MONTHS_EN = ["Chaitra", "Vaishakha", "Jyeshtha", "Ashadha", "Shravana", "Bhadrapada", "Ashvayuja", "Kartika",
             "Margashira", "Pushya", "Magha", "Phalguna"]
SAMVATSARAS = ["ప్రభవ", "విభవ", "శుక్ల", "ప్రమోదూత", "ప్రజోత్పత్తి", "ఆంగీరస", "శ్రీముఖ", "భావ", "యువ", "ధాత",
               "ఈశ్వర", "బహుధాన్య", "ప్రమాది", "విక్రమ", "వృష", "చిత్రభాను", "స్వభాను", "తారణ", "పార్థివ", "వ్యయ",
               "సర్వజిత్", "సర్వధారి", "విరోధి", "వికృతి", "ఖర", "నందన", "విజయ", "జయ", "మన్మథ", "దుర్ముఖి",
               "హేవిళంబి", "విళంబి", "వికారి", "శార్వరి", "ప్లవ", "శుభకృత్", "శోభకృత్", "క్రోధి", "విశ్వావసు", "పరాభవ",
               "ప్లవంగ", "కీలక", "సౌమ్య", "సాధారణ", "విరోధికృత్", "పరీధావి", "ప్రమాదీచ", "ఆనంద", "రాక్షస", "నల",
               "పింగళ", "కాళయుక్తి", "సిద్ధార్థి", "రౌద్రి", "దుర్మతి", "దుందుభి", "రుధిరోద్గారి", "రక్తాక్షి", "క్రోధన", "అక్షయ"]
assert len(SAMVATSARAS) == 60 and len(NAKSHATRAS) == 27


def _ed(dt: datetime) -> ephem.Date:
    return ephem.Date(dt.astimezone(timezone.utc).replace(tzinfo=None))


def _dt(d: float) -> datetime:
    return ephem.Date(d).datetime().replace(tzinfo=timezone.utc).astimezone(IST)


def ayanamsa(d: float) -> float:
    """Lahiri ayanamsa in degrees (23.857 deg at J2000, ~50.29" a year)."""
    t = (d - ephem.J2000) / 36525.0
    return 23.857092 + 1.396971 * t + 0.000308 * t * t


def _lon(body, d: float) -> float:
    body.compute(ephem.Date(d), epoch=ephem.Date(d))
    return math.degrees(ephem.Ecliptic(body, epoch=ephem.Date(d)).lon)


def sun_moon(d: float) -> tuple[float, float]:
    """Tropical apparent longitudes of the Sun and Moon (degrees, equinox of date)."""
    return _lon(ephem.Sun(), d), _lon(ephem.Moon(), d)


def elongation(d: float) -> float:
    s, m = sun_moon(d)
    return (m - s) % 360


def sid_moon(d: float) -> float:
    return (sun_moon(d)[1] - ayanamsa(d)) % 360


def sid_sun(d: float) -> float:
    return (sun_moon(d)[0] - ayanamsa(d)) % 360


def _end(d: float, f, step: float) -> float:
    """Time after d when floor(f/step) changes (f increasing, wraps at 360)."""
    cur = int(f(d) // step)
    lo, hi = d, d
    while int(f(hi) // step) == cur:
        lo, hi = hi, hi + 0.1
    for _ in range(30):
        mid = (lo + hi) / 2
        if int(f(mid) // step) == cur:
            lo = mid
        else:
            hi = mid
    return hi


def new_moon_before(d: float) -> float:
    return float(ephem.previous_new_moon(ephem.Date(d)))


def lunar_month(d: float) -> tuple[int, bool]:
    """Amavasyant month index (0 = Chaitra) and whether it is an adhika (extra) month.
    The month is named after the sidereal sign the Sun is in at the new moon that starts it."""
    nm = new_moon_before(d)
    sign = int(sid_sun(nm) // 30)
    nxt = float(ephem.next_new_moon(ephem.Date(nm + 1)))
    adhika = int(sid_sun(nxt) // 30) == sign  # no solar ingress during the month
    return (sign + 1) % 12, adhika


def sunrise(day: date) -> datetime:
    obs = ephem.Observer()
    obs.lat, obs.lon = HYDERABAD
    obs.pressure, obs.horizon = 0, "-0:34"
    start = datetime(day.year, day.month, day.day, tzinfo=IST)
    return _dt(float(obs.next_rising(ephem.Sun(), start=_ed(start))))


def dhanurmasam(day: date) -> dict | None:
    """Dhanurmasam = the Sun in sidereal Dhanus (Sagittarius). Returns start/end dates and the day number."""
    d = float(_ed(sunrise(day)))
    if not 240 <= sid_sun(d) < 270:
        return None
    start = d
    while 240 <= sid_sun(start - 1) < 270:
        start -= 1
    start = _ingress(start - 1.5, 240)
    end = _ingress(d, 270)
    return {"start": _dt(start), "end": _dt(end), "day": (day - _dt(start).date()).days + 1}


def _ingress(d: float, deg: float) -> float:
    """First time after d when the Sun's sidereal longitude reaches deg."""
    f = lambda x: (sid_sun(x) - deg) % 360  # noqa: E731  jumps from ~359.99 to 0 at the ingress
    lo = d
    while f(lo + 1) > f(lo):
        lo += 1
    hi = lo + 1
    for _ in range(30):
        mid = (lo + hi) / 2
        if f(mid) > f(lo) - 1e-9 and f(mid) > 180:
            lo = mid
        else:
            hi = mid
    return hi


def today(day: date | None = None) -> dict:
    day = day or datetime.now(IST).date()
    rise = sunrise(day)
    d = float(_ed(rise))
    el = elongation(d)
    t = int(el // 12)  # 0..29
    paksha = "శుద్ధ" if t < 15 else "బహుళ"
    if t == 14:
        tithi = "పౌర్ణమి"
    elif t == 29:
        tithi = "అమావాస్య"
    else:
        tithi = TITHIS[t % 15]
    tithi_end = _dt(_end(d, elongation, 12))
    nak = int(sid_moon(d) // (360 / 27))
    nak_end = _dt(_end(d, sid_moon, 360 / 27))
    month, adhika = lunar_month(d)
    shaka = day.year - 78 if month < 9 or day.month > 6 else day.year - 79
    samvatsara = SAMVATSARAS[(shaka + 11) % 60]
    observances = []
    if t in (10, 25):
        observances.append("ఏకాదశి")
    if t == 14:
        observances.append("పౌర్ణమి")
    if t == 29:
        observances.append("అమావాస్య")
    dh = dhanurmasam(day)
    if dh and t == 10:
        observances.append("వైకుంఠ ఏకాదశి (ముక్కోటి ఏకాదశి)")
    return {
        "date": day.isoformat(),
        "weekday": WEEKDAYS[day.weekday()],
        "weekday_index": day.weekday(),
        "samvatsara": samvatsara,
        "month": ("అధిక " if adhika else "") + MONTHS[month],
        "month_en": ("Adhika " if adhika else "") + MONTHS_EN[month],
        "paksha": paksha,
        "tithi": tithi,
        "tithi_index": t,
        "tithi_end": tithi_end.strftime("%H:%M"),
        "tithi_end_day": tithi_end.date().isoformat(),
        "nakshatra": NAKSHATRAS[nak],
        "nakshatra_end": nak_end.strftime("%H:%M"),
        "nakshatra_end_day": nak_end.date().isoformat(),
        "sunrise": rise.strftime("%H:%M"),
        "dhanurmasam_day": dh["day"] if dh else None,
        "dhanurmasam_start": dh["start"].date().isoformat() if dh else None,
        "observances": observances,
    }


def spoken(p: dict) -> str:
    """One natural Telugu sentence for the voiceover."""
    head = f"ఈరోజు {p['weekday']}, {p['samvatsara']} నామ సంవత్సరం, {p['month']} మాసం, {p['paksha']} {p['tithi']}"
    tail = f", {p['nakshatra']} నక్షత్రం."
    if p.get("dhanurmasam_day"):
        tail += f" ధనుర్మాసంలో {p['dhanurmasam_day']}వ రోజు."
    return head + tail


if __name__ == "__main__":
    import json
    import sys
    d = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else None
    print(json.dumps(today(d), ensure_ascii=False, indent=1))
