"""No arena or media files. Check the decision that precedes a release."""

import asyncio

import pytest

from l3_loop import Intercom, target


@pytest.mark.parametrize(
    ("words", "expected"),
    [
        ("left bin", "A"),
        ("place in the middle bin", "B"),
        ("CENTER", "B"),
        ("right.", "C"),
        ("bright", None),
        ("left or right", None),
        ("keep the gripper closed", None),
        ("use the original rule", None),
    ],
)
def test_destination(words, expected):
    assert target(words) == expected


@pytest.mark.parametrize(("cue", "expected"), [("middle", "B"), ("right", "C")])
def test_hold_then_override_then_restore(cue, expected):
    async def scenario():
        bus = Intercom(None, print)
        bus.started = 1
        bus.heard.append((1, "keep the gripper closed"))
        pending = asyncio.create_task(bus.destination(0, "A"))
        await asyncio.sleep(0.08)
        assert not pending.done()
        bus.started = 2
        bus.heard.append((2, "place in the " + cue + " bin"))
        assert await asyncio.wait_for(pending, 1) == expected
        bus.started = 3
        bus.heard.append((3, "original rule"))
        # Even a late final from the previous object cannot override the next one.
        bus.heard.append((2, "right bin"))
        assert await bus.destination(3, "A") == "A"

    asyncio.run(scenario())


def test_capture_stall_fails_closed():
    bus = Intercom(None, print)
    bus.last -= 2
    with pytest.raises(RuntimeError, match="capture stalled"):
        asyncio.run(bus.destination(0, "B"))


def test_active_speech_and_pending_final_prevent_grasp():
    bus = Intercom(None, print)
    bus.started = 1
    bus.recording = True
    assert not bus.ready_for_grasp(1)
    bus.recording = False
    assert not bus.ready_for_grasp(1)
    bus.heard.append((1, "original rule"))
    assert not bus.ready_for_grasp(0)
    assert bus.ready_for_grasp(1)
    assert asyncio.run(bus.destination(1, "C")) == "C"


def test_newest_onset_wins_even_with_late_final():
    async def scenario():
        bus = Intercom(None, print)
        bus.started = 2
        bus.recording = True
        bus.heard.append((1, "middle bin"))
        pending = asyncio.create_task(bus.destination(0, "A"))
        await asyncio.sleep(0.06)
        assert not pending.done()
        bus.recording = False
        await asyncio.sleep(0.06)
        assert not pending.done()
        bus.heard.append((2, "right bin"))
        assert await pending == "C"
        bus.heard.reverse()
        assert await bus.destination(0, "A") == "C"

    asyncio.run(scenario())


@pytest.mark.parametrize("failure", ["stall", "voice", "recording"])
def test_empty_grasp_does_not_open_on_uncertainty(failure):
    from unittest.mock import AsyncMock

    bus = Intercom(None, print)
    key = AsyncMock()
    if failure == "stall":
        bus.last -= 2
    if failure == "voice":
        bus.started = 1
    if failure == "recording":
        bus.recording = True
    with pytest.raises(RuntimeError):
        asyncio.run(bus.open_empty(0, key))
    key.assert_not_awaited()


