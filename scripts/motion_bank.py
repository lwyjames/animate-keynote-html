"""Check, select, append and map recording and AE design tracks. Admission requires the original source."""
import argparse
import hashlib
import subprocess
import unicodedata
import json
import math
from pathlib import Path
import re

FIELDS = 'system component phase trigger layout anchor variant'.split()
KEY = re.compile(r'M\d{3,}@v[0-9]{2,}')
TOKEN = re.compile(r'[A-Za-z0-9一-鿿][A-Za-z0-9一-鿿._+-]{0,47}')
UNKNOWN = {'unknown','待定','未知','待确认','any','任意'}

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def number(x):
    return type(x) in (int, float) and math.isfinite(x)

def scope(s, query=False):
    require(isinstance(s, dict) and set(s)==set(FIELDS), '适用条件字段不全')
    for v in s.values():
        require(isinstance(v, str) and TOKEN.fullmatch(v)
                and (query or v not in UNKNOWN), '适用条件不能未定或含自由文本')

def fingerprint(m):
    payload={k:m[k] for k in ('key','scope','source','tracks')}
    return hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':'),
                                     allow_nan=False).encode()).hexdigest()

def frame_times(recording, expected):
    require(recording and Path(recording).is_file(), '入库必须提供用户指定的原始动效录屏')
    path=Path(recording).resolve()
    with path.open('rb') as f:
        h=hashlib.sha256()
        for chunk in iter(lambda:f.read(1048576),b''):
            h.update(chunk)
    require(h.hexdigest()==expected,'原录屏文件摘要不一致')
    cmd=['ffprobe','-v','error','-protocol_whitelist','file','-select_streams','v:0',
         '-show_entries','frame=best_effort_timestamp_time:format=format_name',
         '-of','json',str(path)]
    result=subprocess.run(cmd,capture_output=True,timeout=300)
    require(not result.returncode and not result.stderr.strip(),'原录屏无法完整解码，暂不入库')
    info=json.loads(result.stdout)
    require(set(info['format']['format_name'].split(',')) & {'mov','mp4','matroska','webm','avi','flv','mpegts','asf','mpeg','mxf','ogg'},
            '需要视频容器中的连续原录屏')
    times=[float(f['best_effort_timestamp_time'])*1000 for f in info.get('frames',[])]
    require(len(times)>=3 and all(number(t) for t in times)
            and all(b>a for a,b in zip(times,times[1:])), '没有可核实的连续视频帧')
    return [t-times[0] for t in times]

def verify_frames(m,recording):
    from bisect import bisect_left
    src=m['source']
    times=frame_times(recording,src['sha256'])
    indexes=set()
    for frames in m['tracks'].values():
        prev=-1
        for f in frames:
            t=src['startMs']+f[0]
            j=bisect_left(times,t)
            i=min((k for k in (j-1,j) if 0<=k<len(times)),key=lambda k:abs(times[k]-t))
            require(abs(times[i]-t)<=1.01 and i>prev,'采样时刻与原录屏帧不符或片段越界')
            indexes.add(i)
            prev=i
    require(len(indexes)>=3,'缺少可核对的中间采样帧')
    duration=times[max(indexes)]-times[min(indexes)]
    require(src['resolutionMs']+1.01>=duration/(max(indexes)-min(indexes)),'记录的时间精度高于录屏帧率')

