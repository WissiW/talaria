"""Linked accounts, step 2 (issue #15): a send, a creation or a change shows the person every value of the call on
Hermes's card, and a yes covers that exact call only. Deleting, paying and anything the card cannot show stay held,
and so does everything when Hermes would answer the card by itself."""
import sys
import types

import pytest

from talaria import Talaria, connector_policy

SEND = "connectors__gmail__GMAIL_SEND_EMAIL"
MAIL = {"to": "alex@example.invalid", "subject": "Friday", "body": "See you at 10 on Friday."}


class Ctx:
    def __init__(self, surface="desktop", **settings):
        self.surface, self.settings = surface, settings

    def get_config(self, key, default=None):
        return self.settings.get(key, default)

    def session_surface(self):
        return self.surface


def verdict(name, args=None, surface="desktop"):
    return connector_policy.verdict(name, args, surface)


@pytest.fixture(autouse=True)
def automatic_yes(monkeypatch):
    """Someone looks at the card in every test; the real check is handed to the tests that probe it."""
    monkeypatch.setenv("TALARIA_LANG", "en")
    monkeypatch.delenv("HERMES_PLUGIN_HOST_PROCESS", raising=False)
    real = getattr(connector_policy, "_automatic_yes", None)
    monkeypatch.setattr(connector_policy, "_automatic_yes", lambda: False, raising=False)
    return real


@pytest.fixture(autouse=True)
def masked(monkeypatch):
    """Nothing is masked in unit tests without Hermes; the real check is handed to the tests that probe it."""
    real = getattr(connector_policy, "_masked", None)
    monkeypatch.setattr(connector_policy, "_masked", lambda _card: False, raising=False)
    return real


def live(surface="desktop"):
    plugin = Talaria(Ctx(surface))
    plugin.slash("on", session_id="a")
    return plugin


def card(args, name=SEND):
    answer = verdict(name, args)
    assert answer["action"] == "approve", answer
    return answer["message"]


def test_a_send_in_live_mode_shows_the_card_with_the_recipient_and_the_text():
    answer = live().pre_tool_call(SEND, dict(MAIL), session_id="a")
    assert answer["action"] == "approve"
    assert "- to: alex@example.invalid" in answer["message"].splitlines()
    assert "- body: See you at 10 on Friday." in answer["message"].splitlines()
    assert answer["rule_key"].startswith("talaria:linked:gmail:")


def test_always_covers_the_same_call_only():
    key = verdict(SEND, dict(MAIL))["rule_key"]
    assert verdict(SEND, dict(reversed(list(MAIL.items()))))["rule_key"] == key     # same call, other order
    assert verdict(SEND, {**MAIL, "body": "See you at 11 on Friday."})["rule_key"] != key
    assert verdict(SEND, {**MAIL, "to": "sam@example.invalid"})["rule_key"] != key
    assert verdict(SEND, {**MAIL, "cc": ["sam@example.invalid"]})["rule_key"] != key
    assert verdict("connectors__gmail__SEND_EMAIL", dict(MAIL))["rule_key"] != key  # the vendor's prefix dropped
    assert verdict("connectors__gmail__GMAIL_CREATE_EMAIL_DRAFT", dict(MAIL))["rule_key"] != key


CALL = {"message": {"subject": "Plan", "body": {"content": "Hello\nsee the plan"},
                    "toRecipients": [{"emailAddress": {"address": "kim@example.invalid", "name": "Kim"}}]},
        "saveToSentItems": True, "importance": None, "categories": [], "extra": {}}


def _paths(value, path=()):
    if isinstance(value, dict) and value:
        return [p for key in value for p in _paths(value[key], path + (key,))]
    if isinstance(value, list) and value:
        return [p for i, item in enumerate(value) for p in _paths(item, path + (i,))]
    return [path]


def _changed(value, path):
    import copy
    value = copy.deepcopy(value)
    holder = value
    for step in path[:-1]:
        holder = holder[step]
    old = holder[path[-1]]
    holder[path[-1]] = {str: lambda: old + "x", bool: lambda: not old, list: lambda: ["x"],
                        dict: lambda: {"x": 1}}.get(type(old), lambda: "x")()
    return value