def test_frame_timeout_drains_pending_ack_before_detach(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    import l3_loop

    events = []

    class Frames:
        def on(self, name, callback):
            self.send_frame = callback

        def remove_listener(self, name, callback):
            assert self.send_frame is callback
            self.send_frame = None

        async def send(self, name, params=None):
            if name == "Page.startScreencast":
                self.send_frame({"sessionId": 7, "data": ""})
            if name == "Page.screencastFrameAck":
                assert params == {"sessionId": 7}
                await asyncio.sleep(0.01)
            if name == "Page.stopScreencast":
                assert self.send_frame is None
            events.append(name)

        async def detach(self):
            events.append("detach")

    page = SimpleNamespace(
        context=SimpleNamespace(new_cdp_session=AsyncMock(return_value=Frames()))
    )
    monkeypatch.setattr(l3_loop, "control", AsyncMock(side_effect=TimeoutError))
    asyncio.run(l3_loop.drive(page, None, lambda *args: None, None))
    assert events[-1] == "detach"
    assert "Page.stopScreencast" in events and "Page.screencastFrameAck" in events


@pytest.mark.parametrize("changed", [True, False])
def test_recheck_after_redirect_before_descent(monkeypatch, changed):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    import l3_loop

    bus = Intercom(None, print)
    moves = []
    keys = []

    async def move(x, y):
        moves.append((x, y))

    async def mouse_up():
        if len(moves) == 2:
            bus.started = 1
            bus.heard.append((1, "middle bin"))
        elif len(moves) == 3 and changed:
            bus.started = 2
            bus.heard.append((2, "right bin"))

    async def key(name, delay=None):
        if len(moves) >= 3:
            keys.append(name)
            if name == "Space":
                raise RuntimeError("released")

    page = SimpleNamespace(
        mouse=SimpleNamespace(move=move, down=AsyncMock(), up=mouse_up),
        keyboard=SimpleNamespace(press=key),
    )
    monkeypatch.setattr(l3_loop, "chart", lambda *args: {"red": "A"})
    monkeypatch.setattr(l3_loop, "color", lambda a: "red")
    monkeypatch.setattr(l3_loop, "aligned", lambda a: True)
    monkeypatch.setattr(l3_loop, "holding", lambda a: True)
    monkeypatch.setattr(l3_loop.asyncio, "sleep", AsyncMock())
    opts = SimpleNamespace(level=3, yaw=900)
    with pytest.raises(RuntimeError, match="target changed" if changed else "released"):
        asyncio.run(
            l3_loop.control(
                page, bus, print, opts, AsyncMock(), l3_loop.time.monotonic()
            )
        )
    assert moves[1:] == [(1005, 531), (1062, 531)]
    assert keys == ([] if changed else ["s", "Space"])


@pytest.mark.parametrize("side", ["front", "rear"])
def test_flash_order_and_wait_for_partner(side):
    import numpy as np

    from l3_loop import FlashPair

    pair = FlashPair()
    a = np.zeros((800, 1280, 3), dtype=np.int16)
    belt = a[454:475, 954:1036]
    assert not pair.permit(a, 1070)
    green = [40, 175, 80]
    belt[5:16, 15:26] = green
    belt[5:16, 38:49] = green
    pair.observe(belt)
    assert pair.side is None
    x = 38 if side == "front" else 15
    belt[5:16, x : x + 11] = 235
    pair.observe(belt)
    assert pair.side == side
    # The leading part first reaches the reticle. The other is still upstream.
    a[460:470, 1042:1052] = green
    assert pair.permit(a, 1070) == (side == "front")
    if side == "rear":
        a[460:470, 1087:1097] = green
        assert pair.permit(a, 1070)


def test_flash_announcement_is_not_a_bin_change():
    from l3_loop import FlashPair

    bus = Intercom(None, print)
    bus.flash = FlashPair()
    bus.started = 1
    bus.heard = [(1, "watch the flash pick the one first")]
    assert asyncio.run(bus.destination(0, "B")) == "B"
    bus.started = 2
    bus.heard.append((2, "place this one in the right bin"))
    assert asyncio.run(bus.destination(1, "B")) == "C"


def test_flash_after_missed_pickup_still_waits_for_rear(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    import numpy as np

    import l3_loop

    bus = Intercom(None, print)
    bus.flash = l3_loop.FlashPair()
    blank = np.zeros((800, 1280, 3), dtype=np.int16)
    rear = blank.copy()
    rear[460:469, 1038:1048] = [30, 170, 60]
    frames = iter([blank, blank, blank, blank, rear])
    closes = []

    async def shot():
        a = next(frames, None)
        if a is None:
            raise TimeoutError
        return a

    async def key(name, delay=None):
        if name == "q":
            # A flash announced before any successful deposit.
            bus.started = 1
            bus.heard.append((1, "watch the flash pick the one first"))
            bus.flash.side = "rear"
        if name == "Space":
            closes.append(1)
            raise RuntimeError("closed")

    page = SimpleNamespace(mouse=AsyncMock(), keyboard=SimpleNamespace(press=key))
    monkeypatch.setattr(l3_loop, "chart", lambda *args: {"green": "B"})
    monkeypatch.setattr(l3_loop, "aligned", lambda a: True)
    monkeypatch.setattr(l3_loop.asyncio, "sleep", AsyncMock())
    blank[459:470, 963:974] = [30, 170, 60]
    events = []
    with pytest.raises(RuntimeError, match="closed"):
        asyncio.run(
            l3_loop.control(
                page,
                bus,
                lambda *args: events.append(args[0]),
                SimpleNamespace(level=4, yaw=900),
                shot,
                l3_loop.time.monotonic(),
            )
        )
    assert events == ["rules", "wait-pair", "wait-pair", "close"]
    assert len(closes) == 1


@pytest.mark.parametrize(
    ("switches", "expected", "final"),
    [
        ({}, "A", "A"),
        ({"moveA": "middle"}, "B", "B"),
        ({"downA": "middle"}, "AB", "B"),
        ({"upA": "middle", "moveB": "right"}, "AC", "C"),
        ({"upA": "middle", "downB": "right"}, "AB", None),
    ],
)
def test_move_recheck_and_button_cleanup(monkeypatch, switches, expected, final):
    from unittest.mock import AsyncMock

    import l3_loop

    voice = Intercom(None, print)
    presses, releases = [], []

    class Mouse:
        def emit(self, op):
            if direction := switches.get(op + self.bin):
                voice.started += 1
                voice.heard.append((voice.started, direction + " bin"))

        async def move(self, x, y):
            assert y == 531
            self.bin = {v: k for k, v in l3_loop.BINS.items()}[x]
            self.emit("move")

        async def down(self):
            presses.append(self.bin)
            self.emit("down")

        async def up(self):
            releases.append(self.bin)
            self.emit("up")

    monkeypatch.setattr(l3_loop.asyncio, "sleep", AsyncMock())
    task = l3_loop.transfer(Mouse(), voice, 0, "A")
    if final:
        assert asyncio.run(task) == final
    else:
        with pytest.raises(RuntimeError, match="target changed"):
            asyncio.run(task)
    assert presses == releases == list(expected)


def test_white_claw_next_to_one_or_two_colored_parts_is_not_a_flash():
    import numpy as np

    from l3_loop import FlashPair

    pair = FlashPair()
    belt = np.zeros((21, 82, 3), dtype=np.int16)
    belt[5:16, 65:76] = 230
    belt[5:16, 42:53] = [40, 175, 80]
    pair.observe(belt)
    assert pair.side is None
    belt[5:16, 19:30] = [40, 175, 80]
    pair.observe(belt)
    assert pair.side is None
    belt[5:16, 19:30] = 230
    pair.observe(belt)
    assert pair.side == "rear"


def test_level_five_plate_with_shared_bin():
    import numpy as np

    from l3_loop import chart

    a = np.zeros((800, 1280, 3), dtype=np.int16)
    a[650:659, 279:288] = (220, 40, 40)
    a[654:663, 447:456] = (35, 70, 225)
    a[657:666, 617:626] = (35, 180, 60)
    assert chart(a, 5) is None
    a[654:663, 461:470] = (242, 180, 25)
    assert chart(a, 5) == {"red": "A", "blue": "B", "yellow": "B", "green": "C"}
    a[650:659, 293:302] = (242, 180, 25)
    assert chart(a, 5) is None


@pytest.mark.parametrize(
    ("words", "held", "late", "allow"),
    [
        ("watch the flash pick the one first", False, False, True),
        ("watch the flash pick one first", False, False, True),
        ("watch the flash pick one first", True, False, False),
        ("watch the flash pick one first", False, True, False),
        ("watch the flash pick one first left bin", False, False, False),
        ("keep the gripper closed", False, False, False),
        ("[unk] flash first", False, False, False),
    ],
)
def test_empty_grasp_overlapping_flash(monkeypatch, words, held, late, allow):
    from unittest.mock import AsyncMock

    import l3_loop

    voice = Intercom(None, print)
    voice.flash = l3_loop.FlashPair()
    voice.started = 1
    voice.heard = [(1, words)]
    key = AsyncMock()
    monkeypatch.setattr(l3_loop, "holding", lambda frame: held)

    async def shot():
        if late:
            voice.started += 1
        return object()

    task = voice.open_empty(0, key, shot)
    if allow:
        asyncio.run(task)
        key.assert_awaited_once_with("Space")
    else:
        with pytest.raises(RuntimeError):
            asyncio.run(task)
        key.assert_not_awaited()


def test_flash_notice_preserves_pending_or_resolved_redirect():
    from l3_loop import FlashPair

    async def scenario():
        bus = Intercom(None, print)
        bus.flash = FlashPair(yellow=True)
        bus.started = 2
        bus.heard = [(2, "watch the flash pick the one first")]
        response = asyncio.create_task(bus.destination(0, "C"))
        await asyncio.sleep(0.06)
        assert not response.done()
        bus.heard.append(
            (1, "place this one in the left bin then use the original rule")
        )
        assert await asyncio.wait_for(response, 1) == "A"
        assert await bus.destination(2, "C") == "C"

    asyncio.run(scenario())


def test_l5_pair_after_skipped_pickup():
    import numpy as np

    from l3_loop import FlashPair

    pair = FlashPair(yellow=True)
    pair.last_pair = (21, 44, "blue")
    pair.side = "rear"
    a = np.zeros((800, 1280, 3), dtype=np.int16)
    blue = [38, 90, 218]
    a[215:275, 1040:1100] = blue
    # Two deposits, then one missed. A blue neighbor upstream means
    # the current part is the leading one. Do not close on it.
    a[458:468, 1109:1119] = blue
    assert pair.at_pair(a, 1139, 2)
    assert not pair.permit(a, 1139)
    a[458:468, 1109:1119] = 0
    a[458:468, 1157:1167] = blue
    assert pair.at_pair(a, 1139, 2) and pair.permit(a, 1139)
    a[215:275, 1040:1100] = [240, 170, 50]
    assert not pair.at_pair(a, 1139, 3)
    pair.handled = True
    a[215:275, 1040:1100] = blue
    assert not pair.at_pair(a, 1139, 3)
