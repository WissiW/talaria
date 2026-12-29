"""Tests for 100% open-source local voice (`talaria.local_voice`), `commands` wiring, and `brain.serve()`."""

from __future__ import annotations

import base64
import importlib.util
import json
import os
import queue
import struct
import threading
import time
import unicodedata
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from talaria import brain, commands, local_voice


@pytest.fixture(autouse=True)
def _isolate_stt_temp_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    root = tmp_path / "talaria-stt-test"
    root.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(local_voice, "_stt_temp_root", lambda: root)


def _make_wav(
    duration_ms: int = 500,
    sample_rate: int = 16000,
    *,
    audio_fmt: int = 1,
    channels: int = 1,
    bits: int = 16,
    byte_rate: int | None = None,
) -> bytes:
    samples = int(sample_rate * duration_ms / 1000)
    data = b"\x00\x01" * samples
    br = (sample_rate * channels * (bits // 8)) if byte_rate is None else byte_rate
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF", 36 + len(data), b"WAVE",
        b"fmt ", 16, audio_fmt, channels, sample_rate, br, max(1, channels * (bits // 8)), bits,
        b"data", len(data),
    )
    return header + data


def test_wav_validation_boundaries_german_fillers_stale_sweep_and_auto_engine(tmp_path: Path):
    # Full validate_wav boundary matrix (channel, sample rate, bit depth, exact 250 ms & max-size boundaries)
    assert local_voice.validate_wav(b"") == (False, "empty_audio")
    assert local_voice.validate_wav(b"X" * (local_voice.MAX_AUDIO_BYTES + 1)) == (False, "audio_too_large")
    assert local_voice.validate_wav(b"NOT_A_WAV" * 10) == (False, "invalid_wav")
    assert local_voice.validate_wav(_make_wav(500)[:-10]) == (False, "invalid_wav_header")
    assert local_voice.validate_wav(_make_wav(500, audio_fmt=3)) == (False, "invalid_wav_format")
    assert local_voice.validate_wav(_make_wav(500, channels=0, byte_rate=0)) == (False, "invalid_wav_format")
    assert local_voice.validate_wav(_make_wav(500, sample_rate=4000)) == (False, "invalid_wav_format")
    assert local_voice.validate_wav(_make_wav(500, bits=12, byte_rate=24000)) == (False, "invalid_wav_format")
    assert local_voice.validate_wav(_make_wav(500, byte_rate=9999)) == (False, "invalid_wav_format")
    assert local_voice.validate_wav(_make_wav(249)) == (False, "audio_too_short")
    assert local_voice.validate_wav(_make_wav(250)) == (True, "")

    # Filler stripping preserves German "um", strips English "um" only in English
    assert local_voice.strip_fillers("euh, ouvre Notes", "fr") == "ouvre Notes"
    assert local_voice.strip_fillers("um, open Notes", "en") == "open Notes"
    assert local_voice.strip_fillers("Stell den Wecker um 8 Uhr", "de") == "Stell den Wecker um 8 Uhr"
    assert local_voice.strip_fillers("Schalte das Licht um", "de") == "Schalte das Licht um"
    assert local_voice.strip_fillers("Stell den Wecker um 8 Uhr", "auto") == "Stell den Wecker um 8 Uhr"
    assert local_voice.is_hallucination("Thank you for watching.") is True
    assert local_voice.is_hallucination("ouvre Notes") is False
    assert local_voice._clamp_threads(float("inf")) == local_voice.DEFAULT_THREADS

    # PID-tagged stale temp sweep deletes ONLY dead-PID dirs and preserves live-PID & unrelated dirs
    sweep_root = tmp_path / "stt-root"
    sweep_root.mkdir()
    live_dir = sweep_root / f"p{os.getpid()}-live"
    dead_dir = sweep_root / "p99999999-dead"
    other_dir = sweep_root / "unrelated-dir"
    for d in (live_dir, dead_dir, other_dir):
        d.mkdir()
        (d / "input.wav").write_bytes(b"x")
    local_voice.sweep_stale_temp(sweep_root)
    assert live_dir.exists() and other_dir.exists() and not dead_dir.exists()

    # Auto selection: Parakeet preferred when default model exists, but custom Whisper path STILL selects whisper!
    p_bin = tmp_path / "parakeet-cli"
    p_bin.write_bytes(b"bin")
    (tmp_path / "ggml-parakeet-tdt-0.6b-v3.bin").write_bytes(b"model")
    whisper_custom = tmp_path / "my-whisper-large.bin"
    whisper_custom.write_bytes(b"w")
    assert local_voice.pick_stt_engine("auto", find_binary=lambda _n: None, models_dir=lambda: tmp_path) == "whisper"
    assert local_voice.pick_stt_engine("auto", find_binary=lambda n: p_bin if n == "parakeet-cli" else None, models_dir=lambda: tmp_path) == "parakeet"
    assert local_voice.pick_stt_engine("auto", model_path=str(whisper_custom), find_binary=lambda n: p_bin if n == "parakeet-cli" else None, models_dir=lambda: tmp_path) == "whisper"
    assert local_voice.pick_stt_engine("whisper", find_binary=lambda n: p_bin if n == "parakeet-cli" else None, models_dir=lambda: tmp_path) == "whisper"


def test_transcribe_wav_b64_offline_vad_cancellation_and_fallback_selection(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    # Exact base64 validation errors (empty, oversize, strict invalid char inside valid base64)
    assert local_voice.transcribe_wav(b"bad")["ok"] is False
    assert local_voice.transcribe_wav(_make_wav(100)) == {"ok": True, "text": "", "dropped": "audio_too_short"}
    assert local_voice.transcribe_b64("", lambda _k, d=None: d) == {"ok": False, "error": "invalid_audio_payload"}
    assert local_voice.transcribe_b64("A" * ((local_voice.MAX_AUDIO_BYTES * 4 // 3) + 100), lambda _k, d=None: d) == {"ok": False, "error": "invalid_audio_payload"}
    wav = _make_wav(400)
    corrupt_b64 = base64.b64encode(wav).decode("ascii")[:10] + "!" + base64.b64encode(wav).decode("ascii")[10:]
    assert local_voice.transcribe_b64(corrupt_b64, lambda _k, d=None: d) == {"ok": False, "error": "invalid_base64"}

    # Pre-cancelled transcription stops BEFORE creating any WAV or spawning any process
    assert local_voice.transcribe_wav(wav, cancelled=lambda: True) == {"ok": False, "error": "cancelled"}

    w_bin = tmp_path / "whisper-cli"
    w_bin.write_bytes(b"bin")
    (tmp_path / "ggml-base.bin").write_bytes(b"m")
    custom_model = tmp_path / "custom-whisper.bin"
    custom_model.write_bytes(b"m2")
    downloads = []
    seen_argv = []

    def _fake_run(argv, **_kw):
        seen_argv.append(argv)
        of_idx = argv.index("-of")
        Path(argv[of_idx + 1] + ".txt").write_text("euh ouvre Notes", encoding="utf-8")
        return NS(returncode=0, stdout="", stderr="")

    # Missing optional VAD MUST NOT invoke ensure_models when ggml-base.bin is already present!
    res = local_voice.transcribe_b64(
        base64.b64encode(wav).decode("ascii"),
        lambda k, d=None: {"local_stt": "auto", "local_language": "fr"}.get(k, d),
        runner=_fake_run,
        ensure_models=lambda sz: downloads.append(sz),
        find_binary=lambda n: w_bin if n == "whisper-cli" else None,
        models_dir=lambda: tmp_path,
    )
    assert res["ok"] is True and res["text"] == "ouvre Notes" and downloads == []
    assert "-l" in seen_argv[-1] and seen_argv[-1][seen_argv[-1].index("-l") + 1] == "fr"

    # Custom model path forwarded via transcribe_b64
    res_c = local_voice.transcribe_b64(
        base64.b64encode(wav).decode("ascii"),
        lambda k, d=None: {"local_stt": "whisper", "local_stt_model": str(custom_model), "local_language": "de"}.get(k, d),
        runner=_fake_run,
        find_binary=lambda n: w_bin if n == "whisper-cli" else None,
        models_dir=lambda: tmp_path,
    )
    assert res_c["ok"] is True and seen_argv[-1][seen_argv[-1].index("-m") + 1] == str(custom_model)

    # Local-only fallback: explicit _FASTER_WHISPER_READY=False stays isolated even if host has faster_whisper
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: object() if name == "faster_whisper" else None)
    called = []

    class _FallbackNoFW:
        _FASTER_WHISPER_READY = False

        def transcribe_audio(self, _p):
            raise AssertionError("cloud transcribe_audio must never be called")

        def _transcribe_local(self, _p, _m, language=None):
            raise AssertionError("must not call _transcribe_local when faster-whisper is not installed")

        def transcribe_audio_local_fallback(self, _p):
            called.append("public-local")
            return {"success": True, "transcript": "descends"}

    res_fb = local_voice.transcribe_wav(wav, engine="whisper", language="fr", find_binary=lambda _n: None, transcriber_mod=_FallbackNoFW())
    assert res_fb["ok"] is True and res_fb["text"] == "descends" and called == ["public-local"]

    # When faster-whisper IS ready, passes language to _transcribe_local
    fw_langs = []

    class _FallbackWithFW:
        _FASTER_WHISPER_READY = True

        def _transcribe_local(self, _p, _m, language=None):
            fw_langs.append(language)
            return {"success": True, "transcript": "remonte"}

    res_fw = local_voice.transcribe_wav(wav, engine="whisper", language="fr", find_binary=lambda _n: None, transcriber_mod=_FallbackWithFW())
    assert res_fw["ok"] is True and res_fw["text"] == "remonte" and fw_langs == ["fr"]

    # TTS off / auto without piper returns silent ok
    assert local_voice.synthesize("Bonjour", lambda k, d=None: "off") == {"ok": True, "audio": "", "mime": ""}
    assert local_voice.synthesize("Bonjour", lambda k, d=None: "auto", tts_mod=object()) == {"ok": True, "audio": "", "mime": ""}


def test_commands_local_engine_heard_validation_bool_parsing_and_token_refusal():
    saved: dict = {"local_hands_free": "false"}
    setting = lambda k, d=None: saved.get(k, d)
    res = commands.choose(setting, lambda k, v: saved.__setitem__(k, v), voice="local")
    assert res["ok"] is True and saved["live_engine"] == "local"
    assert res["local_hands_free"] is False
    assert commands.engine(setting) == "local"

    assert commands.choose(setting, lambda k, v: saved.__setitem__(k, v), heard="cedar")["ok"] is False
    assert commands.choose(setting, lambda k, v: saved.__setitem__(k, v), heard="piper")["ok"] is True
    assert saved["local_tts"] == "piper"

    tok = commands.token_payload(setting)
    assert tok["ok"] is False and tok["engine"] == "local"


def test_brain_serve_deterministic_supersede_tts_off_skip_and_clean_quit(monkeypatch):
    gate = threading.Event()
    started_r1 = threading.Event()
    r3_read = threading.Event()
    transcribed_langs: list[str] = []
    synth_calls: list[str] = []

    def _fake_transcribe(_a, _s, language="", cancelled=None):
        if not started_r1.is_set():
            started_r1.set()
            gate.wait(timeout=5)
        transcribed_langs.append(language)
        return {"ok": True, "text": f"hello ({language})", "engine": "whisper"}

    def _fake_synth(text, _s):
        synth_calls.append(text)
        return {"ok": True, "audio": base64.b64encode(b"wav").decode("ascii"), "mime": "audio/wav"}

    monkeypatch.setattr(local_voice, "sweep_stale_temp", lambda *_a, **_k: None)
    monkeypatch.setattr(local_voice, "transcribe_b64", _fake_transcribe)
    monkeypatch.setattr(local_voice, "synthesize", _fake_synth)

    lines: queue.Queue = queue.Queue()
    out: queue.Queue = queue.Queue()

    def _stdin_iter():
        while True:
            item = lines.get()
            if item is None:
                return
            yield item
            if '"r3"' in item:
                # Signal ONLY after reader returns to fetch the next line (so latest_stt == 'r3' is deterministic!)
                r3_read.set()

    class _Out:
        write = staticmethod(lambda text: out.put(json.loads(text)))
        flush = staticmethod(lambda: None)

    tts_mode = ["off"]
    th = threading.Thread(
        target=brain.serve,
        args=(lambda k, d=None: {"live_engine": "local", "local_tts": tts_mode[0]}.get(k, d),),
        daemon=True,
        kwargs=dict(stdin=_stdin_iter(), stdout=_Out(), complete=lambda *a: NS(content="", tool_calls=[])),
    )
    th.start()

    def _wait(kind: str) -> dict:
        while True:
            m = out.get(timeout=5)
            if m["type"] == kind:
                return m

    try:
        ready = _wait("ready")
        assert ready["engine"] == "local"
        # Speak when local_tts=='off' spawns zero synthesis work
        lines.put(json.dumps({"type": "speak", "ref": "s0", "text": "Silent"}))
        lines.put(json.dumps({"type": "transcribe", "ref": "r1", "audio": "AA==", "lang": "fr"}))
        assert started_r1.wait(timeout=5)
        lines.put(json.dumps({"type": "transcribe", "ref": "r2", "audio": "AA==", "lang": "es"}))
        lines.put(json.dumps({"type": "transcribe", "ref": "r3", "audio": "AA==", "lang": "de"}))
        assert r3_read.wait(timeout=5)
        gate.set()

        tr1 = _wait("transcribed")
        tr3 = _wait("transcribed")
        assert tr1["ref"] == "r1" and tr3["ref"] == "r3"
        assert "es" not in transcribed_langs and synth_calls == []

        # Enable local_tts -> speak runs and returns WAV
        tts_mode[0] = "piper"
        lines.put(json.dumps({"type": "speak", "ref": "s1", "text": "Fait."}))
        sp = _wait("spoken")
        assert sp["ref"] == "s1" and sp["ok"] is True and synth_calls == ["Fait."]
    finally:
        gate.set()
        lines.put(None)
        th.join(5)
        assert not th.is_alive()


def test_hallucination_filter_multilingual_and_preserves_short_commands():
    # EN / FR / ES / DE silence & subtitle-outro phantoms (curly apostrophes, NFD accents, multi-clause outros, non-speech tags)
    phantoms = [
        "Thank you for watching.",
        "Thanks for listening!",
        "Please subscribe.",
        "Thank you for watching! Please subscribe.",
        "Thank you for watching, please subscribe!",
        "Subtitles by the Amara.org community",
        "Merci d\u2019avoir regard\u00e9.",
        unicodedata.normalize("NFD", "Merci d'avoir regard\u00e9."),
        "Merci d'avoir regard\u00e9 cette vid\u00e9o ! Abonnez-vous \u00e0 la cha\u00eene.",
        "N\u2019oubliez pas de vous abonner.",
        "Sous-titres r\u00e9alis\u00e9s par la communaut\u00e9 d'Amara.org.",
        "Sous-titrage France T\u00e9l\u00e9visions",
        "Gracias por ver el v\u00eddeo.",
        "\u00a1Suscr\u00edbete al canal!",
        "Muchas gracias por ver. No olvides suscribirte.",
        "Subt\u00edtulos realizados por la comunidad de Amara.org",
        "Vielen Dank f\u00fcrs Zuschauen!",
        "Danke f\u00fcr\u2019s Zuh\u00f6ren.",
        "Vielen Dank f\u00fcrs Zuschauen, bis zum n\u00e4chsten Video!",
        "Untertitel im Auftrag des ZDF",
        "Untertitel der Amara.org-Community",
        "[BLANK_AUDIO]",
        "[BLANK_AUDIO] [MUSIC]",
        "(Musique)",
        "* Musik *",
        "*Musique*",
        "[Silencio]",
        "(Stille)",
        "\u266a (Musik) Merci d\u2019avoir regard\u00e9. \u266a",
        "...",
    ]
    for phrase in phantoms:
        assert local_voice.is_hallucination(phrase) is True, f"expected hallucination: {phrase!r}"

    # Real short commands, standalone politeness, bare words, and mixed speech must NEVER be dropped
    keep = [
        "stop", "yes", "no", "oui", "non", "s\u00ed", "ja", "nein", "ok", "continue",
        "scroll down", "ouvre Notes", "Musik", "Musique",
        "merci", "thanks", "thank you", "gracias", "danke",
        "Stop, merci.",
        "Merci, ouvre Notes",
        "Thanks, close that",
        "Gracias, baja un poco",
        "Danke, mach zu",
        "Thank you for watching. Open Notes.",
        "[BLANK_AUDIO] open Notes",
        "please subscribe to my newsletter",
        "thank you for watching my screen",
    ]
    for phrase in keep:
        assert local_voice.is_hallucination(phrase) is False, f"must keep real speech: {phrase!r}"

    # Linear-time outer punctuation stripping (guards against quadratic regex backtracking)
    t0 = time.monotonic()
    assert local_voice.is_hallucination("a" + "." * 8000 + "a") is False
    assert (time.monotonic() - t0) < 0.25


def test_whisper_initial_prompt_safety_echo_and_unsupported_fallback(tmp_path: Path):
    wav = _make_wav(400)
    w_bin = tmp_path / "whisper-cli"
    w_bin.write_bytes(b"bin")
    (tmp_path / "ggml-base.bin").write_bytes(b"m")
    p_bin = tmp_path / "parakeet-cli"
    p_bin.write_bytes(b"bin")
    (tmp_path / "ggml-parakeet-tdt-0.6b-v3.bin").write_bytes(b"pm")

    seen: list[list[str]] = []

    def _run_ok(text: str):
        def _runner(argv, **_kw):
            seen.append(list(argv))
            Path(argv[argv.index("-of") + 1] + ".txt").write_text(text, encoding="utf-8")
            return NS(returncode=0, stdout="", stderr="")
        return _runner

    # Without Silero VAD model present, built-in default --prompt is omitted so silence/noise is never hallucinated
    res_no_vad = local_voice.transcribe_wav(
        wav, engine="whisper", language="en",
        runner=_run_ok("scroll down"),
        find_binary=lambda n: w_bin if n == "whisper-cli" else None,
        models_dir=lambda: tmp_path,
    )
    assert res_no_vad["ok"] is True and "--prompt" not in seen[-1]

    # Once Silero VAD model is present, supported languages pass ASCII-safe desktop prompts without confirmation words
    (tmp_path / "ggml-silero-v6.2.0.bin").write_bytes(b"vad")
    confirm_words = {"yes", "oui", "si", "s\u00ed", "ja"}
    for lang in ("en", "fr", "es", "de"):
        seen.clear()
        res = local_voice.transcribe_wav(
            wav, engine="whisper", language=lang,
            runner=_run_ok("scroll down"),
            find_binary=lambda n: w_bin if n == "whisper-cli" else None,
            models_dir=lambda: tmp_path,
        )
        assert res["ok"] is True and res["text"] == "scroll down"
        argv = seen[-1]
        assert "--prompt" in argv
        prompt_val = argv[argv.index("--prompt") + 1]
        assert prompt_val and prompt_val.isascii() and len(prompt_val) <= 200
        words = {w.strip(".,!?;:").lower() for w in prompt_val.split()}
        assert words.isdisjoint(confirm_words)
        # Existing whisper-cli flags stay intact
        for flag in ("-m", "-f", "-l", "-t", "-bs", "-bo", "-ng", "-nt", "-otxt", "-of", "--vad"):
            assert flag in argv

    for lang in ("auto", "it"):
        seen.clear()
        res = local_voice.transcribe_wav(
            wav, engine="whisper", language=lang,
            runner=_run_ok("scroll down"),
            find_binary=lambda n: w_bin if n == "whisper-cli" else None,
            models_dir=lambda: tmp_path,
        )
        assert res["ok"] is True and "--prompt" not in seen[-1]

    # Parakeet never receives --prompt
    seen.clear()
    res_p = local_voice.transcribe_wav(
        wav, engine="parakeet", language="en",
        runner=_run_ok("scroll down"),
        find_binary=lambda n: p_bin if n == "parakeet-cli" else None,
        models_dir=lambda: tmp_path,
    )
    assert res_p["ok"] is True and "--prompt" not in seen[-1]

    # Explicit opt-out (prompt="") omits --prompt; custom prompt is sanitized (no leading dash, control chars, >200 chars)
    seen.clear()
    res_off = local_voice.transcribe_wav(
        wav, engine="whisper", language="en", prompt="",
        runner=_run_ok("stop"),
        find_binary=lambda n: w_bin if n == "whisper-cli" else None,
        models_dir=lambda: tmp_path,
    )
    assert res_off["ok"] is True and "--prompt" not in seen[-1]

    seen.clear()
    res_custom = local_voice.transcribe_wav(
        wav, engine="whisper", language="en", prompt="--evil\n\t" + ("a" * 300),
        runner=_run_ok("stop"),
        find_binary=lambda n: w_bin if n == "whisper-cli" else None,
        models_dir=lambda: tmp_path,
    )
    assert res_custom["ok"] is True and "--prompt" in seen[-1]
    san = seen[-1][seen[-1].index("--prompt") + 1]
    assert not san.startswith("-") and "\n" not in san and "\t" not in san and len(san) == 200

    # Verbatim, repeated, and partial (>=5 token) prompt echoes are dropped; short prompt substrings stay
    en_prompt = getattr(local_voice, "initial_prompt", lambda _l: "")("en")
    for echo_text in (
        f"{en_prompt} {en_prompt}",
        "Open, close, click, scroll, copy, paste, search.",
        f"{en_prompt} Open, close,",
    ):
        res_echo = local_voice.transcribe_wav(
            wav, engine="whisper", language="en",
            runner=_run_ok(echo_text),
            find_binary=lambda n: w_bin if n == "whisper-cli" else None,
            models_dir=lambda: tmp_path,
        )
        assert res_echo["ok"] is True and res_echo["text"] == "" and res_echo.get("dropped") == "hallucination"

    res_keep_sub = local_voice.transcribe_wav(
        wav, engine="whisper", language="en",
        runner=_run_ok("copy, paste"),
        find_binary=lambda n: w_bin if n == "whisper-cli" else None,
        models_dir=lambda: tmp_path,
    )
    assert res_keep_sub["ok"] is True and res_keep_sub["text"] == "copy, paste"

    res_short_prompt = local_voice.transcribe_wav(
        wav, engine="whisper", language="en", prompt="Hermes",
        runner=_run_ok("Hermes"),
        find_binary=lambda n: w_bin if n == "whisper-cli" else None,
        models_dir=lambda: tmp_path,
    )
    assert res_short_prompt["ok"] is True and res_short_prompt["text"] == "Hermes"

    # Unsupported --prompt binary retries once without --prompt on BOTH rc=1 and rc=0 (real whisper-cli exits 0 + usage)
    usage_tail = "\nusage: whisper-cli [options]\n  --prompt PROMPT  initial prompt\n  --vad  enable VAD\n"
    for err_rc in (1, 0):
        retry_calls: list[list[str]] = []

        def _unsupported_prompt(argv, _rc=err_rc, **_kw):
            retry_calls.append(list(argv))
            if "--prompt" in argv:
                return NS(returncode=_rc, stdout="", stderr="error: unknown argument: --prompt" + usage_tail)
            Path(argv[argv.index("-of") + 1] + ".txt").write_text("open Notes", encoding="utf-8")
            return NS(returncode=0, stdout="", stderr="")

        res_fb = local_voice.transcribe_wav(
            wav, engine="whisper", language="en",
            runner=_unsupported_prompt,
            find_binary=lambda n: w_bin if n == "whisper-cli" else None,
            models_dir=lambda: tmp_path,
        )
        assert res_fb["ok"] is True and res_fb["text"] == "open Notes"
        assert len(retry_calls) == 2 and "--prompt" in retry_calls[0] and "--prompt" not in retry_calls[1]

    # Unrelated errors (including unknown --vad WITH full usage text listing --prompt, rc=1 or rc=0) must NOT retry and must fail closed
    for err_rc, err_msg in (
        (1, "error: failed to load model"),
        (1, "error: unknown argument: --vad" + usage_tail),
        (0, "error: unknown argument: --vad" + usage_tail),
    ):
        err_calls: list[list[str]] = []

        def _fail_other(argv, _rc=err_rc, _msg=err_msg, **_kw):
            err_calls.append(list(argv))
            return NS(returncode=_rc, stdout="", stderr=_msg)

        res_err = local_voice.transcribe_wav(
            wav, engine="whisper", language="en",
            runner=_fail_other,
            find_binary=lambda n: w_bin if n == "whisper-cli" else None,
            models_dir=lambda: tmp_path,
        )
        assert res_err["ok"] is False and len(err_calls) == 1

    # Cancellation checked before retry
    cancel_state = [False]
    cancel_calls: list[list[str]] = []

    def _cancel_before_retry(argv, **_kw):
        cancel_calls.append(list(argv))
        cancel_state[0] = True
        return NS(returncode=0, stdout="", stderr="error: unknown argument: --prompt" + usage_tail)

    res_can = local_voice.transcribe_wav(
        wav, engine="whisper", language="en",
        runner=_cancel_before_retry,
        find_binary=lambda n: w_bin if n == "whisper-cli" else None,
        models_dir=lambda: tmp_path,
        cancelled=lambda: cancel_state[0],
    )
    assert res_can == {"ok": False, "error": "cancelled"} and len(cancel_calls) == 1


def test_brain_serve_cleans_up_local_voice_on_exception(monkeypatch: pytest.MonkeyPatch):
    started = threading.Event()
    cancelled_seen = threading.Event()
    cancel_active_calls: list[int] = []

    def _blocking_transcribe(_a, _s, language="", cancelled=None):
        started.set()
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if cancelled and cancelled():
                cancelled_seen.set()
                return {"ok": False, "error": "cancelled"}
            time.sleep(0.01)
        return {"ok": False, "error": "timeout"}

    monkeypatch.setattr(local_voice, "sweep_stale_temp", lambda *_a, **_k: None)
    monkeypatch.setattr(local_voice, "transcribe_b64", _blocking_transcribe)
    monkeypatch.setattr(local_voice, "cancel_active", lambda: cancel_active_calls.append(1))

    lines: queue.Queue = queue.Queue()

    def _stdin_iter():
        while True:
            item = lines.get()
            if item is None:
                return
            yield item

    class _Out:
        write = staticmethod(lambda _t: None)
        flush = staticmethod(lambda: None)

    def _boom(*_a, **_k):
        raise SystemExit(143)

    lines.put(json.dumps({"type": "transcribe", "ref": "r1", "audio": "AA==", "lang": "en"}))

    def _release():
        assert started.wait(timeout=5)
        lines.put(json.dumps({"type": "task", "id": "t1", "text": "boom"}))
        lines.put(None)

    releaser = threading.Thread(target=_release, daemon=True)
    releaser.start()
    with pytest.raises(SystemExit) as exc_info:
        brain.serve(
            lambda k, d=None: {"live_engine": "local", "local_tts": "off"}.get(k, d),
            stdin=_stdin_iter(),
            stdout=_Out(),
            complete=_boom,
        )
    releaser.join(timeout=5)
    assert exc_info.value.code == 143
    assert len(cancel_active_calls) >= 1
    assert cancelled_seen.is_set()


def test_serve_fresh_isolates_in_flight_and_queued_local_voice(monkeypatch):
    """fresh bumps voice_epoch in reader() order: pre-fresh STT/TTS never runs after fresh or emits stale results."""
    import time
    r1_started = threading.Event()
    r1_release = threading.Event()
    stt_calls: list[tuple[str, bool]] = []
    cancel_calls: list[int] = []

    def _fake_transcribe(audio_b64, _setting, language="", cancelled=None):
        if audio_b64 == "UjE=":
            r1_started.set()
            assert r1_release.wait(timeout=5)
            stt_calls.append(("r1", bool(cancelled and cancelled())))
            return {"ok": False, "error": "cancelled"}
        stt_calls.append((audio_b64, bool(cancelled and cancelled())))
        return {"ok": True, "text": f"text-{audio_b64}"}

    monkeypatch.setattr(local_voice, "transcribe_b64", _fake_transcribe)
    monkeypatch.setattr(local_voice, "sweep_stale_temp", lambda: None)
    monkeypatch.setattr(local_voice, "cancel_active", lambda: (cancel_calls.append(1), r1_release.set()))

    lines: queue.Queue = queue.Queue()
    emitted: list[dict] = []

    def _stdin_iter():
        while True:
            item = lines.get()
            if item is None:
                return
            yield item

    class _Out:
        def write(self, s):
            emitted.append(json.loads(s))
            return len(s)

        def flush(self):
            pass

    th = threading.Thread(
        target=brain.serve,
        args=(lambda k, d=None: {"live_engine": "local", "local_tts": "off"}.get(k, d),),
        kwargs=dict(stdin=_stdin_iter(), stdout=_Out(), complete=lambda *a, **k: {"content": "ok", "tool_calls": []}),
        daemon=True,
    )
    th.start()
    try:
        lines.put(json.dumps({"type": "transcribe", "ref": "r1", "audio": "UjE=", "lang": "en"}))
        assert r1_started.wait(timeout=5)
        lines.put(json.dumps({"type": "transcribe", "ref": "r2", "audio": "UjI=", "lang": "en"}))
        time.sleep(0.05)  # r2 waits on stt_lock
        lines.put(json.dumps({"type": "fresh"}))
        lines.put(json.dumps({"type": "transcribe", "ref": "r3", "audio": "UjM=", "lang": "en"}))
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if any(m.get("type") == "transcribed" and m.get("ref") == "r3" for m in emitted):
                break
            time.sleep(0.02)
        lines.put(json.dumps({"type": "quit"}))
        lines.put(None)
    finally:
        r1_release.set()
        th.join(timeout=5)
        assert not th.is_alive()

    transcribed = [m for m in emitted if m.get("type") == "transcribed"]
    assert len(cancel_calls) >= 1
    assert ("r1", True) in stt_calls
    assert all(tag != "UjI=" for tag, _ in stt_calls), f"queued pre-fresh r2 must never run: {stt_calls}"
    assert [m["ref"] for m in transcribed] == ["r3"], f"stale pre-fresh transcripts leaked: {transcribed}"


def test_whisper_trusted_app_hints_skip_confirmations_and_leave_parakeet_unchanged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from talaria import driver as driver_mod
    from talaria.safety import Policy

    wav = _make_wav(400)
    w_bin = tmp_path / "whisper-cli"
    w_bin.write_bytes(b"bin")
    p_bin = tmp_path / "parakeet-cli"
    p_bin.write_bytes(b"bin")
    (tmp_path / "ggml-base.bin").write_bytes(b"m")
    (tmp_path / "ggml-silero-v6.2.0.bin").write_bytes(b"v")
    (tmp_path / "ggml-parakeet-tdt-0.6b-v3.bin").write_bytes(b"pm")

    def _find(name: str):
        return w_bin if name == "whisper-cli" else p_bin if name == "parakeet-cli" else None

    seen: list[list[str]] = []
    out_text = ["ouvre Obsidian"]

    def _run(argv, **_kw):
        seen.append(list(argv))
        Path(argv[argv.index("-of") + 1] + ".txt").write_text(out_text[0], encoding="utf-8")
        return NS(returncode=0, stdout="", stderr="")

    # 1. Whisper with VAD + trusted app names appends sanitized ASCII app names, strips .exe / folded " exe",
    #    transliterates ß, excludes FR/ES/DE consent words, strips leading dashes, drops >32-char names, caps at 12.
    apps = [
        "Obsidian.exe", "notepad exe", "Hermes", "Yes", "Oui", "Confirme", "Claro", "Bestätige",
        "Stop", "Send", "Café", "Größe", "hermes", "--weird",
        "SuperLongApplicationNameThatExceedsTheThirtyTwoCharLimit",
        "AppOne", "AppTwo", "AppThree", "AppFour", "AppFive", "AppSix",
        "AppSeven", "AppEight", "AppNine", "AppTen", "AppEleven", "AppTwelve",
    ]
    res = local_voice.transcribe_wav(
        wav, engine="whisper", language="fr", app_names=apps,
        runner=_run, find_binary=_find, models_dir=lambda: tmp_path,
    )
    assert res["ok"] is True and res["text"] == "ouvre Obsidian"
    assert "--prompt" in seen[-1]
    prompt_val = seen[-1][seen[-1].index("--prompt") + 1]
    assert prompt_val.isascii() and len(prompt_val) <= local_voice.MAX_PROMPT_CHARS
    assert "Obsidian" in prompt_val and "notepad" in prompt_val and "Hermes" in prompt_val
    assert "Cafe" in prompt_val and "Grosse" in prompt_val and "weird" in prompt_val
    assert ".exe" not in prompt_val and "notepad exe" not in prompt_val
    assert "--weird" not in prompt_val and "SuperLong" not in prompt_val and "AppNine" not in prompt_val
    for forbidden in ("Yes", "Oui", "Confirme", "Claro", "Bestatige", "Stop", "Send"):
        assert f" {forbidden}" not in f" {prompt_val}" and f",{forbidden}" not in prompt_val
    assert prompt_val.lower().count("hermes") == 1

    # Independent MAX_PROMPT_CHARS cap test (fewer than 12 long ~25-char names) + bare str guard
    long_names = [f"LongAppNameNumber{i:02d}XYZ" for i in range(10)]
    capped = local_voice.initial_prompt("en", long_names)
    assert len(capped) <= local_voice.MAX_PROMPT_CHARS and "LongAppNameNumber00XYZ" in capped and "LongAppNameNumber09XYZ" not in capped
    assert local_voice.initial_prompt("en", "Obsidian") == local_voice.initial_prompt("en")

    # 2. Prompt-echo rejection on appended app names (including accented echo of ASCII-folded hints)
    echo_apps = ["Obsidian", "Hermes", "Paramètres", "Bloc-notes", "Visual Studio Code"]
    out_text[0] = "Obsidian, Hermes, Paramètres, Bloc-notes, Visual Studio Code."
    res_echo = local_voice.transcribe_wav(
        wav, engine="whisper", language="fr", app_names=echo_apps,
        runner=_run, find_binary=_find, models_dir=lambda: tmp_path,
    )
    assert res_echo["ok"] is True and res_echo["text"] == "" and res_echo.get("dropped") == "hallucination"
    out_text[0] = "ouvre Obsidian"

    # 3. Confirmation guard: asking=True omits --prompt completely even with explicit prompt + VAD + app_names
    res_ask = local_voice.transcribe_wav(
        wav, engine="whisper", language="fr", prompt="custom prompt", app_names=["Obsidian", "Hermes"], asking=True,
        runner=_run, find_binary=_find, models_dir=lambda: tmp_path,
    )
    assert res_ask["ok"] is True and res_ask["text"] == "ouvre Obsidian"
    assert "--prompt" not in seen[-1]

    # 4. Parakeet guard: parakeet-cli never receives --prompt and never evaluates lazy app_names
    lazy_ran = [0]

    def _fail_if_called():
        lazy_ran[0] += 1
        return ["Obsidian"]

    res_pk = local_voice.transcribe_wav(
        wav, engine="parakeet", language="fr", app_names=_fail_if_called,
        runner=_run, find_binary=_find, models_dir=lambda: tmp_path,
    )
    assert res_pk["ok"] is True and res_pk["text"] == "ouvre Obsidian"
    assert "--prompt" not in seen[-1] and lazy_ran[0] == 0

    # 5. brain.serve() end-to-end with stub Driver: allowed apps flow on asking=False, blocked apps & window titles
    #    excluded, asking=True & malformed asking fail closed, legacy omitted asking disables dynamic hints, and
    #    stale session IDs never receive hints from an earlier session.
    got_calls: list[dict] = []

    def _spy(audio_b64, _setting, language="", cancelled=None, **kw):
        app_src = kw.get("app_names")
        resolved = app_src() if callable(app_src) else app_src
        got_calls.append({"lang": language, "asking": kw.get("asking"), "resolved": resolved})
        return {"ok": True, "text": "oui"}

    monkeypatch.setattr(local_voice, "transcribe_b64", _spy)
    monkeypatch.setattr(local_voice, "sweep_stale_temp", lambda: None)
    monkeypatch.setattr(local_voice, "cancel_active", lambda: None)
    monkeypatch.setitem(driver_mod._APP_CACHE, "win32", {
        "obsidian": "obsidian.exe",
        "chrome": "chrome.exe",
        "1password": "1password.exe",
    })
    stub_driver = NS(
        platform="win32",
        screen=NS(app="Obsidian", title="Private Note"),
        _windows=[("Chrome", "Secret Bank Balance 9999"), ("1Password", "Vault")],
        policy=Policy(blocked_apps=("1password",)),
        call=lambda *a, **k: {},
    )
    lines: queue.Queue = queue.Queue()
    emitted: list[dict] = []

    def _stdin():
        while True:
            item = lines.get()
            if item is None:
                return
            yield item

    class _Out:
        def write(self, s):
            emitted.append(json.loads(s))
            return len(s)
        def flush(self):
            pass

    def _wait_ref(ref: str):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not any(m.get("type") == "transcribed" and m.get("ref") == ref for m in emitted):
            time.sleep(0.02)

    th = threading.Thread(
        target=brain.serve,
        args=(lambda k, d=None: {"live_engine": "local", "local_tts": "off"}.get(k, d),),
        kwargs=dict(stdin=_stdin(), stdout=_Out(), complete=lambda *a, **k: {"content": "ok", "tool_calls": []}, driver=stub_driver),
        daemon=True,
    )
    th.start()
    try:
        # 5a. Ordinary take with explicit asking=False -> allowed apps only, blocked app & secret title excluded
        lines.put(json.dumps({"type": "transcribe", "ref": "ord1", "audio": "UjE=", "lang": "fr", "asking": False}))
        _wait_ref("ord1")
        # 5b. Confirmation take (asking=True) -> suppressed even with populated driver
        lines.put(json.dumps({"type": "transcribe", "ref": "ask1", "audio": "UjE=", "lang": "fr", "asking": True}))
        _wait_ref("ask1")
        # 5c. Legacy companion (omitted asking) -> no dynamic hints
        lines.put(json.dumps({"type": "transcribe", "ref": "leg1", "audio": "UjE=", "lang": "fr"}))
        _wait_ref("leg1")
        # 5d. Malformed asking="maybe" -> fails closed to asking=True
        lines.put(json.dumps({"type": "transcribe", "ref": "bad1", "audio": "UjE=", "lang": "fr", "asking": "maybe"}))
        _wait_ref("bad1")
        # 5e. New session before any look in that session -> no stale hints from earlier session
        lines.put(json.dumps({"type": "transcribe", "ref": "ses2", "audio": "UjE=", "lang": "fr", "asking": False, "session": "s2"}))
        _wait_ref("ses2")
        lines.put(json.dumps({"type": "quit"}))
        lines.put(None)
    finally:
        th.join(timeout=5)
    by_idx = got_calls
    assert len(by_idx) == 5
    assert by_idx[0]["asking"] is None and by_idx[0]["resolved"] == ["obsidian", "chrome"]
    assert by_idx[1]["asking"] is True and by_idx[1]["resolved"] is None
    assert by_idx[2]["asking"] is None and by_idx[2]["resolved"] is None
    assert by_idx[3]["asking"] is True and by_idx[3]["resolved"] is None
    assert by_idx[4]["asking"] is None and by_idx[4]["resolved"] is None


def test_whisper_cli_uses_beam_5_and_padded_vad(tmp_path):
    model = tmp_path / "ggml-base.bin"
    vad = tmp_path / "ggml-silero-v6.2.0.bin"
    model.write_bytes(b"m")
    vad.write_bytes(b"v")
    seen_cmd: list[str] = []

    def fake_runner(cmd, **kw):
        seen_cmd.extend(cmd)
        out_idx = cmd.index("-of") + 1
        Path(cmd[out_idx] + ".txt").write_text("Open Calculator", encoding="utf-8")
        return NS(returncode=0, stdout="", stderr="")

    res = local_voice.transcribe_wav(
        _make_wav(600),
        engine="whisper",
        language="en",
        runner=fake_runner,
        find_binary=lambda n: Path("/fake/whisper-cli") if n == "whisper-cli" else None,
        models_dir=lambda: tmp_path,
    )
    assert res["ok"] and res["text"] == "Open Calculator"
    assert seen_cmd[seen_cmd.index("-bs") + 1] == "5"
    assert seen_cmd[seen_cmd.index("-bo") + 1] == "5"
    assert seen_cmd[seen_cmd.index("-vp") + 1] == "250"
    assert seen_cmd[seen_cmd.index("-vt") + 1] == "0.3"


def test_warm_whisper_server_reuses_loopback_process_bypasses_proxy_and_falls_back_on_error(tmp_path, monkeypatch):
    from http.server import BaseHTTPRequestHandler, HTTPServer
    import urllib.request as _urlreq

    model = tmp_path / "ggml-base.bin"
    model2 = tmp_path / "ggml-small.bin"
    vad = tmp_path / "ggml-silero-v6.2.0.bin"
    model.write_bytes(b"m")
    model2.write_bytes(b"m2")
    vad.write_bytes(b"v")

    received: list[tuple[str, bytes]] = []
    mode = ["ok"]
    hang_entered = threading.Event()
    hang_release = threading.Event()

    class _Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            received.append((self.path, self.rfile.read(n)))
            if mode[0] == "500":
                self.send_response(500)
                self.end_headers()
                return
            if mode[0] == "hang":
                hang_entered.set()
                hang_release.wait(5.0)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"text":"late"}')
                return
            txt = "Thank you for watching." if mode[0] == "hallucination" else "Open Calculator"
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"text": txt}).encode("utf-8"))

    httpd = HTTPServer(("127.0.0.1", 0), _Handler)
    port = httpd.server_address[1]
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()

    procs: list[Any] = []

    class _FakeProc:
        def __init__(self, argv):
            self.argv = argv
            self.killed = False
            self.waited = False

        def poll(self):
            return 0 if self.killed else None

        def kill(self):
            self.killed = True
            hang_release.set()

        def wait(self, timeout=None):
            self.waited = True
            return 0

    def fake_popen(argv, **kw):
        p = _FakeProc(list(argv))
        procs.append(p)
        return p

    # Verify _LOCAL_OPENER explicitly disables HTTP proxy interception (ProxyHandler({}) registers no http_open hook).
    assert not any(isinstance(h, _urlreq.ProxyHandler) for h in local_voice._LOCAL_OPENER.handle_open.get("http", []))

    monkeypatch.setattr(local_voice, "_pick_loopback_port", lambda: port)
    monkeypatch.setattr(local_voice.subprocess, "Popen", fake_popen)
    local_voice.stop_server()

    def _find(name: str):
        if name == "whisper-server":
            return Path("/fake/whisper-server")
        if name == "whisper-cli":
            return Path("/fake/whisper-cli")
        return None

    wav = _make_wav(600)
    try:
        # 1. warm() no-ops when live_engine != local, starts once with full flags + per-run secret prefix when local.
        assert local_voice.warm(lambda k, d=None: d, find_binary=_find, models_dir=lambda: tmp_path) is False
        assert len(procs) == 0
        assert local_voice.warm(lambda k, d=None: {"live_engine": "local"}.get(k, d), find_binary=_find, models_dir=lambda: tmp_path) is True
        assert len(procs) == 1
        argv0 = procs[0].argv
        prefix0 = argv0[argv0.index("--request-path") + 1]
        assert prefix0.startswith("/") and len(prefix0) == 33
        assert argv0[argv0.index("--host") + 1] == "127.0.0.1"
        assert argv0[argv0.index("-bs") + 1] == "5" and argv0[argv0.index("-bo") + 1] == "5"
        assert "--vad" in argv0 and argv0[argv0.index("-vsd") + 1] == "500"
        assert argv0[argv0.index("-vp") + 1] == "250" and argv0[argv0.index("-vt") + 1] == "0.3"

        # 2. Transcribe reuses warm server (0 spawns), hits secret /<prefix>/inference, sends WAV + language + hint.
        r1 = local_voice.transcribe_wav(
            wav, engine="whisper", language="en", app_names=["Calculator"], asking=False,
            find_binary=_find, models_dir=lambda: tmp_path,
        )
        assert r1["ok"] and r1["text"] == "Open Calculator" and len(procs) == 1
        assert received[0][0] == f"{prefix0}/inference"
        assert wav in received[0][1] and b'name="language"' in received[0][1] and b"Calculator" in received[0][1]
        assert b'name="response_format"' in received[0][1] and b"json" in received[0][1]

        # 3. asking=True explicitly sends empty prompt="" so prior hints never bleed.
        r2 = local_voice.transcribe_wav(
            wav, engine="whisper", language="en", app_names=["Calculator"], asking=True,
            find_binary=_find, models_dir=lambda: tmp_path,
        )
        assert r2["ok"] and len(procs) == 1
        assert (b'name="prompt"' + bytes([13, 10]) * 3) in received[1][1]

        # 4. Hallucination filtering runs on the server path too.
        mode[0] = "hallucination"
        r_hal = local_voice.transcribe_wav(
            wav, engine="whisper", language="en", find_binary=_find, models_dir=lambda: tmp_path,
        )
        assert r_hal["ok"] and r_hal["text"] == "" and r_hal.get("dropped") == "hallucination"
        mode[0] = "ok"

        # 5. Stale idle-timer callback race must NOT kill a freshly rearmed server; config change DOES restart it.
        stale_timer = local_voice._WHISPER_SERVER._idle_timer
        assert stale_timer is not None
        # Re-warm refreshes timer; invoking the superseded callback must be a no-op.
        assert local_voice.warm(lambda k, d=None: {"live_engine": "local"}.get(k, d), find_binary=_find, models_dir=lambda: tmp_path) is True
        assert local_voice._WHISPER_SERVER._idle_timer is not stale_timer
        stale_timer.function()
        assert not procs[0].killed

        # Changing model or threads stops the old server and spawns a new one.
        r_m2 = local_voice.transcribe_wav(
            wav, engine="whisper", model_path=str(model2), language="en", find_binary=_find, models_dir=lambda: tmp_path,
        )
        assert r_m2["ok"] and procs[0].killed and procs[0].waited and len(procs) == 2
        r_t4 = local_voice.transcribe_wav(
            wav, engine="whisper", model_path=str(model2), threads=4, language="en", find_binary=_find, models_dir=lambda: tmp_path,
        )
        assert r_t4["ok"] and procs[1].killed and len(procs) == 3

        # 6. cancel_active() interrupts an in-flight server inference immediately with zero CLI fallback.
        mode[0] = "hang"
        hang_entered.clear()
        hang_release.clear()
        is_cancelled = [False]
        out_cancel: list[dict] = []
        cli_calls: list[list[str]] = []

        def fake_cli(cmd, timeout=30, cancelled=None):
            cli_calls.append(list(cmd))
            out_idx = cmd.index("-of") + 1
            Path(cmd[out_idx] + ".txt").write_text("Fallback CLI", encoding="utf-8")
            return NS(returncode=0, stdout="", stderr="")

        monkeypatch.setattr(local_voice, "_run_cancellable", fake_cli)
        t_inf = threading.Thread(
            target=lambda: out_cancel.append(local_voice.transcribe_wav(
                wav, engine="whisper", model_path=str(model2), threads=4, language="en",
                find_binary=_find, models_dir=lambda: tmp_path, cancelled=lambda: is_cancelled[0],
            )),
            daemon=True,
        )
        t_inf.start()
        assert hang_entered.wait(2.0)
        is_cancelled[0] = True
        local_voice.cancel_active()
        t_inf.join(timeout=2.0)
        assert not t_inf.is_alive()
        assert out_cancel and out_cancel[0] == {"ok": False, "error": "cancelled"}
        assert procs[2].killed and len(cli_calls) == 0

        # 7. On server HTTP 500, stops failed server (kill + wait) and falls back cleanly to whisper-cli.
        mode[0] = "500"
        r3 = local_voice.transcribe_wav(
            wav, engine="whisper", language="en", find_binary=_find, models_dir=lambda: tmp_path,
        )
        assert r3["ok"] and r3["text"] == "Fallback CLI" and len(cli_calls) == 1
        assert procs[-1].killed and procs[-1].waited

        # 8. Port allocation OSError falls back cleanly to whisper-cli instead of escaping.
        monkeypatch.setattr(local_voice, "_pick_loopback_port", lambda: (_ for _ in ()).throw(OSError("bind failed")))
        r4 = local_voice.transcribe_wav(
            wav, engine="whisper", language="en", find_binary=_find, models_dir=lambda: tmp_path,
        )
        assert r4["ok"] and r4["text"] == "Fallback CLI" and len(cli_calls) == 2

        # 9. Cancellation during startup stops the child and leaves no idle timer.
        monkeypatch.setattr(local_voice, "_pick_loopback_port", lambda: port)
        startup_cancel = [False]

        def cancel_on_popen(argv, **kw):
            p = _FakeProc(list(argv))
            procs.append(p)
            startup_cancel[0] = True
            return p

        monkeypatch.setattr(local_voice.subprocess, "Popen", cancel_on_popen)
        r5 = local_voice.transcribe_wav(
            wav, engine="whisper", language="en", find_binary=_find, models_dir=lambda: tmp_path,
            cancelled=lambda: startup_cancel[0],
        )
        assert r5 == {"ok": False, "error": "cancelled"}
        assert procs[-1].killed and procs[-1].waited
        assert local_voice._WHISPER_SERVER._idle_timer is None
    finally:
        hang_release.set()
        local_voice.stop_server()
        httpd.shutdown()
        httpd.server_close()


def test_brain_serve_warm_triggers_local_voice_only_in_local_mode_and_stops_server_on_quit(monkeypatch):
    monkeypatch.setattr(brain, "hermes_tool_schemas", lambda: [])
    monkeypatch.setattr(brain, "profile_memory", lambda: "")
    warm_calls: list[str] = []
    warm_done = threading.Event()
    stop_calls = [0]

    def fake_warm(s, cancelled=None):
        warm_calls.append(str(s("live_engine", "")))
        warm_done.set()
        return True

    monkeypatch.setattr(local_voice, "warm", fake_warm)
    monkeypatch.setattr(local_voice, "stop_server", lambda: stop_calls.__setitem__(0, stop_calls[0] + 1))

    def _run_mode(engine_val: str, expect_warm: bool):
        warm_done.clear()
        q: queue.Queue = queue.Queue()
        q.put(json.dumps({"type": "warm"}) + "\n")
        class _Out:
            def write(self, s): return len(s)
            def flush(self): pass
        def _feed():
            while True:
                item = q.get()
                if item is None: return
                yield item
        th = threading.Thread(
            target=brain.serve,
            args=(lambda k, d=None: {"live_engine": engine_val}.get(k, d),),
            kwargs=dict(stdin=_feed(), stdout=_Out(), complete=lambda *a, **k: NS(content="", tool_calls=[]),
                        dispatch=lambda n, a: "{}"),
            daemon=True,
        )
        th.start()
        try:
            if expect_warm:
                assert warm_done.wait(2.0)
            else:
                time.sleep(0.08)
            q.put(json.dumps({"type": "quit"}) + "\n")
            q.put(None)
        finally:
            th.join(timeout=4.0)
            assert not th.is_alive()

    _run_mode("gpt-live", False)
    assert warm_calls == [] and stop_calls[0] == 1
    _run_mode("local", True)
    assert warm_calls == ["local"] and stop_calls[0] == 2


def test_other_mic_user_handles_self_exclusion_packaged_apps_and_stale_crashes():
    class _FakeKey:
        def __init__(self, tree):
            self.tree = tree
        def __enter__(self): return self
        def __exit__(self, *a): return False

    class _FakeWinReg:
        HKEY_CURRENT_USER = object()
        def __init__(self, roots):
            self.roots = roots
        def OpenKey(self, base, sub):
            if base is self.HKEY_CURRENT_USER:
                if sub not in self.roots:
                    raise FileNotFoundError(sub)
                return _FakeKey(self.roots[sub])
            if sub not in base.tree:
                raise FileNotFoundError(sub)
            return _FakeKey(base.tree[sub])
        def EnumKey(self, key, i):
            ks = list(key.tree.keys())
            if i >= len(ks):
                raise OSError("end")
            return ks[i]
        def QueryValueEx(self, key, name):
            if name not in key.tree:
                raise FileNotFoundError(name)
            return key.tree[name], 11

    base_root = local_voice._WIN_MIC_CONSENT
    np_root = base_root + r"\NonPackaged"
    my_electron = r"C:\Apps\Talaria\electron.exe"
    other_electron = r"C:\Apps\Slack\electron.exe"
    zoom_exe = r"C:\Apps\Zoom\Zoom.exe"

    # 1. Talaria's own exact electron.exe path is excluded BEFORE scanning live processes (0 scans on self-only!).
    scans = [0]
    wr_self = _FakeWinReg({
        base_root: {"NonPackaged": {}},
        np_root: {my_electron.replace("\\", "#"): {"LastUsedTimeStart": 200_000_000_000, "LastUsedTimeStop": 0}},
    })
    assert local_voice.other_mic_user(
        self_paths=(my_electron,), _winreg_mod=wr_self,
        _live_procs=lambda: (scans.__setitem__(0, scans[0] + 1) or ({}, {})), _platform="win32",
    ) == ""
    assert scans[0] == 0

    # 1b. Crashed stale Zoom entry (start < proc_create) is ignored!
    wr1 = _FakeWinReg({
        base_root: {"NonPackaged": {}},
        np_root: {
            my_electron.replace("\\", "#"): {"LastUsedTimeStart": 200_000_000_000, "LastUsedTimeStop": 0},
            zoom_exe.replace("\\", "#"): {"LastUsedTimeStart": 100_000_000_000, "LastUsedTimeStop": 0},
        },
    })
    live1 = lambda: (
        {local_voice._norm_win_path(my_electron): 190_000_000_000,
         local_voice._norm_win_path(zoom_exe): 180_000_000_000},  # relaunched AFTER old crash!
        {},
    )
    assert local_voice.other_mic_user(self_paths=(my_electron,), _winreg_mod=wr1, _live_procs=live1, _platform="win32") == ""

    # 2. A DIFFERENT electron.exe at another path IS detected (not excluded by bare filename!).
    wr2 = _FakeWinReg({
        base_root: {},
        np_root: {
            my_electron.replace("\\", "#"): {"LastUsedTimeStart": 200_000_000_000, "LastUsedTimeStop": 0},
            other_electron.replace("\\", "#"): {"LastUsedTimeStart": 200_000_000_000, "LastUsedTimeStop": 0},
        },
    })
    live2 = lambda: (
        {local_voice._norm_win_path(my_electron): 190_000_000_000,
         local_voice._norm_win_path(other_electron): 195_000_000_000},
        {},
    )
    assert local_voice.other_mic_user(self_paths=(my_electron,), _winreg_mod=wr2, _live_procs=live2, _platform="win32").lower() == "electron"

    # 3. Packaged MSIX Microsoft Teams IS detected when live, ignored when not running.
    wr3 = _FakeWinReg({
        base_root: {"MSTeams_8wekyb3d8bbwe": {"LastUsedTimeStart": 200_000_000_000, "LastUsedTimeStop": 0}},
        np_root: {},
    })
    assert local_voice.other_mic_user(_winreg_mod=wr3, _live_procs=lambda: ({}, {}), _platform="win32") == ""
    assert local_voice.other_mic_user(_winreg_mod=wr3, _live_procs=lambda: ({}, {"msteams_8wekyb3d8bbwe": 195_000_000_000}), _platform="win32") == "MSTeams"

    # 4. Non-Windows & OS errors fail open (return "").
    assert local_voice.other_mic_user(_winreg_mod=wr3, _live_procs=lambda: ({}, {"msteams_8wekyb3d8bbwe": 195_000_000_000}), _platform="linux") == ""
    assert local_voice.other_mic_user(_winreg_mod=object(), _platform="win32") == ""

    # 5. Standalone stop works in 4 languages; digits/non-ASCII/phrases are rejected.
    for w in ("stop", "Stop!", "stoppe", "arrête", "Arrête.", "para", "stopp", "halt"):
        assert local_voice.is_stop_command(w) is True
    for w in ("stop 2", "stop 你好", "detente", "stop the music", "open settings", "don't stop"):
        assert local_voice.is_stop_command(w) is False


def test_brain_serve_hands_free_drops_when_mic_busy_but_keeps_stop_and_push_to_talk(monkeypatch):
    monkeypatch.setattr(brain, "hermes_tool_schemas", lambda: [])
    monkeypatch.setattr(brain, "profile_memory", lambda: "")
    texts = iter(["Open Notes", "Arrête!", "Open Notes"])
    monkeypatch.setattr(local_voice, "transcribe_b64", lambda *a, **k: {"ok": True, "text": next(texts), "ms": 10, "engine": "whisper"})
    monkeypatch.setattr(local_voice, "other_mic_user", lambda self_paths=(): "MSTeams")

    emitted: list[dict] = []
    q: queue.Queue = queue.Queue()

    class _Out:
        def write(self, s):
            emitted.append(json.loads(s))
            return len(s)
        def flush(self): pass

    def _feed():
        while True:
            item = q.get()
            if item is None: return
            yield item

    def _wait_ref(ref: str):
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and not any(m.get("type") == "transcribed" and m.get("ref") == ref for m in emitted):
            time.sleep(0.02)

    th = threading.Thread(
        target=brain.serve,
        args=(lambda k, d=None: {"live_engine": "local", "local_tts": "off"}.get(k, d),),
        kwargs=dict(stdin=_feed(), stdout=_Out(), complete=lambda *a, **k: NS(content="", tool_calls=[]),
                    dispatch=lambda n, a: "{}"),
        daemon=True,
    )
    th.start()
    try:
        # 1. Hands-free normal command while Teams holds mic -> dropped with mic_busy!
        q.put(json.dumps({"type": "transcribe", "ref": "r1", "audio": "UjE=", "lang": "fr", "hands_free": True}) + "\n")
        _wait_ref("r1")
        # 2. Hands-free standalone "Arrête!" while Teams holds mic -> ALLOWED!
        q.put(json.dumps({"type": "transcribe", "ref": "r2", "audio": "UjE=", "lang": "fr", "hands_free": True}) + "\n")
        _wait_ref("r2")
        # 3. Push-to-talk (hands_free=False) while Teams holds mic -> ALLOWED!
        q.put(json.dumps({"type": "transcribe", "ref": "r3", "audio": "UjE=", "lang": "fr", "hands_free": False}) + "\n")
        _wait_ref("r3")
        q.put(json.dumps({"type": "quit"}) + "\n")
        q.put(None)
    finally:
        th.join(timeout=4)

    by_ref = {m["ref"]: m for m in emitted if m.get("type") == "transcribed"}
    assert by_ref["r1"]["text"] == "" and by_ref["r1"].get("dropped") == "mic_busy" and by_ref["r1"].get("by") == "MSTeams"
    assert by_ref["r2"]["text"] == "Arrête!" and by_ref["r2"].get("stop_only") is True and "dropped" not in by_ref["r2"]
    assert by_ref["r3"]["text"] == "Open Notes" and "dropped" not in by_ref["r3"] and not by_ref["r3"].get("stop_only")
