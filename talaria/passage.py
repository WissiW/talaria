"""A text put again in other words where the user selected it: which requests are about it, and what the new one changed.
Pure: nothing is read, kept or done here.

Only what two texts say for certain is compared: figures with their unit, dates, hours, phone numbers, addresses, links, and
names. A wrong amount that is missed misleads; a right one called doubtful annoys, and nobody reads the tenth warning. The
known limits, and which of the two each one costs, are in tests/test_passage.py."""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Callable, Iterable, Optional

from . import safety

# ── Do the words point to a text? ────────────────────────────────────────────
# The Mac app gets POINTS with the other rules (commands._guard), and reads it on words folded the same way: no capital, no
# accent. A wrong yes hands the model a text it did not need; a wrong no costs a turn, since it can still ask for it.
_END = r"(?=\s*(?:$|[.,;:!?]))"   # « das » opens a name, « that » a clause: alone at the end, they point
_HOW = (r"court|long(?!temps)|bref|breve|poli|simple|clair|formel|familier|sec\b|seche|froid|direct|gentil|concis|doux|douce|ferme\b|naturel|chaleureu|diplomat|professionnel|pro\b|sobre"
        r"|detaill|lisible|fluide")
POINTS = "|".join((
    r"\bca\b(?! (?:va|marche|suffit|y est)\b)|\bce(?:la|ci)\b|\b(?:this|that)" + _END + r"|\besto\b|(?<!\bpor )\beso\b|\b(?:das|dies)(?: hier)?" + _END,
    # The text by its name
    r"\b(?:ce|cet|cette|ces|le|la|les|mon|ma|mes|du|au|derniere|premiere) (?:textes?|paragraphes?|passages?|phrases?|extraits?|selection)\b|\bces? mots?\b(?! de passe)|\b(?:selection|surlign)ne\w*",
    r"\b(?:this|that|the|these|my|last|first) (?:text|paragraph|passage|sentence|wording|selection)s?\b|\b(?:this|that|these) words?\b|\b(?:selected|highlighted)\b|\bwhat (?:does|do) .{1,30} mean\b",
    r"\b(?:este|ese|el|mi|esta|esa|la|ultima|primera) (?:texto|parrafo|pasaje|fragmento|frase|seleccion)\b|\b(?:esta|esa) palabra\b|\bseleccionad\w*",
    r"\b(?:dies\w*|de[nrm]|das|mein\w*|im|letzten?|ersten?) (?:text|absatz|abschnitt|satz|auswahl)\b|\bdieses wort\b|\bmarkierte\w*",
    # What is done to one. « Raccourcis » is also an app, and a key
    r"(?<!ouvre )(?<!lance )(?<!l'app )(?<!les )(?<!des )(?<!mes )\braccourci(?:s|r|ssez)\b(?! clavier)|\b(?:corrig|reformul|tradui|simplifi|amelior|condens|etoff|reecri|tutoi|vouvoi)\w*|\b(?:developpe|allonge)[rz]?\b",
    r"\bresume(?:[rz]|[- ]|" + _END + r")(?!(?:the|my|it|playing|playback|music|video)\b)|\b(?:fautes|orthographe|ponctuation)\b|\b(?:synonym|sinonim)",
    r"\b(?:shorten|rewrit|rephras|reword|paraphras|translat|summari[sz]|proofread|simplif|condens|improv)\w*|\bfix it\b|\b(?:typos?|spelling|grammar|punctuation)\b",
    r"\b(?:acort|reescrib|reformul|traduc|traduzc|resumel|resumir|mejoral)\w*|\bortografia\b",
    r"^kurze\b|^kurz (?:das|den|es)\b|\bkurzen" + _END + r"|\b(?:korrigier|ubersetz|umformulier|formulier|vereinfach|verbesser)\w*"
    r"|\bfass\w* .*zusammen\b|\bzusammenfass\w*|\bschreib\w* .*um\b|\b(?:rechtschreib|tippfehler|grammatik)\w*",
    # What it should become
    r"\b(?:plus|moins|trop) (?:" + _HOW + r")",
    r"\b(?:shorter|longer|simpler|clearer|politer|friendlier|nicer|warmer|firmer)\b"
    r"|\b(?:more|less|too) (?:polite|(?:in)?formal|casual|friendly|direct|concise|professional|natural|simple|clear|detailed|diplomatic|wordy|long|short)\b",
    r"\b(?:mas|menos|demasiado) (?:cort|larg|breve|educad|amable|formal|informal|sencill|simple|clar|direct|concis|profesional|natural|cercan|detallad)",
    r"\b(?:kurzer|langer|hoflicher|freundlicher|formeller|formlicher|einfacher|klarer|direkter|knapper|lockerer|sachlicher|professioneller|naturlicher|netter)\b|\bzu lang\b",
    r"\ben (?:anglais|francais|espagnol|allemand|italien|portugais|neerlandais)\b|\b(?:in|into) (?:english|french|spanish|german|italian|portuguese|dutch)\b"
    r"|\b(?:en|al) (?:ingles|frances|espanol|aleman|italiano|portugues)\b|\b(?:auf|ins) (?:englisch|franzosisch|spanisch|deutsch|italienisch|portugiesisch|niederlandisch)",
    r"\bau (?:passe|present|futur)\b|\b(?:past|present|future) tense\b|\ben (?:pasado|futuro)\b|\bvergangenheit\b"
    r"|\b(?:en|in) \w+ (?:phrases?|lignes?|mots|sentences?|lines|words|frases?|lineas|palabras|satz\w*|zeilen|worten)\b"
    r"|\b(?:en|into|in) (?:une |a |una |eine )?list[ae]?\b",
))
_POINTS_RE = re.compile(POINTS)