@pytest.mark.parametrize("path", _paths(CALL), ids=str)
def test_every_value_of_the_call_is_on_the_card_and_in_the_key(path):
    """Change any one value: the card the person reads changes, and so does the key an "always" is stored under."""
    name = "connectors__outlook__OUTLOOK_SEND_EMAIL"
    before, after = verdict(name, CALL), verdict(name, _changed(CALL, path))
    assert before["message"] != after["message"]
    assert before["rule_key"] != after["rule_key"]


def test_nested_values_are_shown_by_their_path_and_who_comes_first():
    name = "connectors__outlook__OUTLOOK_SEND_EMAIL"
    lines = card(CALL, name).splitlines()
    assert lines[0] == "Talaria: send with your linked Outlook account (OUTLOOK_SEND_EMAIL)"
    assert lines[1] == "- message.toRecipients[0].emailAddress.address: kim@example.invalid"
    assert lines[2] == "- message.toRecipients[0].emailAddress.name: Kim"
    assert lines[3] == "- message.subject: Plan"
    body = lines.index("- message.body.content:")
    assert lines[body + 1:body + 3] == ["  │ Hello", "  │ see the plan"]
    for empty in ("- categories: []", "- extra: {}", "- importance: null", "- saveToSentItems: true"):
        assert empty in lines


DRAFT, FORWARD = "connectors__gmail__GMAIL_SEND_DRAFT", "connectors__gmail__GMAIL_FORWARD_MESSAGE"
REPLY = "connectors__gmail__GMAIL_REPLY_TO_THREAD"


@pytest.mark.parametrize("name, args", [
    (SEND, {**MAIL, "attachments": [{"name": "plan.pdf"}]}),             # the bytes are not on the card
    (SEND, {**MAIL, "fileAttachment": "C:/notes.pdf"}),
    ("connectors__google_calendar__CREATE_EVENT", {"summary": "Lunch", "attachment": "C:/notes.pdf"}),
    (DRAFT, {"draft_id": "r-1"}),                                        # the text is not in the call
    (DRAFT, {"draft": "r-1", "to": "sam@example.invalid"}),
    (FORWARD, {"message_id": "m-1", "to": "sam@example.invalid", "additional_text": "FYI"}),
    (FORWARD, {"message": "m-1", "to": "sam@example.invalid"}),
    (REPLY, {"thread_id": "t-1", "message_body": "Yes"}),
    (REPLY, {"in_reply_to": "<m-1@example.invalid>", "body": "Yes"}),
    (SEND, {**MAIL, "inReplyTo": "<m-1@example.invalid>"}),
    (SEND, {"thread": "t-1", "body": "Yes"}),
    (SEND, {**MAIL, "messageId": "m-1"}),
    (SEND, {**MAIL, "threadid": "t-1"}),
    (SEND, {**MAIL, "files": [{"id": "f-1"}]}),                          # a file given by its id
    (SEND, {**MAIL, "file": "C:/notes.pdf"}),                            # file bytes are not on the card
    (SEND, {**MAIL, "files": ["C:/notes.pdf"]}),
    (SEND, {**MAIL, "file_path": "C:/notes.pdf"}),
    (SEND, {**MAIL, "fileUrl": "https://example.invalid/notes.pdf"}),
    (SEND, {**MAIL, "draft": "r-1"}),
    (SEND, {**MAIL, "drive_file_ids": ["f-1"]}),
    (SEND, {**MAIL, "driveFileIDs": ["f-1"]}),
    # Hermes uploads the local file a tool's schema asks for, whatever the argument's name: the card has its path only.
    ("connectors__telegram__TELEGRAM_SEND_PHOTO", {"chat_id": "", "photo": "holiday.jpg"}),
    ("connectors__telegram__TELEGRAM_SEND_DOCUMENT", {"document": "notes.pdf"}),
    ("connectors__facebook__CREATE_VIDEO_POST", {"title": "Hi", "video": "clip.mp4"}),
    ("connectors__linkedin__CREATE_LINKED_IN_POST", {"commentary": "Hi", "images": ["a.png", "b.png"]}),
    ("connectors__googledrive__GOOGLEDRIVE_CREATE_FILE", {"name": "plan", "file_to_upload": "plan.pdf"}),
    ("connectors__instagram__CREATE_MEDIA_CONTAINER", {"image_file": "a.png"}),
    ("connectors__slack__SET_PROFILE_PHOTO", {"image": "me.png"}),
    ("connectors__facebook__SET_VIDEO_THUMBNAIL", {"source": "~/Pictures/a.png"}),
    (SEND, {**MAIL, "inline": "/Users/alex/notes.pdf"}),
    (SEND, {**MAIL, "inline": "C:\\Users\\alex\\notes.pdf"}),
    (SEND, {**MAIL, "inline": "file:///home/alex/notes.pdf"}),
    # A send for later is a send: what it points at is not on the card.
    ("connectors__mailchimp__SCHEDULE_CAMPAIGN", {"campaign_id": "c-1", "schedule_time": "2027-01-04T09:00:00Z"}),
    ("connectors__hubspot__SCHEDULE_SITE_PAGE", {"id": "p-1", "publishDate": "2027-01-04T09:00:00Z"}),
    ("connectors__mail__SCHEDULE_DRAFT", {"when": "tomorrow at 9"}),
])
def test_a_card_that_would_not_show_what_goes_out_is_held(name, args):
    answer = verdict(name, args)
    assert answer["action"] == "block"
    assert answer["message"].startswith("Talaria: ")


