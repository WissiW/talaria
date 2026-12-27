"""journal: a Talaria session becomes a Hermes conversation, each request written once."""
import contextlib
import errno
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from talaria import brain, journal
from talaria.journal import sync, turns


class Fake:
    def __init__(self):
        self.sessions, self.titles, self.messages, self.times = [], {}, [], []

    def create(self, sid, model):
        if sid not in self.sessions:
            self.sessions.append(sid)
            return True
        return False

    def set_title(self, sid, text):
        self.titles[sid] = text

    def append(self, sid, role, content, at):
        self.messages.append((sid, role, content))
        self.times.append(at)

    def last(self, sid):
        return [(role, content, at) for (at_sid, role, content), at in zip(self.messages, self.times) if at_sid == sid][-2:]


def save(folder, items, sid="1700000000000"):
    (folder / f"{sid}.json").write_text(json.dumps({"id": sid, "brain": "m", "items": items}))
    return sid


ITEMS = [
    {"turn": 1, "kind": "you", "text": "Décale mon appel avec Sarah à demain 16 h", "at": 1000},
    {"turn": 1, "kind": "action", "text": "J'ouvre Calendrier", "ok": True},
    {"turn": 1, "kind": "action", "text": "Je clique sur « Envoyer »", "ok": False},
    {"turn": 1, "kind": "talaria", "text": "C'est fait."},
]


def test_a_request_becomes_a_user_message_and_an_answer_with_its_steps(tmp_path, monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "fr")
    fake = Fake()
    sid = save(tmp_path, ITEMS)
    out = sync(sid, folder=tmp_path, writer_factory=lambda: fake)
    assert out == {"ok": True, "written": 1, "session_id": f"talaria_{sid}"}
    assert fake.titles[f"talaria_{sid}"] == "Talaria : Décale mon appel avec Sarah à demain 16 h"
    (_, r1, user), (_, r2, answer) = fake.messages
    assert (r1, r2) == ("user", "assistant") and user.startswith("Décale")
    assert "C'est fait." in answer and "- J'ouvre Calendrier" in answer and "(échec)" in answer


def test_each_request_is_written_once(tmp_path, monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "fr")
    fake = Fake()
    sid = save(tmp_path, ITEMS)
    sync(sid, folder=tmp_path, writer_factory=lambda: fake)
    save(tmp_path, ITEMS + [{"turn": 2, "kind": "you", "text": "Merci"}, {"turn": 2, "kind": "talaria", "text": "Avec plaisir."}], sid)
    out = sync(sid, folder=tmp_path, writer_factory=lambda: fake)
    assert out["written"] == 1 and len(fake.messages) == 4 and len(fake.sessions) == 1
    assert sync(sid, folder=tmp_path, writer_factory=lambda: fake)["written"] == 0


def test_words_without_a_request_are_not_written(tmp_path, monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "fr")
    assert turns([{"turn": 0, "kind": "you", "text": "x"}, {"turn": 1, "kind": "you", "text": " "}]) == []


def test_a_foreign_id_is_refused(tmp_path, monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "fr")
    assert sync("../settings", folder=tmp_path, writer_factory=Fake)["error"] == "bad_id"
    assert sync("123", folder=tmp_path, writer_factory=Fake)["error"] == "not_found"


def test_a_title_already_used_gets_a_number():
    from talaria.journal import set_unique_title
    taken = {"Talaria : Ouvre Notes", "Talaria : Ouvre Notes (2)"}

    class TitleConflict(Exception):
        pass

    def set_title(t):
        if t in taken:
            raise TitleConflict(f"Title '{t}' is already in use")
        taken.add(t)
    assert set_unique_title(set_title, "Talaria : Ouvre Notes") == "Talaria : Ouvre Notes (3)"


def test_one_long_conversation_gathers_every_session(tmp_path, monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "fr")
    fake = Fake()
    first = save(tmp_path, ITEMS, sid="1700000000001")
    second = save(tmp_path, [{**item, "at": 2000} for item in ITEMS], sid="1700000000002")   # the same words, later
    assert sync(first, one=True, folder=tmp_path, writer_factory=lambda: fake)["session_id"] == "talaria_main"
    assert sync(second, one=True, folder=tmp_path, writer_factory=lambda: fake)["session_id"] == "talaria_main"
    assert fake.sessions == ["talaria_main"] and fake.titles == {"talaria_main": "Talaria"}
    assert [m[1] for m in fake.messages] == ["user", "assistant", "user", "assistant"]


def test_choosing_one_conversation_keeps_the_journal_on():
    from talaria import commands
    saved = {}
    out = commands.choose(lambda k, d: saved.get(k, d), saved.__setitem__, journal="one")
    assert out["journal"] is True and out["journal_one"] is True
    out = commands.choose(lambda k, d: saved.get(k, d), saved.__setitem__, journal="off")
    assert out["journal"] is False and saved["journal_one"] is True   # kept for when it comes back on


