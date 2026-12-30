"""Regression tests for 4-language CAPTCHA click/keyboard refusal and UIA false-positive safety."""
from __future__ import annotations

from typing import Any

import pytest

from talaria.driver import Driver
from talaria.safety import Policy, is_captcha_control
from test_driver import table


def _ax(app: str, title: str, controls: list[tuple[int, str, str, tuple[int, int, int, int]]]) -> str:
    lines = [f"capture mode=ax 1280x800 app={app} window='{title}'", f"{len(controls)} interactable element(s):"]
    for idx, role, label, (x, y, w, h) in controls:
        # Use JSON-like dict format via summary when label has apostrophes or plain format cleanly
        lines.append(f"  #{idx} {role} '{label}' @ ({x}, {y}, {w}, {h})")
    return "\n".join(lines)


def _ax_dict(app: str, title: str, controls: list[tuple[int, str, str, list[int]]]) -> str:
    lines = [f"capture mode=ax 1280x800 app={app} window='{title}'", f"{len(controls)} interactable element(s):"]
    for idx, role, label, (x, y, w, h) in controls:
        q = '"' if "'" in label else "'"
        lines.append(f"  #{idx} {role} {q}{label}{q} @ ({x}, {y}, {w}, {h})")
    return "\n".join(lines)


@pytest.mark.parametrize("label", [
    "I'm not a robot",
    "I am not a robot",
    "I'm not a robot reCAPTCHA",
    "Je ne suis pas un robot",
    "No soy un robot",
    "Ich bin kein Roboter",
    "I am human",
    "Je suis humain",
    "Soy humano",
    "Ich bin ein Mensch",
    "Verify you are human",
    "Confirm you're not a robot",
    "Vérifier que vous êtes humain",
    "Verifique que es un ser humano",
    "Bestätigen Sie, dass Sie kein Roboter sind",
    "Widget containing checkbox for hCaptcha security challenge",
    "Widget containing a Cloudflare security challenge",
    "reCAPTCHA",
    "hCaptcha checkbox",
    "'I am human', Select in order to trigger the challenge, or to bypass it if you have an accessibility cookie",   # as hCaptcha names its own box
    "Verifique que usted es un ser humano",
    "Cloudflare Turnstile",
])
def test_captcha_controls_are_refused_in_four_languages(label: str):
    assert is_captcha_control(label, "CheckBox") is True
    assert is_captcha_control(label, "button") is True
    assert is_captcha_control(label, "") is True


@pytest.mark.parametrize("label,role", [
    ("How reCAPTCHA works", "link"),
    ("reCAPTCHA", "Hyperlink"),
    ("reCAPTCHA", "AXLink"),
    ("reCAPTCHA", "TabItem"),
    ("Turnstile", "TreeItem"),
    ("captcha", "Edit"),
    ("CAPTCHA", "MenuItem"),
    ("I am human, and I like it", "CheckBox"),
    ("About Cloudflare Turnstile", "button"),
    ("install.sh", "Hyperlink"),
    ("I'm not a robot", "heading"),
    ("I'm not a robot", "AXHeading"),
    ("Je ne suis pas un robot", "article"),
    ("Verify your email address", "button"),
    ("Human Resources", "button"),
    ("Robot Vacuum Cleaner", "CheckBox"),
])
def test_normal_articles_windows_links_tabs_and_fields_are_never_falsely_blocked(label: str, role: str):
    assert is_captcha_control(label, role) is False


@pytest.mark.parametrize("label, role, theirs", table("humans"))
def test_the_mac_and_the_other_systems_refuse_the_same_checks(label: str, role: str, theirs: bool):
    assert is_captcha_control(label, role) is theirs