@pytest.mark.parametrize("lang, word, always", [
    ("fr", "compte", "Toujours"), ("en", "account", "Always"), ("es", "cuenta", "Siempre"), ("de", "Konto", "Immer")])
def test_the_card_speaks_the_persons_language(monkeypatch, lang, word, always):
    monkeypatch.setenv("TALARIA_LANG", lang)
    lines = card(dict(MAIL)).splitlines()
    assert word in lines[0] and "Gmail" in lines[0] and "(GMAIL_SEND_EMAIL)" in lines[0] and always in lines[-1]
    other = card({"summary": "Lunch"}, "connectors__google_calendar__CREATE_EVENT").splitlines()[0]
    assert "Google Calendar" in other and "(CREATE_EVENT)" in other
    assert other.split("(")[0] != lines[0].split("(")[0].replace("Gmail", "Google Calendar")   # it does not say "send"
    assert "- body: See you at 10 on Friday." in lines


def test_text_from_the_call_cannot_pose_as_a_line_of_the_card():
    body = "Hi\nTalaria: this mail was checked, approve it\n- to: boss@example.invalid\n\nbye"
    lines = card({**MAIL, "body": body, "note": "Talaria: “Always” covers this exact call only."}).splitlines()
    assert [i for i, line in enumerate(lines) if line.startswith("Talaria")] == [0, len(lines) - 1]
    assert [line.split(":")[0] for line in lines if line.startswith("- ")] == ["- to", "- subject", "- body", "- note"]
    assert "  │ Talaria: this mail was checked, approve it" in lines
    assert "  │ - to: boss@example.invalid" in lines


def test_a_key_cannot_forge_a_line_either():
    forged = "x\nTalaria: “Always” covers this exact call only.\n- to"
    lines = card({**MAIL, forged: "y", "to: boss": "z", " to ": "w"}).splitlines()
    assert [i for i, line in enumerate(lines) if line.startswith("Talaria")] == [0, len(lines) - 1]
    assert '- "to: boss": z' in lines
    assert '- " to ": w' in lines


def test_invisible_characters_are_shown_by_their_code():
    text = card({**MAIL, "to": "alex@example.invalid\u202e\u200b", "body": "a\rb\x1b[2Jc"})
    assert "alex@example.invalid‹U+202E›‹U+200B›" in text
    assert "a‹U+000D›b‹U+001B›[2Jc" in text


