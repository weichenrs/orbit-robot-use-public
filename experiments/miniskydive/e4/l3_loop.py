"""English L1–L5 single-round development controller. Only pixels and live audio after Start."""

import argparse
import asyncio
import base64
import functools
import http.server
import io
import itertools
import json
import re
import tempfile
import threading
import time
from pathlib import Path

import numpy as np
from PIL import Image
from skydive_agent.api.skydive_session import resample_pcm16
from skydive_agent.audio.vad import EnergyVAD
from skydive_agent.config import VADConfig
from vosk import KaldiRecognizer, Model, SetLogLevel

from check_l3 import Quiet
from check_loopback import run, stop

BINS = {"A": 1005, "B": 1062, "C": 1120}
WORDS = {"left": "A", "middle": "B", "center": "B", "right": "C"}


def target(text):
    bins = {WORDS[w] for w in re.findall("[a-z]+", text.lower()) if w in WORDS}
    return next(iter(bins)) if len(bins) == 1 else None


class Intercom:
    def __init__(self, model, log):
        self.log = log
        self.model = model
        self.frame = 0
        self.started = 0
        self.last = time.monotonic()
        self.heard = []
        self.ready = asyncio.Event()
        self.recording = False
        self.flash = None

    def decode(self, pcm):
        rec = KaldiRecognizer(
            self.model,
            16000,
            json.dumps(
                [
                    "[unk]",
                    "keep the gripper closed",
                    "left",
                    "right",
                    "middle",
                    "center",
                    "bin",
                    "place this one in the",
                    "then use the original rule",
                    "hang on",
                    *(
                        ["watch the flash pick the flashing one first"]
                        if self.flash
                        else []
                    ),
                ]
            ),
        )
        rec.AcceptWaveform(pcm)
        return json.loads(rec.FinalResult())["text"]

    async def read(self, env):
        vad = EnergyVAD(
            VADConfig(
                backend="energy",
                sample_rate=16000,
                start_ms=60,
                hangover_ms=400,
                speech_dbfs=-40,
                streaming_partial=False,
            )
        )
        proc = await asyncio.create_subprocess_exec(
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

        async def finish(i, pcm):
            text = await asyncio.to_thread(self.decode, pcm)
            self.heard.append((i, text))
            self.log("final", i, text)

        try:
            async with asyncio.TaskGroup() as tg:
                while True:
                    raw = await asyncio.wait_for(proc.stdout.readexactly(1920), 5)
                    self.frame += 1
                    self.last = time.monotonic()
                    if self.frame == 25:
                        self.ready.set()
                    for ev in vad.feed(resample_pcm16(raw, 24000, 16000)):
                        if ev.kind == "speech_start":
                            self.started += 1
                            self.recording = True
                            self.log("voice-start", self.started, self.frame)
                        if ev.kind == "speech_end":
                            self.recording = False
                            tg.create_task(finish(self.started, ev.pcm))
        finally:
            await stop(proc)

    def check_capture(self):
        if time.monotonic() - self.last > 1:
            raise RuntimeError("capture stalled")

    def ready_for_grasp(self, seen):
        """A turn boundary requires a new screen after any overlapping utterance."""
        self.check_capture()
        return (
            not self.recording
            and self.started == seen
            and (not seen or any(i == seen for i, _ in self.heard))
        )

    def flash_only(self, before, text):
        # The separate flash warning carries no bin instruction. Reject mixed,
        # incomplete or unknown transcripts rather than guessing from keywords.
        return (
            self.flash is not None
            and self.started == before + 1
            and bool(
                re.fullmatch(
                    r"watch the flash pick (?:the )?(?:flashing )?one first", text or ""
                )
            )
        )

    async def open_empty(self, before, key, shot=None):
        self.check_capture()
        if self.started != before or self.recording:
            if not self.flash or shot is None or self.started != before + 1:
                raise RuntimeError("voice without hold")
            end = time.monotonic() + 6
            while not self.ready_for_grasp(before + 1):
                if self.started != before + 1 or time.monotonic() >= end:
                    raise RuntimeError("unresolved voice without hold")
                await asyncio.sleep(0.04)
            text = next(t for i, t in self.heard if i == before + 1)
            if (
                not self.flash_only(before, text)
                or holding(await shot())
                or not self.ready_for_grasp(before + 1)
            ):
                raise RuntimeError("uncertain empty gripper")
            self.log("empty confirmed after flash warning")
        await key("Space")

    async def destination(self, before, normal):
        end = time.monotonic() + 18
        while time.monotonic() < end:
            self.check_capture()
            if not self.recording:
                if self.started == before:
                    return normal
                # Sequence IDs follow speech onset, not ASR completion order.
                latest = next(
                    (text for i, text in self.heard if i == self.started), None
                )
                if self.flash_only(self.started - 1, latest):
                    if self.started == before + 1:
                        return normal
                    # A standalone flash notice may follow a bin change
                    # while the same object is still held. Never skip a
                    # missing or ambiguous preceding final.
                    latest = next(
                        (text for i, text in self.heard if i == self.started - 1), None
                    )
                if latest and target(latest):
                    return target(latest)
            await asyncio.sleep(0.04)
        raise RuntimeError("Unresolved speech while holding. Keep gripper closed.")


def masks(crop, yellow=False):
    r, g, b = crop.transpose(2, 0, 1)
    result = {
        "red": ((r > 125) & (r > g + 50) & (r > b + 50)),
        "green": ((g > 100) & (g > r + 50) & (g > b + 30)),
        "blue": ((b > 125) & (b > g + 45) & (b > r + 45)),
    }

    if yellow:
        result["yellow"] = (
            (r > 145) & (g > 115) & (g > b + 45) & (r > b + 70) & (r < g + 95)
        )
        result["red"] &= ~result["yellow"]
    return result


def color(crop, yellow=False):
    counts = {name: mask.sum() for name, mask in masks(crop, yellow).items()}
    winner = max(counts, key=counts.get)
    return winner if counts[winner] > 20 else None


def chart(a, level=3):
    plates = [(283, 654, "A"), (451, 658, "B"), (621, 661, "C")]
    if level == 5:
        mapping = {}
        for x, y, letter in plates:
            for name, mask in masks(a[y - 7 : y + 8, x - 13 : x + 23], True).items():
                if mask.sum() > 18:
                    if name in mapping:
                        return None
                    mapping[name] = letter
        if len(mapping) == 4 and len(set(mapping.values())) == 3:
            return mapping
        return None
    d = {color(a[y - 5 : y + 6, x - 6 : x + 7]): letter for x, y, letter in plates}
    if level == 1:
        if set(d) == {"red", "blue", None}:
            del d[None]
            return d
    elif set(d) == {"red", "blue", "green"}:
        return d


def holding(a):
    r, g, b = a[741:768, 926:1200].T
    return ((r > 175) & (g > 115) & (r > b + 80) & (g > b + 50)).sum() > 60


def aligned(a):
    r, g, b = a[150:300, 1010:1160].T
    return ((g > 155) & (g > r + 70) & (g > b + 35) & (b > 102) & (b < 202)).sum() > 340


def retry_station(a, station, level):
    """Allow a single downstream interception on the slower belts."""
    if level not in (1, 2) or station + 65 > 1163:
        return None
    # Ignore the jaws and the blue robot body outside the belt.
    if color(a[455:475, station + 10 : station + 36]):
        return station + 65
    return None


class FlashPair:
    def __init__(self, yellow=False):
        self.yellow = yellow
        self.side = None
        self.handled = False
        self.last_pair = None

    def observe(self, belt):
        if self.side:
            return

        def groups(mask):
            hot = np.flatnonzero(mask.sum(axis=0) >= 4)
            for group in np.split(hot, np.where(np.diff(hot) > 2)[0] + 1):
                if 5 <= len(group) <= 14:
                    yield int(np.median(group))

        # Track two same-color blobs before accepting a flash. Otherwise the
        # white hand near a single part can look like another bright part.
        for name, mask in masks(belt, self.yellow).items():
            centers = list(groups(mask))
            for x, y in itertools.pairwise(centers):
                if 20 <= y - x <= 26:
                    self.last_pair = (x, y, name)
                    return
        if self.last_pair is None:
            return
        rear, front, tag = self.last_pair
        for x in groups(belt.min(axis=2) > 170):
            for old, delta, side in ((rear, 23, "rear"), (front, -23, "front")):
                y = x + delta
                if (
                    -2 <= x - old <= 19
                    and 5 <= y < belt.shape[1] - 5
                    and color(belt[:, y - 5 : y + 6], self.yellow) == tag
                ):
                    self.side = side
                    return

    def at_pair(self, a, station, placed):
        if self.handled:
            return False
        if self.last_pair is None:
            return placed >= 3
        tag = self.last_pair[2]
        # A delayed resume cue may let an earlier part pass the gripper.
        # Check the two neighbors instead of relying solely on deposit count.
        if color(a[150:324, 1010:1150], self.yellow) != tag:
            return False
        return placed >= 3 or any(
            color(a[455:475, x : x + 24], self.yellow) == tag
            for x in (station - 36, station + 12)
        )

    def permit(self, a, station):
        if not self.side:
            return False
        if self.side == "front":
            return True
        return bool(color(a[455:475, station + 13 : station + 35], self.yellow))


async def drive(page, voice, log, opts):
    t0 = time.monotonic()
    q = asyncio.Queue(maxsize=1)
    client = await page.context.new_cdp_session(page)

    def pixels(event):
        if voice and voice.flash and voice.started and not voice.flash.side:
            raw = base64.b64decode(event["data"])
            if opts.frames:
                (opts.frames / f"watch-{time.monotonic() - t0:07.3f}.jpg").write_bytes(
                    raw
                )
            belt = Image.open(io.BytesIO(raw)).crop((954, 454, 1036, 475))
            voice.flash.observe(np.array(belt, dtype=np.int16))
            if voice.flash.side:
                log("flash", voice.flash.side)
        if q.full():
            q.get_nowait()
        q.put_nowait((time.monotonic(), event["data"]))
        acknowledgments.create_task(
            client.send("Page.screencastFrameAck", {"sessionId": event["sessionId"]})
        )

    async def shot():
        started = time.monotonic()
        while True:
            timestamp, compressed = await asyncio.wait_for(q.get(), 10)
            if timestamp >= started:
                break
        raw = base64.b64decode(compressed)
        if opts.frames:
            (opts.frames / f"{time.monotonic() - t0:07.3f}.jpg").write_bytes(raw)
        a = np.array(Image.open(io.BytesIO(raw)), dtype=np.int16)
        assert a.shape == (800, 1280, 3)
        return a

    # Stop receiving new frames before draining acknowledgments. Otherwise the
    # download UI can generate a frame while the browser is already closing.
    try:
        async with asyncio.TaskGroup() as acknowledgments:
            client.on("Page.screencastFrame", pixels)
            try:
                await client.send(
                    "Page.startScreencast",
                    {"format": "jpeg", "quality": 85, "everyNthFrame": 1},
                )
                try:
                    await control(page, voice, log, opts, shot, t0)
                except (RuntimeError, KeyError, TimeoutError) as error:
                    log("controller-stop", repr(error))
            finally:
                client.remove_listener("Page.screencastFrame", pixels)
                await client.send("Page.stopScreencast")
    finally:
        await client.detach()


async def drag(mouse, duration):
    await mouse.down()
    try:
        await asyncio.sleep(duration)
    finally:
        await mouse.up()


async def transfer(mouse, voice, before, normal):
    """Recheck the destination before committing each drag and before descent."""
    dest = await voice.destination(before, normal)
    drags = 0
    # Bound repeated changes while the pointer is moving with the button up.
    for _ in range(4):
        await mouse.move(BINS[dest], 531)
        current = await voice.destination(before, normal)
        if current != dest:
            dest = current
            continue
        await drag(mouse, 1.16 if not drags else 1.25)
        drags += 1
        current = await voice.destination(before, normal)
        if current == dest:
            return dest
        if drags == 2:
            raise RuntimeError("target changed during redirect")
        dest = current
    raise RuntimeError("unstable target before drag")


async def control(page, voice, log, opts, shot, t0):
    key = page.keyboard.press
    detect = functools.partial(color, yellow=True) if opts.level == 5 else color

    async def goto(x, y, duration):
        await page.mouse.move(x, y)
        await drag(page.mouse, duration)

    await asyncio.sleep(3)
    while time.monotonic() - t0 < 30:
        rules = chart(await shot(), opts.level)
        if rules:
            break
    else:
        raise RuntimeError("Missing rule card")
    log("rules", rules)
    # L5's shorter entry window needs the wrist aligned before the
    # first part passes. The visible rule card confirms the arena is ready.
    if opts.level == 5:
        await key("q", delay=opts.yaw)
    while time.monotonic() - t0 < 40:
        a = await shot()
        if detect(a[454:475, 960:1020]):
            break
    if opts.level != 5:
        await key("q", delay=opts.yaw)
    station = 1018
    await goto(station, 464, 0.39)
    await key("s", delay=1620)
    count = opts.level + 2
    retried = False
    placed = 0
    while time.monotonic() - t0 < 96 and placed < count:
        before = voice.started
        if not voice.ready_for_grasp(before):
            await asyncio.sleep(0.04)
            continue
        a = await shot()
        if not aligned(a):
            # Anticipate input lag when the leading edge enters the wrist reticle.
            edge_limit = 265 if opts.level == 5 else 252
            edge = detect(a[229:edge_limit, 1040:1120])
            if not edge or edge != detect(a[292:324, 1040:1120]):
                continue
            await asyncio.sleep(0.04)
        if not voice.ready_for_grasp(before):
            continue
        # The flash warning can arrive after a missed pickup. A count of
        # previous deposits cannot identify the pair in that case.
        pair = voice.flash and not voice.flash.handled and (before or placed == 2)
        if opts.level == 5:
            # L5 gives an earlier rerouting cue before its pair arrives.
            pair = voice.flash.at_pair(a, station, placed)
        if pair and not voice.flash.permit(a, station):
            log("wait-pair", voice.flash.side)
            continue
        log("close", before)
        await key("Space")
        await asyncio.sleep(0.07 if opts.level == 5 else 0.13)
        await key("w", delay=770)
        a = await shot()
        if not holding(a):
            a = await shot()
        if not holding(a):
            log("empty")
            await voice.open_empty(before, key, shot)
            intercept = None if retried else retry_station(a, station, opts.level)
            if intercept is not None:
                retried = True
                station = intercept
                log("retry downstream", station)
                await goto(station, 464, 0.78)
            await key("s", delay=1670)
            continue
        if pair:
            voice.flash.handled = True
        c = detect(a[150:290, 1010:1150])
        normal = rules[c]
        log("holding", c, normal, before, voice.started)
        # Allow onset to arrive before starting the transfer.
        await asyncio.sleep(0.35)
        dest = await transfer(page.mouse, voice, before, normal)
        if opts.level < 4:
            await key("s", delay=440)
            await asyncio.sleep(0.2)
        if await voice.destination(before, normal) != dest:
            raise RuntimeError("late change")
        log("open", c, dest, "override" if dest != normal else "normal")
        await key("Space")
        placed += 1
        if placed == count:
            break
        if opts.level == 5:
            await asyncio.sleep(0.35)
            station = (1032, 1139, 1143, 1146, 1172, 1172)[placed - 1]
            await goto(station, 464, 0.96)
            await key("s", delay=1080)
            continue
        if opts.level == 4:
            await asyncio.sleep(0.42)
            station = min(1164, station + (68 if pair else 18 if placed == 1 else 34))
            await goto(station, 464, 1.14)
            await key("s", delay=1250)
            continue
        await asyncio.sleep(0.26)
        await key("w", delay=725)
        # L1 and L2 have wider spacing and a slower belt.
        step = {1: 6, 2: 14, 3: 25}[opts.level]
        station = min(1163, station + (70 if voice.started > before else step))
        await goto(station, 464, 1.14)
        await key("s", delay=1720)
    log("done", placed)


async def play_match(page, env, root, model, play, seconds, guard):
    return await play(env, model)


async def match(opts, model, base):
    start = time.monotonic()

    def log(*args):
        print(round(time.monotonic() - start, 3), *args, flush=True)

    async def prepare(page):
        await page.route(
            "**/*",
            lambda r: r.continue_() if r.request.url.startswith(base) else r.abort(),
        )
        await page.goto(base + "?lang=en")
        for selector in [
            '[href="#robot"]',
            "#choose",
            "#role [data-value=agent]",
            "#mode [data-value=single]",
            f'#level [data-value="{opts.level}"]',
            "#save",
        ]:
            await page.click(selector)

        async def play(env, model):
            voice = Intercom(model, log)
            if opts.level >= 4:
                voice.flash = FlashPair(opts.level == 5)
            async with asyncio.TaskGroup() as tg:
                audio = tg.create_task(voice.read(env))
                await asyncio.wait_for(voice.ready.wait(), 10)
                await page.click("#start")
                log("start")
                await drive(page, voice, log, opts)
                await page.wait_for_selector("#download", timeout=205000)
                async with page.expect_download() as ev:
                    await page.click("#download")
                await (await ev.value).save_as(opts.result)
                audio.cancel()
                log("export", voice.frame)

        return play

    with tempfile.TemporaryDirectory() as tmp:
        await run(Path(tmp), model, prepare, 260, False, listener=play_match)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("model", type=Path)
    parser.add_argument("arena", type=Path)
    parser.add_argument("result", type=Path)
    parser.add_argument("--level", type=int, choices=[1, 2, 3, 4, 5], default=3)
    parser.add_argument("--frames", type=Path)
    parser.add_argument("--yaw", type=int, default=900)
    opts = parser.parse_args()
    if opts.frames:
        opts.frames.mkdir(parents=True, exist_ok=True)
    SetLogLevel(-1)
    model = Model(str(opts.model))
    handler = functools.partial(Quiet, directory=str(opts.arena.resolve()))
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            asyncio.run(match(opts, model, f"http://127.0.0.1:{server.server_port}/"))
        finally:
            server.shutdown()
