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
        r"|detaill|lisible|fluide|sympa|amical|cordial|agressi")
POINTS = "|".join((
    r"\bca\b(?! (?:va|marche|suffit|y est)\b)|\bce(?:la|ci)\b|\b(?:this|that)" + _END + r"|\bthis (?:to|into|in|for|as|out|sound|more|less|better|so|and|please)\b|\besto\b|(?<!\bpor )\beso\b|\b(?:das|dies)(?: hier)?" + _END,
    # The text by its name
    r"\b(?:ce|cet|cette|ces|le|la|les|mon|ma|mes|du|au|derniere|premiere) (?:textes?|paragraphes?|passages?|phrases?|extraits?|selection)\b|\bces? mots?\b(?! de passe)|\b(?:selection|surlign)ne\w*",
    r"\b(?:this|that|the|these|my|last|first) (?:text|paragraph|passage|sentence|wording|selection)s?\b|\b(?:this|that|these) words?\b|\b(?:selected|highlighted)\b|\bwhat (?:does|do) .{1,30} mean\b",
    r"\b(?:este|ese|el|mi|esta|esa|la|ultima|primera) (?:texto|parrafo|pasaje|fragmento|frase|seleccion)\b|\b(?:esta|esa) palabra\b|\bseleccionad\w*",
    r"\b(?:dies\w*|de[nrm]|das|mein\w*|im|letzten?|ersten?) (?:text|absatz|abschnitt|satz|auswahl)\b|\bdieses wort\b|\bmarkierte\w*",
    # What is done to one. « Raccourcis » is also an app, and a key
    r"(?<!ouvre )(?<!lance )(?<!l'app )(?<!les )(?<!des )(?<!mes )\braccourci(?:s|r|ssez)\b(?! clavier)|\b(?:corrig|abreg|rallong|reformul|tradui|simplifi|amelior|condens|etoff|reecri|tutoi|vouvoi)\w*|\b(?:developpe|allonge)[rz]?\b",
    r"\bresume(?:[rz]|[- ]|" + _END + r")(?!(?:the|my|it|playing|playback|music|video)\b)|\b(?:fautes|orthographe|ponctuation)\b|\b(?:synonym|sinonim)",
    r"\b(?:shorten|rewrit|rephras|reword|paraphras|translat|summari[sz]|proofread|simplif|condens|improv)\w*|\bfix it\b|\bcorrect (?:it|my)\b|\bbullet points?\b|\b(?:typos?|spelling|grammar|punctuation)\b",
    r"\b(?:acort|reescrib|reformul|traduc|traduzc|resumel|resumir|mejoral)\w*|\bmejora (?:est[ea]|mi|el)\b|\bortografia\b",
    r"^kurze\b|^kurz (?:das|den|es)\b|\bkurzen(?: bitte)?" + _END + r"|\b(?:korrigier|ubersetz|umformulier|formulier|vereinfach|verbesser)\w*"
    r"|\bfass\w* .*zusammen\b|\bzusammenfass\w*|\bschreib\w* .*um\b|\b(?:rechtschreib|tippfehler|grammatik)\w*",
    # What it should become
    r"\b(?:plus|moins|trop) (?:" + _HOW + r")",
    r"\b(?:shorter|longer|simpler|clearer|politer|friendlier|nicer|warmer|firmer)\b"
    r"|\b(?:more|less|too) (?:polite|(?:in)?formal|casual|friendly|direct|concise|professional|natural|simple|clear|detailed|diplomatic|wordy|long|short)\b",
    r"\b(?:mas|menos|demasiado) (?:cort|larg|breve|educad|amable|formal|informal|sencill|simple|clar|direct|concis|profesional|natural|cercan|detallad|amistos|agresiv)",
    r"\b(?:kurzer|langer|hoflicher|freundlicher|formeller|formlicher|einfacher|klarer|direkter|knapper|lockerer|sachlicher|professioneller|naturlicher|netter)\b|\bzu lang\b|\b(?:weniger|zu) (?:formlich|formell|direkt)\b",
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
    1: "une un one una ein eine eins", 15: "quinze fifteen quince funfzehn quinzaine", 20: "vingt twenty veinte zwanzig vingtaine", 30: "trente thirty treinta dreißig trentaine",
    40: "quarante forty cuarenta vierzig quarantaine", 50: "cinquante fifty cincuenta funfzig cinquantaine", 60: "soixante sixty sesenta sechzig soixantaine", 100: "hundred cien hundert centaine",
    1000: "mille thousand mil tausend", 10: "dizaine", 12: "dozen douzaine docena dutzend"}.items() for word in row.split()})