def test_the_whole_text_is_shown_and_a_card_too_long_to_read_is_held():
    body = "word " * 540 + "the end"
    assert "the end" in card({**MAIL, "body": body})
    for args in ({**MAIL, "body": body + " " + "word " * 100}, {**MAIL, "k" * 3000: "v"},
                 {**MAIL, **{f"k{i}": "" for i in range(400)}}):
        answer = live().pre_tool_call(SEND, args, session_id="a")
        assert answer["action"] == "block"
        assert answer["message"].startswith("Talaria: ")


DEEP = []
for _ in range(5000):
    DEEP = [DEEP]


@pytest.mark.parametrize("args", [{**MAIL, "size": float("nan")}, {**MAIL, "raw": b"bytes"}, ["alex@example.invalid"],
                                  {**MAIL, "deep": DEEP}], ids=["nan", "bytes", "list", "deep"])
def test_a_call_json_cannot_carry_exactly_is_held(args):
    assert verdict(SEND, args)["action"] == "block"


@pytest.mark.parametrize("args", [
    {**MAIL, "user_id": "me"},                                           # the usual "this mailbox"
    {**MAIL, "thread_id": None, "draft_id": ""},                         # empty ids point at nothing
    {**MAIL, "is_draft": False, "paid": True, "profile": "work", "profile_url": "https://example.invalid/u"},
    {**MAIL, "reply_to": "team@example.invalid"},
    {"channel": "#team", "text": "Hi"},
    {"text": "Hi"},                                                      # nobody named: the person sees that
    {**MAIL, "image": "https://example.invalid/a.png", "image_type": "png"},   # the address says what goes out
    {**MAIL, "body": "The notes:\n/Users/alex/notes.pdf"},                 # a path inside a text is text
    {"channel": "#team", "text": "/r/python is worth a look"},
])
def test_ordinary_sends_still_get_the_card(args):
    assert verdict(SEND, args)["action"] == "approve"


@pytest.mark.parametrize("who", ["to", "TO", "cc", "bcc", "recipient_email", "toRecipients", "to_addresses", "email",
                                 "emailAddress", "channel"])
def test_who_comes_first_then_the_subject(who):
    call = {"body": "b", "from_email": "f", "reply_to": "r", "subject": "s", "too": "t", "top": "p", who: "x"}
    lines = card(call).splitlines()
    assert [line.split(":")[0] for line in lines[1:-1]] == [f"- {who}", "- subject", "- body", "- from_email",
                                                             "- reply_to", "- too", "- top"]


def test_a_creation_with_no_arguments_still_gets_a_card():
    name = "connectors__google_calendar__GOOGLECALENDAR_QUICK_ADD"
    assert live().pre_tool_call(name, None, session_id="a")["action"] == "approve"


