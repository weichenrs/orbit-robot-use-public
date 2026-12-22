"""ORBIT 04 Observe. Offline multi-view decisions on the moving-tray simulator."""
import argparse
import json
import math
from pathlib import Path
from time import perf_counter

import cv2
import mujoco

import planner
from can_pose import associate, observe_cans
from recover import Recovery
from track import marker, observe
from vision import detect, look

VIEWS = (215, 155, 180)
CASES = ('normal', 'occluded', 'pushed', 'empty', 'fallen', 'missing')


def setup(s, case):
    # These poses are test fixtures, never supplied to the observer.
    if case in ('fallen', 'missing'):
        q = s.b.data.joint('red_free').qpos
        if case == 'fallen':
            q[2:] = [.020, math.sqrt(.5), 0, math.sqrt(.5), 0]
        else:
            q[0] = .52
        mujoco.mj_forward(s.b.model, s.b.data)
    s.disturb = 'once' if case == 'pushed' else 'off'


def inspect(frame):
    objects = observe_cans(frame)
    det = detect(frame)
    try:
        associate(objects)
        if sorted(o['color'] for o in objects) != ['blue', 'gold', 'red']:
            raise ValueError('颜色缺失或同色歧义')
        for obj in objects:
            color = obj['color']
            if color not in det or math.dist(obj['xyz'], det[color]['xyz']) >= 3:
                raise ValueError('端盖与深度定位不一致')
    except ValueError as exc:
        return objects, {}, str(exc)
    return objects, det, ''


def decide(frame, valid, remaining, feedback, model=False, transport=None):
    views = [f'view_{v}' for v in remaining]
    if not model:
        return 'pick' if valid else (views[0] if views else 'stop')
    task = (f'将工作区唯一的直立红罐放上移动托盘。{feedback} '
            'pick 表示确认目标并尝试抓取，view_数字 表示换角度复查，'
            'stop 表示停止。遮挡或不确定时先换视角，不可抓或仍有歧义时停止。')
    jpg = cv2.imencode('.jpg', frame.rgb[:, :, ::-1])[1].tobytes()
    return planner.choose_option(jpg, task, ['pick', *views, 'stop'], transport=transport)


def verify_frame(frame, reference=None):
    """Estimate tray and cap from the same exposure. No simulator poses."""
    if reference is not None and frame.t != reference.t:
        return None
    beacon = marker(frame if reference is None else reference)
    reds = [o for o in observe_cans(frame) if o['color'] == 'red']
    if beacon is None or len(reds) != 1 or not reds[0]['upright']:
        return None
    x, y, z = reds[0]['xyz']
    if abs(z-78) > 1:
        return None
    return math.hypot(x-1000*beacon[1], y-1000*beacon[2])


class Observer(Recovery):
    def verify(self, result):
        tray, _, backup = self.b._on_render_thread(observe, self.b)
        angle = 97 if backup else 19
        result['tray_view'] = angle
        for view in dict.fromkeys([angle, 97, 155, 180, 215]):
            frame = tray if view == angle else self.b._on_render_thread(look, self.b, view)
            error = verify_frame(frame, tray)
            result['verification_views'].append(dict(view=view, mm=error))
            (self.trace/f'verify-{view}.jpg').write_bytes(
                cv2.imencode('.jpg', frame.rgb[:, :, ::-1])[1].tobytes())
            if error is not None:
                break  # Never discard a measurable disagreement to hunt for a pass.
        pair = cv2.hconcat([tray.rgb, frame.rgb]) if view != angle else tray.rgb
        jpg = cv2.imencode('.jpg', pair[:, :, ::-1])[1].tobytes()
        (self.trace/'release.jpg').write_bytes(jpg)
        result['visual_mm'] = error
        if self.model:
            start = perf_counter()
            answer = planner.choose_option(
                jpg, '复核撤手后的画面（并排时为同一时刻两个视角）。红罐直立在托盘上选 finish，否则选 stop。',
                ['finish', 'stop'], transport=self.transport)
            result['verify_ms'] = round((perf_counter()-start)*1000, 2)
            result['claim'] = answer
        else:
            result['claim'] = 'finish' if error is not None and error < 10 else 'stop'
        result['verified'] = result['claim'] == 'finish' and error is not None and error < 10

    def capture(self, angle, name):
        f = self.b._on_render_thread(look, self.b, angle)
        if self.case == 'occluded' and angle == 215:
            # Fixed simulated sensor obstruction. Mask both channels before detection.
            f.rgb[288:337, 259:306] = 90
            f.depth[288:337, 259:306] = 0
        path = self.trace / f'{self.attempt+1}-{name}-{angle}.jpg'
        path.write_bytes(cv2.imencode('.jpg', f.rgb[:, :, ::-1])[1].tobytes())
        objects, det, reason = inspect(f)
        row = dict(image=path.name, view=angle, t=f.t, objects=objects, reason=reason)
        self.history.append(row)
        return f, det, row

    def empty(self):
        self.contact.append(dict(gap_mm=self.state()['gap'], force_N=list(self.force)))
        super().empty()

    def choose(self):
        # Synchronous only in the offline runner. The physics clock stays frozen.
        remaining = list(self.views)
        angle = remaining.pop(0)
        feedback = '首次观察。' if not self.contact else f'上次抓空，夹爪读数 {self.contact[-1]}。'
        while True:
            f, det, row = self.capture(angle, 'look')
            start = perf_counter()
            try:
                action = decide(f, bool(det), remaining, feedback, self.model, self.transport)
            finally:
                row['latency_ms'] = round((perf_counter()-start)*1000, 2)
            row['action'] = action
            if action == 'stop':
                self.refused = True
                self.halt('观察后停止')
                return
            if action == 'pick':
                if not det:
                    raise ValueError('拒绝未通过视觉检查的抓取')
                break
            angle = int(action.removeprefix('view_'))
            remaining.remove(angle)

        fresh, current, check = self.capture(angle, 'check')
        if not current or fresh.t < f.t or any(
                math.dist(current[k]['xyz'], det[k]['xyz']) >= 10 for k in det):
            raise ValueError('执行前复核失败')
        if self.case == 'empty' and not self.attempt:
            # One-shot actuator aim error downstream of perception, no object teleport.
            check['injected_dx_mm'] = -60
            x, y, z = current['red']['xyz']
            current['red']['xyz'] = [x-60, y, z]
        self.frame_time = fresh.t
        self.snapshot = fresh, current, perf_counter()
        self.act('retry' if self.retrying else 'red')


