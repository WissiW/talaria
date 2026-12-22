"""The computer's volume: where a gesture takes it, and what is read afterwards. A stand-in device: no test moves a real volume."""
import ctypes
import subprocess
from types import SimpleNamespace as NS

import pytest

from talaria import gestures, sound
from talaria.sound import Level, Sound, find   # `find` itself: conftest takes it away from the others


class Device:
    """`step`: it rounds to that; `stuck`: it takes the order and does nothing; `late`: so many readings before it shows."""

    def __init__(self, points=50.0, muted=False, step=0.0, stuck=False, late=0):
        self.output = "speakers"
        self.points, self.muted, self.step, self.stuck, self.late = points, muted, step, stuck, late
        self.shown, self.waits, self.orders = Level(points, muted, self.output), 0, []

    def _now(self, order):
        self.orders.append(order)
        self.waits = self.late

    def read(self):
        if self.waits:
            self.waits -= 1
            return self.shown
        self.shown = Level(self.points, self.muted, self.output)
        return self.shown

    def set(self, points):
        self._now(round(points, 1))
        if not self.stuck:
            self.points = round(points / self.step) * self.step if self.step else points

    def mute(self, on):
        self._now("mute" if on else "unmute")
        if not self.stuck:
            self.muted = on


def on(device):
    clock = {"t": 0.0}
    return Sound(device, sleep=lambda s: clock.__setitem__("t", clock["t"] + s), clock=lambda: clock["t"])


def do(said, device, **how):
    return on(device).do(gestures.parse(said, "fr"), **how)


def ends(moved):
    return moved.kind, round(moved.now.points), moved.now.muted


# said, from, to
@pytest.mark.parametrize("said, start, end", [
    ("baisse le son", 50, 38), ("baisse un peu le son", 50, 44), ("baisse beaucoup le son", 80, 55), ("monte le son", 50, 62), ("monte le son", 95, 100),
    ("baisse le son", 20, 10), ("baisse beaucoup le son", 30, 15), ("baisse un peu le son", 8, 4),   # never below half of it
    ("baisse le son", 6, 0), ("baisse un peu le son", 5, 0),
    ("baisse le son de 30", 40, 10), ("baisse le son de 12", 14, 2), ("baisse le son de 30", 20, 0),   # a number said wins
    ("mets le son à 30", 80, 30), ("mets le son à fond", 80, 100), ("mets le son à 0", 40, 0),
])
def test_where_a_gesture_takes_the_volume(said, start, end):
    assert ends(do(said, Device(start))) == ("done", end, False)


def test_already_there():
    for said, device in [("baisse le son", Device(0)), ("monte le son", Device(100)), ("mets le son à 30", Device(30.2)), ("coupe le son", Device(muted=True)),
                         ("remets le son", Device(50)), ("monte le son", Device(120))]:   # Linux goes above 100: louder never lowers it
        moved = do(said, device)
        assert moved.kind == "same" and device.orders == [], said


def test_an_output_without_a_volume():
    device = Device(None, None)
    for said in ("baisse le son", "coupe le son", "remets le son", "mets le son à 30"):
        assert do(said, device).kind == "cannot" and device.orders == []


def test_it_is_read_again_and_nothing_is_claimed_that_did_not_move():
    assert do("baisse le son", Device(50, stuck=True)).kind == "failed"
    assert do("coupe le son", Device(50, stuck=True)).kind == "failed"
    assert do("baisse un peu le son", Device(50, stuck=True)).kind == "failed"       # near what was asked, and yet it did not move
    assert ends(do("baisse le son", Device(50, late=5))) == ("done", 38, False)      # a headset that takes its time
    assert do("baisse le son", Device(50, late=50)).kind == "failed"                 # 300 ms at most
    assert ends(do("baisse le son", Device(50, step=6.25))) == ("done", 38, False)   # 37.5: the value read, not the one asked
    assert ends(do("mets le son à 30", Device(25, step=12.5))) == ("done", 25, False)   # as near as this device goes
    assert do("mets le son à 30", Device(80, stuck=True)).kind == "failed"


def test_a_device_that_refuses_the_order_failed_and_one_that_cannot_be_read_is_nobody_s_failure():
    device = Device(50)
    device.set = lambda points: (_ for _ in ()).throw(OSError("refused"))
    assert do("baisse le son", device).kind == "failed"
    device.read = lambda: (_ for _ in ()).throw(OSError("gone"))
    with pytest.raises(OSError):   # nothing was touched: the caller may give the request to the model
        do("baisse le son", device)


