"""100% open-source local voice (STT + optional TTS) using only tools Hermes already ships.

STT backends (`local_stt`):
  * auto     — picks `parakeet` if parakeet-cli + model are installed, else `whisper` (default)
  * whisper  — whisper.cpp (MIT) + ggml-base.bin + Silero VAD, or Hermes local faster-whisper fallback
  * parakeet — parakeet-cli (NVIDIA Parakeet TDT 0.6B v3, CC-BY-4.0, 25 EU languages)

TTS backends (`local_tts`, strictly open-source — never falls back to closed OS voices):
  * off       — silent text-only replies in the capsule (default)
  * auto      — uses Piper when installed in Hermes, else stays silent (`off`)
  * piper     — Hermes speech.synthesis.local Piper VITS
  * kittentts — Hermes speech.synthesis.local KittenTTS (Apache-2.0)
"""

from __future__ import annotations

import atexit
import base64
import inspect
import json
import ntpath
import os
import re
import secrets
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.request
from pathlib import Path, PureWindowsPath
from typing import Any, Callable, Optional

from .i18n import lang as default_lang

STT_ENGINES = ("auto", "whisper", "parakeet")
TTS_ENGINES = ("off", "auto", "piper", "kittentts")
MAX_AUDIO_BYTES = 10 * 1024 * 1024   # 10 MB (~5 min of 16 kHz mono PCM16 WAV)
MIN_SPEECH_MS = 250                  # clips shorter than 250 ms are clicks/breaths, not commands
MAX_THREADS = 16
DEFAULT_THREADS = 8
WHISPER_BEAM_SIZE = 5
VAD_SILENCE_MS = 500
VAD_SPEECH_PAD_MS = 250
VAD_THRESHOLD = "0.3"
SERVER_IDLE_SECONDS = 300.0
SERVER_START_TIMEOUT = 12.0
MAX_PROMPT_CHARS = 200
_LANG_RE = re.compile(r"^(?:auto|haw|yue|[a-z]{2})$")
# "um" is a real word in German ("um 8 Uhr") and Portuguese ("um cafe"): strip it ONLY for English.
_FILLER_EN_RE = re.compile(r"(?i)(?:^|(?<=\s))(?:um+|uh+|erm+|hmm+)(?:[,\.\s]+|$)")
_FILLER_OTHER_RE = re.compile(r"(?i)(?:^|(?<=\s))(?:uh+|erm+|hmm+|euh+)(?:[,\.\s]+|$)")

# Short ASCII-only desktop-command prompts per supported language.
# Kept ASCII-safe for narrow-argv whisper-cli builds on Windows, and free of confirmation words (yes/oui/si/ja).
_INITIAL_PROMPTS: dict[str, str] = {
    "en": "Open, close, click, scroll, copy, paste, search, stop.",
    "fr": "Ouvre, ferme, clique, descends, monte, copie, colle, cherche, stop.",
    "es": "Abre, cierra, pulsa, baja, sube, copia, pega, busca, para.",
    "de": "Klick, kopiere, suche, scrolle, weiter, hoch, runter, stopp.",
}

_NON_SPEECH_TAGS = frozenset({
    "blank audio", "no audio", "audio vide", "sin audio", "kein ton",
    "silence", "silencio", "stille",
    "music", "musique", "música", "musica", "musik",
    "applause", "applaudissements", "aplausos", "applaus",
    "laughter", "rires", "risas", "lachen",
    "inaudible", "unverständlich", "unverstandlich",
    "noise", "background noise", "bruit", "bruit de fond", "ruido", "geräusch", "gerausch",
    "subtitles", "sous-titrage", "sous-titres", "subtítulos", "subtitulos", "untertitel",
})

# Known Whisper silence/fan-noise subtitle and video-outro phantoms across EN/FR/ES/DE.
# Never include real short commands or standalone politeness words ("stop", "yes", "ok", "merci", "thanks").
_HALLUCINATIONS = frozenset({
    "",
    # English
    "thank you for watching", "thanks for watching",
    "thank you for watching this video", "thanks for watching this video",
    "thank you for listening", "thanks for listening",
    "please subscribe", "please like and subscribe", "like and subscribe",
    "subscribe to my channel", "subscribe to our channel", "don't forget to subscribe",
    "see you in the next video",
    "subtitles by the amara.org community", "subtitles by amara.org",
    # French
    "merci d'avoir regardé", "merci d'avoir regardé cette vidéo", "merci d'avoir regardé la vidéo",
    "merci d'avoir écouté", "merci de nous avoir suivis",
    "abonnez-vous à la chaîne", "abonnez-vous à ma chaîne",
    "n'oubliez pas de vous abonner", "merci de vous abonner", "pensez à vous abonner",
    "à bientôt dans une prochaine vidéo",
    "sous-titres réalisés par la communauté d'amara.org",
    "sous-titres réalisés para la communauté d'amara.org",
    "sous-titres par la communauté d'amara.org",
    "sous-titrage société radio-canada", "sous-titrage st' 501", "sous-titrage st 501",
    "sous-titrage cbc", "sous-titrage france télévisions",
    # Spanish
    "gracias por ver", "gracias por ver el video", "gracias por ver el vídeo",
    "gracias por ver este video", "gracias por ver este vídeo",
    "gracias por vernos", "gracias por escuchar",
    "muchas gracias por ver", "muchas gracias por ver el video", "muchas gracias por ver el vídeo",
    "suscríbete al canal", "suscríbete a mi canal", "no olvides suscribirte",
    "dale like y suscríbete", "por favor suscríbete",
    "nos vemos en el próximo video", "nos vemos en el próximo vídeo",
    "subtítulos realizados por la comunidad de amara.org",
    "subtítulos hechos por la comunidad de amara.org",
    "subtítulos por la comunidad de amara.org",
    # German
    "vielen dank fürs zuschauen", "danke fürs zuschauen",
    "vielen dank für's zuschauen", "danke für's zuschauen",
    "vielen dank für das zuschauen", "vielen dank fürs zusehen", "danke fürs zusehen",
    "vielen dank fürs zuhören", "danke fürs zuhören",
    "vielen dank für's zuhören", "danke für's zuhören",
    "abonniere meinen kanal", "abonniert meinen kanal", "abonnieren sie meinen kanal",
    "vergiss nicht zu abonnieren", "vergesst nicht zu abonnieren", "bitte abonnieren",
    "bis zum nächsten video",
    "untertitel der amara.org-community", "untertitel von der amara.org-community",
    "untertitel im auftrag des zdf", "untertitel im auftrag des zdf für funk",
})

