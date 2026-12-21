"""Fit recorded, single-phase layer tracks. The output never replaces bank observations."""
import json
import math
from pathlib import Path

LIB = json.loads((Path(__file__).resolve().parents[1]/'assets/motion-curves.json').read_text(encoding='utf8'))
LIMIT = LIB['screening']
FIELDS = ('dx','dy','scale','opacity','rotateY','rotate','clip')


def bezier(time, points):
    # CSS progress is y(x^-1(time)), not y(time).
    if time <= 0 or time >= 1:
        return max(0., min(1.,time))
    x1,y1,x2,y2=points
    def at(u,a,b):
        return u*(3*(1-u)*((1-u)*a+u*b)+u*u)
    lo,hi=0.,1.
    for _ in range(38):
        u=(lo+hi)/2
        if at(u,x1,x2)<time:
            lo=u
        else:
            hi=u
    return at((lo+hi)/2,y1,y2)


def spring(seconds,omega,zeta,v=0.):
    # Unit step, displacement 0 -> 1. v is initial progress per second.
    t=seconds
    a=omega*zeta
    if abs(zeta-1)<1e-7:
        return 1+math.exp(-a*t)*(-1+(v-a)*t)
    if zeta<1:
        b=omega*math.sqrt(1-zeta*zeta)
        return 1+math.exp(-a*t)*(-math.cos(b*t)+(v-a)*math.sin(b*t)/b)
    b=omega*math.sqrt(zeta*zeta-1)
    slow=-omega*omega/(a+b)
    fast=-a-b
    c=(v+fast)/(slow-fast)
    return 1+c*math.exp(slow*t)+(-1-c)*math.exp(fast*t)


def models(duration,params):
    curves={code:(lambda u,p=spec['points']:bezier(u,p)) for code,spec in LIB['bezier'].items()}
    for code,spec in LIB['spring'].items():
        if 'response' in spec:
            w,z,v=2*math.pi/spec['response'],spec['dampingFraction'],0.
        else:
            if params is None:
                continue
            if (not isinstance(params,dict) or set(params)!=set(spec['required'])
                    or not all(type(x) in (float,int) and math.isfinite(x) for x in params.values())):
                raise ValueError('P03 需要四个有限数值，不能使用默认参数')
            v,m,k,d=(params[s] for s in spec['required'])
            if m<=0 or k<=0 or d<0:
                raise ValueError('P03 质量和刚度应为正，阻尼非负')
            w=math.sqrt(k/m)
            z=d/(2*m*w)
            if w<=0 or not all(map(math.isfinite,(w,z))):
                raise ValueError('P03 参数超出计算范围')
        curves[code]=lambda u,w=w,z=z,v=v:spring(duration*u/1000,w,z,v)
    return curves