_UNITS = {"€": "€", "eur": "€", "euro": "€", "euros": "€", "$": "$", "usd": "$", "dollar": "$", "dollars": "$", "dolar": "$", "dolares": "$", "£": "£", "gbp": "£", "chf": "chf",
          "%": "%", "percent": "%", "per cent": "%", "pour cent": "%", "por ciento": "%", "prozent": "%"}
_TIMES = {"k": 1e3, "mille": 1e3, "mil": 1e3, "thousand": 1e3, "tausend": 1e3, "tsd": 1e3, "m": 1e6, "mio": 1e6, "million": 1e6, "millions": 1e6, "millionen": 1e6, "millon": 1e6, "millones": 1e6,
          "md": 1e9, "mds": 1e9, "mrd": 1e9, "bn": 1e9, "milliard": 1e9, "milliards": 1e9, "milliarde": 1e9, "milliarden": 1e9, "billion": 1e9, "mil millones": 1e9}
# Half hours and quarters, in minutes from the hour they are said with
_PARTS = {"half past": 30, "halb": -30, "quarter past": 15, "quarter to": -15, "viertel nach": 15, "viertel vor": -15, "et demi": 30, "et demie": 30, "y media": 30, "and a half": 30,
          "halb stunden": 30, "et quart": 15, "y cuarto": 15, "moins le quart": -15, "menos cuarto": -15}
# Lengths of time said without their number: they only confirm it.
_LENGTHS = ((r"demi-heure|half an hour|half-hour|media hora|halbe\w* stunde", (30,)), (r"quart d'heure|quarter of an hour|cuarto de hora|viertelstunde", (15,)),
            (r"(?:2|two|deux|dos|zwei) (?:weeks|semaines|semanas|wochen)", (14, 15)))


def _one_of(words: Iterable[str]) -> str:
    return "(?:" + "|".join(sorted(map(re.escape, words), key=len, reverse=True)) + ")"


_MONTH, _UNIT, _WORD, _TIMES_WORD = map(_one_of, (_MONTHS, _UNITS, _WORDS, _TIMES))
_TO = r" ?(?:[-&]|\b(?:a|au|et|ou|to|and|or|till|until|y|o|al|und|oder|bis|bis zum)\b) ?(?:le |the |el |las? |den |dem )?"   # « 14 à 16 h », "May 3 to 7"
_LINK = re.compile(r"(?:(?:https?://|www\.)[^\s<>\"»)]+"
                   r"|(?<![\w.@-])[a-z0-9-]{2,}(?:\.[a-z0-9-]+)*\.(?:com|org|net|info|eu|io|app|fr|es|de|at|ch|be|uk)(?![\w-]|\.\w)(?:/[^\s<>\"»)]*)?)(?<![.,;:!?])")
_MAIL = re.compile(r"(?<![\w.+-])" + safety._MAIL_RE.pattern)
_PHONE = re.compile(r"(?:\+|\b00)[1-9](?:(?:[./-]| ?[()] ?| )?\d){7,13}(?!\d)|\b0\d([ .-]?)\d\d(?:\1\d\d){3}(?!\d)|\b0\d{2,5}[ /-]\d{3,}(?:[ -]\d{2,})*"
                    r"|\b0\d{3}(?:[ .-]\d\d){3}(?!\d)|(?<![\d.,/])(?<!\d )(?:[6-9]\d\d(?:(?:[ .-]\d\d){3}|(?:[ -]\d{3}){2})|(?:\([2-9]\d\d\) ?|\b[2-9]\d\d[ .-])\d{3}[ .-]\d{4})"
                    rf"(?!\d| ?{_UNIT})")
_DATE = re.compile(r"(?<![\d/.])(?:(?P<y>\d{4})-(?P<m>\d\d)-(?P<d>\d\d)|(?P<d2>\d{1,2})([/.-])(?P<m2>\d{1,2})\5(?P<y2>\d{4}|\d\d)"
                   r"|(?P<d3>\d{1,2})/(?P<m3>\d{1,2})|(?P<d4>\d{1,2})\.(?P<m4>\d{1,2})\.)(?![\d/])")
