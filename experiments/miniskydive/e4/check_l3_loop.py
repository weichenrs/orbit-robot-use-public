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
