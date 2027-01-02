"""Offline dispatch regression for MiniSkydive b7c2c19. Explicit pytest target."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from skydive_agent.actions.executor import DryRunExecutor
from skydive_agent.agent.runtime import SkyDiveRuntime
from skydive_agent.api.skydive_session import SkydiveAppSession
from skydive_agent.audio.asr import MockASR
from skydive_agent.config import AppConfig
from skydive_agent.context.history_store import HistoryStore


@pytest.mark.parametrize("repause", [False, True])
@pytest.mark.parametrize("cancel", [False, True])
def test_dispatch_after_wakeup(tmp_path, repause, cancel):
    async def run():
        release = asyncio.Event()
        parked = asyncio.Event()
        first = "click 100 100"
        second = "click 200 200"

        class Gate(asyncio.Event):
            async def wait(self):
                if not self.is_set():
                    parked.set()
                return await super().wait()

        class Model:
            last_ttft_ms = 1

            def __init__(self):
                self.last_usage = {}

            async def stream_fast_action(self, messages):
                yield first + "\n"
                await release.wait()
                yield second + "\n"
                await asyncio.Event().wait()

            async def aclose(self):
                pass

        cfg = AppConfig()
        cfg.context.runs_dir = str(tmp_path)
        cfg.context.persistent_desktop_memory = False
        cfg.agent.dry_run = True
        base = SkyDiveRuntime(
            cfg, llm=Model(), asr=MockASR("unused"),
            history=HistoryStore(tmp_path, session_id="repause"),
        )
        session = SkydiveAppSession(AsyncMock(), base)
        rt = session.runtime
        rt.executor = DryRunExecutor()
        rt._resume_event = Gate()
        rt.set_soft_pause(False)

        def sent():
            return [cmd.raw for cmd in rt.executor.executed]

        try:
            session.latest_app_frame = session._provide_latest_frame(1)
            await session._start_task("Click twice", source="text")
            while not sent():
                await asyncio.sleep(0.001)
            rt.set_soft_pause(True)
            release.set()
            await parked.wait()
            assert sent() == [first]

            # No scheduling point between wakeup and the next speech onset.
            rt.set_soft_pause(False)
            if repause:
                rt.set_soft_pause(True)
            if cancel:
                rt._cancel_event.set()

            # Observe a bounded interval, well below the 6 s upstream timeout.
            if repause or cancel:
                await asyncio.sleep(0.1)
                assert sent() == [first]
            if repause:
                rt.set_soft_pause(False)
            if cancel:
                await asyncio.sleep(0.1)
                assert sent() == [first]
            else:
                while len(sent()) < 2:
                    await asyncio.sleep(0.001)
                assert sent() == [first, second]
        finally:
            rt._cancel_event.set()
            rt.set_soft_pause(False)
            await rt.aclose()
            await base.aclose()

    asyncio.run(asyncio.wait_for(run(), timeout=5))