def measure(frames,col,params):
    times=[r[0] for r in frames]
    values=[r[col] for r in frames]
    def raw(reason,**extra):
        return dict(selected=None,reason=reason,**extra),None
    indexes=[i for i in range(len(values)-1) if abs(values[i+1]-values[i])>1e-10]
    if not indexes:
        return raw('静止')
    start,end=indexes[0],indexes[-1]+1
    t=times[start:end+1]
    span=t[-1]-t[0]
    delta=values[end]-values[start]
    meta=dict(intervalMs=[t[0],t[-1]],samples=len(t))
    if abs(delta)<1e-8:
        return raw('回到起点，保留原轨迹',**meta)
    gaps=[b-a for a,b in zip(t,t[1:])]
    if len(t)<LIMIT['minSamples'] or max(gaps)>span*LIMIT['maxGapFraction']:
        return raw('采样稀疏',**meta)
    u=[(x-t[0])/span for x in t]
    y=[(v-values[start])/delta for v in values[start:end+1]]
    # Duration weighting keeps bursts of variable-rate samples from dominating.
    weights=[(u[min(i+1,len(t)-1)]-u[max(0,i-1)])/2 for i in range(len(t))]
    def err(pred):
        diffs=[abs(a-b) for a,b in zip(pred,y)]
        return math.sqrt(sum(w*d*d for w,d in zip(weights,diffs))),max(diffs)
    funcs=models(span,params)
    results=[]
    for code,fn in funcs.items():
        p=[fn(x) for x in u]
        if not all(math.isfinite(x) for x in p):
            continue
        rms,worst=err(p)
        peak=0.
        # Compare timing of visible over/undershoot on the source time grid.
        for sign in [1,-1]:
            def extreme(seq):
                return max(range(len(t)),key=lambda i:sign*seq[i])
            i,j=extreme(y),extreme(p)
            limit=1 if sign==1 else 0
            if max(sign*(y[i]-limit),sign*(p[j]-limit))>.01:
                peak=max(peak,abs(t[i]-t[j]))
        results.append(dict(id=code,rmse=rms,maxAbs=worst,peakShiftMs=peak))
    results.sort(key=lambda x:x['rmse'])
    best=results[0]
    linear=err(u)[0]
    lead=min(results[1]['rmse'],linear)-best['rmse']
    meta.update(candidates=results,linearRMSE=linear,lead=lead,
                p03='已提供参数' if params is not None else '缺少参数，未参与')
    if best['rmse']>LIMIT['maxRMSE'] or best['maxAbs']>LIMIT['maxAbs']:
        return raw('误差过大',**meta)
    if lead<LIMIT['minLead']:
        return raw('候选难区分或不优于线性',**meta)
    if best['peakShiftMs']>sorted(gaps)[len(gaps)//2]*LIMIT['maxPeakShiftFrames']:
        return raw('峰值时刻不符',**meta)
    fn=funcs[best['id']]
    def interpolate(i,f):
        a,b=values[i],values[i+1]
        if i<start or i>=end or a==b:
            return a+(b-a)*f
        ua,ub=u[i-start],u[i+1-start]
        left,right=fn(ua),fn(ub)
        # Preserve every measurement, no extra extremes or invented overshoots.
        if abs(right-left)<1e-9 or (right-left)*(b-a)*delta<=0:
            return a+(b-a)*f
        progress=(fn(ua+(ub-ua)*f)-left)/(right-left)
        return a+(b-a)*min(1.,max(0.,progress))
    return dict(selected=best['id'],reason='帧间拟合',**meta),interpolate


def fit(tracks,options=None):
    """Input is already validated by motion_bank. Keep fitted keys separate from originals."""
    options=options or {}
    if not isinstance(options,dict) or set(options)-{'springs','raw'}:
        raise ValueError('曲线选项只接受 springs 和 raw')
    springs=options.get('springs',{})
    raw=options.get('raw',[])
    keys={role+'.'+name for role in tracks for name in FIELDS}
    if not isinstance(springs,dict) or not isinstance(raw,list) or (set(springs)|set(raw))-keys:
        raise ValueError('请检查图层和属性名')
    out={}
    report={'schema':LIB['schema'],'screening':LIMIT,'layers':{},'springs':springs}
    for role,frames in tracks.items():
        observed=report['layers'][role]={}
        fns=[]
        for col,name in enumerate(FIELDS,1):
            channel=role+'.'+name
            if channel in raw:
                detail,fn={'selected':None,'reason':'指定保留原轨迹'},None
            else:
                detail,fn=measure(frames,col,springs.get(channel))
            observed[name]=detail
            fns.append(fn)
        if not any(fns):
            out[role]=frames
            continue
        rows=out[role]=[]
        for i,(a,b) in enumerate(zip(frames,frames[1:])):
            rows.append(a)
            n=min(32,max(1,math.ceil((b[0]-a[0])*120/1000)))
            for j in range(1,n):
                f=j/n
                rows.append([a[0]+(b[0]-a[0])*f]+[
                    fn(i,f) if fn else a[k]+(b[k]-a[k])*f for k,fn in enumerate(fns,1)])
        rows.append(frames[-1])
    return out,report
