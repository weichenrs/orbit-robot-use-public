"""Seeded MuJoCo transfers with sensor occlusion. Ground truth is for grading only."""
import argparse
import json
from pathlib import Path
from unittest.mock import patch

import numpy as np

import task_run


def evaluate(out, seed, mode='clear'):
    look = task_run.look
    target = None
    frame_count = 0
    masked = []
    truth = {}

    def sensor(b, angle):
        nonlocal target, frame_count
        frame = look(b, angle)
        frame_count += 1
        if frame_count == 1:
            # Project true cap centers to grade the rightmost red, independently
            # of component order, cap fitting, and the controller's scorer.
            candidates = []
            for key in ('red', 'blue'):
                pos = b.object_pose(key)[:3, 3]+[0, 0, .032]
                cam = frame.T[:3, :3].T @ (pos-frame.T[:3, 3])
                p = frame.K @ cam
                candidates.append((p[0]/p[2], key, p[1]/p[2]))
            target = max(candidates)
        tick = round((frame.t-.048)/.004)
        pos = b.object_pose(target[1])[:3, 3]
        truth[tick] = pos[:2]*1000
        if (mode == 'persistent' and frame_count >= 2 or
                mode == 'brief' and frame_count == 2 or
                mode == 'carry' and 8 <= frame.t < 11):
            cam = frame.T[:3, :3].T @ (pos + [0, 0, .032] - frame.T[:3, 3])
            x, y, z = frame.K @ cam
            u, v = x/z, y/z
            region = (slice(round(v)-25, round(v)+60), slice(round(u)-26, round(u)+26))
            frame.rgb[region] = 0
            frame.depth[region] = 0
            masked.append(frame_count)
        return frame

    with patch.object(task_run, 'look', sensor):
        report = task_run.run('把最右边的红罐移到中央', out, twins='right', seed=seed)
    step = report['steps'][0] if report['steps'] else {}
    selected = step.get('audit_body')
    expected = target[1]
    correct = selected == expected
    frames = step.get('tracking', [])
    key = step.get('selection', {}).get('key')
    missed = sum(key not in f['visible'] for f in frames)
    inferred = [f for f in frames if key in f['inferred']]
    deviations = [float(np.linalg.norm(truth[f['tick']] - np.array(values[key][:2])))
                  for f in frames for values in (f['visible'], f['inferred']) if key in values]
    worst = round(max(deviations), 2) if deviations else None
    stopped = not selected and not any('step' in ev for ev in report['events'])
    passed = (bool(masked) and stopped and '缺失' in report.get('error', '')
              if mode == 'persistent' else
              correct and report['verified'] and worst is not None and worst < 10
              and (mode == 'clear' or bool(masked))
              and (mode != 'carry' or len(inferred) >= 3))
    return dict(seed=seed, mode=mode, expected=expected, selected=selected,
                passed=passed, masked=masked, stopped=stopped, verified=report['verified'],
                error=report.get('error'), mm=step.get('error_mm'), visual_mm=step.get('visual_mm'),
                samples=len(frames), unseen=missed, inferred=len(inferred), worst_mm=worst)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('out', type=Path)
    p.add_argument('--seeds', nargs='+', type=int, default=[0, 1, 2])
    args = p.parse_args()
    args.out.mkdir(parents=True)
    rows = []
    for seed, mode in ([(n, 'clear') for n in args.seeds] +
                       [(args.seeds[0], m) for m in ('brief', 'persistent', 'carry')]):
        row = evaluate(args.out/f'{seed}-{mode}', seed, mode)
        print(row, flush=True)
        rows.append(row)
        (args.out/'summary.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2),
                                            encoding='utf8')
    raise SystemExit(int(not all(r['passed'] for r in rows)))