def test_silence_then_the_sound_back():
    device = Device(80)
    hands = on(device)
    assert ends(hands.do({"do": "sound", "act": "mute"})) == ("done", 80, True)
    assert ends(hands.do({"do": "sound", "by": -12})) == ("done", 68, True)       # lower, and still silent
    assert ends(hands.do({"do": "sound", "act": "unmute"}, free=False)) == ("done", 68, False)
    for said in ("plus fort", "remets le son"):   # the user's own level, whatever the limit of a raise
        assert ends(do(said, Device(80, muted=True), free=False)) == ("done", 80, False)


def test_an_output_with_no_mute_goes_to_zero_and_comes_back():
    device = Device(64, None)
    hands = on(device)
    assert ends(hands.do({"do": "sound", "act": "mute"})) == ("done", 0, None)
    assert ends(hands.do({"do": "sound", "act": "unmute"}, free=False)) == ("done", 64, None)
    assert ends(on(Device(0, None)).do({"do": "sound", "act": "unmute"}, free=False)) == ("done", 30, None)   # never heard above 0
    assert ends(on(Device(0)).do({"do": "sound", "by": 12}, free=False)) == ("done", 30, False)


def test_a_muted_output_is_set_before_it_is_heard_again():
    device = Device(90, muted=True)
    assert ends(do("mets le son à 20", device)) == ("done", 20, False)
    assert device.orders == [20, "unmute"]


def test_a_raise_nobody_confirmed_stops_25_points_higher_and_is_finished_later():
    device = Device(5)
    hands = on(device)
    first = hands.do({"do": "sound", "to": 50}, free=False)
    assert ends(first) == ("done", 30, False) and first.goal == 50
    end = hands.finish(first)
    assert ends(end) == ("done", 50, False) and end.goal is None
    assert ends(hands.back(end)) == ("done", 5, False)                    # before all of it
    assert do("monte le son", Device(50), free=False).goal is None        # 12 points: nothing was cut
    assert do("baisse le son", Device(50), free=False).goal is None
    muted = do("mets le son à 50", Device(80, muted=True), free=False)    # silent counts as 0
    assert ends(muted) == ("done", 25, False) and muted.goal == 50


def test_a_cut_raise_corrected_upwards_still_goes_to_its_end():
    device = Device(10)
    hands = on(device)
    first = hands.do({"do": "sound", "to": 50}, free=False)                       # « à cinquante »
    second = hands.do({"do": "sound", "to": 55}, free=False, instead_of=first)    # « …cinq »: it is at 35 already
    assert ends(second) == ("same", 35, False) and second.goal == 55
    assert ends(hands.finish(second)) == ("done", 55, False)
    first = hands.do({"do": "sound", "to": 100}, free=False)
    assert ends(hands.back(hands.do({"do": "sound", "to": 90}, free=False, instead_of=first))) == ("done", 55, False)


def test_the_level_of_one_output_is_never_given_to_another():
    device = Device(80, None)
    hands = on(device)
    hands.look()
    device.output, device.points = "earbuds", 0
    assert ends(hands.do({"do": "sound", "by": 6}, free=False)) == ("done", 30, None)   # their own level is not known
    device.points = 20
    hands.do({"do": "sound", "act": "mute"})
    device.output, device.points = "speakers", 100
    half = hands.do({"do": "sound", "to": 50})
    device.output, device.points = "earbuds", 0
    assert ends(hands.do({"do": "sound", "act": "unmute"})) == ("done", 20, None)       # known now
    device.points = 50
    assert ends(hands.back(half)) == ("same", 50, None)
    device.output, device.points = "speakers", 5
    cut = hands.do({"do": "sound", "to": 50}, free=False)
    device.output = "earbuds"
    assert ends(hands.finish(cut)) == ("same", 30, None)
    device.points = None
    assert hands.back(cut).kind == hands.finish(cut).kind == "cannot"


def test_a_raise_is_not_finished_over_what_the_user_did_since():
    device = Device(5)
    hands = on(device)
    first = hands.do({"do": "sound", "to": 50}, free=False)
    device.points = 12
    assert ends(hands.finish(first)) == ("same", 12, False)
    whole = hands.do({"do": "sound", "to": 20})
    assert ends(hands.finish(whole)) == ("same", 20, False)   # it was not cut: nothing is done twice


def test_several_calls_of_one_request_share_one_limit():
    device = Device(10)
    hands = on(device)
    first = hands.do({"do": "sound", "by": 20}, free=False)
    again = hands.do({"do": "sound", "by": 20}, free=False, heard=first.before.heard)
    assert ends(again) == ("done", 35, False)