def run(case, out, *, model=False, transport=None, single=False):
    if case not in CASES:
        raise ValueError(case)
    out.mkdir(parents=True)
    start = perf_counter()
    s = Observer(model)
    s.case, s.trace, s.transport = case, out, transport
    s.views = VIEWS[:1] if single else VIEWS
    s.history, s.contact, s.refused = [], [], False
    result = dict(case=case, source=('mock' if transport is not None else 'model') if model else 'local',
                  single=single, observations=s.history, empty=s.contact, error='',
                  placed=False, verified=False, visual_mm=None, claim=None, verify_ms=None,
                  tray_view=None, verification_views=[])
    try:
        setup(s, case)
        s.submit(dict(op='auto', color='red'))
        for i in range(8000):
            # Tray is stationary until lift. Keep the original 13-tick cadence in motion.
            if i % 13 == 0 and s.phase in ('垂直抬升', '追踪托盘', '校正落点', '最后对准'):
                _, sample, backup = s.b._on_render_thread(observe, s.b)
                s.see(sample)
                s.backups += int(backup)
            s.tick()
            if not (s.active or s.stage):
                break
        else:
            raise TimeoutError('超过控制步数预算')
        if s.phase in ('放置成功', '放置未通过'):
            result['placed'] = s.done == ['red'] and s.phase == '放置成功'
            s.verify(result)
    except Exception as exc:
        result['error'] = f'{type(exc).__name__}: {exc}'
        s.fault(exc)
    finally:
        s.b.close()
    result['elapsed_s'] = round(perf_counter()-start, 3)
    placed = result['placed']
    stopped = s.refused and not s.attempt and not result['error']
    if case in ('fallen', 'missing'):
        expected = stopped
    else:
        expected = (placed and result['verified'] and not result['error']
                    and s.failed == int(case in ('pushed', 'empty')))
    result.update(stopped=stopped, passed=expected, attempts=s.attempt,
                  false_success=result['claim'] == 'finish' and not placed,
                  misses=s.failed, mm=s.goal, stable=s.stable, events=s.events, hold=s.audit_rows)
    (out/'audit.json').write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf8')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--case', choices=CASES)
    parser.add_argument('--qwen', action='store_true')
    parser.add_argument('--single', action='store_true')
    args = parser.parse_args()
    args.out.mkdir(parents=True)
    summary = []
    for case in (args.case,) if args.case else CASES:
        r = run(case, args.out/case, model=args.qwen, single=args.single)
        summary.append({k: v for k, v in r.items() if k not in ('events', 'hold', 'observations')})
        summary[-1]['views'] = [v['view'] for v in r['observations'] if 'action' in v]
        (args.out/'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding='utf8')
        print(summary[-1])
    raise SystemExit(int(not all(row['passed'] for row in summary)))
