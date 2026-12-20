"""journal: a Talaria session becomes a Hermes conversation, each request written once."""
import json

from talaria.journal import sync, turns


class Fake:
    def __init__(self):
        self.sessions, self.titles, self.messages = [], {}, []

    def create(self, sid, model):
        if sid not in self.sessions:
            self.sessions.append(sid)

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


def test_a_request_becomes_a_user_message_and_an_answer_with_its_steps(tmp_path):
    fake = Fake()
    sid = save(tmp_path, ITEMS)
    out = sync(sid, folder=tmp_path, writer_factory=lambda: fake)
    assert out == {"ok": True, "written": 1, "session_id": f"talaria_{sid}"}
    assert fake.titles[f"talaria_{sid}"] == "Talaria : Décale mon appel avec Sarah à demain 16 h"
    (_, r1, user), (_, r2, answer) = fake.messages
    assert (r1, r2) == ("user", "assistant") and user.startswith("Décale")
    assert "C'est fait." in answer and "- J'ouvre Calendrier" in answer and "(échec)" in answer


def test_each_request_is_written_once(tmp_path):
    fake = Fake()
    sid = save(tmp_path, ITEMS)
    sync(sid, folder=tmp_path, writer_factory=lambda: fake)
    save(tmp_path, ITEMS + [{"turn": 2, "kind": "you", "text": "Merci"}, {"turn": 2, "kind": "talaria", "text": "Avec plaisir."}], sid)
    out = sync(sid, folder=tmp_path, writer_factory=lambda: fake)
    assert out["written"] == 1 and len(fake.messages) == 4 and len(fake.sessions) == 1
    assert sync(sid, folder=tmp_path, writer_factory=lambda: fake)["written"] == 0


def test_words_without_a_request_are_not_written(tmp_path):
    assert turns([{"turn": 0, "kind": "you", "text": "x"}, {"turn": 1, "kind": "you", "text": " "}]) == []


def test_a_foreign_id_is_refused(tmp_path):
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
