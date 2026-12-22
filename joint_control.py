"""Joint targets and joint-space can transfers for the static MuJoCo station.

Call on the station's control thread. Drive the queue with Station.tick; if a
tick raises, call Station.fault before handing control back to the operator.
"""
import math

import numpy as np

from control import ARM_JOINTS, grip, now, robot


JOINTS = tuple(ARM_JOINTS['left'])
SPEED_RAD_S = 0.85


def _indices(s):
    return [s.c.jidx[name] for name in JOINTS]


def joint_state(s):
    """Read measured and commanded left-arm values in the controller's joint order."""
    state = robot.State(s.c.state())
    indices = _indices(s)
    return dict(joints=list(JOINTS), t=state.t,
                q_rad=state.q(JOINTS).tolist(), dq_rad_s=state.dq(JOINTS).tolist(),
                q_cmd_rad=state.q_cmd[indices].tolist(), effort_nm=state.effort(JOINTS).tolist(),
                limits_rad=np.column_stack((s.c.lo[indices], s.c.hi[indices])).tolist())


def _check_idle(s):
    if getattr(s, 'track', False) or getattr(s, 'stage', ''):
        raise ValueError('仅支持静态工作台')
    state = robot.State(s.c.state())
    if s.active or s.paused or any(v is not None for v in state.busy.values()):
        raise ValueError('工作台忙或已暂停')
    if state.fault or max(s.force) > .05:
        raise ValueError('控制器故障或夹爪有接触')
    return state


def _vector(values, size):
    arr = np.asarray(values)
    if arr.shape != (size,) or arr.dtype.kind not in 'iuf' or not np.isfinite(arr).all():
        raise ValueError(f'需要 {size} 个有限数值')
    return arr.astype(float)


def _angles(s, values):
    q = _vector(values, len(JOINTS))
    indices = _indices(s)
    if np.any(q < s.c.lo[indices]) or np.any(q > s.c.hi[indices]):
        raise ValueError('关节角度超出限位')
    return q


def _start(s, mode, steps):
    s.mode = mode
    s.error = ''
    s.msg = '正在执行'
    s.idx = 0
    s.total = len(steps)
    s.queue = steps
    s.active = True
    s.next()


def start_joint_move(s, q_rad):
    """Queue one absolute six-axis target in radians, using the controller's limits."""
    _check_idle(s)
    target = _angles(s, q_rad).tolist()
    command = robot.Move(target, joints=list(JOINTS), speed=SPEED_RAD_S, replace=False)
    _start(s, 'joint', [('关节移动', command)])
    return dict(joints=list(JOINTS), q_rad=target, speed_rad_s=SPEED_RAD_S)


def _check_xy(xy):
    if not (170 < xy[0] < 420 and 115 < xy[1] < 405):
        raise ValueError('超出静态抓放工作区')
    # Static bins from engine.build. Can radius 20 mm + wall half-width 2 mm
    # + 3 mm clearance. The entire allowed Y interval spans the side rails.
    x, y = xy
    if min(abs(x - 158), abs(x - 244)) < 25:
        raise ValueError('罐体与分拣挡板间距不足')
    if x < 269 and min(abs(y - wall) for wall in (105.5, 208.5, 311.5, 414.5)) < 25:
        raise ValueError('罐体与分拣挡板间距不足')


def start_transfer(s, key, dest_mm):
    """Plan all arm legs from fresh RGB-D and queue only after every IK check passes."""
    state = _check_idle(s)
    if not s.cans or key not in s.detected or now() - s.sight > .55:
        raise ValueError('请先重新观察目标罐')
    if state.ee['left'].T[2, 3] < .09:
        raise ValueError('请先将机械臂复位')
    source = _vector(s.detected[key]['xyz'], 3)
    dest = _vector(dest_mm, 2)
    _check_xy(source[:2])
    _check_xy(dest)
    if abs(source[2] - 64) > 1:
        raise ValueError('仅支持桌面直立罐')
    for other, obj in s.detected.items():
        if other != key and np.linalg.norm(_vector(obj['xyz'], 3)[:2] - dest) < 65:
            raise ValueError('放置区已被占用')

    return _queue_transfer(s, state, source, dest, key=key)


def _queue_transfer(s, state, source, dest, *, key=None, lab=None):
    x, y, z = source / 1000
    drop = dest / 1000
    steps = [('张开夹爪', grip(.070))]
    legs = []
    q = state.q(JOINTS)
    last = None

    def leg(phase, end):
        nonlocal q, last
        # After the initial joint move, follow short segments seeded from the
        # preceding IK solution to keep the gripper vertical through the lift.
        samples = [end] if last is None else np.linspace(last, end, 16)[1:]
        points = []
        for xyz in samples:
            pose = robot.pose(xyz, rpy=[math.pi, 0, math.pi])
            ik = s.c.solve_ik('left', pose, seed=q)
            if not ik['ok'] or tuple(ik['joints']) != JOINTS:
                raise ValueError(f'{phase}无可用逆解')
            target = _angles(s, ik['q'])
            if last is not None and np.max(np.abs(target - q)) > .35:
                raise ValueError(f'{phase}关节轨迹不连续')
            q = target
            points.append(q.tolist())
        command = robot.Move(points[0] if last is None else points, joints=list(JOINTS),
                             speed=SPEED_RAD_S, replace=False)
        steps.append((phase, command))
        legs.append(dict(phase=phase, q_rad=points))
        last = end

    leg('移动至上方', [x, y, .180 if lab == 'lift' else .105])
    leg('下降对准', [x, y, z - (.019 if lab == 'lift' else .043)])
    close = robot.Gripper('left', 0, speed=.015, force=5.) if lab == 'lift' else grip(0)
    steps.append(('闭合夹爪', close))
    travel = .078 if lab == 'lift' else .136
    leg('垂直抬升', [x, y, travel])
    if lab == 'lift':
        steps.append(('短暂停留', .5))
    else:
        leg('移至放置区', [*drop, travel])
    leg('平稳下放', [*drop, .090 if lab == 'stack' else .050 if lab == 'lift' else .026])
    steps.append(('松开夹爪', grip(.070)))
    leg('退出放置区', [*drop, .180 if lab == 'lift' else .14])
    steps.append(('检查落点', 2.15 if lab else .65))

    # Reuse Station's contact monitor and placement verdict without changing
    # object poses or consulting simulator object positions to plan motion.
    if lab:
        return _start(s, 'experiment', steps)
    s.target = key
    s.saved = source / 1000
    s.bin = drop
    s.goal = None
    s.lift_steps = s.contact_steps = s.stable = 0
    s.peak = s.dip = s.peak_load = 0.
    _start(s, 'auto', steps)
    return dict(target=key, source_mm=source.tolist(), dest_mm=dest.tolist(),
                joints=list(JOINTS), speed_rad_s=SPEED_RAD_S, legs=legs)