_NON_SPEECH_TAG_RE = re.compile(r"(?:\[([^\]\[]{1,48})\]|\(([^\)\(]{1,48})\)|\*([^\*\n]{1,48})\*)")
_OUTER_PUNCT_CHARS = " \t\r\n.!?,;:…\"'«»„“”¡¿-♪♫🎵🎶*"
_CLAUSE_SPLIT_RE = re.compile(r"(?<![.!?,;…])[.!?,;…]+(?:\s+|$)")
_SENTENCE_SPLIT_RE = re.compile(r"(?<![.!?…])[.!?…]+(?:\s+|$)")
_SUBTITLE_CREDIT_RE = re.compile(
    r"^(?:"
    r"(?:subtitles|captioned)\s+by\s+(?:the\s+)?amara\.org(?:\s+community)?|"
    r"sous-titr(?:es|age)\s+(?:(?:r[ée]alis[ée]s\s+)?par(?:a)?\s+la\s+communaut[ée]\s+d'amara\.org|"
    r"soci[ée]t[ée]\s+radio-canada|st'?\s*501|france\s+t[ée]l[ée]visions|cbc)|"
    r"subt[íi]tulos\s+(?:(?:realizados|hechos)\s+)?por\s+la\s+comunidad\s+de\s+amara\.org|"
    r"untertitel\s+(?:(?:von\s+)?der\s+amara\.org[- ]community|"
    r"im\s+auftrag\s+des\s+(?:zdf|ard|ndr|swr|wdr|br|mdr|orf|srf)(?:\s+f[üu]r\s+\w+)?)"
    r")$"
)
_UNKNOWN_FLAG_ERR_RE = re.compile(r"(?i)(?:unknown|unrecognized|invalid|unexpected)\s+(?:argument|option|flag)")
_PROMPT_FLAG_ERR_RE = re.compile(
    r"(?i)(?:unknown|unrecognized|invalid|unexpected)\s+(?:argument|option|flag):?\s*['\"]?--prompt\b"
)