_MONTH_OF = re.compile(r"(?<![\d/.])(0?[1-9]|1[0-2])/(\d{4})(?![\d/])")
_D = r"(?<![\d.,/])(?:0?[1-9]|[12]\d|3[01])(?:er|st|nd|rd|th)?"
_NTH = rf"(?:{_D}\.?)"
_NO_DAY = rf"(?!\d|[:.,]\d| ?(?:h|uhr|am|pm|[ap]\. ?m)\b| ?{_UNIT})"
# "May 3, 5 and 9", but not "May 3, 2-4 pm" nor "May 3, 25 people"; « mar. 3 mars » is a Tuesday
_DAY = re.compile(rf"((?:{_NTH}(?:{_TO}|, ?)){{0,9}})({_NTH})[ -](?:de |of )?({_MONTH})\b"
                  rf"|\b({_MONTH})\.? ({_D}{_NO_DAY}(?:(?:, ?{_D}{_NO_DAY}){{0,9}}{_TO}{_D}{_NO_DAY}){{0,9}})(?! {_MONTH}\b)")
# A day without its month: « du 3 au 7.5. », « le lundi 3 et le mardi 4 mai »
_A_DAY = re.compile(rf"\b(?:le|the|el|den|am|vom|du|au|del|al|{_one_of(set(_WEEKDAYS) - _SHORT_WEEKDAYS)}) ({_D}|{_WORD}\b){_NO_DAY}|({_D})\.?{_TO}(?=\x01)")
_ALONE = re.compile(rf"\b{_MONTH}\b")
_MORNING = r"am\b|a\. ?m\b\.?|du matin\b|de la manana\b|in the morning\b|morgens\b"
_EVENING = r"pm\b|p\. ?m\b\.?|du soir\b|de l'apres-midi\b|de la (?:tarde|noche)\b|in the (?:afternoon|evening)\b|nachmittags\b|abends\b"
_H = r"(?:2[0-3]|[01]?\d)(?!\d)"
_OF_HOURS = r"(?:h(?:eures?|oras?|ours?|rs?)?|uhr|stunden?|std)(?![a-z])"
# In short, a day of the week is one beside another, or before a date or an hour: « mon » is also a word.
_SHORT = _one_of(_SHORT_WEEKDAYS)
_WEEKDAY = re.compile(rf"\b(?:{_one_of(set(_WEEKDAYS) - _SHORT_WEEKDAYS)}(?=s?\b)|((?:{_SHORT}\.?(?:{_TO}|, ?))+{_SHORT})\b"
                      rf"|({_SHORT})(?=\b[.,]{{0,2}} ?(?:(?:at|a|um) )?(?:\x01|{_H}(?:[:.][0-5]\d| ?{_OF_HOURS}| ?[ap]\.?m\b| ?(?:-|to|a|bis) ?\d))))")
_TIME = re.compile(rf"(?<![\w.,:/])((?:{_H}{_TO}){{0,4}})({_H})(?:([:.])([0-5]\d)(?!\d))?(?: ?({_OF_HOURS})(?: ?([0-5]\d)(?!\d|[.,]\d| ?{_UNIT}))?)?(?: ?(?:(?P<am>{_MORNING})|(?P<pm>{_EVENING})))?")
_NOON = re.compile(r"\b(?:(?:a|vers|avant|jusqu'a) midi|(?:at|by|before|around|until|till) (?:noon|midday)|al mediodia|(?:gegen|bis) mittag|(minuit|midnight|medianoche|mitternacht))\b")
_AT_FIVE = re.compile(rf"\b(?:at|a las?) ({_H})(?=\s*(?:$|[.,;!?)]|(?:on|at|in|with|to|and|sharp|tomorrow|today|en|y|con|del?)\b))")
# An hour can be a bare number, "at 2", "9 to 5", or be said without one, « ce midi »: enough to confirm « 14 h ».
_AT = re.compile(rf"\b(?:at|by|till|until|before|after|around|from|between|um|ab|bis|gegen|vor|nach|von|zwischen|a las?|las|vers|avant|apres|a|to|and|et|y|und)\s({_H}|{_WORD})\b(?! ?(?:\d|{_UNIT})|[:.,]\d)"
                 rf"|\b({_H}|{_WORD})(?= ?(?:-|to|a|bis) ?\d| ?(?:o'clock|{_OF_HOURS}))")
