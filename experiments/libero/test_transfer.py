"""Run with python -m unittest. No network, GPU or simulation required."""

import io
import json
import os
import unittest
from unittest.mock import patch

from libagent import Client, NoRedirect, packet, parse


class TransferTests(unittest.TestCase):
    def client(self, profile, base="https://gateway.invalid/v1"):
        with patch.dict(
            os.environ,
            {
                "ORBIT_BASE_URL": base,
                "ORBIT_MODEL": "test",
                "ORBIT_API_KEY": "sentinel",
            },
            clear=True,
        ):
            return Client(profile)

    def test_no_implicit_remote_or_plaintext_credentials(self):
        for url in (
            "",
            "http://gateway.invalid",
            "https://name:pass@example.invalid",
            "https://gateway.invalid/v1?token=private",
        ):
            with self.assertRaises(ValueError):
                self.client("generic", url)
        self.assertEqual(
            self.client("llama", "http://127.0.0.1:8080/v1").url,
            "http://127.0.0.1:8080/v1/chat/completions",
        )
        self.assertIsNone(
            NoRedirect().redirect_request(
                None, None, 302, "", {}, "https://example.invalid"
            )
        )

    def test_provider_profiles(self):
        extras = {
            "qwen": {"enable_thinking": False},
            "deepseek": {"thinking": {"type": "disabled"}},
            "vllm": {"chat_template_kwargs": {"enable_thinking": False}},
            "generic": {},
            "llama": {"cache_prompt": False, "seed": 42},
        }
        for profile, expected in extras.items():
            client = self.client(profile)
            with patch.object(
                client.http,
                "open",
                return_value=io.BytesIO(b'{"choices":[{"message":{"content":"{}"}}]}'),
            ) as opener:
                client.request("json", [])
                req = opener.call_args.args[0]
                self.assertEqual(
                    req.full_url, "https://gateway.invalid/v1/chat/completions"
                )
                self.assertEqual(req.get_header("Authorization"), "Bearer sentinel")
                self.assertNotIn(b"sentinel", req.data)
                body = json.loads(req.data)
                self.assertEqual(
                    {k: body[k] for k in set().union(*extras.values()) if k in body},
                    expected,
                )

    def test_truncation(self):
        client = self.client("generic")
        with (
            patch.object(
                client.http,
                "open",
                return_value=io.BytesIO(
                    b'{"choices":[{"finish_reason":"length","message":{"content":"{"}}]}'
                ),
            ),
            self.assertRaises(RuntimeError),
        ):
            client.request("json", [])

    def test_four_image_order(self):
        client = self.client("deepseek")
        with (
            patch("libagent.secrets.SystemRandom.shuffle"),
            patch.object(
                client,
                "request",
                return_value={
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {"colors": ["yellow", "red", "green", "blue"]}
                                )
                            }
                        }
                    ]
                },
            ) as send,
        ):
            with self.assertRaises(RuntimeError):
                client.probe()
            self.assertEqual(
                sum(p["type"] == "image_url" for p in send.call_args.args[1]), 4
            )

    def test_shared_observations(self):
        robot = {"eef_mm": [1, 2, 3], "finger_gap_mm": 80}
        record = {
            "action": {"tool": "move", "v": [0, 0, 0, -1]},
            "robot": robot,
            "score": "never-send",
            "steps": [{"done": True}],
        }
        a, b = [packet("test", [], robot, m, 0) for m in ("base", "orbit")]
        self.assertEqual(a, b)
        a, b = [packet("test", [record], robot, m, 1) for m in ("base", "orbit")]
        self.assertNotEqual(a, b)
        for p in (a, b):
            self.assertEqual(
                [x["file"] for x in p if x["type"] == "img"],
                ["00-0.png", "00-1.png", "01-0.png", "01-1.png"],
            )
            self.assertNotIn("never-send", str(p))
            self.assertNotIn("done", str(p))

    def test_invalid_actions(self):
        for v in (
            [100, 50, 0, 0, 0],
            [0, 0, 0, 0, 0, 0],
            [0, 0, 0, 0, 0, True],
            [-1, 0, 0, 0, 0, 1],
            [0, 0, 0, 0, float("nan"), 1],
        ):
            with self.assertRaises(ValueError):
                parse(json.dumps({"tool": "point", "v": v}))
        self.assertEqual(parse('{"tool":"move","v":[0,0,30,1]}')["v"][2], 30)


if __name__ == "__main__":
    unittest.main()