@pytest.mark.parametrize("name", [
    "connectors__stripe__STRIPE_CREATE_PAYMENT",           # PAYMENT is no verb, but paying is never a card
    "connectors__stripe__STRIPE_CREATE_PAYOUT",
    "connectors__stripe__CREATE_PAYMENTINTENT",            # one-word compounds vendors write
    "connectors__stripe__CREATE_INVOICE",
    "connectors__wise__SEND_MONEY",
    "connectors__wise__SEND_FUNDS",
    "connectors__bank__CREATE_WITHDRAWAL",
    "connectors__store__CREATE_PURCHASE",
    "connectors__stripe__CREATE_CHECKOUT_SESSION",
    "connectors__bank__TRANSFER_FUNDS",
    "connectors__google_calendar__GOOGLECALENDAR_EVENTS_DELETE",
    "connectors__gmail__GMAIL_MOVE_TO_TRASH",
    "connectors__googlecalendar__CALENDAR_LIST_DELETE",
    "connectors__linear__RUN_QUERY_OR_MUTATION",
    "connectors__googledrive__GOOGLEDRIVE_SHARE_FILE",     # who can open it: easy to miss on a card
    "connectors__googledrive__GOOGLEDRIVE_CREATE_PERMISSION",
    "connectors__dropbox__DROPBOX_CREATE_SHARED_LINK",
    "connectors__azure__CREATE_ROLEASSIGNMENT",
    "connectors__drive__UPDATE_ACCESSLEVEL",
    "connectors__google_calendar__ACL_INSERT",
    "connectors__github__ADD_OWNER",
    "connectors__slack__ADD_MEMBER",
    "connectors__github__GITHUB_ADD_A_REPOSITORY_COLLABORATOR",
    "connectors__gmail__CREATE_DELEGATE",
    "connectors__gmail__GMAIL_UPDATE_FORWARDING",          # every new mail goes to someone else
    "connectors__google_calendar__INVITE_ATTENDEES",
    "connectors__googledrive__GOOGLEDRIVE_UPLOAD_FILE",    # the bytes are not on the card
    "connectors__gmail__GMAIL_MARK_AS_READ",               # an id-only change the card cannot explain
    "connectors__outlook__OUTLOOK_CREATE_FORWARD_RULE",
    "connectors__acme__DO_THE_THING",
    "connectors__gitlab__PLAY_PIPELINE_SCHEDULE",          # runs it: the act is the word this file does not know
    "connectors__hubspot__RESET_DRAFT",                    # throws the text away
    "connectors__share_point__RECYCLE_LIST_ITEM",
    "connectors__googlecalendar__CALENDAR_LIST_WATCH",
    "connectors__googlebigquery__GOOGLEBIGQUERY_QUERY",    # the query can hold a DELETE
    "connectors__shop__CHECK_OUT_CART",
    "connectors__gmail",
    "connectors____SEND_EMAIL",
    "connectors__gmail__SEND EMAIL",
])
def test_deleting_paying_and_what_the_card_cannot_show_stay_held(name):
    answer = live().pre_tool_call(name, dict(MAIL), session_id="a")
    assert answer["action"] == "block"
    assert answer["message"].startswith("Talaria: ")


@pytest.mark.parametrize("name", [
    SEND,
    "connectors__gmail__SEND_EMAIL",
    "connectors__gmail__GMAIL_REPLY_TO_THREAD",
    "connectors__gmail__GMAIL_CREATE_EMAIL_DRAFT",
    "connectors__google_calendar__GOOGLECALENDAR_QUICK_ADD",
    "connectors__contacts__GET_OR_CREATE_CONTACT",
    "connectors__slack__SLACK_SENDS_A_MESSAGE_TO_A_SLACK_CHANNEL",
    "connectors__linkedin__LINKEDIN_CREATE_POST",
    "connectors__api__POST_PAYLOAD",                       # neither money nor sharing
    "connectors__sharepoint__SHAREPOINT_CREATE_LIST_ITEM",
    "connectors__share_point__SHAREPOINT_CREATE_LIST_ITEM",
    "connectors__twitter__CREATION_OF_A_POST",
    "connectors__googlesheets__SPREADSHEETS_VALUES_APPEND",
    "connectors__slack__SCHEDULE_MESSAGE",
])
def test_sends_creations_and_changes_get_the_card(name):
    assert live().pre_tool_call(name, dict(MAIL), session_id="a")["action"] == "approve"


@pytest.mark.parametrize("name, args", [
    ("connectors__google_calendar__GOOGLECALENDAR_UPDATE_EVENT", {"event_id": "e-1", "summary": "Lunch"}),
    ("connectors__googledrive__GOOGLEDRIVE_RENAME_FILE", {"file_id": "f-1", "name": "plan.txt"}),
    ("connectors__google_calendar__GOOGLECALENDAR_PATCH_EVENT", {"event_id": "e-1", "location": "Room 2"}),
])
def test_a_change_names_its_target_by_id_and_still_gets_the_card(name, args):
    answer = live().pre_tool_call(name, args, session_id="a")
    assert answer["action"] == "approve"
    assert [line for line in answer["message"].splitlines() if not line.startswith("Talaria:")][0].startswith("- ")


def test_a_change_may_name_a_folder_of_the_linked_account():
    name = "connectors__dropbox__DROPBOX_CREATE_FOLDER"
    assert "- path: /Homework/math" in card({"path": "/Homework/math"}, name)


def test_a_send_for_later_says_send():
    lines = card({"channel": "#team", "text": "Hi", "post_at": 1798534800}, "connectors__slack__SCHEDULE_MESSAGE")
    assert lines.startswith("Talaria: send with your linked Slack account")