def test_no_puts_it_back_unless_the_user_moved_it():
    device = Device(50)
    hands = on(device)
    assert ends(hands.back(hands.do({"do": "sound", "by": -12}))) == ("done", 50, False)
    assert ends(hands.back(hands.do({"do": "sound", "to": 2}))) == ("done", 50, False)   # no limit: it is the user's own level
    assert ends(hands.back(hands.do({"do": "sound", "act": "mute"}))) == ("done", 50, False)
    done = hands.do({"do": "sound", "by": -12})
    device.points = 45
    assert ends(hands.back(done)) == ("same", 45, False)
    done = hands.do({"do": "sound", "by": -12})
    device.muted = True   # the mute key: « non » is no reason to be heard again
    assert ends(hands.back(done)) == ("same", 33, True)


def test_a_correction_counts_from_before():
    device = Device(50)
    hands = on(device)
    first = hands.do({"do": "sound", "by": -12})
    second = hands.do({"do": "sound", "by": -6}, instead_of=first)
    assert ends(second) == ("done", 44, False) and second.before.points == 50
    assert ends(hands.back(second)) == ("done", 50, False)
    muted = hands.do({"do": "sound", "act": "mute"})
    assert ends(hands.do({"do": "sound", "by": -12}, instead_of=muted)) == ("done", 38, False)   # « non, baisse »: heard again
    low = hands.do({"do": "sound", "to": 10})
    assert ends(hands.do({"do": "sound", "to": 60}, free=False, instead_of=low)) == ("done", 60, False)   # 38 before, so 63 at most
    device.points = 20   # the keys, meanwhile
    assert ends(hands.do({"do": "sound", "by": -6}, instead_of=second)) == ("done", 14, False)


# ── The three systems ────────────────────────────────────────────────────────

class CoreAudio:
    """`has`: the properties of output 80, as Core Audio names them; the ones in `fixed` cannot be set."""

    def __init__(self, fixed=(), **has):
        self.has, self.fixed, self.default = has, fixed, 80

    @staticmethod
    def _name(address):
        assert address.element == 0
        return address.selector.to_bytes(4, "big").decode(), address.scope.to_bytes(4, "big").decode()

    def _mine(self, thing, address):
        name, scope = self._name(address)
        return name if (thing, scope) == (80, "outp") and name in self.has else ""

    def AudioObjectHasProperty(self, thing, address): return bool(self._mine(thing, address))

    def AudioObjectIsPropertySettable(self, thing, address, out):
        out.value = self._mine(thing, address) not in self.fixed
        return 0

    def AudioObjectGetPropertyData(self, thing, address, more, extra, size, out):
        if (thing, *self._name(address)) == (1, "dOut", "glob"):
            out._obj.value = self.default
            return 0
        if not (name := self._mine(thing, address)):
            return 2003332927   # 'who?'
        assert size.value == 4
        out._obj.value = self.has[name]
        return 0

    def AudioObjectSetPropertyData(self, thing, address, more, extra, size, value):
        if not (name := self._mine(thing, address)):
            return 2003332927
        assert size == 4
        self.has[name] = value._obj.value
        return 0


def test_the_mac_reads_and_sets_the_output_that_plays_now():
    audio = CoreAudio(vmvc=0.4, mute=0)
    mac = sound.Mac(audio)
    assert mac.read() == Level(pytest.approx(40, abs=0.01), False, 80)
    mac.set(28)
    mac.mute(True)
    assert mac.read() == Level(pytest.approx(28, abs=0.01), True, 80) and audio.has["mute"] == 1
    assert sound.Mac(CoreAudio()).read() == Level(None, None, 80)   # a DisplayPort screen
    assert sound.Mac(CoreAudio(fixed=("vmvc",), vmvc=1.0)).read() == Level(None, None, 80)
    audio.default = 103   # another output, meanwhile
    assert mac.read() == Level(None, None, 103)
    with pytest.raises(OSError):
        mac.set(50)


def test_linux_speaks_to_wpctl_without_a_shell():
    calls, answer = [], {"out": "Volume: 0.40\n", "code": 0, "name": '  * node.name = "alsa_output.usb"\n'}

    def run(argv, **how):
        if argv[1] == "inspect":   # which output it is: an older wpctl may not say
            return NS(returncode=not answer["name"], stdout=f'id 47, type PipeWire:Interface:Node\n    node.nick = "USB"\n{answer["name"]}', stderr="")
        calls.append(argv)
        assert how["stdin"] == subprocess.DEVNULL and how["env"]["LC_ALL"] == "C" and how["timeout"] == 1 and not how.get("shell")
        return NS(returncode=answer["code"], stdout=answer["out"], stderr="no server")
    wpctl = sound.Linux(run)
    assert wpctl.read() == Level(40.0, False, "alsa_output.usb")
    answer["name"] = ""
    answer["out"] = "Volume: 0.40 [MUTED]\n"
    assert wpctl.read() == Level(40.0, True, None)
    wpctl.set(28.4)
    wpctl.mute(True)
    wpctl.mute(False)
    sink = "@DEFAULT_AUDIO_SINK@"
    assert calls[2:] == [["wpctl", "set-volume", sink, "0.28"], ["wpctl", "set-mute", sink, "1"], ["wpctl", "set-mute", sink, "0"]]
    answer["code"] = 1
    with pytest.raises(OSError):
        wpctl.read()