def points_to_text(said: str) -> bool:
    """The request is about a text the user has under their eyes: « raccourcis ça », « plus poli », « en anglais »."""
    return _POINTS_RE.search(safety._fold(said)) is not None


# ── What the new text changed ────────────────────────────────────────────────
def _named(rows: Iterable[str], start: int) -> tuple[dict[str, int], frozenset[str]]:
    return ({word: i for i, row in enumerate(rows, start) for word in row.replace("|", " ").split()},
            frozenset(word for row in rows for word in row.partition("|")[2].split()))


# After the bar, the words that are also something else (« mon », "may"): they only confirm a date.
_MONTHS, _SHORT_MONTHS = _named((
    "janvier january enero januar | janv jan", "fevrier february febrero februar | fevr feb", "mars marzo marz | march mar", "avril april abril | avr apr abr", "mai mayo | may", "juin june junio juni | jun",
    "juillet july julio juli | juil jul", "aout august agosto | aug ago", "septembre september septiembre | sept sep", "octobre october octubre oktober | oct okt", "novembre november noviembre | nov",
    "decembre december diciembre dezember | dec dez dic"), 1)
_WEEKDAYS, _SHORT_WEEKDAYS = _named((
    "lundi monday lunes montag | lun mon mo", "mardi tuesday martes dienstag | mar tue di", "mercredi wednesday miercoles mittwoch | mer wed mie mi", "jeudi thursday jueves donnerstag | jeu thu jue do",
    "vendredi friday viernes freitag | ven fri vie fr", "samedi saturday sabado samstag sonnabend | sam sat sab sa", "dimanche sunday domingo sonntag | dim sun dom so"), 0)
# Small and round numbers are often put in words, the others seldom.
_WORDS = {word: i for i, row in enumerate((
    "deux two dos zwei", "trois three tres drei", "quatre four cuatro vier", "cinq five cinco funf", "six seis sechs", "sept seven siete sieben", "huit eight ocho acht", "neuf nine nueve neun",
    "dix ten diez zehn", "onze eleven once elf", "douze twelve doce zwolf"), 2) for word in row.split()}
_WORDS.update({word: value for value, row in {
    1: "une un one una ein eine", 15: "quinze fifteen quince funfzehn quinzaine", 20: "vingt twenty veinte zwanzig vingtaine", 30: "trente thirty treinta dreißig trentaine",
    40: "quarante forty cuarenta vierzig quarantaine", 50: "cinquante fifty cincuenta funfzig cinquantaine", 60: "soixante sixty sesenta sechzig soixantaine", 100: "hundred cien hundert centaine",
    1000: "mille thousand mil tausend", 10: "dizaine", 12: "dozen douzaine docena dutzend"}.items() for word in row.split()})
