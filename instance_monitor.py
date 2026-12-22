"""Identity continuity for a single static arm, including temporary loss of sight."""
import math


def sample(objects, anchors, moving=None):
    """Match visible cap positions only. Never label an unobserved prediction as seen."""
    expected = {key: obj['xyz'][:2] for key, obj in anchors.items()}
    if moving:
        expected[moving[0]] = moving[1]
    matches = {}
    for key, xy in expected.items():
        choices = [o for o in objects if o['xyz'] is not None
                   and o['color'] == anchors[key]['color']
                   and math.dist(o['xyz'][:2], xy) < 10]
        if len(choices) == 1:
            matches[key] = choices[0]
    return {key: obj for key, obj in matches.items()
            if sum(other is obj for other in matches.values()) == 1}


def monitor(s, objects, task, tcp_xy):
    anchors = s.anchors
    moving = None
    inferred = {}
    move = task.move if task else None
    if move:
        key, dest = move
        if task.phase == 'returning' or s.phase in ('松开夹爪', '退出放置区', '检查落点'):
            moving = key, dest
        elif s.phase in ('垂直抬升', '移至放置区', '平稳下放'):
            moving = key, tcp_xy
            if min(s.force) > .05:
                inferred[key] = tcp_xy
    visible = sample(objects, anchors, moving)
    rows = []
    for key, old in anchors.items():
        obj = visible.get(key)
        rows.append(dict(key=key, color=old['color'], xyz=obj['xyz'] if obj else None,
                         tilt=obj['tilt'] if obj else None,
                         status=('可抓' if obj['graspable'] else '不可抓') if obj else
                         ('夹持推算' if key in inferred else '未确认')))
    for obj in objects:
        if not any(obj is v for v in visible.values()):
            rows.append(dict(key='?', color=obj['color'], tilt=obj['tilt'], status='未关联'))
    s.pose_rows = rows
    return dict(visible={key: obj['xyz'] for key, obj in visible.items()},
                inferred={key: xy for key, xy in inferred.items() if key not in visible})
