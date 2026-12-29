"""Screen master v1. Canonical reader in animate-keynote-html. Keep consumer copies identical."""
import hashlib
import json
import math
import re
from pathlib import Path

MARK = '<script id="screen-master" type="application/json">'
TOUCH = {'tap', 'hold', 'drag', 'swipe', 'multi'}


def check(ok, why):
    if not ok:
        raise ValueError(why)


def number(x):
    return type(x) in (float, int) and math.isfinite(x)


def span(t, end, point=False):
    return (isinstance(t, list) and len(t) == 2 and all(map(number, t))
            and 0 <= t[0] <= t[1] <= end and (point or t[0] < t[1]))


def validate(m):
    check(m['schema'] == 'screen-master/1' and m['clean'] is True, '需要无框、无演示点的屏内母版 v1')
    for k in ('project', 'version', 'device', 'evidence', 'review'):
        check(isinstance(m[k], str) and m[k].strip(), '缺少 '+k)
    check(all(number(m[k]) and m[k] > 0 for k in ('duration', 'fps')), '时长或帧率错误')
    w,h = m['screen']
    check(all(type(x) is int and x > 0 for x in (w,h)), '原屏尺寸错误')
    check(isinstance(m['events'],list), '缺事件表')
    ids = set()
    for e in m['events']:
        k = e['id']
        check(re.fullmatch(r'E[0-9]{3,}', k) and k not in ids, '操作编号重复或错误 '+k)
        ids.add(k)
        kind = e['kind']
        check(kind in TOUCH | {'auto','external','view'}, k+' 触发类型')
        check(span(e['t'], m['duration']), k+' 来源区间')
        a,b = e['t']
        check(span(e['feedback'], b, True) and e['feedback'][0] >= a, k+' 反馈时间')
        check(all(isinstance(e[f],str) and e[f].strip() for f in ('row','before','target','after')), k+' 目标与前后状态')
        check(isinstance(e['ux'],list) and e['ux'] and all(isinstance(x,str) and x.strip() for x in e['ux']), k+' UX 来源')
        paths = e.get('paths', [])
        check(isinstance(paths,list) and (len(paths)>=2 if kind=='multi' else len(paths)==int(kind in TOUCH)), k+' 操作指数量')
        for path in paths:
            check(len(path)>=2, k+' 缺按下或释放')
            prev = -1
            for t,x,y in path:
                check(all(map(number,(t,x,y))) and a <= t <= b and t > prev and
                      0 <= x < w and 0 <= y < h, k+' 轨迹越界或倒序')
                prev=t
        if 'box' in e:
            x,y,u,v = e['box']
            check(all(map(number,(x,y,u,v))) and 0<=x<x+u<=w and 0<=y<y+v<=h, k+' 控件区域')
            for path in paths:
                _,px,py=path[0]
                check(x<=px<x+u and y<=py<y+v, k+' 起点未命中')
    inputs=m.get('positionInput',[])
    check(isinstance(inputs,list) and set(inputs)<={e['id'] for e in m['events'] if e['kind'] in ('drag','swipe','multi')},
          '跟手输入只允许引用已有直接操控事件')
    return m


def read_master(path):
    raw=Path(path).read_bytes()
    doc=raw.decode('utf-8-sig')
    check(doc.count(MARK)==1 and '</script>' in doc.split(MARK,1)[1], '缺少唯一的屏内母版清单')
    info=validate(json.loads(doc.split(MARK,1)[1].split('</script>',1)[0], object_pairs_hook=unique_keys))
    return info,hashlib.sha256(raw).hexdigest()


def intersects(x,y):
    if x[0]==x[1] or y[0]==y[1]:
        return x[0]<=y[1] and y[0]<=x[1]
    return x[0]<y[1] and y[0]<x[1]


def events_at(m,t):
    check(span(t,m['duration'],True), '来源越界')
    return [e['id'] for e in m['events'] if intersects(t,e['t'])]


def usage(m, digest, branch, rows):
    """rows = (local ID, media interval, master interval). One record per occurrence."""
    data=[]
    for key,local,t in rows:
        check(isinstance(key,str) and key.strip() and span(local, math.inf), '缺少成片引用或时间错误')
        events=events_at(m,t)
        # Distinguish the action from its last visible result. A consumer may be holding a gap.
        results=[]
        for e in m['events']:
            end=e['t'][1]
            next_start=min((q['t'][0] for q in m['events'] if q['t'][0]>=end),default=m['duration'])
            if next_start>end and intersects(t,[end,next_start]) and e['id'] not in events:
                results.append(e['id'])
        data.append(dict(row=key,mediaTime=local,sourceTime=t,events=events,results=results))
    return {**{k:m[k] for k in ('project','version','device')},'sha256':digest,
            'branch':branch,'uses':data}


def pin(plan, digest):
    check(plan['sha256']==digest,'引用的母版已变化，请按事件和秒段对照后重建，不自动切换')


