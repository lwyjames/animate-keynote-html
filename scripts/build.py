"""Compile a local motion score and its image assets into an offline HTML file."""
from pathlib import Path
import json, sys, base64, math
def has_placement(layers):
    return any('uxPlacement' in layer or has_placement(layer.get('children',[])) for layer in layers)

def has_longshot(layers):
    return any('longShot' in layer or has_longshot(layer.get('children',[])) for layer in layers)

def check_presentation(data):
    missing=[]
    if data.get('background') not in ('#000000','#FFFFFF','#ffffff'):
        missing.append('舞台背景（纯黑 #000000 或纯白 #FFFFFF）')
    if data.get('cameraMode') not in ('motion','fixed'):
        missing.append('镜头（带运镜 motion 或固定镜头 fixed）')
    if missing:
        raise ValueError('制作前须让用户明确选择'+'、'.join(missing))
    data['background']=data['background'].upper()

def build(src,dst,*,master=None):
    src,dst=Path(src),Path(dst)
    data=json.loads(src.read_text(encoding='utf8'))
    if master is None:
        check_presentation(data)
    else:
        from screen_master import validate, check
        validate(master)
        check('cameraMode' not in data and data.get('background','transparent')=='transparent',
              '请先从图层工程移除舞台和运镜')
        check([data['width'],data['height']]==master['screen'] and data['duration']==master['duration']
              and data.get('fps',30)==master['fps'], '清单与播放器尺寸或时钟不符')
        data['background']='transparent'
    for k,v in dict(width=1920,height=1080,fps=30,title=src.stem,assets={}).items():data.setdefault(k,v)
    assert all(data[k]>0 for k in ['width','height','fps','duration'])
    # Optional placement of standalone system bars and cropped page assets.
    if has_placement(data['layers']):
        from ux_placement import resolve_placements
        resolve_placements(data,src.parent)
    from dynamic_content import resolve_content
    resolve_content(data)
    if has_longshot(data['layers']):
        from longshot import prepare
        strips=prepare(data,src.parent)
    else:
        strips={}
    for name,path in data['assets'].items():
        f=src.parent/path
        if f.suffix.lower()=='.svg':
            from ux_pair import svg_source
            svg_source(f)
        mime={'.jpg':'jpeg','.jpeg':'jpeg','.png':'png','.svg':'svg+xml','.webp':'webp','.avif':'avif'}[f.suffix.lower()]
        data['assets'][name]='data:image/'+mime+';base64,'+base64.b64encode(f.read_bytes()).decode()
    data["assets"].update(strips)
    ids=set()
    def check(ls):
        for s in ls:
            n=s['id']
            assert n not in ids and n not in ['stage','score','demo'],n
            ids.add(n)
            assert len(s['size'])==2 and min(s['size'])>0,n
            if 'asset' in s:assert s['asset'] in data['assets'],n
            if 'number' in s:assert len(s['number']) in (4,5) and s['number'][0]<s['number'][1],n
            if 'type' in s:assert s['text'] and s['type'][0]<s['type'][1],n
            if 'windowRects' in s:
                rows=s['windowRects']
                if not isinstance(rows,list) or len(rows)<2 or any(len(k)>7 and k[7]!=100 for k in s['keys']):
                    raise ValueError(f'{n} 动态窗口需独立使用，不可叠加横向裁切')
                prev=-1
                for row in rows:
                    if len(row)!=6 or not all(math.isfinite(x) for x in row):
                        raise ValueError(f'{n} 窗口必须为六个有限数值')
                    t,x,y,w,h,r=row
                    if not (0<=t<=data['duration'] and prev<t and min(w,h)>0 and 0<=r<=min(w,h)/2+1e-7):
                        raise ValueError(f'{n} 窗口时间、尺寸或圆角无效')
                    prev=t
            last=-1
            for k in s['keys']:
                if len(k)==11:
                    assert 0<=k[9]<=1 and math.isfinite(k[10]) and k[10]>=0
                assert (len(k)==11)==(len(s['keys'][0])==11)
                assert (3<=len(k)<=9 or len(k)==11) and all(math.isfinite(x) for x in k[:8]),(n,k)
                assert last<k[0]<=data['duration'] and k[0]>=0,(n,k)
                if len(k)>4:assert 0<=k[4]<=1,(n,k)
                if len(k)>8:assert k[8] in ['linear','smooth','out','in','hold'],(n,k)
                last=k[0]
            assert last>=0,n
            check(s.get('children',[]))
    check(data['layers'])
    template=(Path(__file__).resolve().parents[1]/'assets/player.html').read_text(encoding='utf8')
    # The single-device template carries the entire camera transform on this layer.
    if master is None and len(data['layers'])==1 and data['layers'][0]['id']=='device':
        poses={(k[1],k[2],k[3] if len(k)>3 else 1,k[5] if len(k)>5 else 0,k[6] if len(k)>6 else 0)
               for k in data['layers'][0]['keys']}
        if (len(poses)>1) != (data['cameraMode']=='motion'):
            raise ValueError('整机关键帧与已选镜头不一致，请按分镜调整 device 层，保留屏内动效。')
    template=template.replace('__STAGE_COLOR__',data['background'])
    if master is not None:
        from export_master import write
        write(template.replace('__SCORE__',json.dumps(data,ensure_ascii=False,allow_nan=False).replace('<',r'\u003c')),master,dst)
        return
    dst.write_text(template.replace('__SCORE__',json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')),encoding='utf8')
    print(dst,dst.stat().st_size,'bytes',len(ids),'layers')
if __name__=='__main__':
    sys.dont_write_bytecode=True
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('src')
    p.add_argument('dst')
    p.add_argument('--screen',type=Path,help='仅干净全屏图层，附带交互清单 JSON')
    args=p.parse_args()
    build(args.src,args.dst,master=json.loads(args.screen.read_text(encoding='utf-8-sig')) if args.screen else None)