_UNITS = {"€": "€", "eur": "€", "euro": "€", "euros": "€", "$": "$", "usd": "$", "dollar": "$", "dollars": "$", "dolar": "$", "dolares": "$", "£": "£", "gbp": "£", "chf": "chf",
          "%": "%", "percent": "%", "per cent": "%", "pour cent": "%", "por ciento": "%", "prozent": "%"}
_TIMES = {"k": 1e3, "mille": 1e3, "mil": 1e3, "thousand": 1e3, "tausend": 1e3, "tsd": 1e3, "m": 1e6, "mio": 1e6, "million": 1e6, "millions": 1e6, "millionen": 1e6, "millon": 1e6, "millones": 1e6,
          "md": 1e9, "mds": 1e9, "mrd": 1e9, "bn": 1e9, "milliard": 1e9, "milliards": 1e9, "milliarde": 1e9, "milliarden": 1e9, "billion": 1e9, "mil millones": 1e9}


def _one_of(words: Iterable[str]) -> str:
    return "(?:" + "|".join(sorted(map(re.escape, words), key=len, reverse=True)) + ")"


_MONTH, _UNIT, _WORD, _TIMES_WORD = map(_one_of, (_MONTHS, _UNITS, _WORDS, _TIMES))
_TO = r" ?(?:[-&]|\b(?:a|au|et|ou|to|and|or|till|until|y|o|al|und|oder|bis|bis zum)\b) ?(?:le |the |el |las? |den |dem )?"   # « 14 à 16 h », "May 3 to 7"
_LINK = re.compile(r"(?:(?:https?://|www\.)[^\s<>\"»)]+"
                   r"|(?<![\w.@-])[a-z0-9-]{2,}(?:\.[a-z0-9-]+)*\.(?:com|org|net|info|eu|io|app|fr|es|de|at|ch|be|uk)(?![\w-]|\.\w)(?:/[^\s<>\"»)]*)?)(?<![.,;:!?])")
_MAIL = re.compile(r"(?<![\w.+-])" + safety._MAIL_RE.pattern)
_PHONE = re.compile(r"(?:\+|\b00)[1-9](?:(?:[./-]| ?[()] ?| )?\d){7,13}(?!\d)|\b0\d([ .-]?)\d\d(?:\1\d\d){3}(?!\d)|\b0\d{2,5}[ /-]\d{3,}(?:[ -]\d{2,})*")
_DATE = re.compile(r"(?<![\d/.])(?:(?P<y>\d{4})-(?P<m>\d\d)-(?P<d>\d\d)|(?P<d2>\d{1,2})([/.-])(?P<m2>\d{1,2})\5(?P<y2>\d{4}|\d\d)"
                   r"|(?P<d3>\d{1,2})/(?P<m3>\d{1,2})|(?P<d4>\d{1,2})\.(?P<m4>\d{1,2})\.)(?![\d/])")
