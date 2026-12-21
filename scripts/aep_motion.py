"""Read RIFX/Egg! as data. Extract local numeric AE channels, never run expressions."""
import argparse, hashlib, json, math, re, struct
from pathlib import Path
from bisect import bisect_right

def need(ok, msg='AEP 结构或属性暂不支持'):
    if not ok:
        raise ValueError(msg)

def get(b, i, fmt='I'):
    need(i+struct.calcsize('>'+fmt)<=len(b),'AEP 字段截断')
    return struct.unpack_from('>'+fmt,b,i)[0]

def ratio(b,i):
    d=get(b,i+4)
    need(d)
    return get(b,i,'i')/d

def parse(b):
    need(b[:4]==b'RIFX' and b[8:12]==b'Egg!' and 12<=get(b,4)+8<=len(b),'需要完整 RIFX/Egg! 二进制 AEP')
    def children(i,end,depth=0):
        need(depth<80)
        out=[]
        while i<end:
            n=get(b,i+4)
            tag=b[i:i+4].decode('latin1')
            i+=8
            need(i+n<=end,'AEP 块截断')
            if tag=='LIST':
                need(n>=4)
                out.append((b[i:i+4].decode('latin1'),children(i+4,i+n,depth+1)))
            else:
                out.append((tag,b[i:i+n]))
            i+=n+n%2
        need(i==end)
        return out
    return children(12,get(b,4)+8)

def allnodes(tree):
    for tag,data in tree:
        yield tag,data
        if isinstance(data,list):
            yield from allnodes(data)

def first(tree,key,default=b''):
    return next((v for k,v in tree if k==key),default)

def label(b):
    return b.split(b'\0')[0].decode('utf8','replace')[:160]

def streams(tree,path=()):
    name=''
    for tag,v in tree:
        if tag=='tdmn':
            name=label(v)
        if isinstance(v,list):
            if tag=='tdbs':
                yield path+(name,),v
            else:
                yield from streams(v,path+(name,))

def keys(stream,start,spatial=False):
    h=first(stream,'tdb4')
    base=get(h,12)
    dim=get(h,2,'H')
    ls=first(stream,'list')
    head=first(ls,'lhd3')
    count,size=get(head,8),get(head,16)
    b=first(ls,'ldat')
    expected=56+24*dim if spatial else 8+40*dim
    need(base and 1<=dim<=3 and size==expected and count and count*size==len(b))
    rows=[]
    for i in range(0,len(b),size):
        ticks,ip,op,flags=struct.unpack_from('>iBBH',b,i)
        need(ticks!=-2147483648 and ip in (1,2,3) and op in (1,2,3) and not flags&48)
        t=round((start+ticks/base)*1000,8)
        need(not rows or t>rows[-1][0])
        if spatial:
            v=struct.unpack_from('>'+str(3*dim)+'d',b,i+56)
            ease=struct.unpack_from('>4d',b,i+24)
            need(dim>=2 and all(map(math.isfinite,(*v,*ease))))
            rows.append([t,ip,op,list(v[:dim]),*ease,list(v[dim:2*dim]),list(v[2*dim:])])
            continue
        v=struct.unpack_from('>'+str(5*dim)+'d',b,i+8)
        need(all(map(math.isfinite,v)))
        rows.append([t,ip,op]+[list(v[k:k+dim]) for k in range(0,len(v),dim)])
    return rows

def straight(rows,axis):
    # Arc length easing reduces to a scalar on a straight non-reversing path.
    result=[]
    for i,r in enumerate(rows):
        key=r[:3]+[r[3][axis],0,r[5],0,r[7]]
        if i:
            prev=rows[i-1]
            delta=[y-x for x,y in zip(prev[3],r[3])]
            need(len(delta)==2 or abs(delta[2])<1e-8)
            length=math.hypot(*delta)
            for tangent,sign in ((prev[9],1),(r[8],-1)):
                dot=sum(x*y*sign for x,y in zip(delta,tangent))
                need(-1e-7<=dot<=length**2+1e-7 and
                     all(abs(y*sign-x*dot/(length**2 or 1))<1e-6 for x,y in zip(delta,tangent)))
            need(length>0 or prev[6]==r[4]==0)
            result[-1][6]=prev[6]*delta[axis]/(length or 1)
            key[4]=r[4]*delta[axis]/(length or 1)
        result.append(key)
    return result