_ACTIVE_LOCK = threading.Lock()
_ACTIVE_PROCS: set[Any] = set()
_PID_DIR_RE = re.compile(r"^p(\d+)-")
_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _pick_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _build_multipart(fields: list[tuple[str, str]], wav_bytes: bytes) -> tuple[bytes, str]:
    boundary = "----TalariaLocalVoice7MA4YWxk"
    parts: list[bytes] = []
    for key, val in fields:
        parts.append(
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n{val}\r\n".encode("utf-8")
        )
    parts.append(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"input.wav\"\r\n"
        f"Content-Type: audio/wav\r\n\r\n".encode("utf-8") + wav_bytes + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


_WIN_JOB_HANDLE: Optional[int] = None


def _attach_parent_death(proc: subprocess.Popen[Any]) -> None:
    """Bind child lifetime to this brain process on Windows so a hard kill never leaves an orphan server."""
    global _WIN_JOB_HANDLE
    if sys.platform != "win32":
        return
    try:
        import ctypes  # noqa: PLC0415
        from ctypes import wintypes  # noqa: PLC0415
        k32 = ctypes.windll.kernel32
        if _WIN_JOB_HANDLE is None:
            hjob = k32.CreateJobObjectW(None, None)
            if not hjob:
                return

            class _IO_COUNTERS(ctypes.Structure):
                _fields_ = [(n, ctypes.c_uint64) for n in ("r", "w", "o", "rt", "wt", "ot")]

            class _BASIC(ctypes.Structure):
                _fields_ = [
                    ("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD),
                ]

            class _EXT(ctypes.Structure):
                _fields_ = [
                    ("BasicLimitInformation", _BASIC), ("IoInfo", _IO_COUNTERS),
                    ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t),
                ]

            info = _EXT()
            info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if not k32.SetInformationJobObject(hjob, 9, ctypes.byref(info), ctypes.sizeof(info)):
                k32.CloseHandle(hjob)
                return
            _WIN_JOB_HANDLE = int(hjob)
        phandle = getattr(proc, "_handle", None)
        if phandle:
            k32.AssignProcessToJobObject(wintypes.HANDLE(_WIN_JOB_HANDLE), wintypes.HANDLE(int(phandle)))
    except Exception:
        pass


def _linux_pdeathsig() -> Optional[Callable[[], None]]:
    if not sys.platform.startswith("linux"):
        return None

    def _set() -> None:
        try:
            import ctypes  # noqa: PLC0415
            ctypes.CDLL("libc.so.6").prctl(1, signal.SIGTERM)  # PR_SET_PDEATHSIG
        except Exception:
            pass

    return _set


class _WhisperServer:
    """Keeps a single local-only whisper-server warm on 127.0.0.1 to skip model reload per utterance."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen[Any]] = None
        self._port: int = 0
        self._prefix: str = ""
        self._key: Optional[tuple[str, str, str, int]] = None
        self._idle_timer: Optional[threading.Timer] = None

    def _cancel_timer_locked(self) -> None:
        if self._idle_timer is not None:
            self._idle_timer.cancel()
            self._idle_timer = None

    def _arm_timer_locked(self) -> None:
        self._cancel_timer_locked()
        timer: Optional[threading.Timer] = None

        def _on_idle() -> None:
            with self._lock:
                if self._idle_timer is timer:
                    self._stop_locked()

        timer = threading.Timer(SERVER_IDLE_SECONDS, _on_idle)
        timer.daemon = True
        self._idle_timer = timer
        timer.start()

    def _stop_locked(self) -> None:
        self._cancel_timer_locked()
        proc, self._proc, self._port, self._prefix, self._key = self._proc, None, 0, "", None
        if proc is not None:
            with _ACTIVE_LOCK:
                _ACTIVE_PROCS.discard(proc)
            try:
                proc.kill()
            except Exception:
                pass
            try:
                proc.wait(timeout=3)
            except Exception:
                pass

    def stop(self) -> None:
        with self._lock:
            self._stop_locked()

    def _ensure_locked(self, srv_bin: Path, mpath: Path, vad_path: Optional[Path], threads: int,
                       cancelled: Optional[Callable[[], bool]] = None) -> Optional[tuple[int, str]]:
        if cancelled and cancelled():
            return None
        key = (str(srv_bin), str(mpath), str(vad_path) if vad_path is not None else "", threads)
        if self._proc is not None and self._proc.poll() is None and self._key == key:
            self._arm_timer_locked()
            return self._port, self._prefix
        self._stop_locked()
        try:
            port = _pick_loopback_port()
        except OSError:
            return None
        prefix = f"/{secrets.token_hex(16)}"
        argv = [
            str(srv_bin), "-m", str(mpath), "--host", "127.0.0.1", "--port", str(port),
            "--request-path", prefix,
            "-t", str(threads), "-bs", str(WHISPER_BEAM_SIZE), "-bo", str(WHISPER_BEAM_SIZE), "-ng",
        ]
        if vad_path is not None:
            argv += ["--vad", "-vm", str(vad_path), "-vsd", str(VAD_SILENCE_MS),
                     "-vp", str(VAD_SPEECH_PAD_MS), "-vt", VAD_THRESHOLD]
        pdeath = _linux_pdeathsig()
        extra = {"preexec_fn": pdeath} if pdeath is not None else {}
        try:
            with _ACTIVE_LOCK:
                if cancelled and cancelled():
                    return None
                proc = subprocess.Popen(
                    argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    **_subproc_flags(), **extra,
                )
                _ACTIVE_PROCS.add(proc)
        except Exception:
            return None
        _attach_parent_death(proc)
        self._proc, self._port, self._prefix, self._key = proc, port, prefix, key
        try:
            deadline = time.monotonic() + SERVER_START_TIMEOUT
            while time.monotonic() < deadline:
                if cancelled and cancelled():
                    self._stop_locked()
                    return None
                if proc.poll() is not None:
                    self._stop_locked()
                    return None
                try:
                    with _LOCAL_OPENER.open(f"http://127.0.0.1:{port}{prefix}/", timeout=0.4):
                        if proc.poll() is not None:
                            self._stop_locked()
                            return None
                        self._arm_timer_locked()
                        return port, prefix
                except Exception:
                    time.sleep(0.04)
            self._stop_locked()
            return None
        finally:
            with _ACTIVE_LOCK:
                _ACTIVE_PROCS.discard(proc)

    def ensure_warm(self, srv_bin: Path, mpath: Path, vad_path: Optional[Path], threads: int,
                    cancelled: Optional[Callable[[], bool]] = None) -> bool:
        with self._lock:
            return self._ensure_locked(srv_bin, mpath, vad_path, threads, cancelled=cancelled) is not None

    def transcribe(self, srv_bin: Path, mpath: Path, vad_path: Optional[Path], threads: int,
                   wav_bytes: bytes, lang_code: str, prompt: str,
                   cancelled: Optional[Callable[[], bool]] = None) -> Optional[str]:
        with self._lock:
            self._cancel_timer_locked()
            ready = self._ensure_locked(srv_bin, mpath, vad_path, threads, cancelled=cancelled)
            if ready is None:
                return None
            port, prefix = ready
            proc = self._proc
            if proc is None:
                return None
            self._cancel_timer_locked()
            body, ctype = _build_multipart(
                [("language", lang_code), ("prompt", prompt), ("response_format", "json")],
                wav_bytes,
            )
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}{prefix}/inference",
                data=body,
                headers={"Content-Type": ctype, "Connection": "close"},
            )
            with _ACTIVE_LOCK:
                if cancelled and cancelled():
                    return None
                _ACTIVE_PROCS.add(proc)
            try:
                with _LOCAL_OPENER.open(req, timeout=25) as resp:
                    payload = json.loads(resp.read().decode("utf-8", errors="replace"))
                if not isinstance(payload, dict) or "text" not in payload:
                    self._stop_locked()
                    return None
                self._arm_timer_locked()
                return str(payload.get("text") or "").strip()
            except Exception:
                self._stop_locked()
                return None
            finally:
                with _ACTIVE_LOCK:
                    _ACTIVE_PROCS.discard(proc)


_WHISPER_SERVER = _WhisperServer()
atexit.register(_WHISPER_SERVER.stop)


def stop_server() -> None:
    """Stop any warm local whisper-server process cleanly."""
    _WHISPER_SERVER.stop()


def warm(
    setting: Callable[[str, Any], Any],
    *,
    find_binary: Optional[Callable[[str], Optional[Path]]] = None,
    models_dir: Optional[Callable[[], Path]] = None,
    cancelled: Optional[Callable[[], bool]] = None,
) -> bool:
    """Pre-start the warm local whisper-server when local Whisper mode is active and files already exist."""
    if cancelled and cancelled():
        return False
    if str(setting("live_engine", "") or "").strip().lower() != "local":
        return False
    raw_eng = str(setting("local_stt", "auto") or "auto").strip().lower()
    model_path = str(setting("local_stt_model", "") or "")
    if raw_eng not in STT_ENGINES:
        return False
    finder = find_binary or _find_binary
    mdir_fn = models_dir or _whisper_models_dir
    if pick_stt_engine(raw_eng, model_path=model_path, find_binary=finder, models_dir=mdir_fn) != "whisper":
        return False
    srv_bin = finder("whisper-server")
    if srv_bin is None:
        return False
    mdir = mdir_fn()
    mpath = Path(model_path).expanduser() if model_path else (mdir / "ggml-base.bin")
    if not mpath.exists():
        return False
    vad_cand = mdir / "ggml-silero-v6.2.0.bin"
    vad_path = vad_cand if vad_cand.exists() else None
    return _WHISPER_SERVER.ensure_warm(srv_bin, mpath, vad_path, DEFAULT_THREADS, cancelled=cancelled)


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if sys.platform == "win32":
        try:
            import ctypes  # noqa: PLC0415
            SYNCHRONIZE = 0x00100000
            h = ctypes.windll.kernel32.OpenProcess(SYNCHRONIZE, False, pid)
            if not h:
                return False
            ctypes.windll.kernel32.CloseHandle(h)
            return True
        except Exception:
            return True
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _stt_temp_root() -> Path:
    root = Path(tempfile.gettempdir()) / "talaria-stt"
    root.mkdir(parents=True, exist_ok=True)
    return root


_STOP_ONLY_RE = re.compile(r"^(?:stop|stopp|stoppe|arrete|arreter|para|halt)$")
_WIN_MIC_CONSENT = r"SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"
_FILETIME_SLACK = 50_000_000   # 5 seconds in 100 ns FILETIME ticks


def is_stop_command(text: str) -> bool:
    """True for a standalone stop command in FR/EN/ES/DE (aligned with companion words.js, preserves digits/non-ASCII)."""
    folded = unicodedata.normalize("NFKD", str(text or "").replace("ß", "ss").replace("ẞ", "ss"))
    folded = "".join(ch for ch in folded if not unicodedata.combining(ch)).lower()
    cleaned = re.sub(r"[\s.,!?;:\"'«»()\-]+", " ", folded).strip()
    return bool(cleaned and _STOP_ONLY_RE.fullmatch(cleaned))


def _norm_win_path(raw: str) -> str:
    s = str(raw or "").strip().replace("/", "\\")
    return ntpath.normcase(ntpath.normpath(s)) if s else ""


def _win_live_processes() -> tuple[dict[str, int], dict[str, int]]:
    """Return (by_exe_path -> earliest_create_filetime, by_pkg_family -> earliest_create_filetime) via Win32 ctypes."""
    if sys.platform != "win32":
        return {}, {}
    try:
        import ctypes  # noqa: PLC0415
        from ctypes import wintypes  # noqa: PLC0415

        class _PE32(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260),
            ]

        class _FT(ctypes.Structure):
            _fields_ = [("lo", wintypes.DWORD), ("hi", wintypes.DWORD)]

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PE32)]
        k32.Process32FirstW.restype = wintypes.BOOL
        k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PE32)]
        k32.Process32NextW.restype = wintypes.BOOL
        k32.GetProcessTimes.argtypes = [wintypes.HANDLE, ctypes.POINTER(_FT), ctypes.POINTER(_FT), ctypes.POINTER(_FT), ctypes.POINTER(_FT)]
        k32.GetProcessTimes.restype = wintypes.BOOL
        k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        k32.QueryFullProcessImageNameW.restype = wintypes.BOOL
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.CloseHandle.restype = wintypes.BOOL
        get_pkg = getattr(k32, "GetPackageFamilyName", None)
        if get_pkg is not None:
            get_pkg.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD), wintypes.LPWSTR]
            get_pkg.restype = wintypes.LONG

        invalid_h = ctypes.c_void_p(-1).value
        snap = k32.CreateToolhelp32Snapshot(0x00000002, 0)  # TH32CS_SNAPPROCESS
        if not snap or snap == invalid_h:
            return {}, {}

        pe = _PE32()
        pe.dwSize = ctypes.sizeof(pe)
        by_exe: dict[str, int] = {}
        by_pkg: dict[str, int] = {}
        buf = ctypes.create_unicode_buffer(1024)
        pbuf = ctypes.create_unicode_buffer(256)
        try:
            ok = k32.Process32FirstW(snap, ctypes.byref(pe))
            while ok:
                pid = int(pe.th32ProcessID)
                if pid > 4:
                    h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
                    if h:
                        try:
                            ct, et, kt, ut = _FT(), _FT(), _FT(), _FT()
                            if k32.GetProcessTimes(h, ctypes.byref(ct), ctypes.byref(et), ctypes.byref(kt), ctypes.byref(ut)):
                                cft = (int(ct.hi) << 32) | int(ct.lo)
                                sz = wintypes.DWORD(len(buf))
                                if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(sz)):
                                    np = _norm_win_path(buf.value)
                                    if np and (np not in by_exe or cft < by_exe[np]):
                                        by_exe[np] = cft
                                if get_pkg is not None:
                                    psz = wintypes.DWORD(len(pbuf))
                                    if get_pkg(h, ctypes.byref(psz), pbuf) == 0 and pbuf.value:
                                        pk = pbuf.value.casefold()
                                        if pk not in by_pkg or cft < by_pkg[pk]:
                                            by_pkg[pk] = cft
                        finally:
                            k32.CloseHandle(h)
                ok = k32.Process32NextW(snap, ctypes.byref(pe))
        finally:
            k32.CloseHandle(snap)
        return by_exe, by_pkg
    except Exception:
        return {}, {}


def other_mic_user(
    *,
    self_paths: Any = (),
    _winreg_mod: Any = None,
    _live_procs: Optional[Callable[[], tuple[dict[str, int], dict[str, int]]]] = None,
    _platform: Optional[str] = None,
) -> str:
    """Return another live app's short name if it holds the Windows microphone (excluding Talaria's exact paths
    and crashed stale ConsentStore entries), or '' when idle / non-Windows / unavailable (fail-open)."""
    plat = sys.platform if _platform is None else _platform
    if plat != "win32":
        return ""
    try:
        wr = _winreg_mod
        if wr is None:
            import winreg as wr  # noqa: PLC0415
        excluded = {_norm_win_path(sys.executable)}
        for raw in (self_paths or ()):
            np = _norm_win_path(str(raw))
            if np:
                excluded.add(np)
        excluded.discard("")

        candidates: list[tuple[bool, str, int]] = []  # (is_packaged, key_or_norm_path, start_ft)
        for is_pkg, sub_path in ((True, _WIN_MIC_CONSENT), (False, _WIN_MIC_CONSENT + r"\NonPackaged")):
            try:
                with wr.OpenKey(wr.HKEY_CURRENT_USER, sub_path) as root:
                    i = 0
                    while True:
                        try:
                            name = wr.EnumKey(root, i)
                            i += 1
                        except OSError:
                            break
                        if is_pkg and name == "NonPackaged":
                            continue
                        try:
                            with wr.OpenKey(root, name) as sk:
                                start_ft, _ = wr.QueryValueEx(sk, "LastUsedTimeStart")
                                stop_ft, _ = wr.QueryValueEx(sk, "LastUsedTimeStop")
                                if int(start_ft) > 0 and int(stop_ft) == 0:
                                    if is_pkg:
                                        candidates.append((True, name, int(start_ft)))
                                    else:
                                        exe_path = _norm_win_path(name.replace("#", "\\"))
                                        if exe_path and exe_path not in excluded:
                                            candidates.append((False, exe_path, int(start_ft)))
                        except OSError:
                            continue
            except OSError:
                continue

        if not candidates:
            return ""
        by_exe, by_pkg = (_live_procs or _win_live_processes)()
        for is_pkg, key_or_path, start_ft in candidates:
            if is_pkg:
                pk = key_or_path.casefold()
                proc_ft = by_pkg.get(pk)
                if proc_ft is not None and start_ft >= proc_ft - _FILETIME_SLACK:
                    return key_or_path.split("_", 1)[0]
            else:
                proc_ft = by_exe.get(key_or_path)
                if proc_ft is not None and start_ft >= proc_ft - _FILETIME_SLACK:
                    return PureWindowsPath(key_or_path).stem
        return ""
    except Exception:
        return ""


def cancel_active() -> None:
    """Terminate any running local speech child process so temporary WAV files delete cleanly on exit."""
    with _ACTIVE_LOCK:
        procs = list(_ACTIVE_PROCS)
    for proc in procs:
        try:
            proc.kill()
        except Exception:
            pass


def sweep_stale_temp(root: Optional[Path] = None) -> None:
    """Remove only abandoned PID-tagged temp dirs whose owning process has exited."""
    base = root if root is not None else (Path(tempfile.gettempdir()) / "talaria-stt")
    if not base.exists():
        return
    try:
        for entry in base.iterdir():
            if not entry.is_dir():
                continue
            m = _PID_DIR_RE.match(entry.name)
            if not m:
                continue
            if not _pid_alive(int(m.group(1))):
                shutil.rmtree(entry, ignore_errors=True)
    except Exception:
        pass


def as_bool(value: Any, default: bool = True) -> bool:
    """Strict boolean parser: avoids Python's truthy bool('false') trap."""
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "on"):
        return True
    if text in ("0", "false", "no", "off"):
        return False
    return default


