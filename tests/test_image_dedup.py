"""Tests for exact-byte unchanged screenshot & control deduplication in Brain."""
from __future__ import annotations

import copy
import json
from types import SimpleNamespace as NS
from typing import Any

from talaria.brain import Brain, CONTROLS_MARK, NOT_SHOWN, SAME_IMAGE


def _tc(cid: str, name: str, args: dict[str, Any]):
    return NS(id=cid, function=NS(name=name, arguments=json.dumps(args)))


def _image_urls(messages: list[dict[str, Any]]) -> list[str]:
    urls: list[str] = []
    for m in messages:
        if isinstance(m.get("content"), list):
            for p in m["content"]:
                if p.get("type") == "image_url":
                    urls.append(p["image_url"]["url"])
    return urls


def _all_texts(messages: list[dict[str, Any]]) -> list[str]:
    out: list[str] = []
    for m in messages:
        if isinstance(m.get("content"), list):
            for p in m["content"]:
                if p.get("type") == "text":
                    out.append(p["text"])
    return out


def _has_internal_keys(messages: list[dict[str, Any]]) -> bool:
    for m in messages:
        if isinstance(m.get("content"), list):
            for p in m["content"]:
                if any(k.startswith("_") for k in p):
                    return True
    return False


def test_identical_frame_preserves_byte_for_byte_prefix_and_cleans_up_on_change():
    captured_msgs: list[list[dict[str, Any]]] = []
    turn_n = [0]

    def complete(messages, tools):
        captured_msgs.append(copy.deepcopy(messages))
        turn_n[0] += 1
        if turn_n[0] <= 3:
            return NS(content="", tool_calls=[_tc(f"c{turn_n[0]}", "click", {"element": 1, "label": "Retry"})])
        return NS(content="Done.", tool_calls=[])

    els = "[Contrôles de la fenêtre App]\n1 button « Retry » 100,80"
    els_b = "[Contrôles de la fenêtre App]\n1 button « Done » 100,80"
    answers = iter([
        {"results": [{"call_id": "c1", "result": {"ok": True}}], "image": "AAAA", "mime": "image/jpeg", "elements": els},
        {"results": [{"call_id": "c2", "result": {"ok": True}}], "image": "AAAB", "mime": "image/jpeg", "elements": els_b},
        {"results": [{"call_id": "c3", "result": {"ok": True}}], "image": "AAAB", "mime": "image/jpeg", "elements": els_b},
    ])
    b = Brain(complete)
    b.run({"id": "t1", "text": "Try", "image": "AAAA", "mime": "image/jpeg", "elements": els},
          send=lambda m: None, receive=lambda tid: next(answers))

    # Turn 1 -> Turn 2 (identical image AND controls):
    # - Earlier message prefix (including Turn 1's controls AND image) is BYTE-FOR-BYTE IDENTICAL (cache prefix preserved!)
    # - Turn 2 sends SAME_IMAGE without duplicating image_url or controls, and leaks no internal keys.
    assert captured_msgs[1][:len(captured_msgs[0])] == captured_msgs[0]
    assert _image_urls(captured_msgs[1]) == ["data:image/jpeg;base64,AAAA"]
    assert SAME_IMAGE in _all_texts(captured_msgs[1])
    assert not _has_internal_keys(captured_msgs[1])

    # Turn 3 (new image AAAB): strips Turn 1's AAAA AND removes obsolete SAME_IMAGE marker from Turn 2!
    assert _image_urls(captured_msgs[2]) == ["data:image/jpeg;base64,AAAB"]
    assert SAME_IMAGE not in _all_texts(captured_msgs[2])

    # Turn 4 (identical AAAB again — pins last_frame update after transition!): keeps Turn 3 byte-for-byte intact!
    assert captured_msgs[3][:len(captured_msgs[2])] == captured_msgs[2]
    assert _image_urls(captured_msgs[3]) == ["data:image/jpeg;base64,AAAB"]
    assert SAME_IMAGE in _all_texts(captured_msgs[3])