CHANNELS={'ADBE Position_0':'dx','ADBE Position_1':'dy','ADBE Scale':'scale','ADBE Opacity':'alpha','ADBE Rotate Z':'rotation'}
def layer(tree):
    d=first(tree,'ldta')
    need(len(d) in (160,164))
    start=ratio(d,12)
    problems=[]
    if get(d,8,'i')!=get(d,108) or not get(d,108): problems.append('stretch')
    if get(d,132) or d[107]: problems.append('parent/matte')
    if not d[39]&1: problems.append('disabled')
    info=dict(id=get(d,0),name=label(first(tree,'Utf8')),sourceId=get(d,40),
              startMs=start*1000,inMs=(start+ratio(d,20))*1000,outMs=(start+ratio(d,28))*1000,
              issues=problems,markers=[],properties={},channels={})
    for tag,v in allnodes(tree):
        if tag=='Nmrd' and isinstance(v,list) and first(v,'Utf8'):
            info['markers'].append(label(first(v,'Utf8')))
    for path,s in streams(tree):
        name=path[-1]
        if any(k in ('Utf8','expr') and v for k,v in s): problems.append('expression')
        if 'ADBE Marker' in path: continue
        target=CHANNELS.get(name) if 'ADBE Transform Group' in path else None
        prop='/'.join(filter(None,path))
        if first(s,'list'):
            try:
                spatial=name=='ADBE Position' and 'ADBE Transform Group' in path
                rows=keys(s,start,spatial)
                info['properties'][prop]=rows
                if spatial:
                    for axis,k in enumerate(('dx','dy')):
                        info['channels'][k]=straight(rows,axis)
                    continue
                need(target and target not in info['channels'])
                if target=='scale':
                    need(all(len(x)>=2 and abs(x[0]-x[1])<1e-7 for row in rows for x in row[3:]))
                else:
                    need(len(rows[0][3])==1)
                info['channels'][target]=[r[:3]+[x[0] for x in r[3:]] for r in rows]
            except ValueError:
                problems.append('unsupported animated '+prop)
        elif first(s,'cdat') and (target or name in ('ADBE Position','ADBE Anchor Point','ADBE Vector Ellipse Size','ADBE Vector Fill Color') or name.startswith(('ADBE Glo2-', 'ADBE Drop Shadow-'))):
            b=first(s,'cdat')
            dim=get(first(s,'tdb4'),2,'H')
            if not 1<=dim<=4 or len(b)<8*dim:
                if target: problems.append('static '+prop)
                continue
            v=struct.unpack_from('>'+str(dim)+'d',b)
            need(all(map(math.isfinite,v)))
            info['properties'][prop]=v
            if target and target not in ('dx','dy'):
                if target=='scale' and (dim<2 or abs(v[0]-v[1])>1e-7): problems.append('nonuniform scale')
                info['channels'][target]=v[0]
    return info

def inspect(file):
    b=Path(file).read_bytes()
    tree=parse(b)
    comps=[]
    for tag,item in allnodes(tree):
        if tag!='Item' or not isinstance(item,list): continue
        c=first(item,'cdta')
        if not c: continue
        need(get(c,4)>0 and get(c,8)>0)
        comps.append(dict(id=get(first(item,'idta'),16),name=label(first(item,'Utf8')),
            size=[get(c,140,'H'),get(c,142,'H')],fps=get(c,8)/get(c,4),
            durationMs=ratio(c,44)*1000,workStartMs=ratio(c,28)*1000,
            workEndMs=ratio(c,36)*1000 if get(c,36)!=0xffffffff else ratio(c,44)*1000,
            layers=[layer(v) for k,v in item if k=='Layr']))
    need(comps,'未找到可识别合成')
    files=set()
    for k,v in allnodes(tree):
        if k=='alas' and isinstance(v,bytes) and b'fullpath' in v:
            try:
                files.add(re.split(r'[\\/]',json.loads(v[v.index(b'{'):].rstrip(b'\0'))['fullpath'])[-1])
            except (ValueError,KeyError,TypeError): pass
    return dict(sha256=hashlib.sha256(b).hexdigest(),externalHints=sorted(files),comps=comps)

def extract(file,req):
    doc=inspect(file)
    need(req['sha256']==doc['sha256'],'工程摘要不一致')
    found=[c for c in doc['comps'] if c['id']==req['compId']]
    need(len(found)==1,'合成无法唯一定位')
    c=found[0]
    a,b=req['startMs'],req['endMs']
    need(0<=a<b<=c['durationMs']+1e-6 and req['roles'])
    if set(req['roles'])=={'outgoingPage','incomingPage'}:
        from page_forward import extract_page
        return extract_page(doc,req)
    tracks={}
    for role,ident in req['roles'].items():
        layers=[l for l in c['layers'] if l['id']==ident]
        need(len(layers)==1,'图层无法唯一定位')
        l=layers[0]
        need(not l['issues'] and not any(t['id']==l['sourceId'] for t in doc['comps']),
             '含未支持的图层依赖或动画，改用对应录屏或单独导出合成')
        need(l['inMs']<=a+1e-6 and l['outMs']>=b-1e-6,'超出图层可用时间')
        channels=l['channels']
        for k,rows in channels.items():
            if k in ('dx','dy'):
                origin=rows[0][3]
                span=c['size'][int(k=='dy')]
                need(span)
                for row in rows:
                    row[3]=(row[3]-origin)/span
                    row[4]/=span
                    row[6]/=span
            if isinstance(rows,list):
                need(rows[0][0]>=a-1e-6 and rows[-1][0]<=b+1e-6,'请选择包含所选层完整关键帧的范围，或将阶段独立成合成')
        tracks[role]=channels
    src=dict(kind='user-aep',sha256=doc['sha256'],compId=c['id'],roles=req['roles'],
             startMs=a,endMs=b,fps=c['fps'],verified=True)
    return dict(key=req['key'],scope=req['scope'],source=src,tracks=tracks)

