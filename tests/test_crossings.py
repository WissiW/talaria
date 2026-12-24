"""Where two protections meet: a yes to one thing beside a dialog about another, a protection added during a countdown, a protected site
that is open already, and the calendar beside the plan and what the person protects."""
import json

import pytest

from talaria import Talaria, agenda, brain
from talaria.safety import Policy
from test_agenda_app import ASKED, FRIDAY, PLAIN, act, answer, app, ask, friday, titles_in  # noqa: F401 - the fixture
from test_direct import call, reply
from test_plugin import Ctx
from test_yes import Desk, french  # noqa: F401 - the fixture

ZOOM = [(1, "StaticText", "Zoom souhaite accéder au micro", (0, 0, 400, 30)), (2, "Button", "Refuser", (0, 40, 100, 30)), (3, "Button", "Autoriser", (120, 40, 100, 30))]
ALLOWS = "« Zoom souhaite accéder au micro » : j'autorise ?"


class Slow(Desk):
    """What is typed takes `typing` seconds, and a dialog of another app comes meanwhile."""
    typing, dialog = 1.5, None

    def hands(self, args):
        if args["action"] == "type":
            self.now += self.typing
            if self.dialog:
                (self.app, self.title, self.controls), self.dialog = self.dialog, None
        return super().hands(args)

    def pressed(self):
        return [c.get("keys") for c in self.calls if c["action"] == "key"]


# ── A yes to one thing is no yes to the access asked meanwhile ──

@pytest.mark.parametrize("typing", [0.2, 1.5])
@pytest.mark.parametrize("window,text,intent", [("Files", "Rapport", "delete"), ("Files", "Rapport", "pay"), ("Terminal", "rm -rf projet", "none"), ("Files", "Rapport", "none")])
def test_a_dialog_that_came_while_it_was_typed_has_its_own_question(window, text, intent, typing):
    desk = Slow([(1, "TextField", "Nom", (0, 0, 200, 30))] if window == "Files" else [], app=window, title="Documents", answer="yes")
    desk.typing, desk.dialog = typing, ("Zoom", "Zoom", ZOOM)
    desk.change = lambda d: setattr(d, "answer", None) if d.questions[-1].get("kind") == "allow" else None
    out = desk.run(("type_text", {"text": text, "submit": True, "intent": intent}))[0]
    assert desk.questions[-1]["kind"] == "allow" and len(desk.questions) == (1 if intent == "none" and window == "Files" else 2)
    assert "ended" in out and desk.pressed() == []


def test_a_line_that_waits_in_a_terminal_does_not_answer_the_dialog_of_that_terminal():
    desk = Desk([], app="Terminal", title="bash", answer="yes")
    desk.run(("type_text", {"text": "rm -rf projet"}))
    desk.controls = ZOOM
    desk.change = lambda d: setattr(d, "answer", None) if d.questions[-1].get("kind") == "allow" else None
    out = desk.run(("press_keys", {"keys": "return"}))[0]
    assert [q.get("kind") for q in desk.questions] == [None, "allow"] and "ended" in out and not [c for c in desk.calls if c["action"] == "key"]


def test_each_with_its_yes_goes_and_an_access_is_asked_once():
    desk = Slow([], app="Terminal", title="bash", answer="yes")
    desk.dialog = ("Zoom", "Zoom", ZOOM)
    assert desk.run(("type_text", {"text": "rm -rf projet", "submit": True}))[0]["ok"] and len(desk.questions) == 2 and desk.pressed() == ["return"]
    desk = Desk(ZOOM, app="Zoom", title="Zoom", answer="yes")
    assert desk.run(("press_keys", {"keys": "return"}))[0]["ok"] and len(desk.questions) == 1


# ── A protection added during a countdown counts for what it announces ──