def _subproc_flags() -> dict[str, Any]:
    if sys.platform == "win32":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {}


def resolve_language(configured: str = "", fallback: str = "") -> str:
    """Pin an explicit ISO language code (never auto-detect unless the user explicitly chooses 'auto')."""
    fb_raw = (fallback or default_lang() or "en").strip().lower().replace("_", "-").split("-", 1)[0]
    fb = fb_raw if _LANG_RE.fullmatch(fb_raw) else "en"
    raw = (configured or "").strip().lower().replace("_", "-")
    if raw == "auto":
        return "auto"
    if not raw:
        return fb
    code = raw.split("-", 1)[0]
    return code if _LANG_RE.fullmatch(code) else fb


def strip_fillers(text: str, language: str = "") -> str:
    lang_code = (language or "").strip().lower().split("-", 1)[0]
    pat = _FILLER_EN_RE if lang_code == "en" else _FILLER_OTHER_RE
    cleaned = pat.sub(" ", text or "")
    cleaned = re.sub(r"\s+([,.;:!?])", r"\1", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" ,")
    return cleaned


def _sanitize_prompt(text: str) -> str:
    cleaned = re.sub(r"[\x00-\x1f\x7f]+", " ", text or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip().lstrip("- ")
    return cleaned[:MAX_PROMPT_CHARS].strip()


_HINT_FORBIDDEN = frozenset({
    "yes", "oui", "si", "ja", "ok", "okay", "sure", "confirm", "go",
    "confirme", "valide", "accord", "daccord", "claro", "vale",
    "bestatige", "klar", "genau",
    "no", "non", "nein",
    "stop", "stopp", "cancel", "annule", "annuler", "undo",
    "send", "envoyer", "enviar", "senden",
    "pay", "payer", "pagar", "zahlen", "bezahlen",
    "delete", "supprimer", "borrar", "loschen",
})


def _clean_app_hint(raw: Any) -> str:
    text = re.sub(r"(?i)(?:\.exe|\sexe)$", "", str(raw or "").strip())
    text = text.replace("ß", "ss").replace("ẞ", "SS")
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[\x00-\x1f\x7f,;|]+", " ", folded)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -.")
    if not cleaned or len(cleaned) > 32:
        return ""
    words = {w.lower() for w in re.findall(r"[A-Za-z0-9]+", cleaned)}
    if not words or (words & _HINT_FORBIDDEN):
        return ""
    return cleaned


