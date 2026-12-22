"""Offline instance lab. No motion or network by default."""
import argparse
import base64
import http.client
import json
import time
from pathlib import Path

import cv2
import numpy as np
from planner import MODEL, LIMIT


def propose(image):
    # Tuned for bundled 640x480 frames. No hue classes.
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (0, 135, 65), (179, 255, 255))
    stats = cv2.connectedComponentsWithStats(mask)[2][1:]
    return sorted([int(x), int(y), int(w), int(h)]
                  for x, y, w, h, area in stats
                  if 23 <= w <= 48 and 32 <= h <= 66 and area > .48*w*h)


def annotate(image, boxes):
    out = image.copy()
    for i, (x, y, w, h) in enumerate(boxes, 1):
        cv2.rectangle(out, (x, y), (x+w, y+h), (180, 255, 160), 2)
        top = max(0, y-22)
        cv2.rectangle(out, (x, top), (x+30, top+20), (22, 30, 40), -1)
        cv2.putText(out, str(i), (x+4, top+16), 0, .55, (180, 255, 160), 1, cv2.LINE_AA)
    return out


def validate(msg, choices):
    answer = msg['message']['content'].strip()
    if msg['finish_reason'] != 'stop' or answer not in choices:
        raise ValueError('Invalid instance response')
    return answer


def select(image, count, goal, port):
    if not count:
        return 'stop'
    choices = [str(i+1) for i in range(count)] + ['stop']
    data = base64.b64encode(cv2.imencode('.jpg', image)[1]).decode()
    payload = dict(model=MODEL, temperature=0, max_tokens=16, stream=False,
                   chat_template_kwargs={'enable_thinking': False},
                   structured_outputs={'choice': choices},
                   messages=[
                       dict(role='system', content='只返回符合任务的直立饮料罐框编号。缺失、遮挡或不唯一返回 stop。'),
                       dict(role='user', content=[
                           dict(type='text', text=goal),
                           dict(type='image_url', image_url=dict(url='data:image/jpeg;base64,'+data))])])
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=LIMIT)
    try:
        conn.request('POST', '/v1/chat/completions', json.dumps(payload),
                     {'Content-Type': 'application/json'})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f'HTTP {response.status}')
        return validate(json.loads(response.read(262144))['choices'][0], choices)
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    parser.add_argument('--qwen', action='store_true')
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--goal', default='拿画面最右边的饮料罐')
    args = parser.parse_args()
    args.output.mkdir()
    root = Path(__file__).resolve().parent
    rows = []
    for name in ['0', '1', '2', '3', 'retry']:
        image = cv2.imdecode(np.frombuffer((root/'samples'/f'{name}.jpg').read_bytes(),
                                           np.uint8), cv2.IMREAD_COLOR)
        boxes = propose(image)
        view = annotate(image, boxes)
        (args.output/f'{name}.jpg').write_bytes(cv2.imencode('.jpg', view)[1].tobytes())
        row = dict(frame=name, xywh=boxes, model=MODEL if args.qwen else None,
                   goal=args.goal if args.qwen else None, answer=None)
        if args.qwen:
            start = time.monotonic()
            try:
                row['answer'] = select(view, len(boxes), args.goal, args.port)
                if time.monotonic()-start >= LIMIT:
                    row['answer'] = None
                    raise TimeoutError('Late response')
            except Exception as exc:
                row['error'] = str(exc)[:100]
            row['ms'] = round(1000*(time.monotonic()-start))
        rows.append(row)
        print(row)
    (args.output/'results.json').write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding='utf8')
    if any('error' in row for row in rows):
        raise SystemExit(1)


def resolve_instance(answer, boxes, detections):
    """Bridge one numbered proposal to one unique RGB-D track, or abstain."""
    for i, (x, y, w, h) in enumerate(boxes, 1):
        if answer != str(i):
            continue
        matches = [key for key, obj in detections.items()
                   if x <= obj['uv'][0] < x+w and y <= obj['uv'][1] < y+h]
        return matches[0] if len(matches) == 1 else 'stop'
    return 'stop'


if __name__ == '__main__':
    main()