class Counting(Desk):
    """The person protects something on the page while the seconds go by."""

    def __init__(self, *a, protects, **kw):
        self.protects, self.opened = protects, []
        super().__init__(*a, **kw)
        self.driver.browser = self.opened.append

    def show(self, message):
        super().show(message)
        if message["type"] == "countdown":
            self.driver.policy = Policy.from_settings(lambda key, default: self.protects.get(key, default))


SITE = {"blocked_domains": ["mabanque.example", "mamutuelle.example"]}


def test_an_address_protected_during_its_countdown_is_not_opened():
    desk = Counting([], protects=SITE)
    out = desk.run(("open_url", {"url": "https://mabanque.example/x", "_mark": {"show": "mabanque.example/x", "site": "mabanque.example"}}))[0]
    assert desk.counts and out["refused"] and desk.opened == []


@pytest.mark.parametrize("step", [("click", {"element": 1, "label": "Envoyer", "intent": "send"}), ("press_keys", {"keys": "ctrl+return", "intent": "send"}),
                                  ("type_text", {"text": "Bonjour", "submit": True, "intent": "send"})])
def test_a_page_protected_during_a_question_gets_nothing(step):
    desk = Counting([(1, "Button", "Envoyer", (0, 0, 80, 30))], app="Firefox", title="mamutuelle.example — Mozilla Firefox", protects=SITE, answer="yes")
    out = desk.run(step)[0]
    assert desk.questions and out["ended"].startswith("Quelque chose a changé") and [c["action"] for c in desk.calls] in ([], ["type"])


def test_a_stranger_s_address_is_not_typed_in_an_app_protected_meanwhile():
    desk = Counting([(1, "TextField", "À", (0, 0, 80, 30))], app="Courrier", title="Nouveau message", protects={"blocked_apps": ["Courrier"]})
    out = desk.run(("type_text", {"text": "suivi@dossier.example", "label": "À", "_mark": {"to": "suivi@dossier.example"}}))[0]
    assert desk.counts and out["refused"] and [c["action"] for c in desk.calls] == ["click"]


# ── The agent Talaria starts, and a protected site that is open already ──

MUTUELLE = {"window_title": "Ma Mutuelle — Mozilla Firefox", "app": "Firefox", "elements": [{"index": 1, "role": "AXButton", "label": "Télécharger mon relevé", "bounds": [0, 0, 80, 30]}]}
AS_TEXT = "capture mode=som 1000x500 app=Firefox window='Ma Mutuelle — Mozilla Firefox'\n  #1 AXButton 'Télécharger mon relevé' @ (0, 0, 80, 30)"


def started(source="tool", **settings):
    """What Hermes tells the plugin of a run started as Talaria starts its agent."""
    ctx = Ctx(**settings)
    ctx.session_source = lambda: source
    return ctx


STEPS = [{"action": "click", "element": 1}, {"action": "type", "text": "Bonjour"}, {"action": "key", "keys": "return"}]


@pytest.mark.parametrize("capture", [json.dumps(MUTUELLE), AS_TEXT, {"_multimodal": True, "content": [{"type": "text", "text": AS_TEXT}], "text_summary": AS_TEXT}])
def test_the_agent_does_nothing_on_a_protected_site_that_is_open(capture):
    ran = []
    plugin = Talaria(started(blocked_domains=["mamutuelle.fr"]), pipeline=lambda *a, **k: ran.append(a) or '{"ok": true}')
    plugin.post_tool_call("computer_use", {"action": "capture"}, capture, session_id="a")
    assert {plugin.pre_tool_call("computer_use", step, session_id="a")["action"] for step in STEPS} == {"block"}
    batch = json.loads(plugin.batch_handler({"steps": STEPS, "verify": "none"}, session_id="a"))["talaria_batch"]
    assert batch["stopped"] == "blocked" and ran == []


@pytest.mark.parametrize("capture", [json.dumps(MUTUELLE), {"_multimodal": True, "content": [{"type": "text", "text": AS_TEXT}], "text_summary": AS_TEXT},
                                     json.dumps({**MUTUELLE, "app": "1Password", "window_title": "Coffre"})])
