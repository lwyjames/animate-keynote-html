"""Inspect static SVG sources, compare to a PNG and split a selected layer in paint order."""
import argparse
import copy
import json
import math
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from hashlib import sha256
from pathlib import Path

NS='http://www.w3.org/2000/svg'
ET.register_namespace('', NS)
ET.register_namespace('xlink','http://www.w3.org/1999/xlink')
KEEP={'defs','style','title','desc','metadata','mask','clipPath','pattern','filter',
      'symbol','linearGradient','radialGradient','marker'}
DRAW={'g','path','image','text','use','rect','circle','ellipse','line','polygon','polyline'}
def tag(name):
    return name.rsplit('}',1)[-1]

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def svg_source(path):
    raw=Path(path).read_bytes()
    text=raw.decode('utf-8-sig')
    require(not re.search(r'<!DOCTYPE|<!ENTITY|<\?(?!xml\s)|\x00',text,re.I),'SVG 不接受 DTD、实体或外部处理指令')
    root=ET.fromstring(text)
    require(root.tag=='{'+NS+'}svg','需要带 SVG 命名空间的根节点')
    ids=set()
    refs=set()
    layers=[]
    features=set()
    def styles(v):
        require(not re.search(r'@import|@font-face|javascript:|/\*|\\',v,re.I),'样式依赖不能离线核对')
        for match in re.finditer(r'url\s*\(([^)]*)\)',v,re.I):
            val=match[1].strip().strip(chr(34)+chr(39))
            require(val.startswith('#'),'SVG 含外部样式资源')
            refs.add(val[1:])
    def walk(node,hidden=False):
        t=tag(node.tag)
        require(t.lower() not in {'script','foreignobject','set','discard','audio','video','iframe','handler'}
                and not t.lower().startswith('animate'),'只接受静态 SVG')
        ident=node.get('id')
        if ident:
            require(ident not in ids,'SVG 内部 ID 重复')
            ids.add(ident)
        if t=='style':
            styles(node.text or '')
            require(not re.search(r'animation\s*[:\-]|@keyframes|transition\s*[:\-]',node.text or '',re.I),'动态 CSS 不可用')
        for k,v in node.attrib.items():
            name=tag(k).lower()
            require(not name.startswith('on') and name not in {'base','src'},'SVG 含事件或外部基址')
            if name=='href':
                if v.startswith('#'):
                    refs.add(v[1:])
                else:
                    require(t in {'image','feImage'} and re.fullmatch(
                        r'data:image/(?:png|jpeg|webp);base64,[a-zA-Z0-9+/=\s]+',v),'只允许本地引用或内嵌静态位图')
            elif name=='style' or 'url' in v.lower():
                styles(v)
                require(not re.search(r'(animation|transition)\s*[:\-]',v,re.I),'动态样式不可用')
        if t in {'text','filter','mask','clipPath','image','use','style','feImage','pattern'}:
            features.add(t)
        hidden=hidden or t in KEEP
        if not hidden and t in DRAW and ident:
            layers.append({'id':ident,'type':t})
        for child in node:
            walk(child,hidden)
    walk(root)
    require(not refs-ids,'存在未解析的内部引用')
    def px(x):
        m=re.fullmatch(r'\s*([0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:px)?\s*',x or '')
        return float(m[1]) if m else None
    w,h=px(root.get('width')),px(root.get('height'))
    if root.get('viewBox'):
        vb=list(map(float,re.split(r'[\s,]+',root.get('viewBox').strip())))
    else:
        require(w and h,'缺少 viewBox 或有效画布尺寸')
        vb=[0,0,w,h]
    require(len(vb)==4 and all(map(math.isfinite,vb)) and min(vb[2:])>0,'viewBox 无效')
    if w is None and h is not None: w=h*vb[2]/vb[3]
    if h is None and w is not None: h=w*vb[3]/vb[2]
    if w is None and h is None: w,h=vb[2:]
    require(all(math.isfinite(k) and k>0 for k in [w,h]),'SVG 画布无效')
    info=dict(sha256=sha256(raw).hexdigest(),size=[w,h],viewBox=vb,
              features=sorted(features),layers=layers)
    return root,info

def ratio_ok(size,target):
    w,h=size
    x,y=target
    return abs(w*y-h*x)<=max(w,h)*1.01

