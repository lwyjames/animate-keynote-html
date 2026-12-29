"""Build a self-contained macOS Keynote automation kit from an authored slide score."""
import argparse
import json
import re
import struct
import subprocess
import time
import zlib
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

TEMPLATES = Path(__file__).resolve().parents[1] / 'assets'
LIVE = '''#!/bin/bash
set -eu
cd -P -- "$(dirname "$0")"
exec /bin/bash "$PWD/Build.command" --live "$@"
'''


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def integer(value, low, high, field):
    require(type(value) is int and low <= value <= high, f'{field} must be an integer in [{low}, {high}]')
    return value


def text(value):
    require(isinstance(value, str), 'Text fields must be strings')
    value = value.replace('\r\n', '\n').replace('\r', '\n').replace('\t', ' ')
    require(not re.search(r'[\x00-\x09\x0b-\x1f\x7f\u2028\u2029]', value), 'Unsupported control character')
    return value


def apple(value):
    """Escape literal data once and never evaluate it as an AppleScript fragment."""
    if type(value) is int:
        return str(value)
    if isinstance(value, list):
        return '{' + ', '.join(map(apple, value)) + '}'
    return '"' + text(value).replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n') + '"'


def stage(width, height, color):
    """Create a plain black or white stage object independent of localized themes."""
    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag+data))
    head = struct.pack('>IIBBBBB', width, height, 8, 0, 0, 0, 0)
    line = b'\x00' + (b'\x00' if color == '#000000' else b'\xff') * width
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', head)
            + chunk(b'IDAT', zlib.compress(line*height)) + chunk(b'IEND', b''))


def unique(pairs):
    out = {}
    for name, value in pairs:
        require(name not in out, 'Duplicate JSON key '+name)
        out[name] = value
    return out


def local(folder, entry):
    path = (folder / text(entry)).resolve(strict=True)
    require(not Path(entry).is_absolute() and folder in path.parents and path.is_file(), 'Use a project-local file')
    return path