def affected(record, ids=(), spans=(), *, include_results=False):
    """Conservative union, including repeats. Empty diff means unknown scope."""
    return [r for r in record['uses'] if not (ids or spans) or set(r['events']).intersection(ids)
            or (include_results and set(r.get('results',[])).intersection(ids))
            or any(intersects(r['sourceTime'],s) for s in spans)]


BRANCHES = ('keynote', 'shoulder', 'social')


def unique_keys(items):
    out = {}
    for k, value in items:
        check(k not in out, '重复字段 '+k)
        out[k] = value
    return out


def file_hash(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def verify_usage(m, digest, branch, record):
    """Check recorded dependencies against the old source, not the new edit."""
    check(branch in BRANCHES and record['branch'] == branch, '媒体分支不符')
    pin(record, digest)
    for key in ('project', 'version', 'device'):
        check(record[key] == m[key], '母版与用量记录不一致 '+key)
    uses = record['uses']
    check(isinstance(uses, list) and uses, '缺少实际使用区间')
    rebuilt = usage(m, digest, branch, [(x['row'], x['mediaTime'], x['sourceTime']) for x in uses])
    for x, ref in zip(uses, rebuilt['uses']):
        for key in ('events', 'results'):
            check(x[key] == ref[key], x['row']+' 与母版时间不符 '+key)
        if branch == 'social' and re.fullmatch(r'E[0-9]{3,}', str(x.get('origin', ''))):
            check(x['origin'] in x['events'] or
                  (x.get('mode') == 'hold' and x['origin'] in x['results']), x['row']+' 来源事件不符')
    if branch == 'shoulder':
        check(record.get('basis') in ('simulation', 'measured'), '缺少模拟或实测依据')
        pairs = record['timeMap']
        check(len(pairs) == len(uses)+1 and pairs[0][0] == 0 and
              all(x['mediaTime'] == [a[0], b[0]] and x['sourceTime'] == [a[1], b[1]]
                  for x, a, b in zip(uses, pairs, pairs[1:])), '过肩锚点与用量记录不符')
    return record


def handoff(root, *, launch, slide, revision, segment, branch, master, usage_file,
            asset, edition, kind, rows=(), slots=()):
    """Rebuild a single L4 reference from real local files. No approval inferred."""
    for x in (launch, slide, segment, edition, *rows, *slots):
        check(isinstance(x, str) and x.strip() and '\n' not in x, '交接标识为空或无效')
    check(type(revision) is int and revision > 0 and kind in ('preview', 'render'), '页面修订或用途无效')
    root = Path(root).resolve(strict=True)
    paths = [(root / f).resolve(strict=True) for f in (master, usage_file, asset)]
    check(len(set(paths)) == 3 and all(p.is_file() and p.stat().st_size for p in paths),
          '母版、用量与媒体文件须分别存在且非空')
    names = [p.relative_to(root).as_posix() for p in paths]
    m, digest = read_master(paths[0])
    raw = paths[1].read_bytes()
    rec = verify_usage(m, digest, branch, json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique_keys))
    check(len(set(rows)) == len(rows) and len(set(slots)) == len(slots), '重复的行或放映页')
    uses = [x for x in rec['uses'] if not rows or x['row'] in rows]
    check(uses and (not rows or set(rows) == {x['row'] for x in uses}), '选定行不在实际成片映射中')
    if branch == 'shoulder' and kind == 'render':
        check(rec['basis'] == 'measured', '模拟轨迹仅供试验，不能登记为真实过肩成片')
    keys = ('launch','slide','revision','segment','branch','edition','kind')
    ref = dict(zip(keys, (launch,slide,revision,segment,branch,edition,kind)))
    ref.update(schema='media-link/1', master=names[0], usage_file=names[1], asset=names[2],
               rows=list(rows), slots=list(slots), project=m['project'], device=m['device'],
               version=m['version'], sha256=digest, usage_sha256=hashlib.sha256(raw).hexdigest(),
               asset_sha256=file_hash(paths[2]), basis=rec.get('basis'),
               events=sorted({e for x in uses for e in x['events']}),
               results=sorted({e for x in uses for e in x['results']}))
    return ref, m, {**rec, 'uses':uses}


def media_cli():
    import argparse
    p = argparse.ArgumentParser(description='生成供 L4 采用的单行引用，默认仅为预览，不写主稿')
    for name in ('master','usage_file','asset'):
        p.add_argument(name, help='相对项目根目录的文件')
    for key in ('root','launch','slide','segment','edition'):
        p.add_argument('--'+key, required=True)
    p.add_argument('--branch', choices=BRANCHES, required=True)
    p.add_argument('--revision', type=int, required=True)
    p.add_argument('--kind', choices=('preview','render'), default='preview')
    p.add_argument('--row', dest='rows', action='append', default=[])
    p.add_argument('--slot', dest='slots', action='append', default=[])
    try:
        ref, _, _ = handoff(**vars(p.parse_args()))
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError) as exc:
        p.error('不能生成媒体引用 '+str(exc))
    print('@media '+json.dumps(ref, ensure_ascii=False, separators=(',',':')))


if __name__ == '__main__':
    media_cli()