_MIDDAY = re.compile(r"\b(?:(?<!apres.)midi|noon|midday|mediodia|mittags?)\b")
_PART = re.compile(rf"\b(half past|halb|quarter (?:past|to)|viertel (?:nach|vor)) ({_H}|{_WORD})\b|\b(?:({_H}|{_WORD}|an) ?{_OF_HOURS}|(midi|minuit)) (et demie?|et quart|moins le quart|y media|(?:y|menos) cuarto|and a half)\b"
                   rf"|\blas? ({_H}|{_WORD}) (y media|(?:y|menos) cuarto)\b|\b({_H}|{_WORD}) (and a half)(?= hours?\b)|\b({_WORD}|andert)(?:ein)?(halb stunden)\b")
_NUMBER = re.compile(rf"(?:({_UNIT}) ?)?((?<!\d)\d{{1,3}}(?:[ ']\d{{3}})+(?!\d)(?:[.,]\d+)?|\d+(?:[.,']\d+)*)(?: ?({_TIMES_WORD})\b(?:\.(?= ?{_UNIT}))?)?(?: ?(?:de |d')?({_UNIT})(?![a-z]))?"
                     r"(?:(?:(?<=[€$£])|(?<=euros) (?=\d\d\s*(?:$|[.,;:!?)])))(\d\d)(?!\d|[.,]\d))?")   # « 12€50 »
_IN_WORDS = re.compile(rf"(?<!\w)(?<!\w-)({_WORD})\b(?!-{_WORD}\b)(?: ({_one_of(word for word in _TIMES if len(word) > 3)})\b)?")   # not « vingt » in « vingt-deux »
_ITEM = re.compile(rf"(?m)^[ \t]*\d{{1,2}}[.)](?=\s)(?!\s(?:{_MONTH}|bis|und|oder)\b)")   # « 1. »: the number of a line, not a figure
# Pounds are also a weight, and « livres » are books: these words only say what a number can be.
_POUNDS = re.compile(r"\b(?:pounds?|livres?|libras?|pfund)\b")
# The little words that one language alone has.
_LITTLE = {"fr": "le les une du et est pour avec dans qui vous nous je sur au aux ce cette pas il elle sont votre notre à où", "en": "the of and is for with that you we to at this not are be have your our it",
           "es": "el los y con para por del una su está pero más al usted", "de": "der das ein eine und ist für mit dass sie wir ich auf zu nicht den dem von im über um bis oder"}
_TITLES = frozenset("madame monsieur mme mlle mr mrs ms miss dr sir madam señor señora sr sra don doña frau herr herrn tous toutes all everyone todos i you your vous votre vos"
                    " best kind warm regards wishes sincerely yours thanks cordialement merci saludo saludos gracias".split())