def initial_prompt(language: str, app_names: Any = ()) -> str:
    """Return a short ASCII desktop-command prompt with optional trusted app names, or '' when unsafe/unknown."""
    code = (language or "").strip().lower().replace("_", "-").split("-", 1)[0]
    base = _INITIAL_PROMPTS.get(code, "")
    if not base or not app_names or isinstance(app_names, (str, bytes)):
        return base
    resolved = app_names() if callable(app_names) else app_names
    if not resolved or isinstance(resolved, (str, bytes)):
        return base
    out = base
    seen: set[str] = set()
    added = 0
    for raw in resolved:
        name = _clean_app_hint(raw)
        if not name:
            continue
        key = name.casefold()
        if key in seen:
            continue
        sep = " " if out.endswith(".") else ", "
        cand = f"{out}{sep}{name}"
        if len(cand) > MAX_PROMPT_CHARS:
            break
        seen.add(key)
        out = cand
        added += 1
        if added >= 12:
            break
    return out


def _strip_non_speech_tags(text: str) -> str:
    def _drop(match: re.Match[str]) -> str:
        raw = match.group(1) or match.group(2) or match.group(3) or ""
        inner = re.sub(r"[\s_]+", " ", raw).strip().casefold()
        return " " if inner in _NON_SPEECH_TAGS else match.group(0)
    return _NON_SPEECH_TAG_RE.sub(_drop, text)


def _norm_hallucination_text(text: str) -> str:
    s = unicodedata.normalize("NFC", text or "").strip().casefold()
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("`", "'")
    s = _strip_non_speech_tags(s)
    s = re.sub(r"\s+", " ", s)
    return s.strip(_OUTER_PUNCT_CHARS)


def _word_tokens(text: str) -> tuple[str, ...]:
    return tuple(re.findall(r"\w+(?:'\w+)*", (text or "").replace("_", " ")))


def _fold_echo_token(token: str) -> str:
    t = token.replace("ß", "ss")
    return unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode("ascii") or token


def _is_prompt_echo_tokens(tokens: tuple[str, ...], prompt_tokens: tuple[str, ...]) -> bool:
    if len(prompt_tokens) < 4 or not tokens:
        return False
    tokens = tuple(_fold_echo_token(t) for t in tokens)
    prompt_tokens = tuple(_fold_echo_token(t) for t in prompt_tokens)
    if tokens == prompt_tokens:
        return True
    if len(tokens) < 5:
        return False
    n = len(tokens)
    m = len(prompt_tokens)
    idx = 0
    matched_long = False
    while idx < n:
        best = 0
        for start in range(m):
            if prompt_tokens[start] != tokens[idx]:
                continue
            k = 0
            while idx + k < n and start + k < m and tokens[idx + k] == prompt_tokens[start + k]:
                k += 1
            if k > best:
                best = k
        if best >= 5:
            matched_long = True
            idx += best
        elif matched_long and best >= 1:
            idx += best
        else:
            return False
    return matched_long


def _is_hallucination_clause(norm_clause: str) -> bool:
    if not norm_clause:
        return True
    if norm_clause in _HALLUCINATIONS:
        return True
    return bool(_SUBTITLE_CREDIT_RE.fullmatch(norm_clause))


