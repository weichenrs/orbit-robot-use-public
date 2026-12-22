"""RGB-D can observations and conservative association for a static tabletop."""
import math

import cv2
import numpy as np


def fit_axis(points):
    # A cylindrical side can look locally planar. Require two full cap spans.
    rng = np.random.default_rng(17)
    a, b, c = points[rng.integers(len(points), size=(3, 192))]
    normals = np.cross(b-a, c-a)
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)
    errors = abs(points @ normals.T - (a*normals).sum(axis=1))
    votes = (errors < .55).sum(axis=0)
    for i in np.argsort(-votes)[:8]:
        mask = errors[:, i] < .55
        if votes[i] < 150 or np.linalg.norm(normals[i]) < .99:
            continue
        cap = points[mask]
        _, _, basis = np.linalg.svd(cap-cap.mean(0), full_matrices=False)
        lo, hi = np.percentile(cap @ basis.T, [1, 99], axis=0)
        if min((hi-lo)[:2]) < 32 or max(hi-lo) > 43:
            continue
        axis = basis[2]
        if axis[2] < 0:
            axis = -axis
        return axis, ((hi+lo)/2) @ basis, mask
    # Without a readable end, report the principal axis only. Never pick from it.
    axis = np.linalg.svd(points-points.mean(0), full_matrices=False)[2][0]
    return axis if axis[2] >= 0 else -axis, None, None


def observe_cans(frame):
    hsv = cv2.cvtColor(frame.rgb, cv2.COLOR_RGB2HSV)
    mask = cv2.inRange(hsv, (0, 135, 65), (179, 255, 255))
    _, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    result = []
    for label, (x, y, w, h, area) in enumerate(stats[1:], 1):
        if not (20 <= w <= 90 and 20 <= h <= 90 and area >= 300):
            continue
        v, u = np.nonzero(labels == label)
        depth = frame.depth[v, u]
        rays = np.column_stack((u+.5, v+.5, np.ones(len(u)))) @ np.linalg.inv(frame.K).T
        points = ((rays*depth[:, None]) @ frame.T[:3, :3].T + frame.T[:3, 3])*1000
        valid = np.isfinite(points).all(axis=1) & (depth > 0)
        points, u, v = points[valid], u[valid], v[valid]
        if len(points) < 300:
            continue
        center = np.median(points, axis=0)
        if not (150 < center[0] < 460 and 100 < center[1] < 420 and 0 < center[2] < 120):
            continue
        hue = np.median(hsv[v, u, 0])
        color = ('red' if hue < 9 or hue > 169 else 'gold' if 12 <= hue < 40
                 else 'blue' if 101 < hue < 140 else 'unknown')
        axis, cap, sel = fit_axis(points)
        tilt = math.degrees(math.acos(np.clip(axis[2], 0, 1)))
        if cap is not None:
            u, v = u[sel], v[sel]
        upright = cap is not None and tilt < 5
        result.append(dict(color=color, box=[int(n) for n in (x, y, w, h)],
                           uv=[round(float(u.mean())), round(float(v.mean()))],
                           axis=axis.round(5).tolist(), tilt=round(tilt, 2),
                           method='cap' if cap is not None else 'pca',
                           xyz=cap.round(2).tolist() if cap is not None else None,
                           upright=upright, graspable=upright and bool(abs(cap[2]-64) <= 1)))
    return sorted(result, key=lambda d: d['uv'][0])


def associate(objects, previous=None, move=None):
    if any(not obj['graspable'] for obj in objects):
        raise ValueError('看见罐体但姿态或高度不可抓')
    if len(objects) != 3:
        raise ValueError('目标缺失、遮挡或候选数量异常')
    if previous is None:
        return {f'can-{i}': obj for i, obj in enumerate(objects, 1)}
    result = {}
    for key, old in previous.items():
        expected = move[1] if move and move[0] == key else old['xyz'][:2]
        matches = [obj for obj in objects if math.dist(obj['xyz'][:2], expected) < 10]
        if len(matches) != 1 or matches[0]['color'] != old['color']:
            raise ValueError('实例关联不唯一或目标偏离预期')
        result[key] = matches[0]
    if len({id(obj) for obj in result.values()}) != len(objects):
        raise ValueError('多个实例匹配同一罐')
    return result
