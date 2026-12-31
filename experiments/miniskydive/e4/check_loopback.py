"""Linux only. Isolated Chromium -> PulseAudio monitor -> MiniSkydive session."""

import argparse
import asyncio
import base64
import itertools
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from unittest.mock import AsyncMock

from playwright.async_api import async_playwright
from skydive_agent.actions.executor import DryRunExecutor
from skydive_agent.agent.runtime import SkyDiveRuntime
from skydive_agent.api.skydive_session import MEDIA_HEADER, SkydiveAppSession
from skydive_agent.audio.asr import ASREvent
from skydive_agent.audio.vad import rms_dbfs
from skydive_agent.config import AppConfig, VADConfig
from skydive_agent.context.history_store import HistoryStore
from vosk import KaldiRecognizer, Model, SetLogLevel

from pause_guard import cancel_stalled


class Speech:
    name = "vosk-local"

    def __init__(self, model):
        self.model = model
        self.finals = []

    def decode(self, pcm, rate):
        rec = KaldiRecognizer(self.model, rate)
        parts = []
        for i in range(0, len(pcm), 1280):
            if rec.AcceptWaveform(pcm[i : i + 1280]):
                parts.append(json.loads(rec.Result())["text"])
        parts.append(json.loads(rec.FinalResult())["text"])
        return " ".join(parts).strip()

    async def transcribe(self, pcm, rate):
        assert rate == 16000
        start = time.monotonic()
        text = await asyncio.to_thread(self.decode, pcm, rate)
        self.finals.append(text)
        return ASREvent(text=text, elapsed_ms=1000 * (time.monotonic() - start))


class Stub:
    last_ttft_ms = 1

    def __init__(self):
        self.calls = []
        self.last_usage = {}
        self.release = asyncio.Event()
        self.sent = asyncio.Event()

    async def stream_fast_action(self, messages):
        self.calls.append(messages)
        if len(self.calls) == 1:
            yield "click 100 100\n"
            await self.release.wait()
            yield "click 200 200\n"
            self.sent.set()
            await asyncio.Event().wait()
        else:
            yield 'done "ok"\n'

    async def aclose(self):
        pass


async def stop(proc):
    if proc.returncode is None:
        proc.terminate()
        await proc.wait()


async def listen(page, env, root, model, play, seconds, guard):
    stub, speech = Stub(), Speech(model)
    cfg = AppConfig(
        vad=VADConfig(
            backend="energy",
            start_ms=60,
            hangover_ms=450,
            speech_dbfs=-40,
            streaming_partial=False,
        )
    )
    cfg.context.runs_dir = str(root)
    cfg.context.persistent_desktop_memory = False
    cfg.agent.dry_run = True
    base = SkyDiveRuntime(
        cfg, llm=stub, asr=speech, history=HistoryStore(root, session_id="probe")
    )
    session = SkydiveAppSession(AsyncMock(), base)
    rt = session.runtime
    rt.executor = DryRunExecutor()
    session.latest_app_frame = session._provide_latest_frame(1)
    await session._start_task("Waiting for speech", source="text")
    while not rt.executor.executed:
        await asyncio.sleep(0.01)
    recorder = await asyncio.create_subprocess_exec(
        "parec",
        "-d",
        "e4.monitor",
        "--raw",
        "--format=s16le",
        "--channels=1",
        "--rate=24000",
        "--latency-msec=40",
        "--process-time-msec=20",
        env=env,
        stdout=asyncio.subprocess.PIPE,
    )
    times, levels, received = [], [], []
    dispatched = []
    paused_at = None
    superseded_at = None

    async def receive(raw):
        kind, sent, number = MEDIA_HEADER.unpack_from(raw)
        assert kind == 2 and len(raw) == MEDIA_HEADER.size + 1920
        assert number == len(received) + 1 and sent == times[number - 1]
        await session.handle_binary(raw)
        received.append(number)
        dispatched.append(time.monotonic())

    watchdog = None
    pause = None
    playback = None
    try:
        for seq in range(1, 25 * seconds + 1):
            pcm = await asyncio.wait_for(recorder.stdout.readexactly(1920), 5)
            times.append(time.monotonic())
            levels.append(rms_dbfs(pcm))
            packet = MEDIA_HEADER.pack(2, times[-1], seq) + pcm
            await receive(packet)
            if seq == 25:
                assert (
                    max(levels) < -70
                    and rt._resume_event.is_set()
                    and not speech.finals
                )
                playback = asyncio.create_task(play(page))
            if playback and playback.done():
                playback.result()
            if not rt._resume_event.is_set() and pause is None:
                pause = seq
                paused_at = time.monotonic()
                if guard:
                    watchdog = asyncio.create_task(cancel_stalled(rt, rt._active_task))
                stub.release.set()
                await asyncio.wait_for(stub.sent.wait(), 1)
            if len(stub.calls) > 1:
                superseded_at = time.monotonic()
                break
        first = next((i for i, x in enumerate(levels, 1) if x >= -40), None)
        intervals = [round(1000 * (b - a), 1) for a, b in itertools.pairwise(times)]
        pause_delay = (
            round(1000 * (paused_at - times[first - 1]))
            if paused_at and first
            else None
        )
        switch_delay = (
            round(1000 * (superseded_at - paused_at))
            if superseded_at and paused_at
            else None
        )
        actions = [c.raw for c in rt.executor.executed]
        print(
            json.dumps(
                {
                    "frames": len(times),
                    "guard_enabled": guard,
                    "guard_cancelled": bool(
                        watchdog and watchdog.done() and watchdog.result()
                    ),
                    "handled": len(received),
                    "silent_peak": round(max(levels[:25]), 1),
                    "peak": round(max(levels), 1),
                    "first": first,
                    "pause": pause,
                    "onset_to_pause_ms": pause_delay,
                    "pause_to_observed_switch_ms": switch_delay,
                    "max_handler_ms": round(
                        max(b - a for a, b in zip(times, dispatched)) * 1000, 1
                    ),
                    "max_gap_ms": max(intervals),
                    "gaps_over_100ms": sum(t > 100 for t in intervals),
                    "elapsed_ms": round(1000 * (times[-1] - times[0])),
                    "finals": speech.finals,
                    "actions": actions,
                    "calls": len(stub.calls),
                }
            ),
            flush=True,
        )
        assert received == list(range(1, len(times) + 1))
        if first is None:
            raise RuntimeError(
                "No above-threshold audio in the capture window. Check grasp opportunity and routing."
            )
        if pause is None:
            raise RuntimeError("Audio received but no soft pause observed.")
        if len(stub.calls) < 2:
            raise RuntimeError(
                "Soft pause observed without a new model turn. Check VAD end and ASR final."
            )
        assert pause > first
        assert "click 200 200" not in actions and actions[0] == "click 100 100"
        assert "click 100 100\n# interrupted by user" in [
            m["content"] for m in stub.calls[1]
        ]
        assert any(text and text in str(stub.calls[1]) for text in speech.finals)
        return speech.finals
    finally:
        if watchdog:
            watchdog.cancel()
            await asyncio.gather(watchdog, return_exceptions=True)
        if playback:
            playback.cancel()
            await asyncio.gather(playback, return_exceptions=True)
        await stop(recorder)
        await rt.aclose()
        await base.aclose()