def test_words_left_unanswered_join_the_next_request():
    out = turns([
        {"turn": 1, "kind": "you", "text": "Hey", "at": 1},
        {"turn": 2, "kind": "you", "text": "Ouvre Calendrier", "at": 2},
        {"turn": 3, "kind": "you", "text": "There", "at": 3},
        {"turn": 3, "kind": "talaria", "text": "C'est affiché."},
    ])
    assert len(out) == 1 and out[0]["you"] == ["Hey", "Ouvre Calendrier", "There"] and out[0]["turn"] == 3 and out[0]["at"] == 1


def test_raw_utf8_history_syncs_even_under_a_cp1252_default_locale(tmp_path, monkeypatch):
    from pathlib import Path
    # The companion writes raw UTF-8 (JSON.stringify) including curly quotes like ” (UTF-8 E2 80 9D; byte 0x9D fails cp1252).
    raw_items = [
        {"turn": 1, "kind": "you", "text": "Ouvre « Paramètres » — café €", "at": 1000},
        {"turn": 1, "kind": "action", "text": "Clicking \u201cText editor\u201d", "ok": True},
        {"turn": 1, "kind": "talaria", "text": "C\u2019est écrit."},
    ]
    sid = "1700000000099"
    (tmp_path / f"{sid}.json").write_bytes(json.dumps({"id": sid, "brain": "m", "items": raw_items}, ensure_ascii=False).encode("utf-8"))

    real_read, real_write = Path.read_text, Path.write_text
    seen_encodings = []

    def cp1252_read(self, encoding=None, errors=None, *a, **kw):
        if self.parent != tmp_path:
            return real_read(self, encoding=encoding, errors=errors, *a, **kw)
        seen_encodings.append(("read", self.name, encoding))
        return real_read(self, encoding=encoding or "cp1252", errors=errors, *a, **kw)

    def cp1252_write(self, data, encoding=None, errors=None, *a, **kw):
        if self.parent != tmp_path:
            return real_write(self, data, encoding=encoding, errors=errors, *a, **kw)
        seen_encodings.append(("write", self.name, encoding))
        return real_write(self, data, encoding=encoding or "cp1252", errors=errors, *a, **kw)

    monkeypatch.setattr(Path, "read_text", cp1252_read)
    monkeypatch.setattr(Path, "write_text", cp1252_write)

    fake = Fake()
    first = sync(sid, folder=tmp_path, writer_factory=lambda: fake)
    second = sync(sid, folder=tmp_path, writer_factory=lambda: fake)
    assert first == {"ok": True, "written": 1, "session_id": f"talaria_{sid}"}
    assert second == {"ok": True, "written": 0, "session_id": f"talaria_{sid}"}
    assert fake.messages[0][2] == "Ouvre « Paramètres » — café €"
    assert "Clicking \u201cText editor\u201d" in fake.messages[1][2]
    assert ("read", f"{sid}.json", "utf-8") in seen_encodings
    assert ("write", f"{sid}.tmp", "utf-8") in seen_encodings
    assert ("read", f"{sid}.journal", "utf-8") in seen_encodings
    assert all(enc == "utf-8" for _, _, enc in seen_encodings)


def test_the_conversation_is_written_covered_and_the_app_s_own_file_is_not_touched(tmp_path, monkeypatch):
    monkeypatch.setenv("TALARIA_LANG", "fr")
    iban, card = "FR76 3000 6000 0112 3456 7890 189", "4242 4242 4242 4242"
    fake = Fake()
    sid = save(tmp_path, [{"turn": 1, "kind": "you", "text": f"Retrouve le virement vers {iban}"}, {"turn": 1, "kind": "action", "text": f"Je clique sur « Carte {card} »"},
                          {"turn": 1, "kind": "talaria", "text": f"Il est sur le compte {iban}."}])
    before = (tmp_path / f"{sid}.json").read_text()
    sync(sid, folder=tmp_path, writer_factory=lambda: fake)
    written = json.dumps([fake.titles, fake.messages], ensure_ascii=False)
    assert "3000" not in written and "4242" not in written and written.count("[masqué]") == 4
    assert (tmp_path / f"{sid}.json").read_text() == before