def validate(m):
    require(set(m)=={'key','scope','source','tracks','digest'} and m['digest']==fingerprint(m), '缺少来源核验摘要或内容有变动')
    require(KEY.fullmatch(m['key']), '编号须如 M001@v01')
    scope(m['scope'])
    src=m['source']
    if src.get('kind')=='user-aep':
        from aep_motion import validate as validate_design
        validate_design(src,m['tracks'])
        return
    require(set(src)=={'kind','sha256','startMs','endMs','resolutionMs','verified'} and src['kind']=='user-screen-recording'
            and re.fullmatch('[0-9a-f]{64}',src['sha256']) and src['verified'] is True,
            '须为经实测核对的录屏片段')
    a,b,r=[src[k] for k in ('startMs','endMs','resolutionMs')]
    require(all(map(number,(a,b,r))) and 0<=a<b and 0<r<=b-a, '时间或精度无效')
    require(isinstance(m['tracks'],dict) and m['tracks'], '缺少轨迹')
    for role,frames in m['tracks'].items():
        require(TOKEN.fullmatch(role) and isinstance(frames,list) and len(frames)>=2,'图层角色或采样不足')
        prev=-1
        for f in frames:
            require(isinstance(f,list) and len(f)==8 and all(map(number,f)), '帧必须为八个有限数值')
            t,dx,dy,z,alpha,ry,rz,clip=f
            require(0<=t<=b-a+1e-6 and t>prev and 0<=alpha<=1 and 0<=clip<=1
                    and z>=0 and max(abs(dx),abs(dy))<=10,'帧越界或时间倒序')
            prev=t
        require(frames[0][0]==0 and abs(prev-(b-a))<1e-5, '各层需包含整个动作首尾，延迟用保持帧')

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def check(bank):
    require(set(bank) in ({'schema','motions'},{'schema','motions','names'}) and bank['schema']=='keynote-motion/1'
            and isinstance(bank['motions'],list),'不支持的库格式')
    latest={}
    for m in bank['motions']:
        validate(m)
        ident,v=m['key'].split('@v')
        old=latest.get(ident)
        require(int(v)==(int(old['key'].split('@v')[1])+1 if old else 1),'版本重复或不连续')
        require(not old or old['scope']==m['scope'],'变体需要不同编号')
        require(not any(k!=ident and row['scope']==m['scope'] for k,row in latest.items()),
                '相同适用条件应沿用编号')
        latest[ident]=m
    names=bank.get('names',{})
    keys={m['key'] for m in bank['motions']}
    require(isinstance(names,dict),'命名索引无效')
    seen=set()
    for label,key in names.items():
        token=canonical(label)
        require(token not in seen and isinstance(key,str) and key in keys,'名称重复或指向不存在的版本')
        seen.add(token)
    return latest

def canonical(label):
    require(isinstance(label,str) and 0<len(label.strip())<=80
            and not any(unicodedata.category(c).startswith('C') for c in label),'需提供清晰的单行名称')
    return ' '.join(unicodedata.normalize('NFKC', label).casefold().split())

def resolve(bank, request):
    check(bank)
    target=canonical(request['name'])
    for label,key in bank.get('names',{}).items():
        if canonical(label)==target:
            m=next(m for m in bank['motions'] if m['key']==key)
            result={'name':label,'key':key,'sourceKind':m['source']['kind'],'scope':m['scope']}
            if 'scope' in request:
                scope(request['scope'],True)
                diff=[k for k in FIELDS if request['scope'][k]!=m['scope'][k]]
                result.update(match=key if not diff else None,differences=diff)
            return result
    return {'name':request['name'],'key':None,'match':None}

def bind_name(bank, request):
    old=resolve(bank,request)
    key=request['key']
    require('scope' not in request,'绑定名称只指定名称与已验证的版本')
    if old['key']==key and key:
        return bank
    if old['key']:
        require(request.get('replaceKey')==old['key'],'已存在同名动效，不能默默替换')
    else:
        require('replaceKey' not in request,'旧绑定不存在，请重查')
    labels=bank.get('names',{}).copy()
    labels[old['name'].strip() if not old['key'] else old['name']]=key
    updated=dict(bank,names=labels)
    check(updated)
    return updated

def lookup(bank, target, pin=None):
    latest=check(bank)
    scope(target,True)
    rows=list(latest.values()) if not pin else [m for m in bank['motions'] if m['key']==pin]
    matches=[]
    for m in rows:
        diff=[k for k in FIELDS if target[k]!=m['scope'][k]]
        if 'phase' in diff or 'component' in diff:
            continue
        matches.append({'key':m['key'],'sourceKind':m['source']['kind'],'differences':diff,'scope':m['scope']})
    exact=[x['key'] for x in matches if not x['differences']]
    return {'match':exact[0] if len(exact)==1 else None,'candidates':matches}

def append(bank, new, recording):
    latest=check(bank)
    require('digest' not in new,'请使用原始测量数据，不能导回已有记录')
    new=dict(new,digest=fingerprint(new))
    validate(new)
    require(new['source']['kind']=='user-screen-recording','工程必须经 append-aep 直接读取')
    verify_frames(new,recording)
    return insert(bank,new,latest)

def append_aep(bank,req,project):
    from aep_motion import extract,sample
    latest=check(bank)
    require(project and set(req)==set('key scope sha256 compId roles startMs endMs reviewed'.split())
            and req['reviewed'] is True,'需要原工程和核对过的选层范围，禁止手填轨迹')
    new=extract(project,req)
    new['digest']=fingerprint(new)
    validate(new)
    sample(new['source'],new['tracks'])
    return insert(bank,new,latest)