def validate(src,tracks):
    page='pageForward' in src
    extra={'pageForward'} if page else set()
    need(set(src)==set('kind sha256 compId roles startMs endMs fps verified'.split())|extra and
         src['verified'] is True and re.fullmatch('[a-f0-9]{64}',src['sha256']))
    a,b=src['startMs'],src['endMs']
    need(0<=a<b and 0<src['fps']<=1000 and type(src['compId']) is int)
    need(tracks and len(set(src['roles'].values()))==len(tracks) and set(tracks)==set(src['roles']) and all(type(v) is int for v in src['roles'].values()))
    animated=False
    for role,ch in tracks.items():
        need(re.fullmatch(r'[A-Za-z0-9一-鿿][A-Za-z0-9一-鿿._+-]{0,47}',role) and set(ch)<=set(CHANNELS.values())|({'shadowAlpha','softnessW'} if page else set()))
        for k,v in ch.items():
            if isinstance(v,list):
                prev=a-1e-5
                need(v)
                for row in v:
                    need(len(row)==8 and all(math.isfinite(x) for x in row))
                    t,ip,op,x,vi,ii,vo,io=row
                    need(prev<t<=b+1e-6 and ip in (1,2) and op in (1,2) and 0<=ii<=1 and 0<=io<=1,
                         '时间或缓动不支持，保持帧须另行核对')
                    prev=t
                animated |= len(v)>1
            else: need(math.isfinite(v))
    if page:
        from page_forward import verify
        verify(src,tracks)
    need(animated,'没有可用的动态轨迹')

def at(rows,t):
    if not isinstance(rows,list): return rows
    j=bisect_right(rows,t,key=lambda r:r[0])
    if not j: return rows[0][3]
    if j==len(rows): return rows[-1][3]
    l,r=rows[j-1],rows[j]
    dt=r[0]-l[0]
    p=(t-l[0])/dt
    x,y=l[3],r[3]
    if p==0: return x
    if l[2]==r[1]==1: return x+(y-x)*p
    u=l[7] if l[2]==2 else 1/3
    v=r[5] if r[1]==2 else 1/3
    c=x+(l[6]*dt/1000 if l[2]==2 else y-x)*u
    d=y-(r[4]*dt/1000 if r[1]==2 else y-x)*v
    lo,hi=0.,1.
    for _ in range(36):
        q=(lo+hi)/2
        h=1-q
        if 3*h*h*q*u+3*h*q*q*(1-v)+q**3<p: lo=q
        else: hi=q
    return h**3*x+3*h*h*q*c+3*h*q*q*d+q**3*y

def sample(src,tracks):
    validate(src,tracks)
    a,b=src['startMs'],src['endMs']
    n=math.ceil((b-a)*max(120,src['fps'])/1000)
    need(n*len(tracks)<=500000,'阶段过长，请分段')
    result={}
    for role,ch in tracks.items():
        ts={a,b}|{round(a+(b-a)*i/n,8) for i in range(1,n)}
        for v in ch.values():
            if isinstance(v,list): ts.update(row[0] for row in v if a<row[0]<b)
        out=[]
        for t in sorted(ts):
            z,alpha,rot=[at(ch.get(k,default),t) for k,default in [('scale',1),('alpha',1),('rotation',0)]]
            need(z>=0 and 0<=alpha<=1,'缩放或透明度越界')
            dx,dy=at(ch.get('dx',0),t),at(ch.get('dy',0),t)
            need(max(abs(dx),abs(dy))<=10)
            out.append([t-a,dx,dy,z,alpha,0,rot,1])
        result[role]=out
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('file')
    args=p.parse_args()
    try:
        print(json.dumps(inspect(args.file),ensure_ascii=False,allow_nan=False,indent=2))
    except (OSError,ValueError,TypeError,struct.error) as e:
        p.error(str(e))