_MONTH_OF = re.compile(r"(?<![\d/.])(0?[1-9]|1[0-2])/(\d{4})(?![\d/])")
_D = r"(?<![\d.,/])(?:0?[1-9]|[12]\d|3[01])(?:er|st|nd|rd|th)?"
_NTH = rf"(?:{_D}\.?)"
_NO_DAY = rf"(?!\d|[:.,]\d| ?(?:h|uhr|am|pm|[ap]\. ?m)\b| ?{_UNIT})"
_DAY = re.compile(rf"((?:{_NTH}(?:{_TO}|, ?)){{0,9}})({_NTH})[ -](?:de |of )?({_MONTH})\b|\b({_MONTH})\.? ({_D}{_NO_DAY}(?:(?:{_TO}|, ?){_D}{_NO_DAY}){{0,9}})")
_ALONE = re.compile(rf"\b{_MONTH}\b")
_WEEKDAY = re.compile(rf"\b(?:{_one_of(set(_WEEKDAYS) - _SHORT_WEEKDAYS)}(?=s?\b)|{_one_of(_SHORT_WEEKDAYS)}(?=\b[.,]{{0,2}} ?[\d|]))")
_MORNING = r"am\b|a\. ?m\b\.?|du matin\b|de la manana\b|in the morning\b|morgens\b"
_EVENING = r"pm\b|p\. ?m\b\.?|du soir\b|de l'apres-midi\b|de la (?:tarde|noche)\b|in the (?:afternoon|evening)\b|nachmittags\b|abends\b"
_H = r"(?:2[0-3]|[01]?\d)(?!\d)"
_OF_HOURS = r"(?:h(?:eures?|oras?|ours?|rs?)?|uhr|stunden?|std)(?![a-z])"
_TIME = re.compile(rf"(?<![\w.,:/])((?:{_H}{_TO}){{0,4}})({_H})(?:([:.])([0-5]\d)(?!\d))?(?: ?({_OF_HOURS})(?: ?([0-5]\d)(?!\d|[.,]\d| ?{_UNIT}))?)?(?: ?(?:(?P<am>{_MORNING})|(?P<pm>{_EVENING})))?")
_NOON = re.compile(r"\b(?:(?:a|vers|avant|jusqu'a) midi|(?:at|by|before|around|until|till) (?:noon|midday)|al mediodia|(?:gegen|bis) mittag|(minuit|midnight|medianoche|mitternacht))\b")
_AT_FIVE = re.compile(rf"\b(?:at|a las?) ({_H})(?=\s*(?:$|[.,;!?)]|(?:on|at|in|with|to|and|sharp|tomorrow|today|en|y|con|del?)\b))")
# An hour can be a bare number, "at 2", "9 to 5", or be said without one, « ce midi », « halb neun »: enough to confirm « 14 h ».
_AT = re.compile(rf"\b(?:at|by|till|until|before|after|around|from|between|um|ab|bis|gegen|vor|nach|von|zwischen|a las?|las|vers|avant|apres|a|to|and|et|y|und)\s({_H}|{_WORD})\b(?! ?(?:\d|{_UNIT})|[:.,]\d)"
                 rf"|\b({_H}|{_WORD})(?= ?(?:-|to|a|bis) ?\d| ?(?:o'clock|{_OF_HOURS}))")
_MIDDAY = re.compile(r"\b(?:(?<!apres.)midi|noon|midday|mediodia|mittags?)\b")
_SPOKEN_MINUTES = ((r"\b(?:half past|et demie?|y media|halb)\b", (30,)), (r"\b(?:quarter (?:past|to)|et quart|moins le quart|(?:y|menos) cuarto|viertel (?:nach|vor))\b", (15, 45)))
_NUMBER = re.compile(rf"(?:({_UNIT}) ?)?((?<!\d)\d{{1,3}}(?:[ ']\d{{3}})+(?!\d)(?:[.,]\d+)?|\d+(?:[.,']\d+)*)(?: ?({_TIMES_WORD})\b(?:\.(?= ?{_UNIT}))?)?(?: ?(?:de |d')?({_UNIT})(?![a-z]))?")
_IN_WORDS = re.compile(rf"(?<!\w)(?<!\w-)({_WORD})\b(?!-{_WORD}\b)(?: ({_one_of(word for word in _TIMES if len(word) > 3)})\b)?")   # not « vingt » in « vingt-deux »
_ITEM = re.compile(rf"(?m)^[ \t]*\d{{1,2}}[.)](?=\s)(?!\s(?:{_MONTH}|bis|und|oder)\b)")   # « 1. »: the number of a line, not a figure
# Pounds are also a weight, and « livres » are books: these words only say what a number can be.
_POUNDS = re.compile(r"\b(?:pounds?|livres?|libras?|pfund)\b")
# The little words that one language alone has.
_LITTLE = {"fr": "le les une du et est pour avec dans qui vous nous je sur au aux ce cette pas il elle sont votre notre à où", "en": "the of and is for with that you we to at this not are be have your our it",
           "es": "el los y con para por del una su está pero más al usted", "de": "der das ein eine und ist für mit dass sie wir ich auf zu nicht den dem von im über um bis oder"}
