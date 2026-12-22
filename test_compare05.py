"""Local-only protocol tests. Server responses here are synthetic."""
import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import compare05 as c
from test_transport import reply


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)/'report'

    def test_missing_model_is_not_zero(self):
        with patch.object(c, 'discover', side_effect=ValueError('offline')):
            self.assertEqual(c.compare(self.out, True, only_c=True), 2)
        report = json.loads((self.out/'summary.json').read_text())
        self.assertNotIn('C', report['groups'])
        self.assertEqual(report['model_status'], 'unavailable')

    def test_local_probe_and_model_selection(self):
        calls = []

        class Handler(BaseHTTPRequestHandler):
            def send(self, data):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(data).encode())

            def do_GET(self):
                self.send({'data': [{'id': 'Qwen-VL-a'}, {'id': 'qwen-vl-b'}]})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                calls.append((self.path, body['model'], self.headers.get('Authorization'),
                              body['messages'][1]['content'][1]['image_url']['url'][:22]))
                self.send(reply(c.PROBES[len(calls)-1][3]))

        with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with self.assertRaises(ValueError):
                    c.discover([server.server_port], None)
                with patch.dict(os.environ, ORBIT_API_KEY='dummy'), patch.object(c.planner, 'MODEL', 'test'):
                    self.out.mkdir()
                    meta = c.preflight([server.server_port], 'Qwen-VL-a', self.out)
                    self.assertEqual(meta['probe_correct'], 6)
                    self.assertEqual(calls, [('/v1/chat/completions', 'Qwen-VL-a', None,
                                              'data:image/jpeg;base64')]*6)
            finally:
                server.shutdown()

    def test_probe_all_failures_block_scoring(self):
        self.out.mkdir()
        with patch.dict(os.environ), patch.object(c.planner, 'MODEL', 'test'), \
             patch.object(c, 'discover', return_value=(8000, 'test')), \
             patch.object(c.planner, 'choose', side_effect=TimeoutError):
            with self.assertRaises(ValueError):
                c.preflight([8000], None, self.out)

    def test_scoring_denominators(self):
        rows = [dict(case=case, passed=case!='occluded', error='', false_success=False,
                     views=[215], decision_ms=[2, 10]) for case in c.CASES]
        m = c.metrics(rows)
        self.assertEqual(m['positive'], [3, 4])
        self.assertEqual(m['refusal'], [2, 2])
        self.assertEqual(m['recovery_cases'], [2, 2])
        self.assertEqual(m['p95_ms'], 10)

    def test_mock_never_in_model_group(self):
        with patch.object(c, 'preflight', return_value={}), patch.object(c, 'run', return_value={'source':'mock'}):
            with self.assertRaisesRegex(ValueError, '来源'):
                c.compare(self.out, True, only_c=True)
