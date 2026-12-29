"""Validate the structure of an exported motion plan. Rendered output is checked separately."""

import json
import math
from pathlib import Path
import sys

EPS = 1e-6  # Rounding of time values in seconds, never a visual tolerance.
TOUCH = {'tap', 'drag', 'swipe', 'hold', 'multi'}


def need(condition, message):
    if not condition:
        raise ValueError(message)


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def interval(times):
    return (isinstance(times, list) and len(times) == 2 and all(map(number, times))
            and 0 <= times[0] < times[1])


def names(values):
    return (isinstance(values, list) and bool(values) and all(map(text, values))
            and len(set(values)) == len(values))


def check_action(action, duration):
    key = action['id']
    mode, times = action['mode'], action['t']
    need(mode in ('R', 'O') and text(action['row']) and names(action['writes']), key + ' 分派')
    need(interval(times) and times[1] <= duration + EPS, key + ' 时间')
    for field in ('entry', 'exit'):
        state = action[field]
        need(isinstance(state, dict) and state and all(map(text, state)), key + ' 边界状态')
    for field in ('event', 'lane'):
        need(field not in action or text(action[field]), key + ' ' + field)
    kind = action['kind']
    need(kind in TOUCH | {'auto', 'external', 'view'}, key + ' 触发')
    if kind in TOUCH:
        need(text(action.get('gesture')), key + ' 触点')
    else:
        need(not action.get('gesture'), key + ' 触点')

    if mode == 'R':
        source = action.get('source', {})
        need('intent' not in action and isinstance(source, dict)
             and source.get('kind') in ('capture', 'aep', 'verified')
             and text(source.get('id')) and interval(source.get('span')), key + ' 还原证据')
        start, end = source['span']
        need(abs((times[1] - times[0]) - (end - start)) < EPS, key + ' 变速')
    else:
        intent = action.get('intent', {})
        fields = ('authority', 'verb', 'middle', 'focus', 'negative')
        need('source' not in action and isinstance(intent, dict)
             and all(text(intent.get(k)) for k in fields), key + ' 原创依据')
        need(names(intent.get('allowed')) and set(action['writes']) <= set(intent['allowed']),
             key + ' 授权范围')


def check_links(items, links):
    edges = {}
    for edge in links:
        pair = (edge['from'], edge['to'])
        need(all(k in items for k in pair), '交接引用不存在的动作')
        a, b = (items[k] for k in pair)
        name = ' → '.join(pair)
        kind, keys = edge.get('kind', 'continuous'), edge['keys']
        gap = b['t'][0] - a['t'][1]
        need(names(keys) and pair not in edges and a is not b, name + ' 交接字段')
        need(gap >= -EPS and kind in ('continuous', 'hold', 'cut'), name + ' 顺序')
        need(kind == 'continuous' or text(edge.get('reason')), name + ' 缺原因')
        need(kind == 'hold' or abs(gap) < EPS, name + ' 断档')
        for key in keys:
            need(key in a['exit'] and key in b['entry'], name + ' 缺 ' + key)
            need(kind == 'cut' or a['exit'][key] == b['entry'][key], name + ' 状态不一致 ' + key)
        edges[pair] = set(keys)
    return edges


def audit(data):
    duration = data['duration']
    need(number(duration) and duration > 0, 'duration')
    need(isinstance(data['actions'], list) and data['actions'], '无事件')
    need(isinstance(data['links'], list), '交接列表')
    items, writers, lanes, gestures = {}, {}, {}, {}
    for action in data['actions']:
        key = action['id']
        need(text(key) and key not in items, '重复或空 ID')
        check_action(action, duration)
        if 'event' in action and action['kind'] in TOUCH:
            event = action['event']
            trigger = (action['kind'], action['gesture'])
            need(gestures.setdefault(event, trigger) == trigger, event + ' 同一事件触点不一致')
        items[key] = action
        lanes.setdefault(action.get('lane'), []).append(action)
        for prop in action['writes']:
            writers.setdefault(prop, []).append(action)
    edges = check_links(items, data['links'])

    # A handoff can span different attributes. Check matching states within each sequence.
    for actions in lanes.values():
        for a in actions:
            for b in actions:
                if a['mode'] == b['mode'] or abs(a['t'][1] - b['t'][0]) > EPS:
                    continue
                shared = a['exit'].keys() & b['entry'].keys()
                pair = (a['id'], b['id'])
                need(shared <= edges.get(pair, set()), ' → '.join(pair) + ' 跨流程状态未核对')

    # Names refer to the final composed property, including device and layer scope.
    for prop, actions in writers.items():
        actions.sort(key=lambda a: a['t'][0])
        for a, b in zip(actions, actions[1:]):
            need(a['t'][1] <= b['t'][0] + EPS, '同一属性冲突 ' + prop)
            if a['mode'] != b['mode']:
                need((a['id'], b['id']) in edges, '跨流程交接缺失 ' + prop)

    restored = sum(a['mode'] == 'R' for a in items.values())
    return {'actions': len(items), 'R': restored, 'O': len(items) - restored,
            'links': len(edges), 'scope': 'structure only'}


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('用法  python3 check_mix.py plan.json')
    try:
        print(json.dumps(audit(json.loads(Path(sys.argv[1]).read_text(encoding='utf-8')))))
    except (KeyError, IndexError, TypeError, ValueError, OSError, AttributeError) as exc:
        sys.exit('检查失败 ' + str(exc))