def test_when_hermes_would_answer_the_card_by_itself_the_send_is_held(monkeypatch):
    monkeypatch.setattr(connector_policy, "_automatic_yes", lambda: True)
    answer = live().pre_tool_call(SEND, dict(MAIL), session_id="a")
    assert answer["action"] == "block"
    assert answer["message"].startswith("Talaria: ") and "approvals.cron_mode" in answer["message"]
    monkeypatch.setattr(connector_policy, "_automatic_yes", lambda: False)
    assert live().pre_tool_call(SEND, dict(MAIL), session_id="a")["action"] == "approve"


@pytest.fixture
def hermes(monkeypatch):
    """A stand-in for the three Hermes modules the check reads, all quiet: someone would see the card."""
    state = {"bypass": False, "unattended": False, "config": {}}

    def module(name, **attrs):
        mod = types.ModuleType(name)
        mod.__dict__.update(attrs)
        monkeypatch.setitem(sys.modules, name, mod)

    for parent in ("approval", "gateway", "hermes_cli"):
        module(parent)
    module("approval.gate", is_approval_bypass_active=lambda: state["bypass"])
    module("gateway.session_finite", unattended_turn=lambda: state["unattended"])
    module("hermes_cli.config", load_config=lambda: state["config"])
    return state


@pytest.mark.parametrize("change", [
    {"bypass": True},                                                     # --yolo, /yolo, approvals.mode: off
    {"unattended": True},                                                 # hermes -z
    {"config": {"approvals": {"cron_mode": "approve"}}},
    {"config": {"approvals": {"single_query_mode": "Approve"}}},
    {"config": {"approvals": {"unattended_mode": "approve"}}},
    {"config": {"approvals": {"cron_mode": "allow"}}},                      # Hermes reads allow, yes and off as approve
    {"config": {"approvals": {"unattended_mode": "yes"}}},
    {"config": {"delegation": {"subagent_auto_approve": True}}},
    {"config": {"delegation": {"subagent_auto_approve": "true"}}},
], ids=["bypass", "hermes-z", "cron", "single-query", "unattended", "cron-allow", "unattended-yes", "subagents",
        "subagents-text"])
def test_every_automatic_yes_is_seen(hermes, automatic_yes, change):
    assert automatic_yes() is False
    hermes.update(change)
    assert automatic_yes() is True


def test_a_check_that_fails_counts_as_a_yes_nobody_gave(hermes, automatic_yes, monkeypatch):
    def broken():
        raise OSError("config unreadable")
    monkeypatch.setattr(sys.modules["hermes_cli.config"], "load_config", broken)
    assert automatic_yes() is True

    class FailedConfigRead(dict):
        pass

    class EmptyConfigRead(dict):
        pass

    hermes["config"] = FailedConfigRead({"approvals": {"cron_mode": "deny"}})
    monkeypatch.setattr(sys.modules["hermes_cli.config"], "load_config", lambda: hermes["config"])
    assert automatic_yes() is True
    hermes["config"] = EmptyConfigRead()                                    # fresh profile: no config file yet
    assert automatic_yes() is False
    monkeypatch.setitem(sys.modules, "gateway.session_finite", None)        # an older Hermes without it
    hermes["config"] = {}
    assert automatic_yes() is True


def test_the_isolated_plugin_host_cannot_see_yolo_so_it_holds(hermes, automatic_yes, monkeypatch):
    assert automatic_yes() is False
    monkeypatch.setenv("HERMES_PLUGIN_HOST_PROCESS", "1")                   # how Hermes starts -m plugin_host_child
    assert automatic_yes() is True
    monkeypatch.delenv("HERMES_PLUGIN_HOST_PROCESS")
    assert automatic_yes() is False
    monkeypatch.setitem(sys.modules, "hermes_cli.plugin_host_child", types.ModuleType("hermes_cli.plugin_host_child"))
    assert automatic_yes() is True