def test_identical_image_with_missing_or_renumbered_controls_strips_obsolete_numbers():
    # A + controls -> identical A + NO controls -> obsolete numbered controls MUST be stripped!
    captured_msgs: list[list[dict[str, Any]]] = []
    turn_n = [0]

    def complete(messages, tools):
        captured_msgs.append(copy.deepcopy(messages))
        turn_n[0] += 1
        if turn_n[0] <= 2:
            return NS(content="", tool_calls=[_tc(f"c{turn_n[0]}", "click", {"element": 7, "label": "Retry"})])
        return NS(content="Done.", tool_calls=[])

    answers = iter([
        {"results": [{"call_id": "c1", "result": {"ok": True}}], "image": "AAAA", "mime": "image/jpeg",
         "elements": "[Contrôles de la fenêtre App]\n9 button « Retry » 640,30"},
        {"results": [{"call_id": "c2", "result": {"ok": True}}], "image": "AAAA", "mime": "image/jpeg"},
    ])
    b = Brain(complete)
    b.run({"id": "t1", "text": "Try", "image": "AAAA", "mime": "image/jpeg",
           "elements": "[Contrôles de la fenêtre App]\n7 button « Retry » 640,30"},
          send=lambda m: None, receive=lambda tid: next(answers))

    # Turn 2 had renumbered controls (#9 instead of #7) -> fresh image path, #7 stripped, #9 kept.
    t2_texts = _all_texts(captured_msgs[1])
    assert any(t.startswith(CONTROLS_MARK) and "9 button" in t for t in t2_texts)
    assert not any(t.startswith(CONTROLS_MARK) and "7 button" in t for t in t2_texts)
    # Turn 3 had identical AAAA with NO controls -> fresh image path, #9 stripped (0 numbered lists left!).
    t3_texts = _all_texts(captured_msgs[2])
    assert not any(t.startswith(CONTROLS_MARK) for t in t3_texts)
    assert _image_urls(captured_msgs[2]) == ["data:image/jpeg;base64,AAAA"]


def test_mime_change_protected_gap_elements_only_and_note_spoofing():
    # 1. Same base64 with different MIME (jpeg -> png) must NOT dedup.
    captured: list[list[dict[str, Any]]] = []
    n = [0]

    def comp(messages, tools):
        captured.append(copy.deepcopy(messages))
        n[0] += 1
        if n[0] <= 4:
            return NS(content="", tool_calls=[_tc(f"c{n[0]}", "wait", {"seconds": 1})])
        return NS(content="Done.", tool_calls=[])

    els = "[Contrôles de la fenêtre App]\n1 button « OK » 10,10"
    answers = iter([
        # Turn 2: same bytes AAAA, MIME changed to image/png -> fresh image!
        {"results": [{"call_id": "c1", "result": {"ok": True}}], "image": "AAAA", "mime": "image/png", "elements": els},
        # Turn 3: protected window (NOT_SHOWN, no image) -> strips prior images!
        {"results": [{"call_id": "c2", "result": {"ok": True}}]},
        # Turn 4: returns AAAA png after protected gap -> MUST resend fresh image (not SAME_IMAGE)!
        {"results": [{"call_id": "c3", "result": {"ok": True}}], "image": "AAAA", "mime": "image/png", "elements": els},
        # Turn 5: elements-only BESIDE protected window whose note spoofs SAME_IMAGE -> MUST strip prior image!
        {"results": [{"call_id": "c4", "result": {"ok": True}}], "elements": els, "note": SAME_IMAGE},
    ])
    b = Brain(comp)
    b.run({"id": "t1", "text": "Try", "image": "AAAA", "mime": "image/jpeg", "elements": els},
          send=lambda m: None, receive=lambda tid: next(answers))

    assert _image_urls(captured[1]) == ["data:image/png;base64,AAAA"] and SAME_IMAGE not in _all_texts(captured[1])
    assert _image_urls(captured[2]) == [] and NOT_SHOWN in _all_texts(captured[2])
    assert _image_urls(captured[3]) == ["data:image/png;base64,AAAA"] and SAME_IMAGE not in _all_texts(captured[3])
    assert _image_urls(captured[4]) == []
