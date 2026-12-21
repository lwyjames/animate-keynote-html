"""Compile a local motion score and its image assets into an offline HTML file."""
from pathlib import Path
import json, sys, base64, math
def has_placement(layers):
    return any('uxPlacement' in layer or has_placement(layer.get('children',[])) for layer in layers)

def has_longshot(layers):
    return any('longShot' in layer or has_longshot(layer.get('children',[])) for layer in layers)

def build(src,dst):
    src,dst=Path(src),Path(dst)
    data=json.loads(src.read_text(encoding='utf8'))
    for k,v in dict(width=1920,height=1080,fps=30,title=src.stem,background='#f8f7f4',assets={}).items():data.setdefault(k,v)
    assert all(data[k]>0 for k in ['width','height','fps','duration'])
    # Optional placement of standalone system bars and cropped page assets.
    if has_placement(data['layers']):
        from ux_placement import resolve_placements
        resolve_placements(data,src.parent)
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
    dst.write_text(template.replace('__SCORE__',json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')),encoding='utf8')
    print(dst,dst.stat().st_size,'bytes',len(ids),'layers')
if __name__=='__main__':
    sys.dont_write_bytecode=True
    build(*sys.argv[1:])