def test_no_wpctl_no_way_to_the_sound(monkeypatch):
    monkeypatch.setattr(sound.shutil, "which", lambda name: None)
    assert find("linux") is None


F, P = ctypes.CFUNCTYPE, ctypes.c_void_p


def test_windows_calls_the_right_methods_of_the_default_output_and_gives_everything_back():
    """Objects laid out as Windows lays them: a pointer to a table of functions, called by their place in it."""
    state, seen, kept = {"level": 0.4, "mute": 0}, [], []

    def thing(name, **methods):
        def released(this):
            seen.append(f"release {name}")
            return 0
        table = (P * 21)()
        for place, function in {"2": F(ctypes.c_uint32, P)(released), **{key[1:]: value for key, value in methods.items()}}.items():
            kept.append(function)
            table[int(place)] = ctypes.cast(function, P)
        body = P(ctypes.cast(table, P).value)
        kept.extend([table, body])
        return ctypes.addressof(body)

    def give(where, what):
        ctypes.cast(where, ctypes.POINTER(P))[0] = what
        return 0

    def tell(kind, key):
        def read(this, where):
            ctypes.cast(where, ctypes.POINTER(kind))[0] = kind(state[key])
            return 0
        return F(ctypes.c_int32, P, P)(read)

    def take(kind, key):
        def write(this, value, context):
            assert context is None
            state[key] = value
            return 1   # S_FALSE is no failure
        return F(ctypes.c_int32, P, kind, P)(write)
    volume = thing("volume", m7=take(ctypes.c_float, "level"), m9=tell(ctypes.c_float, "level"), m14=take(ctypes.c_int32, "mute"), m15=tell(ctypes.c_int32, "mute"))
    name = ctypes.create_unicode_buffer("{0.0.0}.{speakers}")
    output = thing("output", m5=F(ctypes.c_int32, P, P)(lambda this, where: give(where, ctypes.addressof(name))), m3=F(ctypes.c_int32, P, P, ctypes.c_uint32, P, P)(
        lambda this, iid, where, extra, out: seen.append(ctypes.string_at(iid, 16).hex()) or give(out, volume)))
    enumerator = thing("enumerator", m4=F(ctypes.c_int32, P, ctypes.c_int32, ctypes.c_int32, P)(
        lambda this, flow, role, out: seen.append((flow, role)) or give(out, output)))

    class Ole:
        starts = 0

        def CoInitializeEx(self, reserved, kind):
            self.starts += 1
            return 0

        def CoCreateInstance(self, cls, outer, where, iid, out):
            seen.append(bytes(cls).hex() + bytes(iid).hex())
            return give(ctypes.cast(out, P), enumerator)

        def CoTaskMemFree(self, where):
            seen.append("release name" if where.value == ctypes.addressof(name) else "?")
    ole = Ole()
    hands = sound.Windows(ole)
    assert hands.read() == Level(pytest.approx(40, abs=0.01), False, "{0.0.0}.{speakers}")
    ids = [part for part in seen if isinstance(part, str) and not part.startswith("release")]
    assert ids == ["9503debc2fe57c468e3dc4579291692e" "d26456a91496354fa746de8db63617e6", "822cdf5c1e844645" "97220cf74078229a"]
    assert (0, 1) in seen   # what plays, for films and music
    assert seen.count("release name") == 1 and seen[-3:] == ["release volume", "release output", "release enumerator"]
    hands.set(28)
    hands.mute(True)
    assert hands.read() == Level(pytest.approx(28, abs=0.01), True, "{0.0.0}.{speakers}") and ole.starts == 1   # once for this thread


def test_the_try_puts_the_volume_back_and_prints_the_four_values(monkeypatch, capsys):
    monkeypatch.setattr(sound.time, "sleep", lambda s: None)
    device = Device(40)
    assert sound.main(["--try"], device) == 0
    assert capsys.readouterr().out.split()[:8] == ["before", "40.0,", "asked", "35.0,", "read", "35.0,", "put", "back"] and device.points == 40
    assert sound.main(["--try"], Device(40, stuck=True)) == 1
    assert sound.main(["--try"], Device(None, None)) == 1 and sound.main([], device) == 2
    assert device.orders == [35, 40]   # nothing without --try
