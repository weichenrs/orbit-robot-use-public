"""Read-only language planning. No controller or motion imports."""
import os
import time
import json
from threading import Lock

import planner
from task_plan import REGIONS

BUSY = Lock()
CANS = ('红', '黄', '蓝')
DESTINATIONS = (*REGIONS, '桌边', '红罐上', '黄罐上', '蓝罐上')
SYSTEM = """把完整中文指令按原顺序转成一至三次单罐搬运。不要优化顺序，保留所有动作。
每步给出物体颜色和目的地。罐顶目的地写成颜色加罐上。无法表达或歧义时返回空 steps。
只返回 JSON。"""


def check_plan(steps):
    if not isinstance(steps, list) or not 1 <= len(steps) <= 3:
        raise ValueError('无法得到一至三步明确的搬运计划')
    above = {}
    rows = []
    for item in steps:
        if not isinstance(item, dict) or set(item) != {'color', 'dest'}:
            raise ValueError('计划字段错误')
        color, dest = item['color'], item['dest']
        if color not in CANS or dest not in DESTINATIONS:
            raise ValueError('未知目标或落点')
        reason = ''
        if color in above:
            reason = f'需带载移动，上方有{above[color]}罐'
        elif dest == '桌边':
            reason = '需定位桌沿并核对可达范围'
        elif dest.endswith('罐上'):
            reason = '需要堆叠技能'
        if dest.endswith('罐上'):
            base = dest[0]
            if base == color or base in above:
                raise ValueError('目标罐与抓取物相同，或罐顶已占用')
            node = color
            while node in above:
                node = above[node]
                if node == base:
                    raise ValueError('支撑关系形成循环')
        above = {k: v for k, v in above.items() if v != color}
        if dest.endswith('罐上'):
            above[dest[0]] = color
        rows.append(dict(color=color, dest=dest, reason=reason))
    return rows


def preview(text):
    if not isinstance(text, str) or not 0 < len(text.strip()) <= 100:
        raise ValueError('请输入 1 至 100 字的任务')
    if not BUSY.acquire(blocking=False):
        raise ValueError('正在解析另一条任务')
    try:
        schema = dict(type='object', additionalProperties=False, required=['steps'],
                      properties=dict(steps=dict(type='array', maxItems=3, items=dict(
                          type='object', additionalProperties=False, required=['color', 'dest'],
                          properties=dict(color=dict(type='string', enum=list(CANS)),
                                          dest=dict(type='string', enum=list(DESTINATIONS)))))))
        payload = dict(model=planner.MODEL, stream=False, temperature=0, max_tokens=200,
                       messages=[dict(role='system', content=SYSTEM),
                                 dict(role='user', content=text)],
                       response_format=dict(type='json_schema', json_schema=dict(
                           name='plan', strict=True, schema=schema)),
                       chat_template_kwargs={'enable_thinking': False})
        start = time.monotonic()
        base = os.getenv('ORBIT_BASE')
        reply = planner._post(base or 'http://127.0.0.1:8000/v1',
                              os.getenv('ORBIT_API_KEY') if base else None, payload, 30)
        choice, = reply['choices']
        if choice['finish_reason'] != 'stop':
            raise ValueError('模型回复不完整')
        data = json.loads(choice['message']['content'])
        if not isinstance(data, dict) or set(data) != {'steps'}:
            raise ValueError('模型回复格式错误')
        return dict(ok=True, steps=check_plan(data['steps']), model=planner.MODEL,
                    ms=round((time.monotonic()-start)*1000))
    finally:
        BUSY.release()