_TITLES = frozenset("madame monsieur mme mlle mr mrs ms miss dr sir madam señor señora sr sra don doña frau herr herrn tous toutes all everyone todos i".split())
_CAPITAL = re.compile(r"(?:\b[^\W\d_]{1,2}['’])?([^\W\d_][\w-]*)")   # « d'Anna »

Key = tuple[Any, ...]


def _letter(sign: str) -> str:
    """Folded, one sign for one: a place in the folded text is the same in the text."""
    if sign.isspace():
        return "\n" if sign == "\n" else " "
    plain = "".join(c for c in unicodedata.normalize("NFD", sign) if not unicodedata.combining(c)).lower()
    return {"’": "'", "‘": "'", "–": "-", "—": "-", "−": "-", "\u2011": "-", "|": "/"}.get(plain, plain if len(plain) == 1 else sign)


def _flat(text: str) -> str:
    return "".join(map(_letter, text))


def _tongue(text: str) -> str:
    words = re.findall(r"[^\W\d_]+", text.lower())
    score = sorted((sum(word in little.split() for word in words), tongue) for tongue, little in _LITTLE.items())
    return score[-1][1] if score[-1][0] > score[-2][0] else ""


class _Facts:
    """What a text says that can be compared, each thing by one key however it is written."""

    def __init__(self, text: str) -> None:
        self.text = unicodedata.normalize("NFC", re.sub("[\u00ad\u200b-\u200f\u2060-\u2064\ufeff]", "", text))   # signs nobody sees
        self.tongue = _tongue(self.text)
        self.found: dict[Key, str] = {}    # with the words it is written in
        self.few: dict[Key, str] = {}      # numbers under thirteen without a unit: often put in words, or said another way
        self.known: set[Key] = set()       # those found, and what is said too loosely to be told
        self.unsure: set[Key] = set()      # a day and a month that can change places, an hour of the morning or of the evening
        self.listed: set[Key] = set()      # hours that only the next one makes hours: « le 3 à 14 h »
        self.bare: set[float] = set()      # numbers without a unit
        self.units: set[str] = set()
        self.hours: set[int] = set()       # said without a sign: "at 2", « midi »
        self.minutes: set[int] = set()     # the same: « halb neun »
        self.flat = _flat(self.text)
        self._read()
        self.numbers = self.bare | {key[1] for key in self.known if key[0] in ("sum", "number", "day", "time")}

    def _add(self, key: Key, words: str) -> None:
        self.found.setdefault(key, " ".join(words.split()))
        self.known.add(key)

    def _take(self, pattern: "re.Pattern[str]", keys: Callable[["re.Match[str]"], Optional[Iterable[Key]]]) -> None:
        """What is read is taken out, so that nothing is read twice: « 14 h » is no number. ``keys``: None leaves it there."""
        def one(m: "re.Match[str]") -> str:
            got = keys(m)
            if got is None:
                return m[0]
            for key in got:
                self._add(key, self.text[m.start():m.end()])
            return "|" * len(m[0])
        self.flat = pattern.sub(one, self.flat)

    def _read(self) -> None:
        if self.tongue == "de":   # « Zimmer 9 am Ende »
            self.flat = re.sub(r"(?<=\d )am\b", "an", self.flat)
        self._take(_ITEM, lambda m: ())
        self._take(_MAIL, lambda m: [("mail", m[0])])
        self._take(_LINK, lambda m: [("link", re.sub(r"^(?:https?://)?(?:www\.)?", "", m[0]).rstrip("/"))])
        self._take(_PHONE, lambda m: [("phone", re.sub(r"\D", "", m[0].replace("(0)", "")).lstrip("0"))])
        self._take(_DATE, self._date)
        self._take(_MONTH_OF, lambda m: [("month", int(m[1])), ("number", int(m[2]))])
        self._take(_DAY, self._days)
        self._take(_WEEKDAY, lambda m: self._name("weekday", _WEEKDAYS[m[0]], m[0] in _SHORT_WEEKDAYS))
        self._take(_ALONE, lambda m: self._name("month", _MONTHS[m[0]], m[0] in _SHORT_MONTHS))
        self._take(_NOON, lambda m: [self._hour(0 if m[1] else 12, 0)])
        self._take(_TIME, self._time)
        self._take(_AT_FIVE, lambda m: [self._hour(int(m[1]), 0)])
        self.hours.update(int(_WORDS.get(word, word)) for pair in _AT.findall(self.flat) for word in pair if word)
        self.hours.update([12] if _MIDDAY.search(self.flat) else [])
        self.minutes.update(value for pattern, values in _SPOKEN_MINUTES if re.search(pattern, self.flat) for value in values)
        self.units.update(_UNITS[word] for word in re.findall(rf"(?<![a-z]){_UNIT}(?![a-z])", self.flat))
        if _POUNDS.search(self.flat):
            self.units.add("£")
        for m in _IN_WORDS.finditer(self.flat):
            self._few(_WORDS[m[1]] * _TIMES.get(m[2] or "", 1), m)
        self._take(_NUMBER, self._number)

    def _few(self, value: float, m: "re.Match[str]") -> None:
        self.bare.add(value)
        if value < 13 and value != 1 and m[0] != "once":   # "a", « une »; "once" is eleven in Spanish
            self.few.setdefault(("few", value), self.text[m.start():m.end()])

    def _date(self, m: "re.Match[str]") -> Optional[list[Key]]:
        day, month = int(m["d"] or m["d2"] or m["d3"] or m["d4"]), int(m["m"] or m["m2"] or m["m3"] or m["m4"])
        year = m["y"] or m["y2"]
        numbers = (day, month, float(f"{day}.{month}"))
        if month > 12 and not m["d4"]:
            day, month = month, day
        # « 12.03. » is a day in German; elsewhere it is a price that ends a sentence
        if not (0 < day <= 31 and 0 < month <= 12) or m[0] == "24/7" or m["d4"] and self.tongue not in ("de", ""):
            return None
        key = ("day", day, month)
        self.known.update((key, ("month", month)))
        if day <= 12 and not m["y"]:
            self.unsure.add(key)
        if not year:   # « 10/12 personnes », « Version 2.4. »
            self.bare.update(numbers)
        if year:
            self._add(("number", int(year) + (2000 if len(year) == 2 else 0)), year)
        elif day < month <= 5 and "0" not in m[0]:   # « 3/4 »
            return []
        return [key]

    def _days(self, m: "re.Match[str]") -> list[Key]:
        month = _MONTHS[m[3] or m[4]]
        self.known.add(("month", month))
        return [("day", int(day), month) for day in re.findall(r"\d+", m[5] or m[1] + m[2])]

    def _name(self, kind: str, which: int, short: bool) -> Optional[list[Key]]:
        self.known.add((kind, which))
        return None if short else [(kind, which)]

    def _hour(self, hour: int, minutes: int, half: str = "") -> Key:
        key = ("time", hour % 12 + (12 if half == "pm" else 0) if half else hour, minutes)
        if hour <= 12 and not half:
            self.unsure.add(key)
        return key

    def _time(self, m: "re.Match[str]") -> Optional[list[Key]]:
        half = "am" if m["am"] else "pm" if m["pm"] else ""
        # « 14.30 » is an hour in German, which has a comma in its numbers, and after "at"
        dot = m[3] == "." and (self.tongue == "de" or m.string.endswith("at ", 0, m.start()))
        if not (m[5] or half or m[3] == ":" or dot):
            return None
        listed = [self._hour(int(hour), 0, half if int(hour) <= 12 else "") for hour in re.findall(r"\d+", m[1])]
        self.unsure.update(listed)   # "11 to 2 pm"
        self.listed.update(listed)
        return [*listed, self._hour(int(m[2]), int(m[4] or m[6] or 0), half)]

    def _number(self, m: "re.Match[str]") -> list[Key]:
        unit, value = _UNITS.get(m[1] or m[4] or ""), safety._sum(m[2])
        if m[3] and (m[3] != "m" or unit):   # « 50 m » are metres
            value = round(value * _TIMES[m[3]], 2)
        if unit:
            return [("sum", value, unit)]
        if value < 13 and value == int(value):
            self._few(value, m)
            return []
        self.bare.add(value)
        return [("number", value)]

    def holds(self, key: Key, other: "_Facts", said: bool = False) -> bool:
        """This text says it too, in any way. ``other``: where the key was read; ``said``: this is the request, where « 950 » alone
        is any 950, and « 950 € » is no other."""
        kind, what = key[:2]
        if key in self.known:
            return True
        if kind == "day":   # « du 3 au 7.5. »: the day and the month apart
            turned = ("day", key[2], what)
            return turned in self.known and (key in other.unsure or turned in self.unsure) or (what in self.bare if said else what in self.numbers and ("month", key[2]) in self.known)
        if kind == "time":
            return any(mine[0] == "time" and mine[2] == key[2] and mine[1] % 12 == what % 12 and (key in other.unsure or mine in self.unsure) for mine in self.known) \
                or key[2] in self.minutes or key[2] == 0 and (not self.hours.isdisjoint((what, what % 12 or 12)) or said and what in self.bare or key in other.listed and what in self.numbers)
        if kind == "sum":   # « 500 et 600 € »: the unit once
            return what in self.bare and (said or key[2] in self.units)
        if kind == "phone":
            return any(mine[0] == "phone" and min(len(mine[1]), len(what)) > 7 and (mine[1].endswith(what) or what.endswith(mine[1])) for mine in self.known)
        return kind in ("number", "few") and what in self.numbers


