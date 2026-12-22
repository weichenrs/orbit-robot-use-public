"""Single-option visual decisions. Local vLLM by default, optional gateway or callable."""
import base64
import http.client
import json
import math
import os
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

MODEL = os.environ.get('ORBIT_MODEL', 'Qwen/Qwen3.8-27B-FP8')
POOL = ThreadPoolExecutor(max_workers=1)
LIMIT = 12.0
MAX_RESPONSE = 262144


def _post(base, key, payload, timeout):
    url = urlsplit(base)
    if (url.scheme not in ('http', 'https') or not url.hostname or url.username is not None
            or url.query or url.fragment or any(c.isspace() for c in base)):
        raise ValueError('模型地址应为 HTTP(S) API 前缀，不含用户信息、查询或片段')
    headers = {'Content-Type': 'application/json'}
    if key:
        if any(c.isspace() for c in key) or not key.isascii() or not key.isprintable():
            raise ValueError('模型凭据格式错误')
        headers['Authorization'] = 'Bearer ' + key
    cls = http.client.HTTPSConnection if url.scheme == 'https' else http.client.HTTPConnection
    conn = cls(url.hostname, url.port, timeout=timeout)
    try:
        path = url.path.rstrip('/') + '/chat/completions'
        conn.request('POST', path, json.dumps(payload), headers)
        response = conn.getresponse()
        if response.status != 200:  # Never forward credentials to a redirect.
            raise ValueError(f'模型 HTTP {response.status}')
        raw = response.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise ValueError('模型响应过大')
        return json.loads(raw)
    finally:
        conn.close()


def validate(msg, choices):
    """Reject truncation and explanations, even when the text contains a valid token."""
    if isinstance(msg, dict) and msg.get('finish_reason') == 'stop':
        message = msg.get('message')
        answer = message.get('content') if isinstance(message, dict) else None
        if isinstance(answer, str) and answer.strip() in choices:
            return answer.strip()
    raise ValueError('输出不符合约束')


def choose_option(jpeg, goal, choices, *, base_url=None, key=None, transport=None,
                  port=8000, timeout=LIMIT, system='你是仿真任务规划员。'):
    """transport(payload) returns a decoded chat/completions response, never a motion."""
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError('无效的模型超时')
    allowed = list(choices)
    if 'stop' not in allowed or any(not isinstance(x, str) or not x.strip() for x in allowed):
        raise ValueError('选项必须为非空字符串且包含 stop')

    # A non-default legacy port pins loopback (including the mock server in test_adapter).
    # Never combine an endpoint passed by a caller with a credential from the environment.
    if base_url is None and port == 8000 and transport is None:
        base_url = os.getenv('ORBIT_BASE')
        if base_url is not None and key is None:
            key = os.getenv('ORBIT_API_KEY')

    prompt = system + '只输出一个选项，无法确认时选 stop。禁止解释或附加标点。可选值：' + ','.join(allowed)
    image = 'data:image/jpeg;base64,' + base64.b64encode(jpeg).decode()
    payload = dict(model=MODEL, temperature=0, stream=False,
                   chat_template_kwargs={'enable_thinking': False},
                   messages=[dict(role='system', content=prompt),
                             dict(role='user', content=[dict(type='text', text=goal),
                                                        dict(type='image_url', image_url=dict(url=image))])])
    if base_url is None and transport is None:
        base_url = f'http://127.0.0.1:{port}/v1'
        payload.update(max_tokens=20, structured_outputs={'choice': allowed})
    else:
        payload.update(max_tokens=8, stop=['\n'])

    start = time.monotonic()
    result = transport(payload) if transport is not None else _post(base_url, key, payload, timeout)
    if time.monotonic() - start >= timeout:
        raise TimeoutError('模型响应超时')
    replies = result.get('choices') if isinstance(result, dict) else None
    if not isinstance(replies, list) or len(replies) != 1:
        raise ValueError('输出不符合约束')
    return validate(replies[0], allowed)


def choose(jpeg, goal, previous='', port=8000, *, base_url=None, key=None,
           transport=None, timeout=LIMIT):
    allowed = ['retry', 'stop'] if previous else ['red', 'blue', 'gold', 'stop']
    prompt = ('仅选可见且直立的目标，红色 red、蓝色 blue、黄色 gold。目标不明确或不可见选 stop。'
              if not previous else
              f'刚才夹爪闭合后未夹住物体，现在已经退回。只在 {previous} 罐清晰可见且直立时选择 retry，否则 stop。')
    return choose_option(jpeg, '任务 ' + goal, allowed, system='你是仿真分拣员。' + prompt,
                         port=port, base_url=base_url, key=key, transport=transport, timeout=timeout)
