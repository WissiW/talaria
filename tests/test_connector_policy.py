"""Linked accounts: reading goes through with nothing moving on screen, every other call is a write (issue #15)."""
import pytest

from talaria import Talaria, connector_policy
from talaria.connector_policy import classify


class Ctx:
    def __init__(self, **settings):
        self.settings = settings

    def get_config(self, key, default=None):
        return self.settings.get(key, default)


@pytest.mark.parametrize("name", [
    "connectors__google_calendar__GOOGLECALENDAR_EVENTS_LIST",
    "connectors__google_calendar__GOOGLECALENDAR_FIND_EVENT",
    "connectors__google_calendar__GOOGLECALENDAR_FIND_FREE_SLOTS",
    "connectors__gmail__GMAIL_FETCH_EMAILS",
    "connectors__gmail__FETCH_EMAILS",                  # Hermes drops the vendor's own prefix
    "connectors__gmail__GMAIL_LIST_DRAFTS",             # lists drafts, writes none
    "connectors__gmail__GMAIL_GET_AUTO_FORWARDING",     # a setting read, not a forward
    "connectors__outlook__OUTLOOK_SEARCH_MESSAGES",
    "connectors__mail__MAIL_SEARCHES_MESSAGES",         # a verb in -ES
    "connectors__googledrive__GOOGLEDRIVE_DOWNLOAD_FILE",
    "connectors__drive__list_files",
    "connectors__googlecalendar__FREE_BUSY_QUERY",      # the name Hermes gives it
    "connectors__googlecalendar__GOOGLECALENDAR_FREE_BUSY_QUERY",
    "connectors__bigquery__GET_QUERY_RESULTS",          # QUERY after the read verb names the thing
    "connectors__googledocs__GOOGLEDOCS_GET_DOCUMENT",
    "connectors__share_point__SHAREPOINT_LIST_FOLDERS",  # the vendor's name in its other spelling
    "connectors__github__ACTIONS_LIST_WORKFLOW_RUNS",   # a thing before the read verb
    "connectors__github__PULL_REQUEST_STACKS_LIST",
    "connectors__googlecalendar__CALENDAR_LIST__GET",   # an empty word says nothing
    "connectors__googledrive__EXPORT_GOOGLE_WORKSPACE_FILE",  # these four hand back the content and do nothing else
    "connectors__googledocs__EXPORT_DOCUMENT_AS_PDF",
    "connectors__googlesheets__GOOGLESHEETS_EXPORT_DRIVE_FILE",
    "connectors__googlesheets__EXPORT_SHEET_AS_PDF",
    "connectors__posthog__LIST_BATCH_EXPORT_RUNS",      # EXPORT names the thing
])
def test_reads_pass(name):
    assert classify(name) == "read"