def _is_sentence_hallucination(sentence: str, prompt_tokens: tuple[str, ...]) -> bool:
    norm = sentence.strip(_OUTER_PUNCT_CHARS)
    if not norm or not any(ch.isalnum() for ch in norm):
        return True
    if _is_prompt_echo_tokens(_word_tokens(norm), prompt_tokens):
        return True
    if _is_hallucination_clause(norm):
        return True
    clauses = [c.strip(_OUTER_PUNCT_CHARS) for c in _CLAUSE_SPLIT_RE.split(norm)]
    clauses = [c for c in clauses if c]
    return len(clauses) > 1 and all(_is_hallucination_clause(c) for c in clauses)


def is_hallucination(text: str, *, prompt: str = "") -> bool:
    cleaned = _norm_hallucination_text(text)
    if not cleaned or not any(ch.isalnum() for ch in cleaned):
        return True
    prompt_tokens = _word_tokens(_norm_hallucination_text(prompt)) if prompt else ()
    if _is_prompt_echo_tokens(_word_tokens(cleaned), prompt_tokens):
        return True
    if _is_hallucination_clause(cleaned):
        return True
    sentences = [s for s in _SENTENCE_SPLIT_RE.split(cleaned) if s.strip()]
    if sentences and all(_is_sentence_hallucination(s, prompt_tokens) for s in sentences):
        return True
    return False


def _prompt_flag_unsupported(output: str) -> bool:
    return bool(_PROMPT_FLAG_ERR_RE.search(output or ""))


def validate_wav(data: bytes) -> tuple[bool, str]:
    if not data:
        return False, "empty_audio"
    if len(data) > MAX_AUDIO_BYTES:
        return False, "audio_too_large"
    if len(data) < 44 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return False, "invalid_wav"
    pos, n = 12, len(data)
    fmt_info = None
    data_size = None
    while pos + 8 <= n:
        cid = data[pos:pos + 4]
        csize = struct.unpack_from("<I", data, pos + 4)[0]
        body = pos + 8
        if body + csize > n:
            return False, "invalid_wav_header"
        if cid == b"fmt " and csize >= 16:
            audio_fmt, channels, sample_rate, byte_rate, _align, bits = struct.unpack_from("<HHIIHH", data, body)
            if audio_fmt != 1 or channels < 1 or sample_rate < 8000 or bits not in (8, 16, 24, 32):
                return False, "invalid_wav_format"
            expected_br = sample_rate * channels * (bits // 8)
            if byte_rate != expected_br:
                return False, "invalid_wav_format"
            fmt_info = (channels, sample_rate, expected_br)
        elif cid == b"data":
            data_size = csize
            if fmt_info is not None:
                break
        pos = body + csize + (csize & 1)
    if fmt_info is None or data_size is None:
        return False, "invalid_wav_format"
    if (data_size * 1000.0 / fmt_info[2]) < MIN_SPEECH_MS:
        return False, "audio_too_short"
    return True, ""


def _whisper_tools_dir() -> Optional[Path]:
    try:
        import pm  # noqa: PLC0415 - provided by Hermes runtime
        installed = pm.installed_package("whispercpp-cpu", allow_outdated=True)
        if installed is not None and installed.binary:
            return Path(installed.binary).resolve().parent
    except Exception:
        pass
    which = shutil.which("whisper-cli") or shutil.which("whisper-cli.exe")
    return Path(which).resolve().parent if which else None


def _whisper_models_dir() -> Path:
    try:
        from speech.transcription.whisper_cpp import _model_dir  # noqa: PLC0415
        return Path(_model_dir())
    except Exception:
        home = Path(os.environ.get("HERMES_HOME") or (Path.home() / ".hermes"))
        return home / "cache" / "whisper.cpp"


def _find_binary(name: str) -> Optional[Path]:
    tools = _whisper_tools_dir()
    names = (f"{name}.exe", name) if sys.platform == "win32" else (name,)
    if tools is not None:
        for cand in names:
            p = tools / cand
            if p.exists():
                return p
    for cand in names:
        hit = shutil.which(cand)
        if hit:
            return Path(hit)
    return None


def _clamp_threads(value: Any) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError, OverflowError):
        return DEFAULT_THREADS
    return max(1, min(MAX_THREADS, n))


def pick_stt_engine(
    configured: str = "auto",
    *,
    model_path: str = "",
    find_binary: Callable[[str], Optional[Path]] = _find_binary,
    models_dir: Callable[[], Path] = _whisper_models_dir,
) -> str:
    """Resolve `auto` to the best locally installed open-source STT engine (`parakeet` if ready, else `whisper`)."""
    eng = (configured or "auto").strip().lower()
    if eng != "auto":
        return eng
    p_bin = find_binary("parakeet-cli")
    if p_bin is not None:
        if model_path:
            p_model = Path(model_path).expanduser()
            # Never feed a custom Whisper model file to parakeet-cli under auto mode.
            if "parakeet" in p_model.name.lower() and p_model.exists():
                return "parakeet"
            return "whisper"
        if (models_dir() / "ggml-parakeet-tdt-0.6b-v3.bin").exists():
            return "parakeet"
    return "whisper"


def _run_cancellable(
    argv: list[str],
    timeout: int = 30,
    cancelled: Optional[Callable[[], bool]] = None,
) -> subprocess.CompletedProcess[str]:
    with _ACTIVE_LOCK:
        if cancelled and cancelled():
            raise RuntimeError("cancelled")
        proc = subprocess.Popen(
            argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", **_subproc_flags(),
        )
        _ACTIVE_PROCS.add(proc)
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
        return subprocess.CompletedProcess(argv, proc.returncode, stdout, stderr)
    except BaseException:
        try:
            proc.kill()
        except Exception:
            pass
        try:
            proc.wait(timeout=3)
        except Exception:
            pass
        raise
    finally:
        with _ACTIVE_LOCK:
            _ACTIVE_PROCS.discard(proc)


