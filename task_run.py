"""Natural-language table transfers on the static MuJoCo workcell."""
import argparse
import json
import math
import time
from pathlib import Path

import cv2
import planner
from control import Station, now
from joint_control import joint_state, start_transfer
from task_plan import decide, recheck, split_goal
from vision import detect, look


def observe(s, angle=215):
    frame = s.b._on_render_thread(look, s.b, angle)
    return cv2.cvtColor(frame.rgb, cv2.COLOR_RGB2BGR), detect(frame, True)


class Task:
    """Only planning runs in a worker. The control thread owns all physics and motion."""
    def __init__(self, s, text, model=False, transport=None, out=None):
        if (not s.cans or getattr(s, 'track', False) or s.active or s.paused
                or getattr(s, 'stage', '') or max(s.force) > .05):
            raise ValueError('请在空闲的饮料罐分拣场景启动')
        self.parts = split_goal(text, model)
        self.model, self.transport, self.out = model, transport, out
        source = ('mock' if transport is not None else 'model') if model else 'local'
        self.report = dict(goal=text, source=source, steps=[], verified=False)
        self.phase = 'observe'
        self.future = None
        self.index = 0

    def cancel(self):
        if self.future:
            self.future.cancel()
        self.phase = 'cancelled'

    def snapshot(self, s, name, angle=215):
        image, det = observe(s, angle)
        if self.out:
            path = self.out / f'{self.index + 1}-{name}.jpg'
            path.write_bytes(cv2.imencode('.jpg', image)[1].tobytes())
        return image, det

    def advance(self, s):
        if s.paused:
            return
        if self.phase == 'cancelled':
            raise ValueError('任务已取消')
        if self.phase == 'observe':
            text = self.parts[self.index]
            s.phase = '任务规划'
            s.error = ''
            s.msg = f'{self.index+1}/{len(self.parts)} · {text}'
            s.log(s.phase, source=self.report['source'], instruction=text)
            image, self.initial = self.snapshot(s, 'before')
            self.record = dict(instruction=text, initial=self.initial)
            self.report['steps'].append(self.record)
            self.started = now()
            self.future = planner.POOL.submit(decide, text, image, self.initial,
                                              self.model, self.transport)
            self.phase = 'planning'
        elif self.phase == 'planning':
            elapsed = now() - self.started
            if elapsed > planner.LIMIT:
                self.cancel()
                raise TimeoutError('任务规划超时，未执行搬运')
            if not self.future.done():
                return
            self.plan = self.future.result()
            self.record.update(selection=self.plan, planning_ms=round(elapsed * 1000))
            image, current = self.snapshot(s, 'check')
            dest = recheck(self.plan, self.initial, image, current)
            key = self.plan['key']
            s.log(f"框 {self.plan['number']} → {self.plan['region']}", target=key, dest_mm=dest)
            s.detected, s.sight = current, now()
            self.record['trajectory'] = start_transfer(s, key, dest)
            self.phase = 'moving'
        elif self.phase == 'moving' and not s.active:
            self.record.update(outcome=s.phase, error_mm=s.goal, stable_steps=s.stable,
                               held=s.contact_steps, high=s.lift_steps)
            # A region transfer must not mark a can as sorted into its color bin.
            if s.target in s.done:
                s.done.remove(s.target)
            if s.phase != '放置成功':
                raise ValueError('放置未通过物理验收')
            s.submit({'op': 'home'})
            self.phase = 'returning'
        elif self.phase == 'returning' and not s.active:
            key = self.plan['key']
            dest = self.record['trajectory']['dest_mm']
            for angle in (215, 155, 180):
                _, det = self.snapshot(s, f'after-{angle}', angle)
                if key in det:
                    break
            if key not in det:
                raise ValueError('物理放置通过，但无法目视复核目标')
            error = math.dist(det[key]['xyz'][:2], dest)
            self.record.update(visual_mm=round(error, 2), view=angle, final=det)
            if error >= 10:
                raise ValueError('视觉复核超出 10 mm 容差')
            self.record['verified'] = True
            s.log('视觉复核通过', target=key, visual_mm=round(error, 2))
            self.index += 1
            if self.index == len(self.parts):
                self.phase = 'complete'
                self.report['verified'] = True
                s.phase = '任务完成'
                s.msg = f'{self.index} 次搬运通过 · 末次视觉偏差 {error:.2f} mm'
            else:
                self.phase = 'observe'

    def tick(self, s):
        # Freeze physics while waiting on network latency. Never wait in a motion.
        ran = s.tick() if self.phase in ('moving', 'returning') else False
        self.advance(s)
        return ran


def run(text, out, model=False, transport=None):
    out.mkdir(parents=True)
    s = Station()
    task = None
    report = dict(goal=text, verified=False)
    try:
        task = Task(s, text, model, transport, out)
        report = task.report
        while task.phase != 'complete':
            if s.tickcount > 15000 * len(task.parts):
                raise TimeoutError('超过运动步数预算')
            task.tick(s)
            if task.phase == 'planning':
                time.sleep(.004)
    except Exception as exc:
        if task:
            task.cancel()
        s.fault(exc)
        report['error'] = str(exc)
    finally:
        try:
            report.update(events=s.events, joints=joint_state(s))
            (out / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                             encoding='utf8')
        finally:
            s.b.close()
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('goal')
    parser.add_argument('out', type=Path)
    parser.add_argument('--qwen', action='store_true')
    args = parser.parse_args()
    result = run(args.goal, args.out, args.qwen)
    print('PASS' if result['verified'] else 'STOP', args.out / 'result.json')
    raise SystemExit(0 if result['verified'] else 1)
