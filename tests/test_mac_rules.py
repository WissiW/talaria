"""What a gesture touches is judged the same on the three systems. The examples are in the Mac app's self-test, which runs
them with the lists the plugin sends."""
from test_driver import table

from talaria import commands, driver as hands, safety


def test_the_mac_gets_every_list_it_judges_with():
    sent = commands._guard(lambda key, default: default)
    assert sent["code_editors"] == safety._CODE and sent["bank_apps"] == list(safety.BANK_APPS)
    assert {"terminals", "editors", "receives", "erases", "risky"} <= set(sent)


def test_what_erases_sends_out_or_runs_something_downloaded_or_hidden():
    examples = table("commands")
    assert len(examples) > 100 and [command for command, wrong in examples if bool(safety.risky(command)) is not wrong] == []


def test_an_app_is_known_by_its_name():
    assert [row for row in table("apps") if [safety.is_terminal(row[0]), safety.is_editor(row[0]), safety.is_code_editor(row[0])] != row[1:]] == []


def test_a_field_is_known_by_its_name():
    def found(label):
        name = hands.fold(label)
        return [safety.receives(label), hands._SEARCH_FIELD_RE.search(name) is not None, hands._looks_for(label), hands._MESSAGE_BOX_RE.search(name) is not None]
    assert [(row[0], found(row[0])) for row in table("fields") if found(row[0]) != row[1:]] == []


def test_where_the_delete_key_puts_something_away():
    assert [place for place, erases in table("places") if (safety._ERASES_RE.search(safety._fold(place)) is not None) is not erases] == []