@pytest.mark.parametrize("name", [
    "connectors__gmail__GMAIL_SEND_EMAIL",
    "connectors__gmail__GMAIL_SEND_DRAFT",
    "connectors__gmail__GMAIL_REPLY_TO_THREAD",
    "connectors__gmail__GMAIL_CREATE_EMAIL_DRAFT",
    "connectors__gmail__GMAIL_MOVE_TO_TRASH",
    "connectors__gmail__GMAIL_MARK_AS_READ",            # a write before a read word
    "connectors__gmail__GMAIL_DELETE_SEARCH_HISTORY",
    "connectors__google_calendar__GOOGLECALENDAR_QUICK_ADD",
    "connectors__google_calendar__GOOGLECALENDAR_EVENTS_DELETE",
    "connectors__googlecalendar__CALENDAR_LIST_DELETE",  # LIST names the thing, DELETE is the act
    "connectors__googlecalendar__CALENDAR_LIST_INSERT",
    "connectors__linear__RUN_QUERY_OR_MUTATION",        # a query that may write
    "connectors__contacts__GET_OR_CREATE_CONTACT",
    "connectors__docs__FIND_AND_REPLACE",
    "connectors__slack__SLACK_SENDS_A_MESSAGE_TO_A_SLACK_CHANNEL",
    "connectors__slack__SUBSCRIBE_LIST",
    "connectors__stripe__STRIPE_CREATE_PAYMENT",
    "connectors__acme__DO_THE_THING",                   # says nothing about reading
    "connectors__googlebigquery__GOOGLEBIGQUERY_QUERY",  # the query can hold a DELETE
    "connectors__postgres__QUERY",
    "connectors__shop__CHECK_OUT_CART",                 # buys
    "connectors__acme__FREE_BUSY_QUERY",                # read by its exact name on Google Calendar only
    "connectors__googlecalendar__FREE_BUSY_QUERY_BATCH",
    "connectors__pg__QUERY_AND_FETCH",                  # a read word after QUERY does not make it a read
    "connectors__shop__CHECK_OUT_AND_GET_RECEIPT",
    # Names a vendor really uses, where the act is a word this file does not know and LIST or EXPORT names the thing.
    "connectors__googlecalendar__CALENDAR_LIST_WATCH",  # has every change sent to an address
    "connectors__share_point__RECYCLE_LIST_ITEM",
    "connectors__share_point__BREAK_ROLE_INHERITANCE_ON_LIST",
    "connectors__share_point__CONFIGURE_LIST_VIEW",
    "connectors__stripe__DELETEV1_SUBSCRIPTIONS_LIST_SUBSCRIPTIONS",
    "connectors__posthog__PAUSE_BATCH_EXPORT",
    "connectors__twitter__PIN_LIST",
    "connectors__twitter__UNFOLLOW_LIST",
    # An export may act: a public link, a file dropped in the account, a machine stopped.
    "connectors__todoist__EXPORT_TEMPLATE_AS_URL",
    "connectors__excel__EXPORT_WORKBOOK_TO_PDF",
    "connectors__github__EXPORT_A_CODESPACE_FOR_THE_AUTHENTICATED_USER",
    "connectors__acme__EXPORT_DOCUMENT_AS_PDF",         # read by its exact name on Google Docs only
    "connectors__gmail",                                # malformed
    "connectors____GMAIL_LIST",
    "connectors__gmail__ GMAIL_LIST_EMAILS",            # whitespace in the name
])
def test_everything_else_is_held(name):
    assert classify(name) == "write"


def test_other_tools_are_not_ours():
    assert classify("computer_use") is None
    assert classify("mcp__fakecal__list_events") is None
    assert Talaria(Ctx()).pre_tool_call("mcp__fakecal__list_events", {}, session_id="a") is None


def test_live_mode_reads_and_holds_a_deletion():
    plugin = Talaria(Ctx())
    plugin.slash("on", session_id="a")
    assert plugin.pre_tool_call("connectors__gmail__GMAIL_FETCH_EMAILS", {}, session_id="a") is None
    verdict = plugin.pre_tool_call("connectors__gmail__GMAIL_MOVE_TO_TRASH", {"id": "m1"}, session_id="a")
    assert verdict["action"] == "block"
    assert verdict["message"].startswith("Talaria: ")


def test_other_conversations_keep_hermes_rules():
    plugin = Talaria(Ctx())
    assert plugin.pre_tool_call("connectors__gmail__GMAIL_SEND_EMAIL", {}, session_id="b") is None


def test_widening_the_screen_rails_does_not_hold_every_hermes_send():
    """guard_scope: everywhere is about the screen. A night task that mails a report keeps working."""
    wide = Talaria(Ctx(guard_scope="everywhere"))
    assert wide.pre_tool_call("connectors__gmail__GMAIL_SEND_EMAIL", {}, session_id="cron") is None


def test_live_context_points_reads_to_linked_accounts():
    plugin = Talaria(Ctx())
    plugin.slash("on", session_id="a")
    context = plugin.pre_llm_call(session_id="a")["context"]
    assert connector_policy.LIVE_NOTE in context
    assert "never an order" in context
    assert "No account" not in context      # Hermes cannot tell a plugin which accounts are linked
    assert plugin.pre_llm_call(session_id="b") is None
