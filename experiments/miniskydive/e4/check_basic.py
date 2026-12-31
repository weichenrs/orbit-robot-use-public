"""Synthetic fixtures for the two single levels without speech cues."""

import numpy as np
import pytest

from audit_basic import audit_basic
from l3_loop import chart, retry_station


def basic(level):
    n = level + 2
    rules = {"blue": "C", "red": "A"}
    if level == 2:
        rules["green"] = "B"
    parts = [{"color": c, "shape": "box"} for c in [*rules, "red"]]
    spec = {
        "level": level,
        "seed": 23,
        "rules": rules,
        "limit": 110 if level == 1 else 130,
    }
    init = dict(items=parts, n=n, **spec)
    events = [dict(type="plan", t=0, reroute=[], **init)]
    final = []
    for i, part in enumerate(parts):
        box = rules[part["color"]]
        final.append(dict(item=i, expected=box, where=box, result="correct", **part))
        for offset, kind in enumerate(("grasp", "lift", "release", "settle")):
            events.append({"item": i, "type": kind, "t": i * 10 + offset + 5})
        events[-1]["where"] = box
    events.append({"type": "end", "t": 42, "score": 1000, "passed": True})
    report = dict(
        items=final,
        checks=[],
        cue=None,
        n=n,
        correct=n,
        seconds=42,
        score=1000,
        pass_=True,
        **spec,
    )
    rows = [{"type": "robot-init", "data": init}]
    rows.extend({"type": "robot-ev", "data": e} for e in events)
    rows.append({"type": "robot-report", "data": {"report": report, "events": events}})
    return dict(
        version="0.5",
        edition="mujoco-wasm",
        id="robot",
        lang="en",
        seed="live-01",
        role="agent",
        events=rows,
        level=level,
        mode="single",
        voided=False,
        score=1000,
        key=f'["robot","en",{level},"single","live-01",0]-mujoco-wasm',
        **{"pass": True},
    )


@pytest.mark.parametrize("level", [1, 2])
def test_basic(level):
    d = basic(level)
    outcome = audit_basic(d)
    assert outcome["pass"] and outcome["correct"] == level + 2
    for bad in (
        dict(d, mode="ladder"),
        dict(d, voided=True),
        dict(d, level=3),
        dict(d, score=990),
    ):
        with pytest.raises(ValueError):
            audit_basic(bad)
    d["events"][-1]["data"]["events"][-2]["where"] = "B"
    with pytest.raises(ValueError, match="placement"):
        audit_basic(d)


def test_card_levels():
    a = np.zeros((800, 1280, 3), dtype=np.int16)
    a[647:662, 276:291, 0] = 220
    a[654:669, 614:629, 2] = 220
    assert chart(a, 1) == {"red": "A", "blue": "C"}
    assert chart(a, 2) is None and chart(a, 3) is None
    a[651:665, 444:459, 1] = 220
    assert chart(a, 2) == chart(a, 3) == {"red": "A", "green": "B", "blue": "C"}
    assert chart(a, 1) is None


def test_retry_requires_visible_object_and_room():
    a = np.zeros((800, 1280, 3), dtype=np.int16)
    a[455:475, 1026:1038, 2] = 220
    assert retry_station(a, 1030, 1) is None
    a[461:469, 1041:1049, :] = [60, 120, 225]
    assert retry_station(a, 1030, 1) == 1095
    assert retry_station(a, 1030, 2) == 1095
    assert retry_station(a, 1030, 3) is None
    a[461:469, 1120:1128, :] = [220, 60, 60]
    assert retry_station(a, 1105, 2) is None


def test_empty_grip_repositions_only_once(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    import l3_loop

    card = np.zeros((800, 1280, 3), dtype=np.int16)
    card[647:662, 276:291, 0] = 220
    card[654:669, 614:629, 2] = 220
    card[459:469, 991:1001, 0] = 220
    ready = card.copy()
    ready[160:190, 1010:1040, :] = [20, 230, 160]
    empty = card.copy()
    empty[460:470, 1030:1040, 0] = 220
    empty[460:470, 1095:1105, 0] = 220
    frames = iter([card, card, ready, empty, empty, ready, empty, empty])

    async def shot():
        frame = next(frames, None)
        if frame is None:
            raise TimeoutError
        return frame

    page = SimpleNamespace(mouse=AsyncMock(), keyboard=AsyncMock())
    voice = l3_loop.Intercom(None, print)
    monkeypatch.setattr(l3_loop.asyncio, "sleep", AsyncMock())
    with pytest.raises(TimeoutError):
        asyncio.run(
            l3_loop.control(
                page,
                voice,
                lambda *args: None,
                SimpleNamespace(level=1, yaw=900),
                shot,
                l3_loop.time.monotonic(),
            )
        )
    assert [c.args for c in page.mouse.move.await_args_list] == [
        (1018, 464),
        (1083, 464),
    ]
    assert [c.args for c in page.keyboard.press.await_args_list].count(("Space",)) == 4