def _lost_names(old: _Facts, new: _Facts) -> list[str]:
    """From one language to another, Londres is London: names are left alone. German gives every noun a capital."""
    if not old.tongue or old.tongue != new.tongue:
        return []
    kept, gone = _flat(new.text), []
    for sentence in re.split(r"(?<=[.!?:;])\s+|[\n«“\"(]\s*", re.sub(r"\b(M|Mr|Mrs|Ms|Mme|Dr|Sra?)\. ", r"\1 ", old.text)):
        words, end = list(_CAPITAL.finditer(sentence)), -1
        for before, m in zip(words, words[1:]):   # the first word has its capital anyway
            word, flat = m[1], _flat(m[1])
            if not word[0].isupper() or word.isupper() or word.lower() in _TITLES or flat in _MONTHS or flat in _WEEKDAYS \
                    or old.tongue == "de" and before[1] not in ("Frau", "Herr", "Herrn", "Dr") or re.search(rf"\b{re.escape(flat)}", kept):
                continue
            if m.start() == end + 1:   # « Léa Durand »
                gone[-1] += " " + word
            else:
                gone.append(word)
            end = m.end()
    return gone


def told(old: str, new: str, said: str = "") -> list[tuple[str, str]]:
    """What a rewritten text changed, each as it is written: ("3 avril", "March 4") became, ("", "950 €") is new, ("14 h 30", "")
    is gone; [] when nothing is certain. What matters most first: what became, what is new, what is gone, the names last.
    ``said``: the request. A figure it gives is the person's own, and so is the one thing of its kind that went for it."""
    a, b, asked = _Facts(old), _Facts(new), _Facts(said)
    became: list[tuple[str, str]] = []
    made: list[str] = []
    gone: list[str] = []
    for kind in ("sum", "day", "time", "weekday", "month", "number", "phone", "mail", "link", "few"):
        few = kind == "few"
        went = {words: key for key, words in (a.few if few else a.found).items() if key[0] == kind and not b.holds(key, a)}
        came = {words: key for key, words in (b.few if few else b.found).items() if key[0] == kind and not a.holds(key, b)}
        theirs = {words for words, key in came.items() if asked.holds(key, b, said=True)}
        if len(went) == len(came) == 1:
            if not theirs:
                became.append((*went, *came))
        elif not few:
            gone += went
            made += [words for words in came if words not in theirs]
    return became + [("", words) for words in dict.fromkeys(made)] + [(words, "") for words in dict.fromkeys(gone + _lost_names(a, b))]
