"""Fixed-layout, RGB-D guided blue-on-yellow and loaded lift experiment."""
import argparse
import json
from pathlib import Path

import cv2
import mujoco
import numpy as np

from control import Station, now
from joint_control import _check_idle, _check_xy, _queue_transfer
from task_run import observe


class Lab(Station):
    def __init__(self):
        self.samples = []
        super().__init__()

    def audit(self, m, d):
        super().audit(m, d)
        if not self.active:
            return
        # Simulator poses and contacts are for scoring only.
        blue, gold = d.body('blue'), d.body('gold')
        diff = blue.xpos - gold.xpos
        support = table = 0.
        touched = False
        for i, contact in enumerate(d.contact):
            a, b = map(int, contact.geom)
            names = {self.ids.get(a), self.ids.get(b)}
            if not names.intersection({'blue', 'gold'}):
                continue
            if any(m.body(m.geom_bodyid[g]).name.startswith('left_') for g in (a,b)):
                touched = True
            force = np.zeros(6)
            mujoco.mj_contactForce(m, d, i, force)
            if names == {'blue', 'gold'}:
                support += float(force[0])
            if self.table in (a,b) and 'gold' in names:
                table += float(force[0])
        self.samples.append(dict(t=float(d.time), phase=self.phase,
            blue_z=float(blue.xpos[2]), gold_z=float(gold.xpos[2]),
            offset=float(np.linalg.norm(diff[:2])), support=support, table=table,
            upright=float(min(blue.xmat[8],gold.xmat[8])),
            speed=float(max(np.linalg.norm(b.cvel[3:]) for b in (blue,gold))),
            fingers=min(self.force), touched=touched))


def stacked(row):
    return (row['support'] > .05 and row['offset'] < .01 and row['upright'] > .995
            and abs(row['blue_z'] - row['gold_z'] - .064) < .002)


def verdict(samples, loaded):
    if not samples:
        return False
    final = [r for r in samples if r['t'] >= samples[-1]['t'] - 2]
    if final[-1]['t'] - final[0]['t'] < 1.995:
        return False
    if not all(stacked(r) and r['table'] > .05 and not r['touched']
               and r['speed'] < .005 for r in final):
        return False
    lifted = [r for r in samples if r['gold_z' if loaded else 'blue_z'] > (.045 if loaded else .105)]
    return (len(lifted) > 100 and all(r['fingers'] > .01 for r in lifted)
            and (not loaded or all(stacked(r) for r in samples)))


def trial(out):
    out.mkdir(parents=True)
    s = Lab()
    results = []
    try:
        image, seen = observe(s)
        cv2.imwrite(str(out/'before.jpg'), image)
        gold = np.array(seen['gold']['xyz'])
        blue = np.array(seen['blue']['xyz'])
        for point in (gold, blue):
            _check_xy(point[:2])
        for loaded in (False, True):
            label = 'lift' if loaded else 'stack'
            key = 'gold' if loaded else 'blue'
            s.target = key
            s.samples.clear()
            s.lift_steps = s.contact_steps = 0
            start = now()
            # For the short lift reuse the original measured support position.
            _queue_transfer(s, _check_idle(s), gold if loaded else blue,
                            gold[:2], lab=label)
            while s.active:
                if s.tickcount > 40000:
                    raise TimeoutError('step budget exceeded')
                s.tick()
            seconds = now() - start
            image, _ = observe(s)
            cv2.imwrite(str(out/f'{label}.jpg'), image)
            passed = verdict(s.samples, loaded)
            results.append(dict(stage=label, passed=passed, seconds=round(seconds,3),
                                peak_mm=round(max(r[key+'_z'] for r in s.samples)*1000,2),
                                last=s.samples[-1]))
            (out/f'{label}.json').write_text(json.dumps(s.samples),encoding='utf8')
            if not passed or loaded:
                break
            s.submit({'op':'home'})
            while s.active:
                s.tick()
    except Exception as exc:
        results.append(dict(error=str(exc),phase=s.phase))
        (out/'failure.json').write_text(json.dumps(s.samples),encoding='utf8')
        raise
    finally:
        (out/'summary.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
        s.b.close()
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    rows = trial(parser.parse_args().output)
    print(rows)
    raise SystemExit(int(len(rows)!=2 or not all(r['passed'] for r in rows)))
