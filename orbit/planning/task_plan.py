"""One visible can and one table region per instruction. No simulator dependencies."""
import math
import re

import cv2

import instance_lab
from orbit.planning import planner

# Table frame in millimetres, +Y to the right in the fixed observation view.
REGIONS = {
    '左后': (201, 157), '后中': (201, 260), '右后': (201, 363),
    '左侧': (290, 157), '中央': (290, 260), '右侧': (290, 363),
    '左前': (395, 150), '前中': (395, 260), '右前': (395, 370),
}
COLORS = {'红': 'red', '黄': 'gold', '蓝': 'blue'}
ALIASES = {'中心': '中央', '中间': '中央', '左边': '左侧', '右边': '右侧',
           '左': '左侧', '右': '右侧', '前面': '前中', '后面': '后中'}
COMMAND = re.compile(
    r'(?:请)?(?:把|将)?(?:画面中?|图中)?(?:的)?'
    r'(?P<source>最[左右](?:侧|边|面)?|中间)?(?:的)?(?:那[只个])?'
    r'(?P<color>[红黄蓝]色?)?(?:的)?(?:饮料)?罐子?'
    r'(?:移动|移|搬|放置|放|送)(?:到|至|在|入)(?:桌面|桌子|工作台)?(?:的)?'
    r'(?P<region>' + '|'.join([*REGIONS, *ALIASES]) + r')(?:方|区域|位置)?[。！]?'
)


def split_goal(text, model):
    if not isinstance(text, str) or not 0 < len(text.strip()) <= 100:
        raise ValueError('请输入 1 到 100 字的搬运任务')
    parts = re.split(r'[，,；;]?(?:然后|接着|再)|[；;]', re.sub(r'\s+', '', text))
    parts[0] = parts[0].removeprefix('先')
    if not 1 <= len(parts) <= 3 or not all(parts):
        raise ValueError('请逐项指定一至三次搬运')
    for part in parts:
        if re.search(r'不要|禁止|别把|不能|不许|不准|无需|同时|叠|倒水|冰箱|全部|所有|两个|两只|停止|取消', part):
            raise ValueError('只支持逐个搬运桌面直立罐')
        match = COMMAND.fullmatch(part)
        if match and not (match['source'] or match['color']):
            raise ValueError('目标不明确')
        if not model and not match:
            raise ValueError('指令不明确，请指定一个罐和桌面区域，例如把蓝罐移到中央')
    return parts


def bind(image, detections):
    """Never accept a merged color centroid, missing can or ambiguous box."""
    boxes = instance_lab.propose(image)
    if len(boxes) != 3 or len(detections) != 3:
        raise ValueError('需要三个独立且可见的直立罐')
    keys = [instance_lab.resolve_instance(str(i), boxes, detections) for i in range(1, 4)]
    if set(keys) != set(detections):
        raise ValueError('候选框和深度定位无法一一对应')
    return boxes, keys


def local_intent(match, detections):
    source = match['source']
    color = match['color']
    candidates = [k for k, obj in detections.items()
                  if not color or obj.get('color', k) == COLORS[color[0]]]
    if not candidates or (not source and len(candidates) != 1):
        raise ValueError('颜色缺失或目标不唯一，请指定左右位置')
    order = sorted(candidates, key=lambda k: detections[k]['uv'][0])
    if source == '中间' and len(order) != 3:
        raise ValueError('中间位置不明确')
    key = order[1 if source == '中间' else -1 if source and '右' in source else 0]
    if any(abs(detections[key]['uv'][0] - detections[k]['uv'][0]) < 6
           for k in order if k != key):
        raise ValueError('目标左右关系不明确')
    return key, ALIASES.get(match['region'], match['region'])


def decide(text, image, detections, model=False, transport=None):
    boxes, keys = bind(image, detections)
    match = COMMAND.fullmatch(text)
    intent = local_intent(match, detections) if match else None
    if model:
        # The model can select a frame-local instance and region, never raw coordinates.
        codes = {str(i) + chr(65 + j): (key, region)
                 for i, key in enumerate(keys, 1) for j, region in enumerate(REGIONS)}
        legend = '，'.join(chr(65 + j) + '=' + r for j, r in enumerate(REGIONS))
        system = ('只允许把一个直立罐搬到指定桌面区域。根据图中框编号与用户要求，'
                  '只返回编号加区域字母。按罐顶中心判断左右。' + legend +
                  '。目标或位置不明确、遮挡、不可执行、涉及其他动作或多个物体时只返回stop。')
        marked = instance_lab.annotate(image, boxes)
        jpg = cv2.imencode('.jpg', marked)[1].tobytes()
        answer = planner.choose_option(jpg, text, [*codes, 'stop'], system=system, transport=transport)
        if answer == 'stop':
            raise ValueError('模型未确认目标或落点，停止本次搬运')
        if intent and codes[answer] != intent:
            raise ValueError('模型选择与明确指令不一致')
        intent = codes[answer]
    if not intent:
        raise ValueError('无法解析搬运指令')
    key, region = intent
    return dict(key=key, region=region, number=keys.index(key) + 1, boxes=boxes)


def recheck(plan, old, image, current):
    # Rebind by position and identity, not by reusing an old frame's box index.
    bind(image, current)
    for k in old:
        if (math.dist(current[k]['uv'], old[k]['uv']) > 12 or
                math.dist(current[k]['xyz'], old[k]['xyz']) > 8):
            raise ValueError('场景在规划期间发生变化，请重新下达任务')
    dest = REGIONS[plan['region']]
    if math.dist(current[plan['key']]['xyz'][:2], dest) < 10:
        raise ValueError('目标已经在指定区域内')
    if any(k != plan['key'] and math.dist(obj['xyz'][:2], dest) < 65
           for k, obj in current.items()):
        raise ValueError('目标区域已被占用，未执行搬运')
    return dest
