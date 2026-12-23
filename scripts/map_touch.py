"""Map one verified touch track between corresponding UX regions, before camera transforms."""
import json
import sys
from pathlib import Path
sys.dont_write_bytecode = True
from ux_placement import _box, _numbers


def map_touch(plan):
    if plan.get('reviewed') is not True or not plan.get('samples'):
        raise ValueError('触点待确认，请按镜号询问用户具体操作位置')
    source = _numbers(plan.get('sourceScreen'), 2, '参考有效屏')
    target = _numbers(plan.get('screen'), 2, '目标视口')
    sx, sy, sw, sh = _box(plan.get('sourceBox'), source, '参考操作区域')
    tx, ty, tw, th = _box(plan.get('targetBox'), target, '目标操作区域')
    start, = _numbers([plan.get('start')], 1, '成片起点')
    output = []
    previous = -1
    for row in plan['samples']:
        ms, x, y = _numbers(row, 3, '触点采样')
        if start < 0 or ms < 0 or ms <= previous:
            raise ValueError('需使用非负时间及递增的源时间')
        previous = ms
        u, v = (x-sx)/sw, (y-sy)/sh
        if not (0 <= u <= 1 and 0 <= v <= 1):
            raise ValueError('触点超出已核实区域，请复核触区或询问用户，不能截断坐标')
        px, py = tx+u*tw, ty+v*th
        t = start+(ms-plan['samples'][0][0])/1000
        output.append(dict(time=t, point=[px,py], local=[px-target[0]/2,py-target[1]/2]))
    return output


if __name__ == '__main__':
    try:
        print(json.dumps(map_touch(json.loads(Path(sys.argv[1]).read_text(encoding='utf8')))))
    except ValueError as exc:
        sys.exit(str(exc))
