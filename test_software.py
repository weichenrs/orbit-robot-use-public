"""Integration check against an isolated, local studio.py --software instance."""
import json
import os
from urllib.request import Request, urlopen
import cv2
import numpy as np


def check(port):
    root = f'http://127.0.0.1:{port}'

    def get(path):
        with urlopen(root + path, timeout=15) as reply:
            return reply.read()

    def send(**command):
        request = Request(root + '/action', json.dumps(command).encode(),
                          {'Origin': root, 'Content-Type': 'application/json'})
        with urlopen(request, timeout=15) as reply:
            result = json.load(reply)
            assert result['ok'], result

    assert b'createImageBitmap' in get('/render.js')
    for name in ('front', 'side', 'top', 'wide', 'wrist'):
        data = get('/camera/' + name)
        frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        assert frame.shape == (480, 640, 3) and frame.std() > 1, name

    send(op='reset', disturb='once', retry=True)
    send(op='auto', color='red')
    checked_retry = False
    with urlopen(root + '/events', timeout=15) as stream:
        for line in stream:
            if not line.startswith(b'data: '):
                continue
            state = json.loads(line[6:])
            if not checked_retry and state['attempt'] == 2:
                assert get('/camera/front').startswith(b'\xff\xd8')
                checked_retry = True
            if state['phase'] == '放置成功':
                assert checked_retry and state['misses'] == 1 and state['attempt'] == 2
                assert state['stable'] >= 1.3 and state['goal'] < 10
                print('PASS', state['phase'])
                return
            assert state['phase'] != '未完成', state.get('error')
            assert state['t'] < 35, state['phase']
    raise AssertionError('state stream closed')


if __name__ == '__main__':
    check(int(os.environ['ORBIT_TEST_PORT']))