def transcribe_wav(
    wav_bytes: bytes,
    *,
    engine: str = "auto",
    model_path: str = "",
    language: str = "",
    prompt: Optional[str] = None,
    app_names: Any = (),
    asking: bool = False,
    strip_fillers_on: bool = True,
    threads: int = DEFAULT_THREADS,
    runner: Optional[Callable[..., Any]] = None,
    ensure_models: Optional[Callable[[str], None]] = None,
    find_binary: Callable[[str], Optional[Path]] = _find_binary,
    models_dir: Callable[[], Path] = _whisper_models_dir,
    transcriber_mod: Any = None,
    cancelled: Optional[Callable[[], bool]] = None,
) -> dict[str, Any]:
    """Transcribe a 16 kHz mono WAV buffer locally using 100% open-source binaries."""
    if cancelled and cancelled():
        return {"ok": False, "error": "cancelled"}
    ok, err = validate_wav(wav_bytes)
    if not ok:
        if err == "audio_too_short":
            return {"ok": True, "text": "", "dropped": err}
        return {"ok": False, "error": err}

    raw_eng = (engine or "auto").strip().lower()
    if raw_eng not in STT_ENGINES:
        return {"ok": False, "error": f"unknown_local_stt:{raw_eng}"}
    eng = pick_stt_engine(raw_eng, model_path=model_path, find_binary=find_binary, models_dir=models_dir)

    lang_code = resolve_language(language)
    t_count = _clamp_threads(threads)
    t0 = time.monotonic()

    # Resolve binaries and prepare models BEFORE writing any temporary WAV to disk.
    binary: Optional[Path]
    mpath: Optional[Path] = None
    vad_path: Optional[Path] = None
    if eng == "parakeet":
        binary = find_binary("parakeet-cli")
        if binary is None:
            return {"ok": False, "error": "parakeet-cli not found in Hermes tools."}
        mpath = Path(model_path).expanduser() if model_path else (models_dir() / "ggml-parakeet-tdt-0.6b-v3.bin")
        if not mpath.exists():
            return {"ok": False, "error": f"Parakeet model missing ({mpath})."}
    else:
        binary = find_binary("whisper-cli")
        if binary is not None:
            mdir = models_dir()
            mpath = Path(model_path).expanduser() if model_path else (mdir / "ggml-base.bin")
            vad_path = mdir / "ggml-silero-v6.2.0.bin"
            # Only download when the Whisper model itself is missing — never stall offline for optional Silero VAD.
            if not model_path and not mpath.exists():
                try:
                    if ensure_models is not None:
                        ensure_models("base")
                    else:
                        from speech.transcription.whisper_cpp import ensure_whisper_cpp_models  # noqa: PLC0415
                        ensure_whisper_cpp_models("base")
                except Exception as exc:
                    if not mpath.exists():
                        return {"ok": False, "error": f"whisper model download failed: {type(exc).__name__}: {exc}"}
            if not mpath.exists():
                return {"ok": False, "error": f"Whisper model missing ({mpath})."}

    if cancelled and cancelled():
        return {"ok": False, "error": "cancelled"}

    # Fast path: reuse a warm localhost whisper-server (skips reloading weights per utterance),
    # falling back seamlessly to whisper-cli whenever whisper-server is absent or a test runner is injected.
    if eng == "whisper" and runner is None and binary is not None and mpath is not None:
        srv_bin = find_binary("whisper-server")
        if srv_bin is not None:
            use_vad = vad_path is not None and vad_path.exists()
            srv_prompt = "" if asking else (
                (initial_prompt(lang_code, app_names) if use_vad else "")
                if prompt is None else _sanitize_prompt(prompt)
            )
            srv_text = _WHISPER_SERVER.transcribe(
                srv_bin, mpath, vad_path if use_vad else None, t_count,
                wav_bytes, lang_code, srv_prompt, cancelled=cancelled,
            )
            if cancelled and cancelled():
                return {"ok": False, "error": "cancelled"}
            if srv_text is not None:
                ms = round((time.monotonic() - t0) * 1000)
                text = strip_fillers(srv_text, lang_code) if strip_fillers_on else srv_text
                if is_hallucination(text, prompt=srv_prompt):
                    return {"ok": True, "text": "", "dropped": "hallucination", "ms": ms, "engine": "whisper"}
                return {"ok": True, "text": text, "ms": ms, "engine": "whisper"}

    with tempfile.TemporaryDirectory(prefix=f"p{os.getpid()}-", dir=str(_stt_temp_root())) as td:
        tmp = Path(td)
        wav_file = tmp / "input.wav"
        out_prefix = tmp / "transcript"
        wav_file.write_bytes(wav_bytes)

        if eng == "whisper" and binary is None:
            return _transcribe_hermes_fallback(wav_file, lang_code, strip_fillers_on, t0, transcriber_mod=transcriber_mod)

        used_prompt = ""
        if eng == "parakeet":
            argv = [str(binary), "-m", str(mpath), "-f", str(wav_file), "-t", str(t_count),
                    "-ng", "-otxt", "-of", str(out_prefix), "-np"]
        else:
            argv = [str(binary), "-m", str(mpath), "-f", str(wav_file), "-l", lang_code,
                    "-t", str(t_count), "-bs", str(WHISPER_BEAM_SIZE), "-bo", str(WHISPER_BEAM_SIZE),
                    "-ng", "-nt", "-otxt", "-of", str(out_prefix)]
            use_vad = vad_path is not None and vad_path.exists()
            if use_vad:
                argv += ["--vad", "-vm", str(vad_path), "-vsd", str(VAD_SILENCE_MS),
                         "-vp", str(VAD_SPEECH_PAD_MS), "-vt", VAD_THRESHOLD]
            if asking:
                used_prompt = ""
            else:
                used_prompt = (initial_prompt(lang_code, app_names) if use_vad else "") if prompt is None else _sanitize_prompt(prompt)
            if used_prompt:
                argv += ["--prompt", used_prompt]

        if cancelled and cancelled():
            return {"ok": False, "error": "cancelled"}

        def _exec(cmd: list[str]) -> Any:
            if runner is not None:
                return runner(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=30, check=False, **_subproc_flags())
            return _run_cancellable(cmd, timeout=30, cancelled=cancelled)

        try:
            proc = _exec(argv)
        except Exception as exc:
            return {"ok": False, "error": f"{eng} failed: {type(exc).__name__}: {exc}"}

        txt_file = tmp / "transcript.txt"
        rc = getattr(proc, "returncode", 1)
        combined = f"{getattr(proc, 'stderr', '') or ''}\n{getattr(proc, 'stdout', '') or ''}"
        if (rc != 0 or not txt_file.exists()) and used_prompt and _prompt_flag_unsupported(combined):
            if cancelled and cancelled():
                return {"ok": False, "error": "cancelled"}
            txt_file.unlink(missing_ok=True)
            used_prompt = ""
            try:
                proc = _exec(argv[:-2])
            except Exception as exc:
                return {"ok": False, "error": f"{eng} failed: {type(exc).__name__}: {exc}"}
            rc = getattr(proc, "returncode", 1)
            combined = f"{getattr(proc, 'stderr', '') or ''}\n{getattr(proc, 'stdout', '') or ''}"

        if rc != 0 or (not txt_file.exists() and _UNKNOWN_FLAG_ERR_RE.search(combined)):
            detail = (getattr(proc, "stderr", "") or getattr(proc, "stdout", "") or "").strip()[:240]
            return {"ok": False, "error": f"{eng} exited {rc}: {detail}"}

        raw_text = txt_file.read_text(encoding="utf-8", errors="replace").strip() if txt_file.exists() else (getattr(proc, "stdout", "") or "").strip()

    ms = round((time.monotonic() - t0) * 1000)
    text = strip_fillers(raw_text, lang_code) if strip_fillers_on else raw_text.strip()
    if is_hallucination(text, prompt=used_prompt):
        return {"ok": True, "text": "", "dropped": "hallucination", "ms": ms, "engine": eng}
    return {"ok": True, "text": text, "ms": ms, "engine": eng}