def test_what_was_written_before_is_covered_when_it_is_read(monkeypatch):
    import contextlib
    import sys
    from types import SimpleNamespace as NS
    from talaria import journal
    rows = [NS(role="user", content="Mon IBAN est FR76 3000 6000 0112 3456 7890 189"), NS(role="assistant", content="4242 4242 4242 4242 " + "x" * 3985)]
    store = NS(sessions=NS(get=lambda which: which), messages=NS(read_transcript=lambda which, how: rows))
    monkeypatch.setitem(sys.modules, "persistence_assembly", NS(open_persistence=lambda scope: contextlib.nullcontext(store), profile_scope=lambda: None))
    monkeypatch.setitem(sys.modules, "persistence.conversation.messages", NS(TranscriptRead=lambda **kw: kw))
    monkeypatch.setitem(sys.modules, "persistence", NS())
    monkeypatch.setitem(sys.modules, "persistence.conversation", NS())
    end = journal.recent(chars=100_000)
    assert "Mon IBAN est [masqué]" in end and "3000" not in end
    assert "4242" not in journal.recent(), "cut in the middle of the number, nothing is left of it"


# Another program, as `hermes talaria journal` beside the brain: it writes each message in a file, slowly, then what it answers.
PROGRAM = """
import json, os, sys, time
from pathlib import Path
from talaria import journal
folder, sid, dies = Path(sys.argv[1]), sys.argv[2], sys.argv[3] == "dies"
class Slow:
    def create(self, sid, model): return True
    def set_title(self, sid, text): pass
    def append(self, sid, role, content, at):
        with open(folder / "written", "a", encoding="utf-8") as out: out.write(content + "\\n")
        if dies: os._exit(9)   # nothing is closed, nothing is let go of
        time.sleep(0.05)
print(json.dumps(journal.sync(sid, folder=folder, writer_factory=Slow)))
"""


def program(folder, sid, ends="ends"):
    root = str(Path(journal.__file__).resolve().parents[1])
    return subprocess.Popen([sys.executable, "-c", PROGRAM, str(folder), sid, ends], cwd=root, env={**os.environ, "PYTHONPATH": root}, stdout=subprocess.PIPE, text=True)


def many(count):
    return [{"turn": n, "kind": kind, "text": f"{kind} {n}"} for n in range(1, count + 1) for kind in ("you", "talaria")]


def test_two_programs_at_once_write_each_request_once(tmp_path):
    sid = save(tmp_path, many(10))
    both = [program(tmp_path, sid) for _ in range(2)]
    told = [json.loads(one.communicate(timeout=30)[0]) for one in both]
    assert sorted(one["written"] for one in told) == [0, 10]
    assert (tmp_path / "written").read_text(encoding="utf-8").splitlines() == [f"{kind} {n}" for n in range(1, 11) for kind in ("you", "talaria")]


def test_a_program_that_dies_as_it_writes_keeps_nobody_waiting(tmp_path):
    sid = save(tmp_path, many(3))
    assert program(tmp_path, sid, "dies").wait(timeout=30) == 9
    fake, since = Fake(), time.monotonic()
    assert sync(sid, folder=tmp_path, writer_factory=lambda: fake)["written"] == 3 and len(fake.messages) == 6
    assert time.monotonic() - since < 5


@pytest.mark.parametrize("dies_at", [1, 2, 3, 4])
def test_a_request_half_written_by_a_program_that_died_is_finished_not_written_twice(tmp_path, dies_at):
    """The same words asked twice in a row are two requests."""
    twice = [{"turn": n, "kind": kind, "text": kind, "at": n * 1000} for n in (1, 2) for kind in ("you", "talaria")]
    fake, sid = Fake(), save(tmp_path, twice)
    append = fake.append

    def dies(*message):
        append(*message)
        if len(fake.messages) == dies_at:
            raise KeyboardInterrupt   # after the message is there, before the mark says so
    fake.append = dies
    with pytest.raises(KeyboardInterrupt):
        sync(sid, folder=tmp_path, writer_factory=lambda: fake)
    fake.append = append
    sync(sid, folder=tmp_path, writer_factory=lambda: fake)
    assert [(role, words) for _, role, words in fake.messages] == [("user", "you"), ("assistant", "talaria")] * 2


def test_nothing_is_written_while_another_program_is_still_at_it(tmp_path, monkeypatch):
    sid, fake = save(tmp_path, ITEMS), Fake()
    monkeypatch.setattr(journal, "PATIENCE_S", 0.1)
    with journal._alone(tmp_path) as mine:
        assert mine and sync(sid, folder=tmp_path, writer_factory=lambda: fake) == {"ok": False, "error": "busy"}
    assert fake.messages == [] and sync(sid, folder=tmp_path, writer_factory=lambda: fake)["written"] == 1


def test_a_disk_that_knows_no_locks_is_written_as_before(tmp_path, monkeypatch):
    def refuses(held, on):
        raise OSError(errno.ENOLCK, "no locks here")
    monkeypatch.setattr(journal, "_lock", refuses)
    assert sync(save(tmp_path, ITEMS), folder=tmp_path, writer_factory=Fake)["written"] == 1