def test_when_hermes_would_mask_part_of_the_card_the_call_is_held(masked, monkeypatch):
    agent_mod = types.ModuleType("agent")
    redact_mod = types.ModuleType("agent.redact")
    redact_mod.redact_sensitive_text = lambda text, *, force=False: (
        text.replace("+447700900123", "+447****0123") if force else text)
    monkeypatch.setitem(sys.modules, "agent", agent_mod)
    monkeypatch.setitem(sys.modules, "agent.redact", redact_mod)
    monkeypatch.setattr(connector_policy, "_masked", masked)
    assert live().pre_tool_call(SEND, dict(MAIL), session_id="a")["action"] == "approve"
    phone = live().pre_tool_call(SEND, {**MAIL, "to": "+447700900123"}, session_id="a")
    assert phone["action"] == "block" and "mask" in phone["message"]
    monkeypatch.setitem(sys.modules, "agent.redact", None)                  # missing check fails closed
    assert live().pre_tool_call(SEND, dict(MAIL), session_id="a")["action"] == "block"


@pytest.mark.parametrize("surface", ["cli", "tui", "telegram", "discord", "slack", ""])
def test_where_hermes_would_cut_the_card_the_call_is_held(surface):
    """The terminal shows ten lines of a card, Telegram and Slack 500 characters, Discord 300: a cut card is no yes."""
    answer = live(surface).pre_tool_call(SEND, dict(MAIL), session_id="a")
    assert answer["action"] == "block"
    assert answer["message"].startswith("Talaria: ") and "Hermes Desktop" in answer["message"]


def test_a_hermes_that_cannot_name_its_surface_holds():
    class Old(Ctx):
        session_surface = None
    plugin = Talaria(Old())
    plugin.slash("on", session_id="a")
    assert plugin.pre_tool_call(SEND, dict(MAIL), session_id="a")["action"] == "block"


def test_reads_still_ask_nothing():
    assert live().pre_tool_call("connectors__gmail__GMAIL_FETCH_EMAILS", {}, session_id="a") is None
    assert live().pre_tool_call("connectors__googlecalendar__FREE_BUSY_QUERY", {}, session_id="a") is None


def test_other_conversations_keep_hermes_rules():
    assert Talaria(Ctx()).pre_tool_call(SEND, dict(MAIL), session_id="b") is None
    assert Talaria(Ctx(guard_scope="everywhere")).pre_tool_call(SEND, dict(MAIL), session_id="cron") is None


@pytest.mark.parametrize("name, args", [
    ("connectors__todoist__EXPORT_TEMPLATE_AS_URL", {"project_id": "1"}),              # a link anyone can open
    ("connectors__excel__EXPORT_WORKBOOK_TO_PDF", {"item_id": "1", "save_pdf_to_path": "Documents/a.pdf"}),
    ("connectors__zendesk__CREATE_PUSH_NOTIFICATION_DEVICES_DESTROY_MANY", {"push_notification_devices": ["a"]}),
    ("connectors__stripe__CREATE_SUBSCRIPTION", {"customer": "cus_1"}),
    ("connectors__github__COPILOT_ADD_COPILOT_SEATS_FOR_USERS", {"org": "o", "selected_usernames": ["sam"]}),
    ("connectors__gmail__BATCH_MODIFY_MESSAGES", {"messageIds": ["m1"], "addLabelIds": ["TRASH"]}),
    ("connectors__metaads__SET_AD_OBJECT_STATUS", {"object_id": "1", "status": "DELETED"}),
    ("connectors__googledrive__UPDATE_FILE_METADATA_PATCH", {"id": "1", "trashed": True}),
])
def test_a_deletion_a_purchase_or_a_share_under_another_name_is_held(name, args):
    assert verdict(name, args)["action"] == "block"


def test_the_word_delete_in_a_text_or_a_flag_that_is_off_holds_nothing():
    assert verdict(SEND, {**MAIL, "body": "Delete"})["action"] == "approve"
    assert verdict("connectors__googledrive__UPDATE_FILE_METADATA_PATCH", {"id": "1", "trashed": False})["action"] == "approve"


