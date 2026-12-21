"""Resolve verified UX asset placements into ordinary player layers before bundling."""
import math
from pathlib import Path


def _numbers(value, count, label):
    if not (isinstance(value, list) and len(value) == count and
            all(type(n) in (int, float) and math.isfinite(n) for n in value)):
        raise ValueError(f'{label} 需要 {count} 个有限数值')
    return value


def _box(value, bounds, label):
    x, y, w, h = _numbers(value, 4, label)
    if not (x >= 0 and y >= 0 and w > 0 and h > 0 and
            x + w <= bounds[0] + 1e-6 and y + h <= bounds[1] + 1e-6):
        raise ValueError(f'{label} 超出画布或为空')
    return x, y, w, h


def _asset_size(path):
    if path.suffix.lower() == '.svg':
        from ux_pair import svg_source
        return svg_source(path)[1]['size']
    from PIL import Image
    with Image.open(path) as image:
        if image.format != 'PNG' or getattr(image, 'is_animated', False):
            raise ValueError('独立 UX 定位仅支持核对后的静态 PNG 或 SVG 图层')
        return image.size


def resolve_placements(score, base):
    """Use screen-local coordinates. Existing absolute player layers stay untouched."""
    sizes = {}

    def walk(layers, parent):
        for layer in layers:
            if 'uxPlacement' in layer:
                label = layer['id']
                spec = layer.pop('uxPlacement')
                if (not isinstance(spec, dict) or set(spec) - {'reference','box','sourceBox'}
                        or parent is None or layer.get('asset') not in score['assets']
                        or 'longShot' in layer or 'size' in layer):
                    raise ValueError(f'{label} 请在屏幕子层指定素材和 uxPlacement，勿同时指定 size 或 longShot')
                sw, sh = _numbers(parent.get('size'), 2, label+' 父层')
                rw, rh = _numbers(spec.get('reference', [sw, sh]), 2, label+' reference')
                if min(sw, sh, rw, rh) <= 0 or abs(sw*rh - sh*rw) > max(sw,sh,rw,rh):
                    raise ValueError(f'{label} 参考屏与目标屏比例不符，请先按目标开孔重新确认坐标')
                x,y,w,h = _box(spec.get('box'), (rw,rh), label+' box')
                path = Path(base) / score['assets'][layer['asset']]
                if path not in sizes:
                    sizes[path] = _asset_size(path)
                aw,ah = sizes[path]
                sx,sy,bw,bh = _box(spec.get('sourceBox',[0,0,aw,ah]), (aw,ah), label+' sourceBox')
                # Keep aspect ratio. Tolerate a single pixel of measurement rounding.
                if abs(w*bh-h*bw) > max(w,h,bw,bh) + 1e-6:
                    raise ValueError(f'{label} 组件与目标区域比例不一致，请检查留白与素材版本，禁止拉伸')
                scale = min(w*sw/rw/bw, h*sh/rh/bh)
                dx = (x+w/2)*sw/rw - sw/2 + (aw/2-sx-bw/2)*scale
                dy = (y+h/2)*sh/rh - sh/2 + (ah/2-sy-bh/2)*scale
                layer['size'] = [aw*scale,ah*scale]
                # Optional keyframes are offsets (in target logical units) from the measured rest pose.
                layer['keys'] = [[k[0],dx+k[1],dy+k[2],*k[3:]]
                                 for k in layer.get('keys',[[0,0,0]])]
            walk(layer.get('children', []),layer)
    walk(score['layers'],None)
