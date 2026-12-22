"""Project-only retargeting of a reviewed, centered rectangular motion track."""
import argparse
import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
from aep_motion import at, inspect, need
from ux_placement import _numbers, _box


def one(items, label):
    found = list(items)
    need(len(found) == 1, label + ' 缺失或不唯一')
    return found[0]


def read_rect(path, selection):
    """Original AE channels only. This is not a renderer or bank importer."""
    doc = inspect(path)
    comp = one((x for x in doc['comps'] if x['id'] == selection['compId']), '合成')
    layer = one((x for x in comp['layers'] if x['id'] == selection['layerId']), '矩形层')
    a, b = _numbers(selection['rangeMs'], 2, '阶段')
    need(0 <= a < b <= comp['durationMs'] + 1e-6 and
         layer['inMs'] <= a and b <= layer['outMs'] + 1e-6, '选段越界')
    ch = layer['channels']
    need(set(ch) <= {'dx','dy','scale','alpha'} and {'dx','dy'} <= set(ch),
         '需已核验的二维中心位置，无旋转')
    fields = []
    allowed = set()
    for name, dim in [('Size', 2), ('Roundness', 1)]:
        key = one((k for k in layer['properties'] if k.endswith('/ADBE Vector Rect ' + name)), name)
        allowed.add('unsupported animated ' + key)
        rows = layer['properties'][key]
        need(all(len(r) == 8 and all(len(x) == dim for x in r[3:]) for r in rows),
             '矩形属性无法拆分')
        for i in range(dim):
            fields.append([r[:3]+[x[i] for x in r[3:]] for r in rows])
    need(not set(layer['issues']) - allowed, '矩形控制层存在其他依赖，请改用可见边界实测')
    tracks = [ch['dx'], ch['dy'], *fields, ch.get('scale', 1)]
    fps = comp['fps']
    n = math.ceil((b-a)*max(120, fps)/1000)
    need(0 < n <= 100000, '请缩短选段')
    times = {a, b} | {a+(b-a)*i/n for i in range(1, n)}
    times.update(i*1000/fps for i in range(math.ceil(a*fps/1000), math.ceil(b*fps/1000))
                 if a < i*1000/fps < b)
    for track in tracks:
        if isinstance(track, list):
            need(all(r[1] in (1,2) and r[2] in (1,2) for r in track), '不支持保持帧')
            times.update(r[0] for r in track if a < r[0] < b)
    return [[t]+[at(track,t) for track in tracks] for t in sorted(times)], comp['size'], doc['sha256']


def endpoint(box, screen):
    _numbers(box, 5, '目标区域')
    x, y, w, h = _box(box[:4], screen, '目标区域')
    need(0 <= box[4] <= min(w,h)/2, '目标圆角超限')
    return [x+w/2, y+h/2, w, h, box[4]]


def retarget(plan, rows, source):
    need(plan.get('reviewed') is True, '先确认角色、坐标系、阶段与参考范围')
    screen = _numbers(plan['screen'], 2, '目标屏')
    _numbers(source, 2, '参考屏')
    need(min(*source,*screen)>0 and len(rows)>=3, '屏幕无效或缺少中间采样')
    start = _numbers([plan['start']], 1, '成片起点')[0]
    need(start >= 0, '成片起点不能为负')
    for i,row in enumerate(rows):
        t, x, y, w, h, radius, scale = _numbers(row, 7, '源轨迹')
        need(t>=0 and (not i or t>rows[i-1][0]), '源时间必须递增')
        need(min(w,h,scale)>0 and 0<=radius<=min(w,h)/2+1e-6, '源尺寸或圆角无效')
    for row in (rows[0],rows[-1]):
        _,x,y,w,h,_,s = row
        need(abs(s-1)<1e-6, '起止帧必须是稳定原尺寸，按压缩放单独分离')
        _box([x-w/2,y-h/2,w,h], source, '源端点')
    lo, hi = (endpoint(plan[k],screen) for k in ('from','to'))
    first, last = rows[0][1:6], rows[-1][1:6]
    labels = ['cx','cy','w','h','r']
    drivers = plan.get('drivers', {})
    need(isinstance(drivers,dict) and set(drivers)<=set(labels), '未知联动属性')
    axes = []
    for i,name in enumerate(labels):
        if abs(first[i]-last[i])>1e-8:
            need(name not in drivers, '不得替换已有通道 '+name)
            axes.append(i)
        else:
            need(all(abs(row[i+1]-first[i])<=1e-8 for row in rows),
                 name+' 含往返运动，请按极值分段，不能忽略')
            if lo[i] == hi[i]:
                axes.append(None)
            else:
                need(drivers.get(name) in labels, name+' 源轴静止，缺少已核实的联动依据')
                j = labels.index(drivers[name])
                need(abs(last[j]-first[j])>1e-8, '联动源轴无变化')
                axes.append(j)
    clips, centers, warnings = [], [], set()
    W,H = screen
    for row in rows:
        seconds = round(start+(row[0]-rows[0][0])/1000, 10)
        if clips and seconds == clips[-1][0]:
            continue
        scale = row[6]
        values = []
        for i,j in enumerate(axes):
            p = 0 if j is None else (row[j+1]-first[j])/(last[j]-first[j])
            values.append(lo[i]+(hi[i]-lo[i])*p)
        x,y,w,h,r = values
        w,h,r = w*scale,h*scale,r*scale
        need(min(w,h)>0 and -1e-7<=r<=min(w,h)/2+1e-7, '目标轨迹尺寸或圆角异常，请核对分段')
        if min(x-w/2,y-h/2,W-x-w/2,H-y-h/2)<-1e-6:
            warnings.add('中间帧越出目标区，检查回弹、外层裁切和露底')
        clips.append([seconds,x,y,w,h,max(0,r)])
        centers.append([seconds,x-W/2,y-H/2,scale,1,0,0,100,'linear'])
    return dict(screen=screen, windowRects=clips, centerKeys=centers, warnings=sorted(warnings))


def run(plan, project=None):
    need(plan.get('reviewed') is True, '请先复核源轨迹')
    if project:
        need('samples' not in plan, '工程与实测分开处理')
        rows, source, digest = read_rect(project, plan['ae'])
    else:
        need('ae' not in plan, '请指定 --aep 原件')
        rows, source, digest = plan['samples'], plan['sourceScreen'], None
    result = retarget(plan, rows, source)
    result.update(sourceScreen=source, sourceRangeMs=[rows[0][0],rows[-1][0]], projectHash=digest)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('--aep', type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(run(json.loads(args.plan.read_text(encoding='utf8')), args.aep),
                         allow_nan=False, ensure_ascii=False))
    except (KeyError, TypeError, ValueError, OSError, IndexError) as exc:
        parser.error(str(exc))