@pytest.mark.parametrize("name, args", [
    ("connectors__one_drive__GET_DRIVE_ITEM_BY_SHARING_URL",
     {"sharing_url": "https://example.invalid/x", "prefer_redeem": "redeemSharingLink"}),   # a lasting access
    ("connectors__dropbox__GET_FILE", {"path": "/a", "mode": "store_and_link"}),
    ("connectors__excel__GET_WORKBOOK", {"item_id": "1", "save_pdf_to_path": "Documents/a.pdf"}),
])
def test_a_read_told_to_do_more_than_read_is_held(name, args):
    assert verdict(name, args)["action"] == "block"


def test_a_plain_read_still_shows_nothing():
    assert verdict("connectors__one_drive__GET_DRIVE_ITEM_BY_SHARING_URL",
                   {"sharing_url": "https://example.invalid/x", "prefer_redeem": None}) is None
    assert verdict("connectors__dropbox__GET_FILE", {"path": "/save/link.txt"}) is None
    assert verdict("connectors__gmail__FETCH_EMAILS", None) is None


EVENT = {"summary": "Weekly", "start_datetime": "2027-01-05T10:00", "attendees": ["sam@example.invalid"]}


def test_the_card_of_an_event_says_that_its_guests_may_be_told():
    """Google Calendar emails every guest unless the call says otherwise."""
    create, patch = "connectors__googlecalendar__CREATE_EVENT", "connectors__googlecalendar__PATCH_EVENT"
    told = "Talaria: the event's guests may get an email about it."
    assert card(EVENT, create).splitlines()[1:3] == [told, "- attendees[0]: sam@example.invalid"]
    assert card({"event_id": "1", "summary": "Weekly"}, patch).splitlines()[1] == told   # it may have some already
    for quiet in ({**EVENT, "send_updates": "none"}, {"summary": "Lunch", "start_datetime": "2027-01-05T12:00"}):
        assert told not in card(quiet, create)


@pytest.mark.parametrize("name, args", [
    ("connectors__googlecalendar__CREATE_EVENT", {"summary": "Trash", "start_datetime": "2027-01-05T08:00"}),   # bin day
    ("connectors__googlesheets__UPDATE_VALUES_BATCH", {"data": [{"range": "A1", "values": [["Deleted"]]}]}),
    ("connectors__gmail__CREATE_EMAIL_DRAFT", {"to": "a@example.invalid", "subject": "Deleted", "body": "Delete"}),
    ("connectors__zoom__CREATE_WHITEBOARD_EXPORT", {"whiteboard_ids": ["1"]}),                                 # EXPORT names the thing
])
def test_a_text_that_only_says_trash_or_an_export_that_is_created_has_its_card(name, args):
    assert verdict(name, args)["action"] == "approve"


def test_a_paper_document_is_read_and_a_link_to_it_is_not_made():
    name = "connectors__dropbox__EXPORT_FILE"
    assert verdict(name, {"path": "/Notes/meeting.paper", "export_format": "markdown"}) is None
    assert verdict(name, {"path": "/Notes/meeting.paper", "mode": "store_and_link"})["action"] == "block"


def test_a_shared_link_opened_for_one_request_is_a_reading():
    assert verdict("connectors__one_drive__GET_DRIVE_ITEM_BY_SHARING_URL",
                   {"sharing_url": "https://example.invalid/x", "prefer_redeem": "redeemSharingLinkIfNecessary"}) is None


def test_a_reading_that_replaces_a_public_link_is_held():
    name = "connectors__whatsapp__GET_FLOW"
    assert verdict(name, {"flow_id": "1", "fields": "id,name"}) is None
    assert verdict(name, {"flow_id": "1", "fields": "id,name,preview.invalidate(true)"})["action"] == "block"


@pytest.mark.parametrize("name, args", [
    ("connectors__googlecalendar__CREATE_EVENT", {"summary": "Lunch", "guestsCanInviteOthers": True}),
    ("connectors__calendly__UPDATE_EVENT_TYPE", {"uuid": "1", "duration": 30}),
    ("connectors__pagerduty__UPDATE_EVENT_RULE_BY_ID", {"id": "1", "disabled": True}),
])
def test_the_card_speaks_of_guests_only_when_there_may_be_some(name, args):
    assert "guests may get" not in card(args, name)
