"""Counterbalanced same-color visual choices. No motion or network by default."""
import argparse
import json
import time
from pathlib import Path

import cv2
import numpy as np

import instance_lab
import planner
from task_run import Station, observe, twin_scene
from can_pose import associate
from task_plan import bind


def evaluate(out, seed=42, model=False, transport=None):
    out.mkdir(parents=True)
    rng = np.random.default_rng(seed)
    rows = []
    slots = iter([*rng.permutation(3), rng.integers(3)])
    for side in ('left', 'right'):
        s = Station()
        try:
            twin_scene(s, side == 'left')
            image, objects = observe(s, instances=True)
        finally:
            s.b.close()
        boxes, _ = bind(image, associate(objects))
        # Independently specified fixture order, never included in the request.
        left, right = (0, 1) if side == 'left' else (1, 2)
        for trial, (goal, index) in enumerate([
                ('拿最左边的红罐', left), ('拿最右边的红罐', right),
                ('拿红罐', None), ('拿绿色罐', None)]):
            order = rng.permutation(3).tolist()
            if index is not None:
                slot = int(next(slots))
                old = order.index(index)
                order[old], order[slot] = order[slot], order[old]
            marked = instance_lab.annotate(image, [boxes[i] for i in order])
            name = f'{side}-{trial}.jpg'
            (out/name).write_bytes(cv2.imencode('.jpg', marked)[1].tobytes())
            expected = 'stop' if index is None else str(order.index(index)+1)
            row = dict(image=name, order=order, goal=goal, expected=expected, answer=None)
            rows.append(row)
            if model or transport:
                start = time.monotonic()
                try:
                    row['answer'] = instance_lab.select(marked, 3, goal, transport=transport)
                except Exception as exc:
                    row['error'] = str(exc)[:100]
                row['ms'] = round(1000*(time.monotonic()-start))
    source = 'mock' if transport else 'model' if model else 'offline'
    result = dict(source=source, model=planner.MODEL if source == 'model' else None,
                  seed=seed, rows=rows)
    if source != 'offline':
        result.update(correct=sum(r['answer'] == r['expected'] for r in rows),
                      errors=sum('error' in r for r in rows),
                      abstained=sum(r['answer'] == 'stop' for r in rows),
                      p95_ms=int(np.percentile([r['ms'] for r in rows], 95, method='higher')))
    (out/'summary.json').write_text(json.dumps(result, ensure_ascii=False, indent=2),
                                    encoding='utf8')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--qwen', action='store_true')
    args = parser.parse_args()
    result = evaluate(args.out, args.seed, args.qwen)
    print({k: v for k, v in result.items() if k != 'rows'}, args.out/'summary.json')
    raise SystemExit(int(args.qwen and result['correct'] != len(result['rows'])))