async def run(root, model, prepare, seconds, guard, listener=listen):
    env = dict(
        os.environ,
        HOME=str(root),
        PULSE_STATE_PATH=str(root),
        PULSE_RUNTIME_PATH=str(root),
        PULSE_SERVER=f"unix:{root}/native",
        PULSE_SINK="e4",
        PULSE_COOKIE=str(root / "cookie"),
    )
    pulse = await asyncio.create_subprocess_exec(
        "pulseaudio",
        "-n",
        "--daemonize=no",
        "--exit-idle-time=-1",
        "--use-pid-file=no",
        "--disable-shm",
        "-L",
        "module-null-sink sink_name=e4 rate=48000 channels=2",
        "-L",
        f"module-native-protocol-unix socket={root}/native auth-anonymous=1 auth-cookie-enabled=0",
        env=env,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        while not (root / "native").exists():
            if pulse.returncode is not None:
                raise RuntimeError("private PulseAudio startup failed")
            await asyncio.sleep(0.02)
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                executable_path=shutil.which("chromium"),
                env=env,
                ignore_default_args=["--mute-audio"],
                args=["--enable-unsafe-swiftshader"],
            )
            try:
                page = await browser.new_page(viewport={"width": 1280, "height": 800})
                play = await prepare(page)
                return await listener(page, env, root, model, play, seconds, guard)
            finally:
                await browser.close()
    finally:
        await stop(pulse)


PHRASE = "please put the blue box on the left"


async def synthetic(page):
    wav = await asyncio.to_thread(
        subprocess.check_output,
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"flite=text='{PHRASE}.':voice=slt",
            "-ar",
            "24000",
            "-ac",
            "1",
            "-f",
            "wav",
            "-",
        ],
    )
    await page.set_content(
        f"""<button onclick="play()">Speak</button><script>
        async function play() {{
          const ctx = new AudioContext();
          const source = ctx.createBufferSource();
          source.buffer = await ctx.decodeAudioData(Uint8Array.from(atob('{base64.b64encode(wav).decode()}'), c=>c.charCodeAt(0)).buffer);
          source.connect(ctx.destination);
          source.start();
        }}</script>"""
    )

    async def play(page):
        await page.click("button")

    return play


def probe(model_dir, prepare=synthetic, seconds=16, guard=False):
    SetLogLevel(-1)
    model = Model(str(model_dir))
    with tempfile.TemporaryDirectory() as tmp:
        return asyncio.run(
            asyncio.wait_for(
                run(Path(tmp), model, prepare, seconds, guard), seconds + 40
            )
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("--guard", action="store_true")
    args = parser.parse_args()
    result = probe(args.model, guard=args.guard)
    if result != [PHRASE]:
        raise SystemExit(f"Unexpected transcript: {result!r}")
