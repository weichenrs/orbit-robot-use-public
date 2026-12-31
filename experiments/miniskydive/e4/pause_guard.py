"""Experimental bounded pause for the pinned MiniSkydive dry-run session."""

import asyncio


async def cancel_stalled(runtime, active_task, budget=4.0):
    """Cancel this turn only if neither a resume nor a replacement arrived."""
    if active_task is None:
        return False
    try:
        await asyncio.wait_for(runtime._resume_event.wait(), timeout=budget)
        return False
    except TimeoutError:
        if (
            runtime._active_task is active_task
            and not active_task.done()
            and not runtime._resume_event.is_set()
        ):
            await runtime.stop_current(reason="speech_pause_budget")
            return True
        return False
