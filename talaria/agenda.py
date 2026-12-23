"""« J'ai quoi cet après-midi ? », told from the user's own calendar: no window moves, and no model reads it.

A source is one function, (start, end) → the events between these two times, a list of
    {"title": "Dentiste", "start": "2026-12-23T14:00:00+01:00", "end": "2026-12-23T15:00:00+01:00", "all_day": False}
Times are ISO 8601, this computer's when they name no zone. An all-day event goes from its first day to the day after its last
("2026-12-23", "2026-12-24"), or to that last day's end. It only reads. It raises NoAccess when the user has not allowed it, NoCalendar
when there is none here, and anything else when it failed: then the request goes on as if there were no source.

A title was written by somebody else: it is quoted to the user, and given to no model.
"""
from __future__ import annotations

import time
from datetime import date, datetime, timedelta
from datetime import time as clock
from typing import Any, Callable, NamedTuple, Optional

from . import safety
from .i18n import short

Source = Callable[[datetime, datetime], list[dict[str, Any]]]

SHOWN = 4      # events told; the others are counted
AHEAD = 30     # days in which the next one is looked for
# Wide on purpose: an event told with its hour misleads nobody, one left out does (« esta tarde » is seven in the evening too).
HOURS = {"morning": (0, 12), "afternoon": (12, 19), "evening": (17, 24)}
SECOND = timedelta(seconds=1)


def sources(dispatch: Optional[Callable[[str, dict[str, Any]], Any]]) -> list[Source]:
    """Where a calendar linked in Hermes plugs in, on the three systems: a source that calls its tool with `dispatch(name, args)`,
    given here when that tool is there. The Mac's own is added by brain.serve, when the app says it can read it. On Windows and
    Linux the capsule must first keep `kept` in the place of `text` (brain.py, "done"), in its history and its trace."""
    return []


class NoAccess(Exception):
    """The user has not allowed this calendar to be read."""


class NoCalendar(Exception):
    """There is no calendar here."""


class Question(NamedTuple):
    when: str   # "today", "tomorrow", either with a part of the day (HOURS), "week", "next week", or "next": the next event
    code: str   # the language it was asked in


class Event(NamedTuple):
    start: datetime
    end: datetime
    all_day: bool
    title: str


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


def span(when: str, at: datetime) -> tuple[datetime, datetime]:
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
    day_of = today + timedelta(days=day == "tomorrow")
    return _at(day_of, first), _at(day_of, last)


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
        missing="Je ne trouve pas d'agenda ici. Je regarde à l'écran ?"),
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
        missing="I can't find a calendar here. Shall I look on the screen?"),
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
        missing="No encuentro ningún calendario aquí. ¿Miro en la pantalla?"),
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
        missing="Ich finde hier keinen Kalender. Soll ich auf dem Bildschirm nachsehen?"),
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

    def listed(self, events: list[Event], since: datetime, end: datetime) -> str:
        """The first events from `since`, under the name of their day when there are several, and how many remain."""
        days = _last_day(end) > since.date()
        told = sorted((max(event.start, since).date(), event.all_day, event) for event in events)
        shown = told if len(told) <= SHOWN + 1 else told[:SHOWN]
        out, before = "", None
        for day, _, event in shown:
            what = self.title(event) + self.until(event, day, days) if event.all_day or event.start < since else f"{self.hour(event.start)} {self.title(event)}"
            out += f"{self.w['between'] if out and days and day != before else ', ' if out else ''}{self.day(day) + ' ' if days and day != before else ''}{what}"
            before = day
        return out + (self.w["more"].format(n=len(told) - len(shown)) if len(told) > len(shown) else "")


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def answer(question: Question, events: list[Event], at: datetime) -> str:
    """The whole sentence that answers a plain question. What is over is not told, unless all that was asked about is."""
    start, end = span(question.when, at)
    if question.when == "next":
        return _next(events, at, question.code)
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


def unread(why: Exception, code: str) -> str:
    """Said once: it cannot be read, and what can be done instead."""
    return W[code]["closed" if isinstance(why, NoAccess) else "missing"]
