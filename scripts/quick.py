"""Stage a pair of aligned phone images. Emit an editable score next to the HTML."""
import argparse,json,os,sys
from pathlib import Path
from PIL import Image
sys.dont_write_bytecode=True
from build import build
p=argparse.ArgumentParser()
p.add_argument('before',type=Path);p.add_argument('after',type=Path);p.add_argument('html',type=Path)
p.add_argument('--title',default='',help='External headline, only if requested')
p.add_argument('--result',default='',help='External result copy, only if requested')
p.add_argument('--background',choices=['black','white'],required=True)
p.add_argument('--camera',choices=['motion','fixed'],required=True)
p.add_argument('--focus',nargs=2,type=float,help='Tap position or camera focus (normalized x y)')
p.add_argument('--trigger',choices=['tap','auto','external'],required=True)
p.add_argument('--seconds',type=float,required=True)
p.add_argument('--split',action='store_true',help='use a left-to-right reveal for a comparison')
a=p.parse_args()
if a.trigger=='tap' and a.focus is None:
    p.error('请先向用户确认点击位置，再用 --focus x y 指定落点。')
if a.camera=='motion' and a.focus is None:
    p.error('带运镜时请根据分镜用 --focus x y 指定取景重点。')
bg={'black':'#000000','white':'#FFFFFF'}[a.background]
assert a.html.suffix.lower()=='.html'
assert a.seconds>0 and all(0<=u<=1 for u in (a.focus or (.5,.5)))
with Image.open(a.before) as im:w,h=im.size
with Image.open(a.after) as im:assert im.size==(w,h),'Align the two states before staging.'
a.title=a.title.strip();a.result=a.result.strip()
copy=bool(a.title or a.result)
anchor=435 if copy else 0
scale=min(920/h,(820 if copy else 1560)/w)
W,H=w*scale,h*scale
x,y=[(u-.5)*v for u,v in zip(a.focus or (.5,.5),[W,H])]
zoom=min(1.65,(985 if copy else 1800)/W)
cx=max(390,min(495,435-zoom*x)) if copy else max(-270,min(270,-zoom*x))
cy=max(-365,min(365,-y*zoom))
def keys(*seq):return [[round(f*a.seconds,5),*args] for f,*args in seq]
def state(n,ks):return dict(id=n,asset=n,size=[W,H],keys=ks)
# A static comparison needs no extra establishing zoom. Push only for a chosen focus.
cam=keys((0,anchor,0,1))
if a.camera=='motion':
    cam += keys((.20,anchor,0,1),(.42,cx,cy,zoom),(.80,cx,cy,zoom),(.94,anchor,0,1))
reveal=keys((0,0,0,1,1,0,0,0),(.515,0,0,1,1,0,0,0),(.63,0,0)) if a.split else keys((0,0,0,1,0),(.515,0,0,1,0),(.54,0,0))
children=[state('before',[[0,0,0]]),state('after',reveal)]
if a.trigger=='tap':
    children.append(dict(id='touch',size=[34,34],keys=keys((0,x,y,1,0),(.48,x,y,1,0),(.505,x,y,.78,1),(.535,x,y,1.1,0)),style=dict(background='rgba(255,255,255,.74)',border='1.5px solid rgba(60,60,60,.32)',borderRadius='50%')))
layers=[dict(id='device',size=[W,H],keys=cam,children=children)]
for n,t,ks in [('headline',a.title,keys((.16,-465,35,1,0),(.29,-465,0),(.53,-465,0),(.61,-465,-28,1,0))),('benefit',a.result,keys((.61,-465,30,1,0),(.73,-465,0)))]:
    if not t:continue
    sz=min(98,820/max(map(len,t.splitlines())))
    layers.append(dict(id=n,text=t,size=[850,400],keys=ks,style=dict(fontSize=f'{sz}px',fontWeight='600',color='#FFFFFF' if a.background=='black' else '#181819',textAlign='center')))
out=a.html.with_suffix('.json')
paths={k:os.path.relpath(v,out.parent) for k,v in [('before',a.before),('after',a.after)]}
out.write_text(json.dumps(dict(title=a.title or a.html.stem,duration=a.seconds,background=bg,cameraMode=a.camera,assets=paths,layers=layers),ensure_ascii=False,indent=2),encoding='utf8')
build(out,a.html)