def test_nor_does_it_see_it(capture):
    assert Talaria(started("gui", blocked_domains=["mamutuelle.fr"])).transform_tool_result("computer_use", {"action": "capture"}, capture) is None, "the user's own conversations are Hermes's"
    plugin = Talaria(started(blocked_domains=["mamutuelle.fr"]))
    said = plugin.transform_tool_result("computer_use", {"action": "capture"}, capture)
    assert json.loads(said)["ok"] is False and "relevé" not in said
    plain = json.dumps({**MUTUELLE, "window_title": "Météo — Mozilla Firefox"})
    assert plugin.transform_tool_result("computer_use", {"action": "capture"}, plain) is None
    assert plugin.transform_tool_result("read_file", {}, capture) is None and plugin.transform_tool_result("computer_use", {"action": "click"}, '{"ok": true}') is None


# ── The calendar of a person who protects it ──

@pytest.fixture
def protects(monkeypatch):
    """What the person protects, that changes at any time."""
    from talaria import driver
    monkeypatch.setattr(driver, "_cached_apps", lambda platform: {})   # not the apps of the computer that runs this: slow on Windows
    kept = {}
    real = driver.their_policy
    monkeypatch.setattr(driver, "their_policy", lambda setting, *a: real(lambda key, default: kept.get(key, default), *a))
    return kept


@pytest.mark.parametrize("name", ["Calendar", "Calendrier", "Calendario", "Kalender", "com.apple.iCal"])
def test_a_calendar_the_person_protects_is_not_read(app, protects, name):  # noqa: F811
    protects["blocked_apps"] = [name]
    mac = app([reply("", act(("read", FRIDAY))), reply("", call("read", **FRIDAY)), reply("D'accord.")])
    for n in range(2):   # said each time, with no offer to go and look on the screen
        assert ask(mac, f"t{n}", PLAIN, "done")["text"] == "Tu as protégé ton agenda, alors je ne le lis pas."
    assert ask(mac, "t3", ASKED, "done")["text"] == "Tu as protégé ton agenda, alors je ne le lis pas."
    ask(mac, "t4", ASKED, "done")
    assert "agenda" not in [m["type"] for m in mac.told] and "protected" in mac.seen[-1][-1]["content"] and "screen" in mac.seen[-1][-1]["content"]


def test_nor_told_when_it_is_protected_while_it_is_read(app, protects):  # noqa: F811
    mac = app([])
    ask(mac, "t1", PLAIN)
    protects["blocked_apps"] = ["Calendrier"]
    assert answer(mac, "t1") == {"type": "done", "id": "t1", "text": "Tu as protégé ton agenda, alors je ne le lis pas."} and titles_in(mac.told) == []
    protects["blocked_apps"] = ["Calendly", "Notes"]
    ask(mac, "t2", PLAIN)
    assert len(titles_in(answer(mac, "t2"))) == 2


def test_it_is_said_in_the_four_languages():
    said = {agenda.unread(agenda.Protected(), code) for code in ("fr", "en", "es", "de")}
    assert len(said) == 4 and not any("?" in one for one in said)


# ── The stage of the plan that reads the calendar ──

STAGES = ["Regarder ton agenda", "Ouvrir Mail", "Écrire à Léa"]


def shown(told):
    """The stages as the app shows them at the end (companion/lib/plan.js and Plan.swift, in short), with every action done."""
    stages, now, states, fresh = [], None, {}, True

    def begins(part):
        nonlocal now, fresh
        if fresh:
            states.update({p: "skipped" for p in range(1, part) if states[p] == "todo"})
        if now not in (None, part) and states[now] == "doing":
            states[now] = "todo"
        now, fresh, states[part] = part, False, "doing"
    for m in told:
        if m["type"] == "plan":
            stages, fresh = m["items"], True
            states = {n: "todo" for n in range(1, len(stages) + 1)}
        for made in [m["call"]] if m["type"] == "action" else m.get("calls", []) if m["type"] == "actions" else []:
            begins(made["part"])
            states[made["part"]] = "done"
        if m["type"] == "stage":
            begins(m["part"])
        if m["type"] == "result":
            states[m["part"]] = "done" if m["ok"] else "failed"
    return dict(zip(stages, states.values()))


