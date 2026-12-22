"""Cross-check a complete benchmark against the per-run trial logs, offline."""
import json
import math
import sys
from pathlib import Path

from benchmark import plan, summarize


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def check_observation(name, case, retry, record, events):
    # Positions are measured after the 12 settling ticks, in millimetres.
    layout = record['layout_mm']
    if len(layout) != 3 or any(
            len(point) != 2 or not math.dist(point, target) <= .05
            for point, target in zip(layout, case['layout_mm'])):
        raise ValueError(f'{name}: unexpected initial layout')
    if (record['retry'] is not retry or record['disturb'] != 'once'
            or record['speed_mm_s'] != case['speed_mm_s']
            or record['physics_dt_s'] != .002
            or not math.isclose(record['start_s'], .048, abs_tol=1e-9)):
        raise ValueError(f'{name}: unexpected configuration or clock')
    grasp = next((event for event in events if 'xy_mm' in event), None)
    if not grasp or not math.isclose(grasp['t'], record['start_s'], abs_tol=1e-9):
        raise ValueError(f'{name}: missing initial grasp or wrong start time')
    sign = -1 if grasp['xy_mm'][0] > 352 else 1
    expected = [[case['color'], 1, round(grasp['t'] + (75 + pulse * 80 + tick) * .004, 6),
                 .004, sign * case['force_n']] for pulse in range(4) for tick in range(23)]
    if record['taps'] != expected:
        raise ValueError(f'{name}: unexpected tap force, target or timing')


def check_terminal(name, case, retry, result, events):
    decisions = [(event['note'], event.get('source')) for event in events
                 if event['note'].startswith('决策 · ')]
    expected = [('决策 · ' + case['color'], 'local')]
    if result['attempts'] == 2:
        expected.append(('决策 · retry', 'local'))
    if decisions != expected:
        raise ValueError(f'{name}: unexpected decision history')
    end = events[-1]
    phase = result['phase']
    if phase == '未完成':
        if not (end['note'] == result['err'] == '抓空 · 已停止重试'
                and result['misses'] == result['attempts'] == 1 + int(retry)):
            raise ValueError(f'{name}: unexpected terminal error: {result["err"]}')
    elif phase in ('放置成功', '放置未通过'):
        if (end['note'] != phase or result['err']
                or result['misses'] != result['attempts'] - 1
                or end['err_mm'] != result['mm']
                or end['stable_steps'] != result['stable']
                or not any('speed_mm' in e for e in events)):
            raise ValueError(f'{name}: inconsistent terminal placement')
    else:
        raise ValueError(f'{name}: unknown terminal phase {phase}')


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
            check_terminal(name, case, retry, result, events)
            record = read(root / name / 'observed.json')
            check_observation(name, case, retry, record, events)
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
