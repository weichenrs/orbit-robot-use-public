"""Cross-check a complete benchmark against the per-run trial logs, offline."""
import json
import sys
from pathlib import Path

from benchmark import plan, summarize


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def verify(root):
    manifest = read(root / 'plan.json')
    cases = manifest['cases']
    if cases != plan(manifest['seed'], len(cases)):
        raise ValueError('plan differs from the seed')
    rows = []
    diagnostics = []
    for case in cases:
        for retry in (False, True):
            name = f"{case['pair']:04d}-{'retry' if retry else 'stop'}"
            audit = read(root / name / 'audit.json')
            result, events = audit['result'], audit['events']
            misses = sum(e['note'] == '抓空 · 双指未夹住' for e in events)
            attempts = [e['xy_mm'] for e in events if 'xy_mm' in e]
            if (result['case'] != name or result['misses'] != misses
                    or attempts != [p[:2] for p in result['xy']]
                    or result['attempts'] != len(attempts)
                    or len(attempts) > 1 + int(retry)):
                raise ValueError(f'{name}: inconsistent grasp history')
            if any(e['speed_mm'] != case['speed_mm_s'] for e in events if 'speed_mm' in e):
                raise ValueError(f'{name}: unexpected tray speed')
            detail = dict(case=name, phase=result['phase'], misses=misses)
            if result['phase'] in ('放置成功', '放置未通过'):
                end = events[-1]
                detail.update(dx_mm=round(end['final_mm'][0] - end['tray_mm'][0], 3),
                              dy_mm=round(end['final_mm'][1] - end['tray_mm'][1], 3),
                              held=end['held'], high=end['high'])
            diagnostics.append(detail)
            if result['phase'] == '放置成功':
                verdict = events[-1]
                hold = audit['hold'][-650:]
                if not (verdict['note'] == result['phase'] and
                        verdict['held'] == verdict['high'] > 100 and
                        verdict['err_mm'] == result['mm'] < 10 and
                        verdict['stable_steps'] == result['stable'] >= 650 and
                        len(hold) == 650 and all(row[3] for row in hold)):
                    raise ValueError(f'{name}: placement evidence inconsistent')
            rows.append(dict(result, pair=case['pair'], retry=retry))
    expected = dict(complete=True, rows=rows, **summarize(rows))
    if read(root / 'summary.json') != expected:
        raise ValueError('summary differs from trial logs')
    return dict(paired=expected['paired'], diagnostics=diagnostics)


if __name__ == '__main__':
    print(json.dumps(verify(Path(sys.argv[1])), ensure_ascii=False, indent=2))