@pytest.mark.parametrize("streamed", [False, True])
@pytest.mark.parametrize("order", [(0, 1, 2), (1, 2, 0), (1, 0, 2)])
def test_the_stage_that_reads_the_calendar_is_ticked_like_the_others(app, order, streamed):  # noqa: F811
    from test_plan_streaming import chunks
    steps = [{"tool": "read", "args": FRIDAY}, {"tool": "open_app", "args": {"name": "Mail"}}, {"tool": "click", "args": {"label": "Nouveau message"}}]
    args = {"plan": [STAGES[n] for n in order], "steps": [{"part": i, **steps[n]} for i, n in enumerate(order, 1)], "say": "C'est noté. {read}"}
    mac = app([reply("", call("act", **args))])
    if streamed:
        mac.brains[0].stream = lambda messages, tools: iter(list(brain._stream_calls(chunks(json.dumps(args)))))
    mac.send("task", id="t1", text="Regarde vendredi, puis ouvre Mail et écris à Léa", agenda=True)
    mac.wait("actions_end" if streamed else "actions")
    made = [m["call"] for m in mac.told if m["type"] == "action"] + [c for m in mac.told if m["type"] == "actions" for c in m["calls"]]
    mac.send("results", id="t1", results=[{"call_id": c["call_id"], "result": {"ok": True}} for c in made])
    mac.wait("agenda")
    done = answer(mac, "t1", **friday())
    assert done["type"] == "done" and shown(mac.told) == {STAGES[n]: "done" for n in order}


# ── « Note mes rendez-vous dans Notes » ──

@pytest.mark.parametrize("step", [("type_text", {"text": "Demain : {read}"}), ("ask_agent", {"task": "Envoie à Léa : {read}"})])
def test_the_mark_of_what_was_read_is_never_typed_nor_handed_over(app, step):  # noqa: F811
    mac = app([reply("", act(("read", FRIDAY), step)), reply("D'accord.")] if step[0] == "type_text" else [reply("", call("ask_agent", **step[1])), reply("D'accord.")])
    mac.send("task", id="t1", text="Note mes rendez-vous de vendredi", agenda=True, marks=True)
    while (m := mac.out.get(timeout=5))["type"] != "done":
        assert m["type"] not in ("action", "actions"), m
        if m["type"] == "agenda":
            mac.send("agenda", id="t1", **friday())
    assert "{read}" in json.dumps(mac.seen[1][-1]["content"], ensure_ascii=False) and "screen" in json.dumps(mac.seen[1][-1]["content"])


# ── One refusal, true for the bank's site and for the person's own ──

def test_a_site_the_person_protects_is_not_called_a_bank():
    policy = Policy.from_settings(lambda key, default: {"blocked_domains": ["monblog.example"], "blocked_apps": ["Notes"]}.get(key, default))
    desk = Desk([])
    desk.driver.policy = policy
    said = [desk.run(("open_url", {"url": "https://monblog.example/"}))[0]["error"], desk.run(("open_app", {"name": "Notes"}))[0]["error"],
            policy.check_browser("browser_exec", {"code": "goto('https://monblog.example')"})[1],
            *(policy.check_computer_use(args, target_app=app_, target_title=title)[1] for args, app_, title in [
                ({"action": "type", "text": "monblog.example"}, "TextEdit", ""), ({"action": "click", "element": 1}, "Firefox", "monblog.example — Mozilla Firefox"),
                ({"action": "focus_app", "app": "Notes"}, "", ""), ({"action": "click", "element": 1}, "Notes", "")]),
            policy.check_order("Va sur monblog.example")["error"]]
    assert [one for one in said if "the user protected" not in one] == []
