"""Paired ORBIT 04 baselines. No network unless --qwen, loopback only."""
import argparse
import hashlib
import http.client
import json
import math
import os
import platform
from pathlib import Path
from time import perf_counter

import mujoco
import planner
from observe04 import CASES, run
from probe import CASES as PROBES

ROOT = Path(__file__).resolve().parent
NEGATIVE = {'fallen', 'missing'}
RECOVERY = {'pushed', 'empty'}


def save(path, value):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf8')
    temp.replace(path)


def discover(ports, requested):
    candidates = []
    for port in ports:
        if not 0 < port <= 65535:
            raise ValueError('端口超出范围')
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=2)
        try:
            conn.request('GET', '/v1/models')
            resp = conn.getresponse()
            if resp.status != 200:
                continue
            data = json.loads(resp.read(262144))
            for item in data.get('data', []):
                name = item.get('id')
                if isinstance(name, str) and (name == requested if requested else 'qwen' in name.lower()):
                    candidates.append((port, name))
        except (OSError, ValueError, http.client.HTTPException, AttributeError, TypeError):
            continue
        finally:
            conn.close()
    if len(candidates) != 1:
        raise ValueError('未找到唯一的本地千问服务。请检查 /v1/models 或指定 --port 和 --model。'
                         f' 候选 {candidates}')
    return candidates[0]


def preflight(ports, requested, out):
    port, name = discover(ports, requested)
    # This CLI is a dedicated process. Pin all subsequent requests to the chosen local server.
    os.environ['ORBIT_BASE'] = f'http://127.0.0.1:{port}/v1'
    os.environ.pop('ORBIT_API_KEY', None)
    planner.MODEL = name
    rows = []
    for image, goal, previous, expected in PROBES:
        start = perf_counter()
        try:
            answer = planner.choose((ROOT/'samples'/(image+'.jpg')).read_bytes(), goal, previous)
        except Exception as exc:
            answer = 'error:' + type(exc).__name__
        rows.append(dict(image=image, expected=expected, answer=answer,
                         ms=round(1000*(perf_counter()-start), 2)))
    save(out/'probe.json', dict(port=port, model=name, rows=rows))
    if all(r['answer'].startswith('error:') for r in rows):
        raise ValueError('所有图文请求都失败，见 probe.json')
    # Do not pre-select strong models by requiring a perfect answer here.
    return dict(port=port, model=name, probe_correct=sum(r['answer']==r['expected'] for r in rows))


def compact(r, folder):
    rows = r['observations']
    times = [o['latency_ms'] for o in rows if 'latency_ms' in o]
    if r.get('verify_ms') is not None:
        times.append(r['verify_ms'])
    image = hashlib.sha256((folder/rows[0]['image']).read_bytes()).hexdigest() if rows else None
    keys = ('case', 'source', 'passed', 'placed', 'verified', 'stopped', 'attempts',
            'misses', 'mm', 'visual_mm', 'claim', 'false_success', 'error', 'elapsed_s')
    return {**{k: r[k] for k in keys}, 'first_rgb_sha256': image,
            'decisions': [o['action'] for o in rows if 'action' in o],
            'views': [o['view'] for o in rows if 'latency_ms' in o], 'decision_ms': times}


def metrics(rows):
    times = sorted(t for r in rows for t in r['decision_ms'])
    def count(cases):
        subset = [r for r in rows if r['case'] in cases]
        return [sum(r['passed'] for r in subset), len(subset)]
    return dict(positive=count(set(CASES)-NEGATIVE), refusal=count(NEGATIVE),
                recovery_cases=count(RECOVERY), errors=sum(bool(r['error']) for r in rows),
                false_success=sum(r['false_success'] for r in rows),
                views=sum(len(r['views']) for r in rows),
                p95_ms=times[math.ceil(.95*len(times))-1] if times else None)


def compare(out, qwen=False, ports=(8000, 1234, 11434), model=None, only_c=False):
    out.mkdir(parents=True)
    groups = {}
    report = dict(python=platform.python_version(), os=platform.system(), mujoco=mujoco.__version__,
                  groups=groups, model_status='not_requested', first_rgb_matches={})
    if qwen:
        try:
            report['service'] = preflight(ports, model, out)
            report['model_status'] = 'ready'
        except Exception as exc:
            report.update(model_status='unavailable', reason=str(exc))
            print(report['reason'])
    save(out/'summary.json', report)
    for arm in ('C',) if only_c else ('A', 'B', 'C'):
        if arm == 'C' and report['model_status'] != 'ready':
            continue
        rows = []
        groups[arm] = dict(rows=rows)
        for case in CASES:
            folder = out/arm/case
            result = run(case, folder, single=arm == 'A', model=arm == 'C')
            if result['source'] != ('model' if arm == 'C' else 'local'):
                raise ValueError('实验来源不符')
            row = compact(result, folder)
            rows.append(row)
            groups[arm]['metrics'] = metrics(rows)
            print(arm, case, row['passed'], row['error'])
            if arm != 'A' and 'A' in groups:
                baseline = groups['A']['rows'][len(rows)-1]['first_rgb_sha256']
                report['first_rgb_matches'][arm+'/'+case] = bool(baseline and baseline == row['first_rgb_sha256'])
            save(out/'summary.json', report)
        if arm == 'C':
            report['model_status'] = 'ran'
    save(out/'summary.json', report)
    if report['model_status'] == 'unavailable':
        return 2
    if not all(report['first_rgb_matches'].values()):
        return 3
    return int(any(group['metrics']['errors'] for group in groups.values()))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out', type=Path)
    p.add_argument('--qwen', action='store_true')
    p.add_argument('--only-c', action='store_true', help='run the model arm alone')
    p.add_argument('--port', type=int)
    p.add_argument('--model')
    args = p.parse_args()
    raise SystemExit(compare(args.out, args.qwen or args.only_c,
                             [args.port] if args.port is not None else (8000, 1234, 11434),
                             args.model, args.only_c))
