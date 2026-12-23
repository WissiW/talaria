"""« J'ai quoi cet après-midi ? », told from the user's own calendar: no window moves, and no model reads it.

A source is one function, (start, end) → the events between these two times, a list of
    {"title": "Dentiste", "start": "2026-12-23T14:00:00+01:00", "end": "2026-12-23T15:00:00+01:00", "all_day": False}
Times are ISO 8601, this computer's when they name no zone. An all-day event goes from its first day to the day after its last
("2026-12-23", "2026-12-24"), or to that last day's end. It only reads. It raises NoAccess when the user has not allowed it, NoCalendar
when there is none here, and anything else when it failed: then the request goes on as if there were no source.

A title was written by somebody else: it is quoted to the user, and given to no model.
"""
from __future__ import annotations

import re
import time
from datetime import date, datetime, timedelta
from datetime import time as clock
from typing import Any, Callable, NamedTuple, Optional

from . import safety
from .gestures import JOIN, T, _trim, fold
from .i18n import short

Source = Callable[[datetime, datetime], list[dict[str, Any]]]

SHOWN = 4      # events told; the others are counted
AHEAD = 30     # days in which the next one is looked for
# Wide on purpose: an event told with its hour misleads nobody, one left out does. An evening ends at 4 in the night.
HOURS = {"morning": (0, 12), "afternoon": (12, 19), "evening": (17, 28)}
SECOND = timedelta(seconds=1)


def sources(dispatch: Optional[Callable[[str, dict[str, Any]], Any]]) -> list[Source]:
    """Where a calendar linked in Hermes plugs in, on the three systems: a source that calls its tool with `dispatch(name, args)`,
    given here when that tool is there. The Mac's own is added by brain.serve, when the app says it can read it. On Windows and
    Linux the capsule must first keep `kept` in the place of `text` (brain.py, "done"), in its history and its trace, and do the same
    with what the voice says of it afterwards, as Activity.record does on the Mac."""
    return []


class NoAccess(Exception):
    """The user has not allowed this calendar to be read."""


class NoCalendar(Exception):
    """There is no calendar here."""


class Protected(Exception):
    """The user protected their calendar: no source of it is read."""


class Question(NamedTuple):
    when: str   # "today", "tomorrow", either with a part of the day (HOURS), "week", "next week", or "next": the next event
    code: str   # the language it was asked in


class Event(NamedTuple):
    start: datetime
    end: datetime
    all_day: bool
    title: str


class Read(NamedTuple):
    """What one `read` of the model brought back: for its closing sentence, and never shown to it."""
    events: list[Event]
    start: datetime
    end: datetime


# ── The times ──

def now() -> datetime:
    if hasattr(time, "tzset"):
        time.tzset()   # the user may have travelled since this process began
    return datetime.now().astimezone()