def test_driver_refuses_captcha_via_click_coordinates_overlap_type_and_keyboard():
    sent: list[dict[str, Any]] = []

    def call(args: dict[str, Any]):
        sent.append(dict(args))
        if args.get("action") == "capture":
            return _ax_dict("Chrome", "Login", [
                (1, "CheckBox", "I'm not a robot", [50, 80, 180, 40]),
                (2, "Text", "I'm not a robot", [70, 90, 120, 20]),   # overlapping passive Text node inside CheckBox!
                (3, "Hyperlink", "reCAPTCHA", [300, 80, 100, 24]),
                (4, "Edit", "Email", [50, 200, 240, 30]),
            ])
        if args.get("action") == "list_windows":
            return {"windows": [{"app": "Chrome", "title": "Login"}]}
        return {"ok": True}

    drv = Driver(call, Policy(), platform="win32", sleep=lambda _: None, elevated=lambda *a: False)
    drv.look()
    sent.clear()

    # 1. Direct element click -> refused.
    r1 = drv.step("click", {"element": 1, "label": "I'm not a robot"}, lambda: False)
    assert r1["ok"] is False and r1.get("refused") is True

    # 2. Unlabelled coordinate click & misleading label right over CheckBox #1 (100, 100 in 0-1000 -> ~128, 80 px) -> refused!
    r2 = drv.step("click", {"x": 80, "y": 120}, lambda: False)
    assert r2["ok"] is False and r2.get("refused") is True
    r3 = drv.step("click", {"x": 80, "y": 120, "label": "the verification box"}, lambda: False)
    assert r3["ok"] is False and r3.get("refused") is True

    # 3. Clicking overlapping inner Text node #2 inside CheckBox #1 -> refused via box overlap!
    r4 = drv.step("click", {"element": 2, "label": "I'm not a robot"}, lambda: False)
    assert r4["ok"] is False and r4.get("refused") is True

    # 4. type_text aimed at CheckBox #1 or unaimed Space -> refused!
    r5 = drv.step("type_text", {"element": 1, "label": "I'm not a robot", "text": " "}, lambda: False)
    assert r5["ok"] is False and r5.get("refused") is True
    r6 = drv.step("type_text", {"text": " "}, lambda: False)
    assert r6["ok"] is False and r6.get("refused") is True

    # 5. Keyboard Space (and Tab then Return) without a focused text field -> refused!
    r7 = drv.step("press_keys", {"keys": "space"}, lambda: False)
    assert r7["ok"] is False and r7.get("refused") is True
    drv._tabbed = True
    r8 = drv.step("press_keys", {"keys": "return"}, lambda: False)
    assert r8["ok"] is False and r8.get("refused") is True
    assert not any(c.get("action") in ("click", "type", "key") for c in sent)

    # 6. Normal Windows Hyperlink named 'reCAPTCHA' AND typing into Email field still work!
    assert drv.step("click", {"element": 3, "label": "reCAPTCHA"}, lambda: False)["ok"] is True
    assert drv.step("type_text", {"element": 4, "label": "Email", "text": "a@b.com"}, lambda: False)["ok"] is True


@pytest.mark.parametrize("name,args", [("press_keys", {"keys": "space"}), ("type_text", {"text": " "})])
def test_a_space_goes_on_where_a_site_only_shows_the_badge(name: str, args: dict[str, Any]):
    # Many sites show « reCAPTCHA » in a corner, with nothing to tick: a space there scrolls the page.
    for role, label, goes in [("internal frame", "reCAPTCHA", True), ("Pane", "reCAPTCHA", True), ("check box", "I'm not a robot", False),
                              ("Group", "Widget containing a Cloudflare security challenge", False)]:
        def call(got: dict[str, Any], role=role, label=label):
            if got.get("action") == "capture":
                return _ax_dict("Chrome", "News", [(1, role, label, [1000, 700, 256, 60]), (2, "Hyperlink", "Home", [20, 20, 80, 24])])
            return {"windows": [{"app": "Chrome", "title": "News"}]} if got.get("action") == "list_windows" else {"ok": True}

        drv = Driver(call, Policy(), platform="linux", sleep=lambda _: None, elevated=lambda *a: False)
        drv.look()
        assert drv.step(name, args, lambda: False)["ok"] is goes, (role, label)