def _clip_reply(text: str, limit: int = 600) -> str:
    words = (text or "").strip()
    if len(words) <= limit:
        return words
    head = words[:limit]
    for sep in (". ", "! ", "? ", "\n", " "):
        cut = head.rfind(sep)
        if cut >= limit // 2:
            return head[:cut + (0 if sep in ("\n", " ") else 1)].strip()
    return head.strip()


def _transcribe_hermes_fallback(
    wav_file: Path,
    lang_code: str,
    strip_fillers_on: bool,
    t0: float,
    *,
    transcriber_mod: Any = None,
) -> dict[str, Any]:
    """Strictly local-only fallback (macOS/Linux where Hermes uses faster-whisper). Never calls cloud STT."""
    try:
        if transcriber_mod is None:
            from speech.transcription import transcriber as transcriber_mod  # noqa: PLC0415
        import importlib.util  # noqa: PLC0415
        direct_local = getattr(transcriber_mod, "_transcribe_local", None)
        local_only = getattr(transcriber_mod, "transcribe_audio_local_fallback", None)
        # Prefer Hermes's public local fallback unless faster_whisper is genuinely installed and direct supports language.
        fw_attr = getattr(transcriber_mod, "_FASTER_WHISPER_READY", None)
        has_fw = bool(fw_attr) if fw_attr is not None else (importlib.util.find_spec("faster_whisper") is not None)
        if has_fw and callable(direct_local) and "language" in inspect.signature(direct_local).parameters:
            res = direct_local(str(wav_file), "base", language=None if lang_code == "auto" else lang_code)
        elif callable(local_only):
            res = local_only(str(wav_file))
        else:
            return {"ok": False, "error": "No local open-source STT binary or faster-whisper backend available."}
    except Exception as exc:
        return {"ok": False, "error": f"Local STT fallback failed ({type(exc).__name__}: {exc})."}
    ms = round((time.monotonic() - t0) * 1000)
    if not isinstance(res, dict) or not res.get("success", True):
        return {"ok": False, "error": str((res or {}).get("error") or "transcription_failed"), "ms": ms}
    raw_text = str(res.get("transcript") or res.get("text") or "").strip()
    text = strip_fillers(raw_text, lang_code) if strip_fillers_on else raw_text
    if is_hallucination(text):
        return {"ok": True, "text": "", "dropped": "hallucination", "ms": ms, "engine": "hermes-local"}
    return {"ok": True, "text": text, "ms": ms, "engine": "hermes-local"}


def transcribe_b64(
    audio_b64: str,
    setting: Callable[[str, Any], Any],
    *,
    language: str = "",
    **overrides: Any,
) -> dict[str, Any]:
    if not audio_b64 or len(audio_b64) > (MAX_AUDIO_BYTES * 4 // 3) + 64:
        return {"ok": False, "error": "invalid_audio_payload"}
    try:
        raw = base64.b64decode(audio_b64, validate=True)
    except Exception:
        return {"ok": False, "error": "invalid_base64"}
    return transcribe_wav(
        raw,
        engine=str(setting("local_stt", "auto") or "auto"),
        model_path=str(setting("local_stt_model", "") or ""),
        language=language or str(setting("local_language", "") or ""),
        **overrides,
    )


def _hermes_tts_config() -> dict[str, Any]:
    for mod_name in ("tools.tts_tool", "speech.synthesis.tts"):
        try:
            mod = __import__(mod_name, fromlist=["_load_tts_config"])
            fn = getattr(mod, "_load_tts_config", None)
            if callable(fn):
                cfg = fn()
                if isinstance(cfg, dict):
                    return cfg
        except Exception:
            pass
    return {}


def synthesize(
    text: str,
    setting: Callable[[str, Any], Any],
    *,
    tts_mod: Any = None,
    tts_config: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Optional 100% open-source TTS via Hermes speech.synthesis.local (never proprietary OS voices)."""
    engine = str(setting("local_tts", "off") or "off").strip().lower()
    words = _clip_reply(text)
    if engine == "off" or not words:
        return {"ok": True, "audio": "", "mime": ""}
    if engine not in TTS_ENGINES:
        return {"ok": False, "error": f"unknown_local_tts:{engine}"}
    try:
        if tts_mod is None:
            from speech.synthesis import local as tts_mod  # noqa: PLC0415
    except Exception as exc:
        if engine == "auto":
            return {"ok": True, "audio": "", "mime": ""}
        return {"ok": False, "error": f"Hermes local TTS unavailable: {type(exc).__name__}: {exc}"}
    with tempfile.TemporaryDirectory(prefix="talaria-tts-") as td:
        out_path = str(Path(td) / "reply.wav")
        try:
            if engine in ("auto", "piper"):
                fn = getattr(tts_mod, "_generate_piper_tts", None) or getattr(tts_mod, "_generate_piper", None)
            else:
                fn = getattr(tts_mod, "_generate_kittentts", None)
            if not callable(fn):
                if engine == "auto":
                    return {"ok": True, "audio": "", "mime": ""}
                return {"ok": False, "error": f"{engine} generator not available in this Hermes build."}
            cfg = tts_config if isinstance(tts_config, dict) else _hermes_tts_config()
            written = fn(words, out_path, cfg)
            wav = Path(written or out_path).read_bytes()
            return {"ok": True, "audio": base64.b64encode(wav).decode("ascii"), "mime": "audio/wav"}
        except Exception as exc:
            if engine == "auto":
                return {"ok": True, "audio": "", "mime": ""}
            return {"ok": False, "error": f"{engine} unavailable ({type(exc).__name__}: {exc})"}
