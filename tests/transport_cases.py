"""Offline compatibility tests. No credentials or remote service are used."""
import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

import numpy as np

import instance_lab
import planner


def reply(content, reason='stop'):
    return {'choices': [{'message': {'content': content}, 'finish_reason': reason}]}


class TransportTest(unittest.TestCase):
    def setUp(self):
        self.requests = []
        requests = self.requests

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                requests.append((self.path, self.headers.get('Authorization'), data))
                if self.path.startswith('/redirect/'):
                    self.send_response(307)
                    self.send_header('Location', '/other')
                    self.end_headers()
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(reply('red')).encode())

            def log_message(self, *args):
                pass

        server = HTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': .01})
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.port = server.server_port
        self.base = f'http://127.0.0.1:{self.port}/gateway/v1/'
        env = patch.dict(os.environ, ORBIT_BASE=self.base, ORBIT_API_KEY='example')
        env.start()
        self.addCleanup(env.stop)

    def test_gateway_prefix_prompt_and_auth(self):
        self.assertEqual(planner.choose(b'jpg', '选红罐'), 'red')
        path, auth, body = self.requests[0]
        self.assertEqual(path, '/gateway/v1/chat/completions')
        self.assertEqual(auth, 'Bearer example')
        self.assertEqual(body['max_tokens'], 8)
        self.assertIn('\n', body['stop'])
        self.assertIn('red', body['messages'][0]['content'])
        self.assertNotIn('structured_outputs', body)

    def test_overrides_do_not_inherit_credentials(self):
        planner.choose(b'jpg', 'red', port=self.port)
        planner.choose(b'jpg', 'red', base_url=self.base + 'alternate')
        planner.choose(b'jpg', 'red', base_url=self.base, key='explicit')
        self.assertEqual([r[1] for r in self.requests], [None, None, 'Bearer explicit'])
        path, _, body = self.requests[0]
        self.assertEqual(path, '/v1/chat/completions')
        self.assertEqual(body['structured_outputs']['choice'], ['red', 'blue', 'gold', 'stop'])

    def test_no_redirect_or_key_in_error(self):
        with self.assertRaisesRegex(ValueError, 'HTTP 307') as result:
            planner.choose(b'x', 'red', base_url=f'http://127.0.0.1:{self.port}/redirect',
                           key='example')
        self.assertNotIn('example', str(result.exception))
        self.assertEqual(len(self.requests), 1)

    def test_numbered_gateway(self):
        image = np.zeros((32, 32, 3), dtype=np.uint8)
        # This mock always replies red. A numbered request must reject that answer.
        with self.assertRaisesRegex(ValueError, '输出不符合约束'):
            instance_lab.select(image, 3, '选第一个', base_url=self.base, key='instance')
        path, auth, body = self.requests[0]
        self.assertEqual((path, auth), ('/gateway/v1/chat/completions', 'Bearer instance'))
        self.assertIn('1,2,3,stop', body['messages'][0]['content'])

    def test_reject_invalid_url(self):
        for url in ['', 'ftp://localhost/v1', 'https://u:p@localhost/v1',
                    'https://localhost/v1?key=x', 'https://localhost/v1#fragment']:
            with self.subTest(url=url), self.assertRaises(ValueError):
                planner.choose(b'x', 'red', base_url=url)
        self.assertFalse(self.requests)

    def test_callable_and_abstention(self):
        image = np.zeros((32, 32, 3), dtype=np.uint8)
        calls = []

        def answer(payload):
            calls.append(payload)
            return reply(' 2\n')

        self.assertEqual(instance_lab.select(image, 2, '选第二个', transport=answer), '2')
        self.assertEqual(instance_lab.select(image, 0, '无目标', transport=answer), 'stop')
        self.assertEqual(len(calls), 1)
        self.assertNotIn('example', json.dumps(calls))
        self.assertEqual(planner.choose(b'x', '蓝', 'blue', transport=lambda _: reply('retry')), 'retry')
        self.assertEqual(planner.choose_option(b'x', '指令', ['1', 'stop'],
                                               transport=lambda _: reply('stop')), 'stop')
        self.assertFalse(self.requests)

    def test_invalid_outputs_do_not_move(self):
        for bad in [reply('red blue'), reply('red.'), reply('red', 'length'),
                    reply('red', None), reply(None), reply('retry'), {},
                    {'choices': []}, {'choices': reply('red')['choices'] * 2}]:
            with self.subTest(response=bad), self.assertRaisesRegex(ValueError, '输出不符合约束'):
                planner.choose(b'x', '红', transport=lambda _: bad)

    def test_late_decision_is_rejected(self):
        with patch('planner.time.monotonic', side_effect=[10., 11.]):
            with self.assertRaises(TimeoutError):
                planner.choose(b'x', '红', transport=lambda _: reply('red'), timeout=.5)


if __name__ == '__main__':
    unittest.main()
