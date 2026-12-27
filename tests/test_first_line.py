"""Hermes keeps talaria_do behind its tool search: the model reads one line of it, its first sentence, cut at 80 characters."""
import json
import re

from talaria import context, schemas

SENTENCE = re.compile(r"(?<!\be\.g)(?<!\bi\.e)(?<!\betc)[.!?](?=\s|$)")   # Hermes's own, in tools/tool_search_catalog.py


def test_the_line_hermes_shows_says_when_to_take_it_and_with_what():
    said = schemas.TALARIA_DO["description"]
    line = said[:SENTENCE.search(said).end()]
    assert len(line) <= 80 and "instead of computer_use" in line
    assert list(json.loads(re.search(r"\{.*\}", line)[0])) == schemas.TALARIA_DO["parameters"]["required"]


def test_live_mode_gives_the_call_ready_to_send():
    said = context.build_context(guided=False)
    call = json.loads(re.search(r'\{"calls".*\}', said)[0])["calls"]
    assert [(c["name"], list(c["arguments"])) for c in call] == [("talaria_do", ["task"])]


def test_what_protects_the_user_is_still_said():
    said = schemas.TALARIA_DO["description"]
    for words in ("waits there for the user's own yes: you cannot give it for them", "no answer means it is not done", "off limits", schemas.HIDDEN):
        assert words in said