def insert(bank,new,latest):
    for m in latest.values():
        if m['scope']==new['scope'] and m['tracks']==new['tracks']:
            return bank
    updated=dict(bank,motions=bank['motions']+[new])
    check(updated)
    return updated

def map_tracks(bank, plan, report=None):
    if 'name' in plan:
        key=resolve(bank,plan)['match']
        require(key and plan.get('key',key)==key,'名称不存在、绑定已变或适用条件不符')
    else:
        key=plan['key']
    require(lookup(bank,plan['scope'],key)['match']==key,'固定版本不存在或适用条件不符')
    motion=next(m for m in bank['motions'] if m['key']==key)
    start=plan['start']
    boxes=plan['boxes']
    require(number(start) and start>=0 and set(boxes)==set(motion['tracks']),'检查起点和图层映射')
    tracks=motion['tracks']
    if motion['source']['kind']=='user-aep':
        from aep_motion import sample
        require('curveOptions' not in plan and plan.get('curveMode','aep')=='aep','工程保留原缓动，禁止录屏拟合')
        tracks=sample(motion['source'],tracks)
        if report is not None:
            report.update(key=key,mode='aep',fps=motion['source']['fps'],evidence='design-only')
    elif plan.get('curveMode','fit-v1')=='fit-v1':
        from curve_match import fit
        tracks,diagnostics=fit(tracks,plan.get('curveOptions'))
        if report is not None:
            report.update(diagnostics,key=key)
    else:
        require(plan['curveMode']=='raw','curveMode 只允许 fit-v1 或 raw')
        if report is not None:
            report.update(key=key,mode='raw')
    out={}
    for role,frames in tracks.items():
        box=boxes[role]
        require(len(box)==4 and all(map(number,box)) and min(box[2:])>0,'需要目标图层中心和位移基准宽高')
        x,y,w,h=box
        out[role]=[[start+t/1000,x+dx*w,y+dy*h,z,a,ry,rz,c*100,'linear']
                   for t,dx,dy,z,a,ry,rz,c in frames]
    if 'pageForward' in motion['source']:
        from page_forward import map_page
        map_page(motion,boxes,out)
        if report is not None:
            report.update(profile='page-forward',shadow='black-zero-offset',cssBlurFactor=.4)
    return out

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('operation',choices=['append-aep','check','find','append','map','name','resolve','fit'])
    p.add_argument('bank',type=Path)
    p.add_argument('input',nargs='?',type=Path)
    p.add_argument('--out',type=Path)
    p.add_argument('--project',type=Path)
    p.add_argument('--recording',type=Path)
    p.add_argument('--report',type=Path)
    p.add_argument('--options',type=Path)
    args=p.parse_args()
    try:
        diagnostics={}
        require(not args.report or args.operation in ('fit','map'),'只有 fit 和 map 支持 --report')
        require(not args.options or args.operation=='fit','map 请在 plan 中填写 curveOptions')
        bank=read(args.bank)
        active=check(bank)
        result={'active':list(active),'versions':len(bank['motions']),'names':bank.get('names',{})}
        if args.operation!='check':
            require(args.input,'缺少输入 JSON')
            request=read(args.input)
            if args.operation=='name':
                result=bind_name(bank,request)
            if args.operation=='resolve':
                result=resolve(bank,request)
            if args.operation=='find':
                result=lookup(bank,request)
            if args.operation=='append-aep':
                result=append_aep(bank,request,args.project)
            if args.operation=='append':
                result=append(bank,request,args.recording)
            if args.operation=='map':
                result=map_tracks(bank,request,diagnostics)
            if args.operation=='fit':
                from curve_match import fit
                require('digest' not in request, '请使用本次录屏的实测轨迹')
                measured=dict(request,digest=fingerprint(request))
                validate(measured)
                require(measured['source']['kind']=='user-screen-recording','fit 只接受原录屏实测值')
                verify_frames(measured,args.recording)
                result,diagnostics=fit(measured['tracks'],read(args.options) if args.options else None)
        if args.report:
            with args.report.open('x',encoding='utf8') as file:
                json.dump(diagnostics,file,ensure_ascii=False,indent=2,allow_nan=False)
        body=json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)
        if args.out:
            with args.out.open('x',encoding='utf8') as file:
                file.write(body+'\n')
        else:
            print(body)
    except (ValueError,KeyError,TypeError,AttributeError,IndexError,OSError,OverflowError,subprocess.TimeoutExpired) as exc:
        p.error(str(exc))
