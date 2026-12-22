"""Natural-language table transfers on the static MuJoCo workcell."""
import argparse
import json
import math
import time
from pathlib import Path

import cv2
import planner
from can_pose import associate, observe_cans
from control import Station, now, new_layout
from instance_monitor import monitor
from joint_control import joint_state, start_transfer
from task_plan import decide, recheck, split_goal
from vision import detect, look


def observe(s, angle=215, instances=False):
    frame = s.b._on_render_thread(look, s.b, angle)
    return cv2.cvtColor(frame.rgb, cv2.COLOR_RGB2BGR), (observe_cans(frame) if instances else detect(frame, True))


class Task:
    """Only planning runs in a worker. The control thread owns all physics and motion."""
    def __init__(self, s, text, model=False, transport=None, out=None, instances=False):
        if (not s.cans or getattr(s, 'track', False) or s.active or s.paused
                or getattr(s, 'stage', '') or max(s.force) > .05):
            raise ValueError('请在空闲的饮料罐分拣场景启动')
        self.instances = instances
        self.tracks = getattr(s, 'anchors', None) or None
        self.move = None
        self.parts = split_goal(text, model)
        self.model, self.transport, self.out = model, transport, out
        source = ('mock' if transport is not None else 'model') if model else 'local'
        self.report = dict(goal=text, source=source, observations=[], steps=[], verified=False)
        self.phase = 'observe'
        self.future = None
        self.index = 0

    def cancel(self):
        if self.future:
            self.future.cancel()
        self.phase = 'cancelled'

    def snapshot(self, s, name, angle=215):
        image, det = observe(s, angle, self.instances)
        if self.out:
            path = self.out / f'{self.index + 1}-{name}.jpg'
            path.write_bytes(cv2.imencode('.jpg', image)[1].tobytes())
        if self.instances:
            self.report['observations'].append(dict(step=self.index+1, view=angle, name=name, objects=det))
            try:
                self.tracks = associate(det, self.tracks, self.move)
            except ValueError:
                if name in ('before', 'check') and len(det) < 3:
                    # Reacquire once at the same viewpoint. Never plan on cached pixels.
                    return self.snapshot(s, name+'-retry', angle)
                raise
            s.anchors = self.tracks
            self.move = None
            det = self.tracks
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
            if self.instances:
                # Motion is already queued. Bind the contact scorer only, never the IK input.
                body = score_body(s, current[key]['xyz'])
                s.target = body
                self.record['audit_body'] = body
                self.move = key, dest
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
                try:
                    _, det = self.snapshot(s, f'after-{angle}', angle)
                except ValueError:
                    if angle == 180:
                        raise
                    continue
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
        if (ran and self.instances and self.out and self.phase in ('moving', 'returning')
                and s.tickcount % 250 == 0):
            _, objects = observe(s, instances=True)
            reading = monitor(s, objects, self, s.state()['xyz'][:2])
            self.record.setdefault('tracking', []).append(dict(tick=s.tickcount, phase=s.phase,
                                                               **reading))
        self.advance(s)
        return ran


def score_body(s, xyz):
    hits = [name for name in set(s.ids.values())
            if math.dist(s.b.object_pose(name)[:2, 3]*1000, xyz[:2]) < 10]
    if len(hits) != 1:
        raise ValueError('无法确定物理验收对象')
    return hits[0]


def twin_scene(s, swap=False):
    # Change only appearance. Body names remain private to the physical scorer.
    m = s.b.model
    for i in range(m.ngeom):
        if m.body(m.geom_bodyid[i]).name == ('gold' if swap else 'blue'):
            m.geom_rgba[i] = (.94, .12, .06, 1.)


def run(text, out, model=False, transport=None, *, instances=False, twins=None, seed=None):
    out.mkdir(parents=True)
    s = Station()
    task = None
    report = dict(goal=text, verified=False)
    try:
        if seed is not None:
            s.layout = new_layout(seed)
            s.reset()
        if twins:
            twin_scene(s, twins == 'left')
        task = Task(s, text, model, transport, out, instances or bool(twins))
        task.report.update(twins=twins, instances=task.instances, seed=seed, layout_m=s.layout)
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
    parser.add_argument('--instances', action='store_true')
    parser.add_argument('--twins', choices=['left', 'right'])
    parser.add_argument('--seed', type=int)
    args = parser.parse_args()
    result = run(args.goal, args.out, args.qwen, instances=args.instances, twins=args.twins, seed=args.seed)
    print('PASS' if result['verified'] else 'STOP', args.out / 'result.json')
    raise SystemExit(0 if result['verified'] else 1)
