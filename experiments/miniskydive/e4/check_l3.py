"""Diagnostic only. After Start the grasp script uses pixels, mouse and keyboard."""

import argparse
import asyncio
import functools
import http.server
import io
import threading
import time
from pathlib import Path

import numpy as np
from PIL import Image

from check_loopback import probe


async def drive(page, yaw_ms):
    t0 = time.monotonic()

    def elapsed():
        return round(time.monotonic() - t0, 3)

    async def shot():
        raw = await page.screenshot(type="jpeg", quality=85)
        frame = np.array(Image.open(io.BytesIO(raw)), dtype=np.int16)
        assert frame.shape == (800, 1280, 3)
        return frame

    key = page.keyboard.press
    await asyncio.sleep(9)
    while elapsed() < 48:
        a = await shot()
        r, g, b = a[454:475, 960:1020].T
        obj = (
            ((r > 140) & (r > g + 60) & (r > b + 70))
            | ((g > 110) & (g > r + 55) & (g > b + 40))
            | ((b > 130) & (b > g + 50) & (b > r + 55))
        )
        if obj.sum() > 25:
            break
        await asyncio.sleep(0.35)
    else:
        return 0
    if yaw_ms:
        await key("q", delay=yaw_ms)
    await key("s", delay=1400)
    held = 0
    while elapsed() < 83 and held < 5:
        a = await shot()
        r, g, b = a[150:300, 1010:1160].T
        green = int(((g > 155) & (g > r + 70) & (g > b + 35) & (b > 102)).sum())
        print("crosshair", elapsed(), green, flush=True)
        if green < 340:
            continue
        await key("Space")
        await asyncio.sleep(0.5)
        await key("w", delay=1650)
        a = await shot()
        r, g, b = a[741:768, 926:1200].T
        yellow = int(((r > 175) & (g > 115) & (r > b + 80) & (g > b + 50)).sum())
        print("lift", elapsed(), "yellow HUD pixels", yellow, flush=True)
        # Release in place to keep the next opportunity in view. No sorting policy.
        if yellow > 60:
            held += 1
            await asyncio.sleep(0.65)
            await key("Space")
            await asyncio.sleep(0.4)
        else:
            await key("Space")
        await key("s", delay=1900)
    print("holding observations", held, flush=True)
    return held


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("arena", type=Path)
    parser.add_argument(
        "--yaw-ms",
        type=int,
        default=1460,
        help="Duration of the Q keypress before descent",
    )
    args = parser.parse_args()
    if not 0 <= args.yaw_ms <= 3000:
        parser.error("Expected yaw duration in [0, 3000] ms")
    if not (args.arena / "index.html").is_file():
        parser.error("Pass the skydive-arena directory")
    handler = functools.partial(Quiet, directory=str(args.arena.resolve()))
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}/"

        async def prepare(page):
            await page.route(
                "**/*",
                lambda r: (
                    r.continue_() if r.request.url.startswith(base) else r.abort()
                ),
            )
            await page.goto(base + "?lang=en")
            for selector in [
                '[href="#robot"]',
                "#choose",
                "#mode [data-value=single]",
                '#level [data-value="3"]',
                "#save",
            ]:
                await page.click(selector)

            async def play(page):
                await page.click("#start")
                await drive(page, args.yaw_ms)

            return play

        try:
            probe(args.model, prepare, seconds=105, guard=True)
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
