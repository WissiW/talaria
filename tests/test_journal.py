"""journal: a Talaria session becomes a Hermes conversation, each request written once."""
import json

from talaria.journal import sync, turns


class Fake:
    def __init__(self):
        self.sessions, self.titles, self.messages = [], {}, []

    def create(self, sid, model):
        if sid not in self.sessions:
            self.sessions.append(sid)
            return True
        return False

    def set_title(self, sid, text):
        self.titles[sid] = text

    def append(self, sid, role, content, at):
        self.messages.append((sid, role, content))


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
    second = save(tmp_path, ITEMS, sid="1700000000002")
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
