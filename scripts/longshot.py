"""Validate screenshot pixel coordinates and tile long sources for the offline player."""
import math
import base64
import io
from pathlib import Path


def prepare(data, folder):
    def visit(rows):
        for row in rows:
            if 'longShot' in row:
                yield row
            yield from visit(row.get('children', []))
    jobs = list(visit(data['layers']))
    if not jobs:
        return {}
    from PIL import Image, ImageOps
    tiles, sources = {}, {}
    for row in jobs:
        cfg = row['longShot']
        def require(ok, what):
            if not ok:
                raise ValueError(f"{row['id']}: {what}")
        ref = cfg['source']
        require(ref in data['assets'] and 'asset' not in row and 'text' not in row,
                'Use longShot.source alone for this layer')
        if ref not in sources:
            path = Path(folder) / data['assets'][ref]
            with Image.open(path) as img:
                require(not getattr(img,'is_animated',False), 'Static screenshot required')
                im = ImageOps.exif_transpose(img).convert('RGBA')
            w,h = im.size
            names = []
            for y in range(0,h,2048):
                buf = io.BytesIO()
                im.crop((0,y,w,min(y+2048,h))).save(buf,format='PNG')
                key = f'__strip_{len(tiles)}'
                require(key not in data['assets'], 'Reserved tile name')
                tiles[key] = 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode()
                names.append(key)
            sources[ref] = (im, names)
        im,names = sources[ref]
        w,h = im.size
        sw,sh = row['size']
        screen = round(w * sh / sw)
        top,bot = cfg.get('top',0),cfg.get('bottom',0)
        require(all(type(n) is int and n>=0 for n in (top,bot)) and top+bot<screen<=h,
                'Check the fixed bars, aperture ratio and source height')
        view = screen-top-bot
        body = h-top-bot
        cfg.update(width=w,height=h,screen=screen,top=top,bottom=bot,tiles=names)
        def track(points,limit,steps=False):
            prev = -1
            require(isinstance(points,list) and points,'Missing motion samples')
            for key in points:
                require(2<=len(key)<=3 and math.isfinite(key[0]) and 0<=key[0]<=data['duration']
                        and key[0]>prev and math.isfinite(key[1]) and 0<=key[1]<=limit,
                        'Invalid time or pixel position')
                if len(key)==3:
                    require(not steps and key[2] in ('smooth','linear','out','in','hold'),'Unknown easing')
                prev=key[0]
        if 'scroll' in cfg:
            track(cfg['scroll'],body-view)
        if cfg['mode']=='scroll':
            require('scroll' in cfg and 'lines' not in cfg, 'Scroll needs explicit offset samples')
        else:
            require(cfg['mode']=='stream','Expected scroll or stream')
            pos=cfg['start']
            require(type(pos) is int and 0<=pos<body and cfg.get('lines'),'Missing stream start or bands')
            require(0<=cfg.get('gap',0)<view and cfg.get('follow',0)>=0,'Invalid gap or follow duration')
            if 'background' in cfg:
                bg=cfg['background']
                require(bg in data['assets'] and bg!=ref,'Supply a separate blank body screenshot crop')
                with Image.open(folder / data['assets'][bg]) as under:
                    require(under.size==(w,view),'Background must match visible body size')
            else:
                x,y=cfg['sample']
                require(all(type(n) is int for n in (x,y)) and 0<=x<w and 0<=y<h,'Check background sample')
                r,g,b,a=im.getpixel((x,y))
                require(a==255,'Sample an opaque, uniform background')
                cfg['paper']=f'rgb({r},{g},{b})'
            last=-1
            for end,steps in cfg['lines']:
                require(type(end) is int and pos<end<=body,'Invalid stream band boundary')
                track(steps,w,True)
                require(steps[0][0]>=last and steps[-1][1]==w and
                        all(k[1]<=j[1] for k,j in zip(steps,steps[1:])),
                        'Stream bands must complete in order, ending at full width')
                last=steps[-1][0]
                pos=end
            require(pos==body,'Include the complete body through its last row')
    # A normal layer may intentionally use the same file elsewhere.
    def ordinary(rows):
        for row in rows:
            yield row.get('asset')
            yield row.get('longShot',{}).get('background')
            yield from ordinary(row.get('children',[]))
    for ref in sources.keys()-set(ordinary(data['layers'])):
        del data['assets'][ref]
    return tiles
