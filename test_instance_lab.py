import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

import numpy as np
from instance_lab import propose, select


class LabTest(unittest.TestCase):
    def test_same_color_and_choices(self):
        frame = np.zeros((480, 640, 3), np.uint8)
        for x in (100, 300):
            frame[200:250, x:x+32] = (0, 0, 255)
        self.assertEqual(propose(frame), [[100, 200, 32, 50], [300, 200, 32, 50]])
        seen = []
        answers = iter(['2', '3'])

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                seen.append(body['structured_outputs']['choice'])
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(dict(choices=[
                    dict(finish_reason='stop', message=dict(content=next(answers)))])).encode())

        with HTTPServer(('127.0.0.1', 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                self.assertEqual(select(frame, 2, 'right', server.server_port), '2')
                with self.assertRaises(ValueError):
                    select(frame, 2, 'right', server.server_port)
                self.assertEqual(seen, [['1', '2', 'stop']]*2)
            finally:
                server.shutdown()
                thread.join()
        self.assertEqual(select(frame, 0, 'right', 0), 'stop')
