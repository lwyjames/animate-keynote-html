"""Restricted AE forward navigation: nested outgoing content and incoming precomp."""
from copy import deepcopy
from aep_motion import need, at

OUT, IN = 'outgoingPage', 'incomingPage'
SHADOW = 'ADBE Effect Parade/ADBE Drop Shadow/ADBE Drop Shadow-'
ROLES = {OUT, IN}

def one(items, ident):
    found = [x for x in items if x['id']==ident]
    need(len(found)==1, '缺失或重复的合成或图层 ID')
    return found[0]

def centered(layer, center):
    props=layer['properties']
    for prop in ('ADBE Position','ADBE Anchor Point'):
        pos=props.get('ADBE Transform Group/'+prop)
        if pos is not None and not (prop=='ADBE Position' and 'dx' in layer['channels']):
            need(list(pos[:2])==center,'页面容器必须居中且锚点为中心')
    for key,default in [('scale',1),('alpha',1),('rotation',0)]:
        need(layer['channels'].get(key,default)==default,'不支持叠加变换')
    need(set(layer['channels']) <= {'dx','dy','scale','alpha','rotation'})

def extract_page(doc,req):
    comps=doc['comps']
    c=one(comps,req['compId'])
    a,b=req['startMs'],req['endMs']
    w,h=c['size']
    need(w>0 and h>0 and abs(b-a-300)<1e-5,'标准前进需完整 300 ms')
    roles=req['roles']
    incoming=one(c['layers'],roles[IN])
    parents=[l for l in c['layers'] if l['sourceId'] in {k['id'] for k in comps}
             and any(t['id']==roles[OUT] for t in one(comps,l['sourceId'])['layers'])]
    need(len(parents)==1,'上一页必须位于唯一的一级预合成中')
    parent=parents[0]
    old=one(comps,parent['sourceId'])
    new=one(comps,incoming['sourceId'])
    need(c['layers'].index(incoming)<c['layers'].index(parent) and old!=new)
    need(all(k['size']==c['size'] and k['fps']==c['fps'] for k in (old,new)))
    outgoing=one(old['layers'],roles[OUT])
    need(not any(k['id']==outgoing['sourceId'] for k in comps))
    need(not parent['issues'] and not outgoing['issues'] and 'dx' not in parent['channels'] and 'dy' not in parent['channels'])
    need(incoming['issues']==['unsupported animated '+SHADOW+'0002'],'仅支持单个动态投影')
    for layer,offset in [(parent,0),(outgoing,parent['startMs']),(incoming,0)]:
        need(layer['inMs']+offset<=a+1e-5 and layer['outMs']+offset>=b-1e-5)
        centered(layer,[w/2,h/2])
    for layer,child in [(parent,old),(incoming,new)]:
        need(layer['startMs']<=a and b-layer['startMs']<=child['durationMs']+1e-5)
    tracks={}
    for role,layer,offset,x0 in [(OUT,outgoing,parent['startMs'],w/2),(IN,incoming,0,1.5*w)]:
        x=deepcopy(layer['channels']['dx'])
        y=layer['channels']['dy']
        need(len(x)==len(y)==2 and x[0][3]==x0 and all(r[3]==h/2 and r[4]==r[6]==0 for r in y))
        for row in x:
            row[0]=round(row[0]+offset,8)
            row[3]=(row[3]-x0)/w
            row[4]/=w
            row[6]/=w
        tracks[role]={'dx':x}
    props=incoming['properties']
    need(list(props[SHADOW+'0004'])==[0.] and list(props.get(SHADOW+'0001',[255,0,0,0]))==[255,0,0,0]
         and list(props.get(SHADOW+'0006',[0]))==[0],'仅支持零距离黑色投影')
    alpha=[[row[0],row[1],row[2]]+[v[0] for v in row[3:]] for row in props[SHADOW+'0002']]
    for row in alpha:
        for j in (3,4,6): row[j]/=255
    tracks[IN].update(shadowAlpha=alpha,softnessW=props[SHADOW+'0005'][0]/w)
    source=dict(kind='user-aep',sha256=doc['sha256'],compId=c['id'],roles=roles,
                startMs=a,endMs=b,fps=c['fps'],verified=True,
                pageForward=[parent['id'],old['id'],new['id']])
    return dict(key=req['key'],scope=req['scope'],source=source,tracks=tracks)

def verify(src,tracks):
    ids=src['pageForward']
    need(len(ids)==3 and all(type(i) is int and i>0 for i in ids))
    need(set(tracks)==ROLES and set(tracks[OUT])=={'dx'} and
         set(tracks[IN])=={'dx','shadowAlpha','softnessW'})
    a,b=src['startMs'],src['endMs']
    need(abs(b-a-300)<1e-5 and 0<tracks[IN]['softnessW']<=1)
    for role,end in [(OUT,-.5),(IN,-1)]:
        x=tracks[role]['dx']
        need(len(x)==2 and x[0][3]==0 and x[1][3]==end and
             abs(x[0][0]-a)<1e-5 and abs(x[1][0]-b)<1e-5 and
             x[0][2]==x[1][1]==2 and x[0][6]==x[1][4]==0 and
             abs(x[0][7]-.2)<1e-6 and abs(x[1][5]-.8)<1e-6,'前进转场位移或缓动不匹配')
    alpha=tracks[IN]['shadowAlpha']
    need(len(alpha)==2 and abs(alpha[0][0]-a)<1e-5 and abs(alpha[1][0]-a-200)<1e-5
         and alpha[0][3]==0 and abs(alpha[1][3]-.4)<1e-6 and alpha[0][6]==alpha[1][4]==0
         and alpha[0][2]==alpha[1][1]==2 and all(abs(v-1/3)<1e-6 for v in (alpha[0][7],alpha[1][5])),
         '投影时序不符')

def map_page(motion,boxes,out):
    x,y,w,h=boxes[OUT]
    need(h>w>0,"标准页面前进仅适用竖屏")
    need(list(boxes[IN])==[x+w,y,w,h],'下一页初始中心须在上一页右侧一屏')
    ch=motion['tracks'][IN]
    # CSS blur diameter calibrated against the edge profile in the design preview.
    blur=w*ch['softnessW']*.4
    for old,new in zip(out[OUT],out[IN],strict=True):
        need(old[0]==new[0] and abs((old[1]-x)*2-(new[1]-x-w))<1e-5)
        t=motion['source']['startMs']+(new[0]-out[IN][0][0])*1000
        alpha=at(ch['shadowAlpha'],t)
        need(0<=alpha<=1)
        new.extend([alpha,blur])
