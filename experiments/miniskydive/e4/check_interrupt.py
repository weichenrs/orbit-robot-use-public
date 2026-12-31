"""Offline session dispatch test. No devices, APIs, browser, or game state."""

import asyncio
import copy
import json
from unittest.mock import AsyncMock

import numpy as np
import pytest
from skydive_agent.actions.executor import DryRunExecutor
from skydive_agent.agent.runtime import SkyDiveRuntime
from skydive_agent.api.skydive_session import MEDIA_HEADER, SkydiveAppSession
from skydive_agent.audio.asr import MockASR
from skydive_agent.config import AppConfig, VADConfig
from skydive_agent.context.history_store import HistoryStore

from pause_guard import cancel_stalled


@pytest.mark.parametrize("slow, guard", [(False, False), (True, False), (True, True)])
def test_synthetic_session_interrupt(tmp_path, slow, guard):
    async def run():
        release = asyncio.Event()
        second = asyncio.Event()
        calls = []

        class Model:
            def __init__(self):
                self.last_usage = {}

            last_ttft_ms = 1

            async def stream_fast_action(self, messages):
                calls.append(copy.deepcopy(messages))
                if len(calls) == 1:
                    yield "click 100 100\n"
                    await release.wait()
                    yield "click 200 200\n"
                    second.set()
                    await asyncio.Event().wait()
                else:
                    yield 'done "ok"\n'

            async def aclose(self):
                pass

        class ASR(MockASR):
            async def transcribe(self, pcm, rate):
                assert rate == 16000 and any(pcm)
                if slow:
                    await asyncio.sleep(6.5)
                return await super().transcribe(pcm, rate)

        cfg = AppConfig(
            vad=VADConfig(
                backend="energy",
                start_ms=60,
                hangover_ms=150,
                speech_dbfs=-30,
                streaming_partial=False,
            )
        )
        cfg.context.runs_dir = str(tmp_path)
        cfg.context.persistent_desktop_memory = False
        cfg.agent.dry_run = True
        base = SkyDiveRuntime(
            cfg,
            llm=Model(),
            asr=ASR("改放左边"),
            history=HistoryStore(tmp_path, session_id="test"),
        )
        session = SkydiveAppSession(AsyncMock(), base)
        rt = session.runtime
        rt.executor = DryRunExecutor()
        session.latest_app_frame = session._provide_latest_frame(1)
        await session._start_task("先放右边", source="text")
        while not rt.executor.executed:
            await asyncio.sleep(0.001)
        assert rt._resume_event.is_set()
        for i in range(6):
            t = (i * 960 + np.arange(960)) / 24000
            pcm = (12000 * np.sin(2 * np.pi * 440 * t)).astype("<i2").tobytes()
            await session.handle_binary(MEDIA_HEADER.pack(2, i * 0.04, i + 1) + pcm)
        assert not rt._resume_event.is_set() and not base.asr.calls
        watchdog = None
        if guard:
            watchdog = asyncio.create_task(cancel_stalled(rt, rt._active_task))
        release.set()
        await second.wait()
        await asyncio.sleep(0.02)
        assert [c.raw for c in rt.executor.executed] == ["click 100 100"]
        for i in range(6, 16):
            await session.handle_binary(
                MEDIA_HEADER.pack(2, i * 0.04, i + 1) + bytes(1920)
            )
        while len(calls) < 2:
            await asyncio.sleep(0.001)
        assert base.asr.calls == 1
        if watchdog:
            assert await watchdog
        if slow and not guard:
            # Characterize the pinned upstream timeout. This is an unsafe outcome.
            assert "click 200 200" in [c.raw for c in rt.executor.executed]
            assert "click 200 200" in str(calls[1])
            await rt.aclose()
            await base.aclose()
            return
        assert calls[1][: len(calls[0])] == calls[0]
        marker = "click 100 100\n# interrupted by user"
        assert calls[1][len(calls[0])]["content"] == marker
        assert "改放左边" in str(calls[1]) and "改放左边" not in str(calls[0])
        records = [
            json.loads(line) for line in rt.history.events_path.read_text().splitlines()
        ]
        (hit,) = [e for e in records if e.get("raw") == marker]
        assert [r["raw"] for r in hit["results"] if r["ok"] and r["simulated"]] == [
            "click 100 100"
        ]
        assert "click 200 200" not in str(calls[1]) + str(records) + str(
            rt.executor.executed
        )
        await rt.aclose()
        await base.aclose()

    asyncio.run(asyncio.wait_for(run(), timeout=12))


@pytest.mark.parametrize("event", ["resumed", "replaced", "finished"])
def test_guard_leaves_other_turns_alone(event):
    async def run():
        rt = AsyncMock()
        rt._resume_event = asyncio.Event()
        active = asyncio.create_task(asyncio.sleep(0 if event == "finished" else 1))
        rt._active_task = active
        guard = asyncio.create_task(cancel_stalled(rt, active, budget=0.05))
        await asyncio.sleep(0)
        if event == "resumed":
            rt._resume_event.set()
        if event == "replaced":
            rt._active_task = asyncio.current_task()
        assert not await guard
        rt.stop_current.assert_not_awaited()
        active.cancel()
        await asyncio.gather(active, return_exceptions=True)

    asyncio.run(run())