def plan(src):
    from PIL import Image
    data = json.loads(src.read_text(encoding='utf-8-sig'), object_pairs_hook=unique)
    require(isinstance(data, dict), 'Need a JSON object')
    title = text(data.get('title', 'Keynote'))
    width = integer(data.get('width', 3240), 100, 8192, 'width')
    height = integer(data.get('height', 1080), 100, 8192, 'height')
    require(('width' in data) == ('height' in data), 'Specify both canvas dimensions')
    color = text(data.get('background', '')).upper()
    require(color in ('#000000', '#FFFFFF'), 'Confirm black or white stage background')
    require(data.get('cameraMode') in ('motion', 'fixed'), 'Confirm cameraMode')
    sources, slides = data.get('assets'), data.get('slides')
    require(isinstance(sources, dict) and sources, 'Missing assets')
    require(isinstance(slides, list) and len(slides) >= 2, 'Need at least two native states')
    photos = integer(data.get('photosUntil', 0), 0, len(slides), 'photosUntil')
    media = {'stage.png': stage(width, height, color)}
    names, sizes, warnings = {}, {}, set()
    for i, (key, raw) in enumerate(sources.items(), 1):
        require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,55}', key), 'Use a short ASCII layer id: '+key)
        path = local(src.parent, raw)
        with Image.open(path) as pic:
            require(pic.format == 'PNG' and not getattr(pic, 'is_animated', False), key+' requires one still PNG')
            require(pic.getexif().get(274, 1) == 1, key+' has unapplied EXIF orientation')
            sizes[key] = pic.size
            pic.load()
        names[key] = f'{i:03d}-{key}.png'
        media[names[key]] = path
    frames, ids, previous, used, at = [], set(), [], set(), 0
    for index, slide in enumerate(slides, 1):
        require(isinstance(slide, dict), f'Slide {index} must be an object')
        tag = text(slide['id'])
        require(tag.strip() and tag not in ids and '\n' not in tag, 'Invalid/duplicate slide id: '+tag)
        ids.add(tag)
        notes, cue = text(slide.get('notes', '')), text(slide.get('liveCue', '')).strip()
        delay = integer(slide.get('delayMs', 0), 0, 3600000, tag+' delayMs')
        duration = integer(slide.get('durationMs', 0), 0, 600000, tag+' durationMs')
        effect = slide.get('effect', 'none' if index == len(slides) else 'magic')
        if index == len(slides):
            require(not (duration or delay or cue) and effect == 'none', 'Final state has no outgoing transition')
        else:
            require(effect in ('magic', 'dissolve') and duration > 0, tag+' needs a timed magic/dissolve transition')
        layers = [['stage.png', 0, 0, width, height, 100]]
        keys = []
        require(isinstance(slide.get('layers'), list), tag+' needs a layer list')
        for row in slide['layers']:
            require(isinstance(row, list) and len(row) == 6, tag+' needs [id,x,y,w,h,opacityPercent]')
            key, x, y, w, h, alpha = row
            require(isinstance(key, str) and key in names and key not in keys, tag+' unknown/duplicate layer '+str(key))
            for pos in (x, y):
                integer(pos, -100000, 100000, tag+' '+key+' coordinate')
            for length in (w, h):
                integer(length, 1, 100000, tag+' '+key+' dimension')
            integer(alpha, 0, 100, tag+' '+key+' opacity')
            sw, sh = sizes[key]
            require(abs(w*sh-h*sw) <= 1.5*max(sw, sh), f'{tag} {key}: aspect mismatch. Crop or mask the original first.')
            if max(w/sw, h/sh) > 1.25 and alpha:
                warnings.add(f'{key} 源图为 {sw} × {sh}，请检查大屏放大后的清晰度。')
            keys.append(key)
            used.add(key)
            layers.append([names[key], x, y, w, h, alpha])
        require(keys == [k for k in previous if k in keys] + [k for k in keys if k not in previous],
                tag+' changes z-order. Keep common layers in order and pre-place new lower layers at 0% opacity.')
        if frames and frames[-1][6] == 'magic':
            require(set(keys) & set(previous), tag+' has no shared layer. Use dissolve on the previous slide.')
        previous = keys
        frames.append([at, delay, duration, tag, notes, layers, effect, cue])
        at += delay + duration
    require(set(names) == used, 'Remove unused assets: '+', '.join(sorted(set(names)-used)))
    audio, credit = '', ''
    if data.get('previewAudio'):
        path = local(src.parent, data['previewAudio'])
        require(path.suffix.lower() in ('.wav', '.mp3', '.m4a', '.aac'), 'Unsupported preview audio')
        credit = text(data.get('audioCredit', '')).strip()
        require(credit, 'Identify the reference audio and disclose synthetic speech')
        audio = 'Reference/Voice'+path.suffix.lower()
        media[audio] = path
    # Keep a portable, rebuildable score. Do not copy local paths or unrecognized project fields.
    portable = dict(title=title, width=width, height=height, background=color, cameraMode=data['cameraMode'],
                    assets={k: 'Assets/'+v for k, v in names.items()}, slides=[],
                    tailMs=integer(data.get('tailMs', 500), 0, 3600000, 'tailMs'))
    if audio:
        portable.update(previewAudio=audio, audioCredit=credit)
    if photos:
        portable.update(photosUntil=photos)
    for s, f in zip(slides, frames):
        shot = dict(id=f[3], notes=f[4], layers=s['layers'])
        if f[2]:
            shot.update(delayMs=f[1], durationMs=f[2], effect=f[6])
        if f[7]:
            shot.update(liveCue=f[7])
        portable['slides'].append(shot)
    return dict(title=title, width=width, height=height, frames=frames, audio=audio, credit=credit,
                ms=at+portable['tailMs']), media, sorted(warnings), portable