_GREETING = re.compile(r"(?mi)^((?:bonjour|bonsoir|salut|ch[eè]re?s?|hi|hello|hey|dear|hola|buen[oa]s \w+|estimad[oa]s?|querid[oa]s?)\b[^,\n]{0,40}),[ \t]+")
_CAPITAL = re.compile(r"(?:\b[^\W\d_]{1,2}['’])?([^\W\d_][\w-]*)")   # « d'Anna »
# What the request takes out: what follows « enlève » or « remplace », and one word after « change », « à la place de » or
# ", not". A request that also speaks of keeping takes nothing out: an amount kept in vain is only said for nothing.
_DROP = r"(?:enlev|supprim|retir|remplac|remov|delet|replac|take out|quita|elimin|borra|sustitu|entfern|losch|streich|ersetz)\w*"
_CHANGE = r"(?:chang|cambi)\w*"
_OUT = re.compile(rf"\b{_DROP}(?:(?![,;.:!?](?:\s|$)).)*|(?:, ?(?:pas|not|no|nicht)|\b(?:{_CHANGE}|(?:au lieu|a la place|instead|en lugar|en vez|statt)(?: de| of)?)) (?:(?:les?|the|el|los|las?|die|den|das|der) )?\S+")
_KEEP = re.compile(rf"\b(?:gard|conserv|laiss|touch|oubli|keep|leave|forget|manten|dej[ae]|olvid|behalt|lass|verg[ei]ss)|\b(?:n'|(?:ne|pas|sans|don't|not|never|without|no|sin|nicht) )(?:{_DROP}|{_CHANGE})")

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
        self.text = unicodedata.normalize("NFC", re.sub("[\x01\u00ad\u200b-\u200f\u2060-\u2064\ufeff]", "", text))   # signs nobody sees
        self.tongue = _tongue(self.text)
        self.found: dict[Key, str] = {}    # with the words it is written in
        self.few: dict[Key, str] = {}      # numbers under thirteen without a unit: often put in words, or said another way
        self.known: set[Key] = set()       # those found, and what is said too loosely to be told
        self.unsure: set[Key] = set()      # a day and a month that can change places, an hour of the morning or of the evening
        self.listed: set[Key] = set()      # hours that only the next one makes hours: « le 3 à 14 h »
        self.bare: set[float] = set()      # numbers without a unit
        self.units: set[str] = set()
        self.days: set[int] = set()        # those without their month: « du 3 au 7.5. »
        self.hours: set[int] = set()       # said without a sign: "at 2", « midi »
        self.flat = _flat(self.text)
        self._read()
        self.numbers = self.bare | {key[1] for key in self.known if key[0] in ("sum", "number", "day", "time")}

    def _add(self, key: Key, words: str) -> None:
        self.found.setdefault(key, " ".join(words.split()))
        self.known.add(key)

    def _take(self, pattern: "re.Pattern[str]", keys: Callable[["re.Match[str]"], Optional[Iterable[Key]]], mark: str = "|") -> None:
        """What is read is taken out, so that nothing is read twice: « 14 h » is no number. ``keys``: None leaves it there."""
        def one(m: "re.Match[str]") -> str:
            got = keys(m)
            if got is None:
                return m[0]
            for key in got:
                self._add(key, self.text[m.start():m.end()])
            return mark * len(m[0])
        self.flat = pattern.sub(one, self.flat)

    def _read(self) -> None:
        if self.tongue == "de":   # « Zimmer 9 am Ende »
            self.flat = re.sub(r"(?<=\d )am\b", "an", self.flat)
        self._take(_ITEM, lambda m: ())
        self._take(_MAIL, lambda m: [("mail", m[0])])
        # « C'est noté.De mon côté » is no link
        self._take(_LINK, lambda m: None if re.search(r"\.[A-Z][a-z]+$", self.text[m.start():m.end()]) else [("link", re.sub(r"^(?:https?://)?(?:www\.)?", "", m[0]).rstrip("/"))])
        self._take(_PHONE, lambda m: [("phone", re.sub(r"\D", "", m[0].replace("(0)", "")).lstrip("0"))])
        self._take(_DATE, self._date, "\x01")
        self._take(_MONTH_OF, lambda m: [("month", int(m[1])), ("number", int(m[2]))])
        self._take(_DAY, self._days, "\x01")
        self.days.update(int(_WORDS.get(day) or re.sub(r"\D", "", day)) for pair in _A_DAY.findall(self.flat) for day in pair if day)
        self._take(_WEEKDAY, self._weekday)
        self._take(_ALONE, self._month)
        self._take(_PART, self._part)
        self._take(_NOON, lambda m: [self._hour(0 if m[1] else 12, 0)])
        self._take(_TIME, self._time)
        self._take(_AT_FIVE, lambda m: [self._hour(int(m[1]), 0)])
        self.hours.update(int(_WORDS.get(word, word)) for pair in _AT.findall(self.flat) for word in pair if word)
        self.hours.update([12] if _MIDDAY.search(self.flat) else [])
        self.bare.update(value for pattern, values in _LENGTHS if re.search(rf"\b(?:{pattern})", self.flat) for value in values)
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
        if day <= 12 and not m["y"] and "." not in m[0] and self.tongue in ("en", ""):   # elsewhere the day comes first
            self.unsure.add(key)
        if not year:   # « 10/12 personnes », « Version 2.4. »
            self.bare.update(numbers)
        if year:
            self._add(("number", int(year) + (2000 if len(year) == 2 else 0)), year)
        elif day < month <= 5 and "0" not in m[0]:   # « 3/4 »
            return []
        return [key]

    def _days(self, m: "re.Match[str]") -> Optional[list[Key]]:
        month = _MONTHS[m[3] or m[4]]
        days: list[Key] = [("day", int(day), month) for day in re.findall(r"\d+", m[5] or m[1] + m[2])]
        self.known.update((("month", month), *days))
        return None if m[3] == "may" and self.tongue == "en" and self.text[m.start(3)] == "m" else days   # "Room 12 may be free"

    def _weekday(self, m: "re.Match[str]") -> Optional[list[Key]]:
        short = [word for word in re.findall("[a-z]+", m[1] or m[2] or "") if word in _SHORT_WEEKDAYS]
        if self.tongue not in ("de", "") and any(len(word) == 2 for word in short):   # "Can you do 5 pm?"
            return None
        return [("weekday", _WEEKDAYS[word]) for word in short or [m[0]]]

    def _month(self, m: "re.Match[str]") -> Optional[list[Key]]:
        key = ("month", _MONTHS[m[0]])
        self.known.add(key)
        return None if m[0] in _SHORT_MONTHS else [key]

    def _part(self, m: "re.Match[str]") -> list[Key]:
        hour, part = sorted((word for word in m.groups() if word), key=_PARTS.__contains__)
        minutes = 60 * int({"an": 1, "andert": 1, "midi": 12, "minuit": 0, **_WORDS}.get(hour, hour)) + _PARTS[part]
        return [self._hour(minutes // 60 % 24, minutes % 60)]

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
        # 0,125 is no 125
        unit, value = _UNITS.get(m[1] or m[4] or ""), float(m[2].replace(",", ".")) if re.fullmatch(r"0[.,]\d+", m[2]) else safety._sum(m[2])
        if m[3] and (m[3] != "m" or unit):   # « 50 m » are metres
            value = round(value * _TIMES[m[3]], 2)
        if m[5]:
            value = round(value + int(m[5]) / 100, 2)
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
        if kind == "day":
            turned = ("day", key[2], what)
            theirs, mine = key in other.unsure, turned in self.unsure
            if turned in self.known and (theirs != mine or mine and self.tongue != other.tongue):
                return True
            return what in self.bare if said else what in self.days and ("month", key[2]) in self.known
        if kind == "time":
            return any(mine[0] == "time" and mine[2] == key[2] and mine[1] % 12 == what % 12 and (key in other.unsure or mine in self.unsure) for mine in self.known) \
                or key[2] == 0 and (not self.hours.isdisjoint((what, what % 12 or 12)) or said and what in self.bare or key in other.listed and what in self.numbers)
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
    for sentence in re.split(r"(?<=[.!?:;])\s+|[\n«“\"(]\s*", re.sub(r"\b(M|Mr|Mrs|Ms|Mme|Dr|Sra?)\. ", r"\1 ", _GREETING.sub(r"\1\n", old.text))):
        words, end = list(_CAPITAL.finditer(sentence)), -1
        for before, m in zip(words, words[1:]):   # the first word has its capital anyway
            word, flat = m[1], _flat(m[1])
            if not word[0].isupper() or word.isupper() or word.lower() in _TITLES or flat in _MONTHS or flat in _WEEKDAYS \
                    or old.tongue == "de" and before[1] not in ("Frau", "Herr", "Herrn", "Dr") or re.search(rf"\b{re.escape(flat)}(?:s|e?n)?\b", kept):
                continue
            if m.start() == end + 1:   # « Léa Durand »
                gone[-1] += " " + word
            else:
                gone.append(word)
            end = m.end()
    return gone


def _changed(one: _Facts, other: _Facts, kind: str, request: _Facts) -> dict[str, bool]:
    """What the first says and the second does not, as it is written, and whether the request gives all of it."""
    rows: dict[str, bool] = {}
    for key, words in (one.few if kind == "few" else one.found).items():
        if key[0] == kind and not other.holds(key, one):
            rows[words] = rows.get(words, True) and request.holds(key, one, said=True)
    return rows


def told(old: str, new: str, said: str = "") -> list[tuple[str, str]]:
    """What a rewritten text changed, each as it is written: ("3 avril", "March 4") became, ("", "950 €") is new, ("14 h 30", "")
    is gone; [] when nothing is certain. What matters most first: what became, what is new, what is gone, the names last.
    ``said``: the request. A figure it gives is the person's own, and so is the one thing of its kind that went for it; what it
    takes out is not missing."""
    a, b, asked = _Facts(old), _Facts(new), _flat(said)
    out = "" if _KEEP.search(asked) else " ".join(_OUT.findall(asked))
    given, dropped = _Facts(said), _Facts(out)
    became: list[tuple[str, str]] = []
    made: list[str] = []
    gone: list[str] = []
    for kind in ("sum", "day", "time", "weekday", "month", "number", "phone", "mail", "link", "few"):
        went, came = _changed(a, b, kind, dropped), _changed(b, a, kind, given)
        if len(went) == len(came) == 1:
            if not all(came.values()):
                became.append((*went, *came))
        elif kind != "few":
            gone += [words for words, asked_for in went.items() if not asked_for]
            made += [words for words, asked_for in came.items() if not asked_for]
    gone += [name for name in _lost_names(a, b) if set(_flat(name).split()).isdisjoint(re.findall(r"[\w-]+", out))]
    return became + [("", words) for words in dict.fromkeys(made)] + [(words, "") for words in dict.fromkeys(gone)]
