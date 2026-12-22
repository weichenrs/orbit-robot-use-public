"""Paired recovery benchmark. Planning and reporting need only the standard library."""
import argparse
import json
import random
from pathlib import Path
from statistics import mean


def plan(seed, pairs):
    if pairs < 1:
        raise ValueError('pairs must be positive')
    rng = random.Random(seed)
    cases = []
    for i in range(pairs):
        layout = [[x + rng.randint(-9, 9), y + rng.randint(-9, 9)]
                  for x, y in [(380, 260), (324, 354), (324, 166)]]
        rng.shuffle(layout)
        cases.append(dict(pair=i + 1, color=('red', 'blue', 'gold')[i % 3],
                          layout_mm=layout, speed_mm_s=rng.randint(10, 18),
                          force_n=rng.randint(76, 94) / 100))
    return cases


def save(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    tmp.replace(path)


def evaluate(case, retry, directory):
    from trial import Recovery, run
    robot = Recovery()
    try:
        robot.layout = [tuple(v / 1000 for v in point) for point in case['layout_mm']]
        robot.tap_force_n = case['force_n']
        robot.speed = case['speed_mm_s'] / 1000
        return run(robot, directory, case['color'], 'once', retry)
    finally:
        robot.b.close()


def summarize(rows):
    groups = {}
    for retry, key in [(False, 'stop'), (True, 'retry')]:
        subset = [r for r in rows if r['retry'] == retry]
        placed = [r for r in subset if r['phase'] == '放置成功']
        groups[key] = dict(runs=len(subset), placed=len(placed),
                           missed_runs=sum(r['misses'] > 0 for r in subset),
                           recovered=sum(r['misses'] > 0 for r in placed),
                           mean_error_mm=round(mean(r['mm'] for r in placed), 3) if placed else None)
    results = {(r['pair'], r['retry']): r['phase'] == '放置成功' for r in rows}
    paired = dict(gained=0, lost=0, both_placed=0, neither_placed=0)
    for i, retry in results:
        if retry and (i, False) in results:
            before, after = results[i, False], results[i, True]
            key = (('neither_placed', 'gained'), ('lost', 'both_placed'))[before][after]
            paired[key] += 1
    return dict(groups=groups, paired=paired)


def batch(out, seed, pairs, run_case=evaluate):
    cases = plan(seed, pairs)
    out.mkdir()
    save(out / 'plan.json', dict(seed=seed, cases=cases))
    rows = []
    for case in cases:
        for retry in (False, True):
            name = f"{case['pair']:04d}-{'retry' if retry else 'stop'}"
            result = run_case(case, retry, out / name)
            rows.append(dict(result, pair=case['pair'], retry=retry))
            save(out / 'summary.json', dict(complete=len(rows) == 2 * pairs,
                                            rows=rows, **summarize(rows)))
            print(name, result['phase'], result['mm'], flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--pairs', type=int, default=3)
    args = parser.parse_args()
    batch(args.out, args.seed, args.pairs)