class App:
    """The brain that runs, as the Mac app talks to it."""

    def __init__(self, monkeypatch, settings=None, complete=None):
        monkeypatch.setattr(brain, "hermes_tool_schemas", lambda: [])
        monkeypatch.setattr(brain, "profile_memory", lambda: "")
        self.settings, self.told, self.out = {} if settings is None else settings, threading.Condition(), []
        inside, self.app = os.pipe()
        self.stdin, self.ended = os.fdopen(inside, encoding="utf-8"), threading.Event()
        threading.Thread(target=self.serve, args=(complete or (lambda *a, **k: NS(content="Voilà.", tool_calls=[])),), daemon=True).start()

    def serve(self, complete):
        brain.serve(lambda key, default: self.settings.get(key, default), stdin=self.stdin, stdout=self, complete=complete, dispatch=lambda name, args: "{}")
        self.ended.set()

    def write(self, text):
        with self.told:
            self.out.append(json.loads(text))
            self.told.notify_all()

    def flush(self):
        pass

    def says(self, **message):
        os.write(self.app, (json.dumps(message) + "\n").encode())

    def wait(self, kind, seconds=10):
        with self.told:
            assert self.told.wait_for(lambda: any(m["type"] == kind for m in self.out), seconds), (kind, self.out)
            return next(m for m in self.out if m["type"] == kind)


@pytest.fixture
def slow(monkeypatch):
    """A session that takes as long to write as the test wants."""
    go = NS(begun=threading.Event(), may=threading.Event(), done=[])

    def sync(which, *, one=False):
        go.begun.set()
        assert go.may.wait(10)
        go.done.append((which, one))
        return {"ok": True, "written": 1, "session_id": f"talaria_{which}"}
    monkeypatch.setattr(journal, "sync", sync)
    return go


def test_the_brain_writes_a_session_while_it_answers_a_request(monkeypatch, slow):
    app = App(monkeypatch)
    assert app.wait("ready")["journals"] is True
    app.says(type="journal", ref=7, session="1700000000000")
    assert slow.begun.wait(10)
    app.says(type="task", id="t1", text="Quelle heure est-il à Tokyo ?", image="AAAA")
    app.wait("done")
    assert slow.done == [] and all(m["type"] != "journal" for m in app.out), "answered while the session is still being written"
    slow.may.set()
    assert app.wait("journal") == {"type": "journal", "ref": 7, "ok": True, "written": 1, "session_id": "talaria_1700000000000"}
    app.says(type="quit")


@pytest.mark.parametrize("end", ["quit", "gone"])
def test_the_brain_finishes_what_it_writes_before_it_ends(monkeypatch, slow, end):
    app = App(monkeypatch)
    app.wait("ready")
    app.says(type="journal", ref=1, session="1700000000000")
    if end == "quit":
        app.says(type="quit")
    os.close(app.app)
    assert slow.begun.wait(10) and not app.ended.wait(0.3)
    slow.may.set()
    assert app.ended.wait(10) and slow.done == [("1700000000000", False)]


def test_whether_to_keep_anything_is_read_each_time(monkeypatch, slow):
    slow.may.set()
    settings = {"journal": True, "journal_one": True}
    setting = lambda key, default: settings.get(key, default)
    assert journal.keep("1", setting)["written"] == 1
    settings["journal"] = False   # chosen on the page, or in Hermes, while the brain runs
    assert journal.keep("2", setting) == {"ok": True, "written": 0, "off": True}
    settings.update(journal=True, journal_one=False)
    journal.keep("3", setting)
    assert slow.done == [("1", True), ("3", False)]


@pytest.mark.parametrize("used", [False, True])
def test_hermes_s_storage_is_let_go_of_once_written(monkeypatch, used):
    """Hermes repairs and tidies it only when no other program has it open, and the brain runs for hours."""
    did, home = [], Path("profile")
    hermes = NS(profile_scope=lambda: NS(profile_dir=home), open_persistence=lambda scope: NS(scope=scope, close=lambda: did.append("closed")),
                live_stores=lambda: contextlib.nullcontext(["a tool of the brain"] if used else []), close_stores_under=did.append)
    monkeypatch.setitem(sys.modules, "persistence_assembly", hermes)
    journal.HermesWriter().close()
    assert did == (["closed"] if used else ["closed", home])
    del hermes.live_stores   # another Hermes: written all the same
    journal.HermesWriter().close()


def test_a_failure_is_told_and_the_brain_goes_on(monkeypatch):
    def fails(which, *, one=False):
        raise ImportError("another Hermes")
    monkeypatch.setattr(journal, "sync", fails)
    app = App(monkeypatch)
    app.wait("ready")
    app.says(type="journal", ref=1, session="1700000000000")
    assert app.wait("journal") == {"type": "journal", "ref": 1, "ok": False, "error": "ImportError: another Hermes"}
    app.says(type="task", id="t1", text="Quelle heure est-il à Tokyo ?", image="AAAA")
    app.wait("done")
    app.says(type="quit")