def guide(p, warnings, photos):
    cues = [f'第 {i} 页　{r[7]}' for i, r in enumerate(p['frames'], 1) if r[7]]
    live = ('双击 Live.command 生成现场版，在下列页面等候点按。\n'+'\n'.join(cues)) if cues else '本版按自动时间表播放。'
    if photos:
        live += f'\n仅制作相册段时，可加 --photos-only 生成前 {photos} 页，停在照片上。'
    return f"""{p['title']}　{p['width']} × {p['height']}　共 {len(p['frames'])} 页
完整解压，先启动一次 Keynote 并退出放映。双击 Build.command 生成自动版。
也可打开终端输入 /bin/bash 和空格，将 Build.command 拖入终端后回车。
首次运行请允许终端控制 Keynote。生成期间不要操作新文稿。
文稿和 Build.log 在 Output 的独立子目录内。请从第 1 页放映并核对实际过渡。
{live}

可在命令末尾加 --check 仅检查素材及本机脚本环境，或加 --until N 只做前 N 页。
同时装有两版时，可用 --modern 或 --classic 指定 Keynote 版本。
若看到 -1743，在系统设置 → 隐私与安全性 → 自动化检查终端的 Keynote 权限。
WARN 日志中的字段 1–5 分别是 x、y、宽度、高度、不透明度。请核对相关页。

保留 Score.json 和素材，后续可以交回修改并重新生成。修改 JSON 后须重新打包。
打开 Preview.html 查看自动版图层模拟。浏览器插值与 Keynote 缓动可能有差异。
{p['credit']}
文稿默认静音。所有分层图片可以独立移动、缩放和替换，图片上的字不能直接键入修改。
在对象列表中选择图层，修改相邻页时保留原对象，在离场页的动画效果中调整延迟和时长。
自动版时间表（页号 / 到达毫秒 / 延迟毫秒 / 过渡毫秒 / 原生过渡）
""" + '\n'.join(f'{i}　{r[3]}　{r[0]}　{r[1]}　{r[2]}　{r[6]}' for i,r in enumerate(p['frames'],1)) + '\n' + '\n'.join(warnings) + '\n'


def build(src, dest):
    src, dest = Path(src).resolve(), Path(dest)
    require(dest.suffix.lower() == '.zip', 'Specify a new .zip package')
    p, media, warnings, portable = plan(src)
    photos = portable.get('photosUntil', 0)
    frames = p['frames']
    shots = [f'    set end of knStates to {apple(r)}' for r in frames]
    table = '\n'.join(['    set knStates to {}', *shots, '    return knStates'])
    assets = ['Assets/'+name for name in media if '/' not in name]
    values = dict(WIDTH=str(p['width']), HEIGHT=str(p['height']), COUNT=str(len(frames)),
                  PHOTOHELP=' [--photos-only]' if photos else '',
                  PHOTOCASE=f'--photos-only) pages={photos} ;;' if photos else '',
                  FILES=str(len(assets)), ASSETS=' '.join(assets), TABLE=table,
                  PLAN=json.dumps(p, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c'))
    def render(ext):
        source = (TEMPLATES/('keynote-mac.'+ext)).read_text(encoding='utf-8')
        return re.sub(r'__([A-Z]+)__', lambda m: values[m[1]], source)
    package = {'Preview.html': render('html'), 'Source/Build.applescript': render('applescript'),
               'Build.command': render('sh'), 'README.txt': guide(p, warnings, photos),
               'Score.json': json.dumps(portable, ensure_ascii=False, indent=2)+'\n'}
    if any(s[7] for s in frames):
        package['Live.command'] = LIVE
    for name, item in media.items():
        package[name if '/' in name else 'Assets/'+name] = item
    for name, data in package.items():
        if name.endswith('.command'):
            subprocess.run(['bash','-n'], input=data, text=True, check=True)
    timestamp = time.localtime()[:6]
    with ZipFile(dest, 'x') as archive:
        for name, data in package.items():
            info = ZipInfo('Keynote-Mac/'+name, timestamp)
            info.create_system = 3
            info.external_attr = (0o100755 if name.endswith('.command') else 0o100644) << 16
            archive.writestr(info, data.read_bytes() if isinstance(data, Path) else data, compress_type=ZIP_DEFLATED)
    with ZipFile(dest) as archive:
        require(archive.testzip() is None, 'Archive integrity failure')
    print(dest, len(frames), 'slides,', frames[-1][0], 'ms to last slide')
    for msg in warnings:
        print('WARN', msg)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('score')
    parser.add_argument('archive')
    args = parser.parse_args()
    try:
        build(args.score, args.archive)
    except (KeyError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
