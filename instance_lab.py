"""Offline instance lab. No motion or network by default."""
import argparse
import json
import time
from pathlib import Path

import cv2
import numpy as np
from planner import MODEL, LIMIT, choose_option, validate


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


def select(image, count, goal, port=8000, *, base_url=None, key=None,
           transport=None, timeout=LIMIT):
    if not count:
        return 'stop'
    choices = [str(i+1) for i in range(count)] + ['stop']
    ok, jpg = cv2.imencode('.jpg', image)
    if not ok:
        raise ValueError('候选图编码失败')
    return choose_option(jpg.tobytes(), goal, choices, port=port, base_url=base_url,
                         key=key, transport=transport, timeout=timeout,
                         system='只返回符合任务的直立饮料罐框编号。缺失、遮挡或不唯一返回 stop。')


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