def _at(day: date, hour: int = 0) -> datetime:
    """That hour of that day on this computer's clock: a day may last 23 or 25 hours."""
    return datetime.combine(day + timedelta(days=hour // 24), clock(hour % 24)).astimezone()


def _time(raw: Any) -> datetime:
    return (raw if isinstance(raw, datetime) else datetime.fromisoformat(str(raw))).astimezone()


def _last_day(end: datetime) -> date:
    return (end - SECOND).date()


def span(when: str, at: datetime, code: str = "") -> tuple[datetime, datetime]:
    today = at.date()
    monday = today - timedelta(days=today.weekday())
    if when == "next":
        return at, _at(today + timedelta(days=AHEAD))
    if when == "week":   # on a Sunday, it may also be the one that comes: both, each day is named
        return _at(monday), _at(monday + timedelta(days=14 if today.weekday() == 6 else 7))
    if when == "next week":
        return _at(monday + timedelta(days=7)), _at(monday + timedelta(days=14))
    day, _, part = when.partition(" ")
    first, last = HOURS.get(part, (0, 24))
    if code == "es" and part == "afternoon":
        last = 21   # « las ocho de la tarde »
    day_of = today + timedelta(days=day == "tomorrow")
    return _at(day_of, first), _at(day_of, last)


def times(raw: Any) -> tuple[datetime, datetime]:
    """The two times a model wrote. Any time zone it adds is a habit: it is only told this computer's hour. A day alone, at the end, counts."""
    try:
        first, last = (str(raw[key]).strip() for key in ("from", "to"))
        last = re.sub(r"T24:00(:00)?$", "", last)
        start, end = (datetime.fromisoformat(at).replace(tzinfo=None).astimezone() for at in (first, last))
    except (KeyError, TypeError, ValueError):
        raise ValueError("`agenda` needs `from` and `to`, each as YYYY-MM-DDTHH:MM.") from None
    if len(last) == 10:
        end = _at(end.date(), 24)
    if not start < end <= start + timedelta(days=366):   # the Mac's calendar cuts a longer time short, without a word
        raise ValueError("`to` must come after `from`, a year later at most.")
    return start, end


# ── The events ──

def _events(raw: list[dict[str, Any]], start: datetime, end: datetime) -> list[Event]:
    """Those between these times. One that cannot be read is an error, never left out in silence."""
    out = []
    for one in raw:
        first, last = _time(one["start"]), _time(one.get("end") or one["start"])
        last = max(first, last)
        if one.get("all_day"):
            last = _at(max(first.date(), _last_day(last)), 24)
            first = _at(first.date())
        if first < end and (last > start or first >= start):
            out.append(Event(first, last, bool(one.get("all_day")), str(one.get("title") or "")))
    return out


def read(asked: list[Source], start: datetime, end: datetime) -> list[Event]:
    """Every source, asked once. One that is closed leaves the others; one that fails ends it all, for half of the events would pass
    for the whole."""
    found: set[Event] = set()
    closed: list[Exception] = []
    for source in asked:
        try:
            found.update(_events(source(start, end), start, end))
        except (NoAccess, NoCalendar) as why:
            closed.append(why)
    if len(closed) == len(asked):
        raise closed[0] if closed else NoCalendar()
    return sorted(found)


# ── What is said ──

def _hour_en(h: int, m: int) -> str:
    return f"{h % 12 or 12}{f':{m:02d}' if m else ''} {'am' if h < 12 else 'pm'}"


W: dict[str, dict[str, Any]] = {
    "fr": dict(
        when={"today": "aujourd'hui", "today morning": "ce matin", "today afternoon": "cet après-midi", "today evening": "ce soir", "tomorrow": "demain",
              "tomorrow morning": "demain matin", "tomorrow afternoon": "demain après-midi", "tomorrow evening": "demain soir",
              "week": "cette semaine", "next week": "la semaine prochaine"},
        days="lundi mardi mercredi jeudi vendredi samedi dimanche".split(), date="le {d} {m}", first="1er",
        months="janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split(),
        hour=lambda h, m: f"{h} h {m:02d}" if m else f"{h} h", at="à {h}", midnight="minuit",
        until="jusqu'à {h}", until_day="jusqu'à {d}", until_both="jusqu'à {d} {h}", joined=("jusqu'à le ", "jusqu'au "), all_day="toute la journée",
        told="{When} : {what}.", nothing="Rien de prévu {when}.", over="Plus rien de prévu {when}.", none="rien de prévu", between=" ; ",
        more=", et {n} autres", both=" et ", next="Le prochain : {what}, {when}.", no_next=f"Rien de prévu dans les {AHEAD} prochains jours.",
        quotes="« {} »", untitled="sans titre", kept="(réponse sur l'agenda)",
        closed="Je n'ai pas accès à ton agenda. Tu peux l'autoriser dans les réglages du Mac, à « Calendriers ». Je regarde à l'écran ?",
        missing="Je ne trouve pas d'agenda ici. Je regarde à l'écran ?",
        protected="Tu as protégé ton agenda, alors je ne le lis pas."),
    "en": dict(
        when={"today": "today", "today morning": "this morning", "today afternoon": "this afternoon", "today evening": "this evening", "tomorrow": "tomorrow",
              "tomorrow morning": "tomorrow morning", "tomorrow afternoon": "tomorrow afternoon", "tomorrow evening": "tomorrow evening",
              "week": "this week", "next week": "next week"},
        days="Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split(), date="{m} {d}",
        months="January February March April May June July August September October November December".split(),
        hour=_hour_en, at="at {h}", midnight="midnight",
        until="until {h}", until_day="until {d}", until_both="until {d}, {h}", joined=("", ""), all_day="all day",
        told="{When}: {what}.", nothing="Nothing planned {when}.", over="Nothing left {when}.", none="nothing planned", between="; ",
        more=", and {n} more", both=" and ", next="Next up: {what}, {when}.", no_next=f"Nothing planned in the next {AHEAD} days.",
        quotes="“{}”", untitled="untitled", kept="(an answer about the calendar)",
        closed="I don't have access to your calendar. You can allow it in the Mac's settings, under “Calendars”. Shall I look on the screen?",
        missing="I can't find a calendar here. Shall I look on the screen?",
        protected="You protected your calendar, so I don't read it."),
    "es": dict(
        when={"today": "hoy", "today morning": "esta mañana", "today afternoon": "esta tarde", "today evening": "esta noche", "tomorrow": "mañana",
              "tomorrow morning": "mañana por la mañana", "tomorrow afternoon": "mañana por la tarde", "tomorrow evening": "mañana por la noche",
              "week": "esta semana", "next week": "la semana que viene"},
        days=[f"el {day}" for day in "lunes martes miércoles jueves viernes sábado domingo".split()], date="el {d} de {m}",
        months="enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(),
        hour=lambda h, m: f"{h}:{m:02d}", at="a las {h}", midnight="medianoche",
        until="hasta las {h}", until_day="hasta {d}", until_both="hasta {d} a las {h}", joined=("hasta las medianoche", "hasta medianoche"), all_day="todo el día",
        told="{When}: {what}.", nothing="No tienes nada {when}.", over="Ya no tienes nada {when}.", none="nada previsto", between="; ",
        more=", y {n} más", both=" y ", next="Lo próximo: {what}, {when}.", no_next=f"No tienes nada en los próximos {AHEAD} días.",
        quotes="«{}»", untitled="sin título", kept="(respuesta sobre el calendario)",
        closed="No tengo acceso a tu calendario. Puedes permitirlo en los ajustes del Mac, en «Calendarios». ¿Miro en la pantalla?",
        missing="No encuentro ningún calendario aquí. ¿Miro en la pantalla?",
        protected="Has protegido tu calendario, así que no lo leo."),
    "de": dict(
        when={"today": "heute", "today morning": "heute Morgen", "today afternoon": "heute Nachmittag", "today evening": "heute Abend", "tomorrow": "morgen",
              "tomorrow morning": "morgen früh", "tomorrow afternoon": "morgen Nachmittag", "tomorrow evening": "morgen Abend",
              "week": "diese Woche", "next week": "nächste Woche"},
        days="Montag Dienstag Mittwoch Donnerstag Freitag Samstag Sonntag".split(), date="am {d}. {m}",
        months="Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split(),
        hour=lambda h, m: f"{h}:{m:02d} Uhr" if m else f"{h} Uhr", at="um {h}", midnight="Mitternacht",
        until="bis {h}", until_day="bis {d}", until_both="bis {d} {h}", joined=("bis am ", "bis zum "), all_day="ganztägig",
        told="{When}: {what}.", nothing="{When} steht nichts an.", over="{When} steht nichts mehr an.", none="nichts geplant", between="; ",
        more=", und {n} weitere", both=" und ", next="Als Nächstes: {what}, {when}.", no_next=f"In den nächsten {AHEAD} Tagen steht nichts an.",
        quotes="„{}“", untitled="ohne Titel", kept="(eine Antwort zum Kalender)",
        closed="Ich habe keinen Zugriff auf deinen Kalender. Du kannst ihn in den Einstellungen des Mac unter „Kalender“ erlauben. Soll ich auf dem Bildschirm nachsehen?",
        missing="Ich finde hier keinen Kalender. Soll ich auf dem Bildschirm nachsehen?",
        protected="Du hast deinen Kalender geschützt, deshalb lese ich ihn nicht."),
}
_QUOTES = {ord(sign): '"' for sign in "«»“”„‟"}


class _Teller:
    """The words of one answer: its language, the day it is given, and how many days ahead a day's name alone is clear."""

    def __init__(self, code: str, at: datetime, near: int = 6):
        self.w, self.today, self.near = W[code], at.date(), near

    def day(self, day: date) -> str:
        away = (day - self.today).days
        if away in (0, 1):
            return self.w["when"]["tomorrow" if away else "today"]
        return self.w["days"][day.weekday()] if 0 < away <= self.near else self.w["date"].format(
            d=self.w.get("first", 1) if day.day == 1 else day.day, m=self.w["months"][day.month - 1])

    def hour(self, at: datetime) -> str:
        return self.w["hour"](at.hour, at.minute)

    def title(self, event: Event) -> str:
        """In quotes that nothing written there can close."""
        text = safety.UNSEEN.sub("", event.title).translate(_QUOTES)
        return self.w["quotes"].format(short(text, 60) or self.w["untitled"])

    def until(self, event: Event, day: date, days: bool) -> str:
        """How long it lasts, for one told on that day that began before or goes on all day."""
        last = _last_day(event.end)
        if event.all_day:
            said = self.w["until_day"].format(d=self.day(last)) if days and last > day else self.w["all_day"]
        elif event.end == _at(day, 24):
            said = self.w["until"].format(h=self.w["midnight"])
        else:
            said = self.w["until" if event.end.date() == day else "until_both"].format(h=self.hour(event.end), d=self.day(event.end.date()))
        return f" ({said.replace(*self.w['joined'])})"

    def listed(self, events: list[Event], since: datetime, end: datetime, named: bool = False) -> str:
        """The first events from `since`, and how many remain. Each day is named when there are several, or when it has to be (`named`)."""
        days = _last_day(end) > since.date()
        told = sorted((max(event.start, since).date(), event.all_day, event) for event in events)
        shown = told if len(told) <= SHOWN + 1 else told[:SHOWN]
        out, before = "", None if days or named else since.date()
        for day, _, event in shown:
            timed = not event.all_day and event.start >= since
            what = f"{self.hour(event.start)} {self.title(event)}" if timed else self.title(event)
            if not timed or days and event.end - event.start > timedelta(days=1):
                what += self.until(event, day, days)
            out += f"{'' if not out else ', ' if day == before else self.w['between']}{'' if day == before else self.day(day) + ' '}{what}"
            before = day
        return out + (self.w["more"].format(n=len(told) - len(shown)) if len(told) > len(shown) else "")


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def answer(question: Question, events: list[Event], at: datetime) -> str:
    """The whole sentence that answers a plain question. What is over is not told, unless all that was asked about is."""
    start, end = span(question.when, at, question.code)
    if question.when == "next":
        return _next(events, at, question.code)
    if question.when.endswith("evening"):   # still one evening: only what comes after midnight has its day named
        end = _at(start.date(), 24)
        events = [event for event in events if event.start < end or not event.all_day]
    say = _Teller(question.code, at, max(6, (_last_day(end) - at.date()).days))
    when, since = say.w["when"][question.when], start
    if at.hour < 4 and question.when.startswith("tomorrow"):   # before going to bed, « demain » may be the day that has begun
        when += f" ({say.w['days'][start.weekday()].removeprefix('el ')})"
    left = events
    if at < end:
        since = max(start, at)
        left = [event for event in events if event.end > at or event.start >= at]
    words = {"when": when, "When": _capital(when)}
    if not left:
        return say.w["over" if events else "nothing"].format(**words)
    return say.w["told"].format(what=say.listed(left, since, end), **words)


def _next(events: list[Event], at: datetime, code: str) -> str:
    """The next one that has an hour: a day off or a birthday is only told when there is nothing else."""
    say = _Teller(code, at)
    coming = [event for event in events if event.start > at]
    coming = [event for event in coming if not event.all_day] or coming
    if not coming:
        return say.w["no_next"]
    first = min(event.start for event in coming)
    what = say.w["both"].join(say.title(event) for event in coming if event.start == first)
    day = "" if first.date() == at.date() else say.day(first.date())
    when = f"{day} ({say.w['all_day']})" if coming[0].all_day else f"{day} {say.w['at'].format(h=say.hour(first))}".strip()
    return say.w["next"].format(what=what, when=when)


def fill(said: str, mark: str, reads: list[Read], code: str, at: datetime, sure: bool = True) -> str:
    """The model's sentence with the events where it left `mark`: one read for each. Otherwise all of them together, once; and when it
    has several places, or it is not `sure` which read is whose, each day named: none is ever told as another."""
    say = _Teller(code, at)
    first, *rest = said.split(mark)
    one_each = len(rest) == len(reads)
    named = not sure or len(rest) > 1 and not one_each
    if named or not one_each:
        reads = [Read(sorted({event for one in reads for event in one.events}), min(one.start for one in reads), max(one.end for one in reads))]
        rest = rest[-1:]
    return first + "".join((say.listed(one.events, one.start, one.end, named) if one.events else say.w["none"]) + after for one, after in zip(reads, rest))


def unread(why: Exception, code: str) -> str:
    """Said once: it cannot be read, and what can be done instead. Each time when the user protected it: there is nothing instead."""
    return W[code]["protected" if isinstance(why, Protected) else "closed" if isinstance(why, NoAccess) else "missing"]


# ── The plain questions ──

# A question is plain only when every word of it is known, as for a gesture (gestures.py): « …et préviens Camille » is the model's.
# Folded (gestures.fold). {w}: a time, the `link` before it or not; {a}: `about`, or nothing; {some}: `some`.
# "hears": it asks only with its « ? »; without, it tells.
ASKS: dict[str, dict[str, Any]] = {
    "fr": dict(
        when={"today": "aujourd hui|la journee", "today morning": "ce matin", "today afternoon": "cet apres midi|cette apres midi|cet aprem|cette aprem",
              "today evening": "ce soir", "tomorrow": "demain", "tomorrow morning": "demain matin", "tomorrow afternoon": "demain apres midi|demain aprem",
              "tomorrow evening": "demain soir", "week": "cette semaine|la semaine", "next week": "la semaine prochaine|semaine prochaine"},
        link="pour|de|dans", about="de prevu|comme rendez vous|comme rdv|au programme|(?:dans|sur) (?:mon|l) agenda|dans mon calendrier",
        some="quelque chose|un truc|des trucs|un rendez vous|des rendez vous|un rdv|des rdv",
        asks=["(?:j ai quoi|qu est ce que j ai|qu ai je|quoi de prevu|(?:dis|dire|dites|redis)(?: moi)? ce que j ai){a} {w}{a}", "{w} (?:j ai quoi|qu est ce que j ai){a}",
              "(?:c est quoi|quel est|quels sont|(?:dis|dire|donne|donner|lis)(?: moi)?) (?:mon agenda|mon planning|mon programme|mes rendez vous|mes rdv) {w}",
              "(?:qu est ce qu il y a|qu y a t il|il y a quoi|y a quoi) (?:dans|sur|a) mon agenda {w}", "quels rendez vous (?:j ai|ai je|est ce que j ai) {w}",
              "(?:est ce que j ai|ai je) {some}{a} {w}"],
        hears=["j ai {some}{a} {w}"],
        next=["(?:c est quoi|quel est|quand est|c est quand|il est quand|a quelle heure est|(?:dis|dire|donne)(?: moi)?) mon prochain (?:rendez vous|rdv)",
              "mon prochain (?:rendez vous|rdv) (?:c est|il est) (?:quoi|quand|a quelle heure)"]),
    "en": dict(
        when={"today": "today", "today morning": "this morning", "today afternoon": "this afternoon", "today evening": "this evening|tonight", "tomorrow": "tomorrow",
              "tomorrow morning": "tomorrow morning", "tomorrow afternoon": "tomorrow afternoon", "tomorrow evening": "tomorrow evening|tomorrow night",
              "week": "this week", "next week": "next week"},
        link="for", about="on|planned|scheduled|coming up|(?:on|in) (?:my|the) (?:calendar|schedule|agenda|diary)",
        some="anything|something|an appointment|a meeting|any (?:appointments?|meetings?|events?)",
        asks=["(?:what do i have|what have i got|(?:tell|remind)(?: me)? what (?:i have|i ve got)){a} {w}{a}", "{w} what (?:do i have|have i got){a}",
              "(?:what s|what is|tell me|give me|read me) my (?:schedule|calendar|agenda|day) {w}", "what does my (?:day|week|schedule|calendar|agenda) look like {w}",
              "(?:what s|what is) (?:on|in) my (?:calendar|schedule|agenda|diary) {w}", "what (?:appointments|meetings|events) (?:do i have|have i got) {w}",
              "what are my (?:appointments|meetings|events) {w}", "(?:do i have|have i got) {some}{a} {w}"],
        next=["(?:what s|what is|when s|when is|what time s|what time is|at what time is|tell me) my next (?:appointment|meeting|event)",
              "what s next on my (?:calendar|schedule|agenda)"]),
    "es": dict(
        when={"today": "hoy", "today morning": "esta manana", "today afternoon": "esta tarde", "today evening": "esta noche", "tomorrow": "manana",
              "tomorrow morning": "manana (?:por|en) la manana", "tomorrow afternoon": "manana (?:por|en) la tarde", "tomorrow evening": "manana (?:por|en) la noche",
              "week": "esta semana", "next week": "la semana que viene|la proxima semana|la semana proxima"},
        link="para|de", about="programado|previsto|planeado|agendado|apuntado|en (?:mi|la) agenda|en (?:mi|el) calendario", some="algo|citas|una cita|alguna cita",
        asks=["(?:(?:dime|decirme|recuerdame) )?(?:que|lo que) tengo{a} {w}{a}", "{w} que tengo{a}", "que hay en mi (?:agenda|calendario) {w}", "que citas tengo {w}",
              "(?:cual es|cuales son|como es|como esta|dime|decirme|leeme) (?:mi agenda|mi calendario|mi programa|mis citas) {w}"],
        hears=["tengo {some}{a} {w}"],
        next=["(?:cual es|cuando es|a que hora es|dime|decirme|cuando tengo) (?:mi|la) (?:proxima|siguiente) cita"]),
    "de": dict(
        when={"today": "heute", "today morning": "heute morgen|heute fruh|heute vormittag", "today afternoon": "heute nachmittag", "today evening": "heute abend",
              "tomorrow": "morgen", "tomorrow morning": "morgen fruh|morgen vormittag", "tomorrow afternoon": "morgen nachmittag", "tomorrow evening": "morgen abend",
              "week": "diese woche", "next week": "nachste woche|kommende woche"},
        link="fur", about="vor|geplant|an terminen|(?:im|in meinem) kalender|auf dem plan", some="etwas|was|termine|einen termin",
        asks=["was (?:habe|hab) ich {w}(?: noch| alles)?{a}", "was (?:steht|liegt) {w}(?: noch| alles)? (?:an|(?:im|in meinem) kalender|auf dem plan)",
              "welche termine (?:habe|hab) ich {w}", "was sind meine termine {w}", "(?:sag|sagen)(?: mir)? was ich {w} (?:vorhabe|vorhab|habe|hab)", "(?:habe|hab) ich {w} {some}{a}"],
        next=["(?:was|wann|welcher|um wie viel uhr) ist mein nachster termin", "(?:was|wann|um wie viel uhr) (?:habe|hab) ich (?:meinen|den) nachsten termin"]),
}


def _forms(code: str) -> list[tuple[re.Pattern[str], bool]]:
    """The questions of a language, and whether each needs its « ? »."""
    t = ASKS[code]
    times = "|".join(f"(?P<{when.replace(' ', '_')}>{words})" for when, words in t["when"].items())
    parts = {"{w}": f"(?:(?:{t['link']}) )?(?:{times})", "{a}": f"(?: (?:{t['about']}))?", "{some}": f"(?:{t['some']})"}

    def form(ask: str) -> re.Pattern[str]:
        for mark, words in parts.items():
            ask = ask.replace(mark, words)
        return re.compile(ask)
    return [(form(ask), kind == "hears") for kind in ("asks", "hears", "next") for ask in t.get(kind, ())]


_FORMS = {code: _forms(code) for code in ASKS}


def asked(text: Any, language: str = "fr") -> Optional[Question]:
    """The plain question these words are, or None: the model."""
    raw, own = str(text or ""), str(language or "")[:2].lower()
    if len(raw) > 300:
        return None
    for code in sorted(ASKS, key=lambda one: one != own):
        t = T[code]
        said = _trim(fold(raw), "|".join((JOIN, t["before"], t["polite"], t["asks"])), t["polite"])
        for form, tells in _FORMS[code]:
            found = form.fullmatch(said)
            if found and ("?" in raw or not tells):
                return Question(next((when.replace("_", " ") for when, words in found.groupdict().items() if words), "next"), code)
    return None