def split(root,ident):
    # Keep the original ancestry and definitions in each standalone SVG.
    parents={c:n for n in root.iter() for c in n}
    selected=next((n for n in root.iter() if n.get('id')==ident),None)
    require(selected is not None and tag(selected.tag) in DRAW,'未找到可独立提取的图层')
    route=[]
    while selected is not root:
        parent=parents[selected]
        require(tag(parent.tag) in {'svg','g'},'不可单独拆分定义或复杂容器')
        route.append(list(parent).index(selected))
        selected=parent
    for part in ['below','moving','above']:
        tree=copy.deepcopy(root)
        node=tree
        for level,idx in enumerate(reversed(route)):
            children=list(node)
            for j,c in enumerate(children):
                if tag(c.tag) in KEEP:continue
                if j==idx:
                    if level==len(route)-1 and part!='moving':node.remove(c)
                elif part=='moving' or (part=='below' and j>idx) or (part=='above' and j<idx):
                    node.remove(c)
            node=children[idx]
        yield part,tree

def render(src,dst,size):
    w,h=size
    require(0<w<=65535 and 0<h<=65535 and w*h<=50000000,'请按授权演示范围分段比对超长图')
    if shutil.which('resvg'):
        cmd=['resvg','--width',str(w),'--height',str(h),str(src),str(dst)]
    elif shutil.which('rsvg-convert'):
        cmd=['rsvg-convert','-w',str(w),'-h',str(h),'-o',str(dst),str(src)]
    elif shutil.which('inkscape'):
        cmd=['inkscape',str(src.resolve()),'--export-area-page','--export-width='+str(w),
             '--export-height='+str(h),'--export-filename='+str(dst.resolve())]
    else:
        raise ValueError('缺少 SVG 渲染器，请用目标浏览器等尺寸离线渲染后比对')
    subprocess.run(cmd,check=True,capture_output=True,timeout=90)
    from PIL import Image
    with Image.open(dst) as im:
        require(im.size==tuple(size),'SVG 导出尺寸不符')
        return im.convert('RGBA')

def compare(a,b,out):
    from PIL import ImageChops as C
    require(a.size==b.size,'对比图尺寸不一致')
    # Ignore invisible RGB payloads in fully transparent pixels.
    channels=C.difference(a.convert('RGBa'),b.convert('RGBa')).split()
    delta=C.lighter(C.lighter(channels[0],channels[1]),C.lighter(channels[2],channels[3]))
    delta.save(out)
    return {'maxChannelDelta':delta.getextrema()[1], 'changedBounds':delta.getbbox(),
            'fractionAbove8':sum(delta.histogram()[9:])/(a.width*a.height)}

def review(svg,png,folder,layer):
    from PIL import Image
    root,info=svg_source(svg)
    folder.mkdir(parents=True,exist_ok=False)
    size=[max(1,round(k)) for k in info['size']]
    ref=None
    if png:
        with Image.open(png) as im:
            require(im.format=='PNG' and not getattr(im,'is_animated',False),'视觉基准应为静态 PNG')
            size=list(im.size)
            require(ratio_ok(info['size'],size),'两图比例不一致，不拉伸，先核对设备、裁边和版本')
            ref=im.convert('RGBA')
        info['pngSha256']=sha256(png.read_bytes()).hexdigest()
    info['renderSize']=size
    full=render(svg,folder/'render.png',size)
    if ref is not None:
        info['visualDiff']=compare(ref,full,folder/'diff.png')
    if layer:
        info['selectedLayer']=layer
        merged=Image.new('RGBA',size)
        for name,tree in split(root,layer):
            path=folder/(name+'.svg')
            ET.ElementTree(tree).write(path,encoding='utf-8',xml_declaration=True)
            svg_source(path)
            frame=render(path,folder/(name+'.png'),size)
            if name=='moving':
                info['movingBounds']=frame.getchannel('A').getbbox()
                require(info['movingBounds'],'所选图层没有可见像素')
            merged.alpha_composite(frame)
        merged.save(folder/'merged.png')
        info['splitDiff']=compare(full,merged,folder/'split-diff.png')
        if ref is not None:
            info['mergedVsPng']=compare(ref,merged,folder/'merged-vs-png.png')
    (folder/'review.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf8')
    return info

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('svg',type=Path)
    p.add_argument('--png',type=Path)
    p.add_argument('--out',type=Path)
    p.add_argument('--layer')
    a=p.parse_args()
    try:
        require(a.out or not (a.png or a.layer),'比图和拆层需要新的 --out 目录')
        result=review(a.svg,a.png,a.out,a.layer) if a.out else svg_source(a.svg)[1]
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (ValueError,ET.ParseError,OSError,subprocess.SubprocessError,RecursionError) as exc:
        p.error(str(exc))
