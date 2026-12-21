"""Check an independent shot list against the screenshot files selected for production."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from PIL import Image, ImageOps
from ux_pair import svg_source, ratio_ok


def validate(data, base):
    problems = []

    def index(key, field):
        rows = data.get(key)
        if not isinstance(rows, list):
            problems.append(f'{key} 缺失或格式有误')
            return {}
        found = {}
        for n, row in enumerate(rows, 1):
            value = row.get(field) if isinstance(row, dict) else None
            if not isinstance(value, str) or not value.strip():
                problems.append(f'{key} 第 {n} 行缺少 {field}')
                continue
            if value in found:
                problems.append(f'{key} 重复项 {value}')
                continue
            if not re.fullmatch(r'UX[0-9]{3,}', str(row.get('id', ''))):
                problems.append(f'{value} 截图编号不规范')
            if not re.fullmatch(r'v[0-9]{2,}', str(row.get('version', ''))):
                problems.append(f'{value} 缺少有效版本')
            found[value] = row
        return found

    needs = index('needs', 'slot')
    bindings = index('bindings', 'slot')
    images = index('images', 'id')
    # Legacy slots (S01-主屏-状态, S01-D01-屏幕-状态) have no row suffix.
    row_pattern = re.compile(r'^(S[0-9]{2,}-[0-9]{2,})(?:-|$)')
    if any(row_pattern.match(slot) for slot in needs.keys() | bindings.keys()):
        for name, group in [('needs', needs), ('bindings', bindings)]:
            seen = set()
            for slot in group:
                match = row_pattern.match(slot)
                if not match:
                    problems.append(f'{name} {slot} 缺少行编号，不能混用新旧映射')
                    continue
                row_id = match[1]
                if row_id in seen:
                    problems.append(f'{name} 行编号重复 {row_id}')
                seen.add(row_id)
    multi = 'devices' in data or any(
        any(k in row for k in ('device', 'screen', 'targets'))
        for group in (needs, bindings, images) for row in group.values())
    if multi:
        devices = data.get('devices')
        if not isinstance(devices, dict) or not devices:
            problems.append('缺少多设备清单 devices')
            devices = {}
        valid = set()
        for device, screens in devices.items():
            if (not re.fullmatch(r'D[0-9]{2,}', device) or not isinstance(screens, list)
                    or not all(isinstance(s, str) and s.strip() for s in screens)
                    or len(set(screens)) != len(screens)):
                problems.append(f'{device} 设备或屏幕标识无效')
                continue
            valid.update(f'{device}-{s}' for s in screens)
        required = set()
        assigned = {}
        for code, image in images.items():
            targets = image.get('targets')
            if (not isinstance(targets, list) or not targets
                    or not all(isinstance(t, str) and t in valid for t in targets)):
                problems.append(f'{code} 缺少或错配适用设备与屏幕')
                continue
            assigned[code] = set(targets)
        for slot, need in needs.items():
            device, screen = need.get('device'), need.get('screen')
            target = f'{device}-{screen}'
            if (not isinstance(device, str) or not isinstance(screen, str)
                    or target not in valid or not re.fullmatch(r'S[0-9]+(?:-[0-9]{2,})?-'+re.escape(target)+r'-.+', slot)):
                problems.append(f'{slot} 与设备或屏幕不符')
                continue
            required.add(target)
            code = need.get('id')
            if isinstance(code, str) and target not in assigned.get(code, set()):
                problems.append(f'{slot} 截图 {code} 未核对用于 {target}')
            if slot in bindings and any(bindings[slot].get(k) != need[k] for k in ('device','screen')):
                problems.append(f'{slot} 实际装配端错配，应为 {target}')
        for target in sorted(valid - required):
            problems.append(f'{target} 缺少分镜用图')
    if not needs:
        problems.append('分镜用图需求为空，先按分镜列出所有需用截图的位置')
    used = set()
    for slot, need in needs.items():
        code, version = need.get('id'), need.get('version')
        if not isinstance(code, str):
            continue
        used.add(code)
        if slot not in bindings:
            problems.append(f'{slot} 漏配 {code}')
        elif any(bindings[slot].get(k) != need.get(k) for k in ('id', 'version')):
            problems.append(f'{slot} 错配，应使用 {code} {version}')
        if code not in images:
            problems.append(f'{slot} 未提供 {code} 的 PNG + SVG')
        elif images[code].get('version') != version:
            problems.append(f'{slot} {code} 版本不一致，应使用 {version}')
    for slot in bindings.keys() - needs.keys():
        problems.append(f'分镜外的绑定 {slot}')
    hashes = {}
    for code, image in images.items():
        if code not in used:
            problems.append(f'{code} 未被分镜引用，请移出当前映射')
        if image.get('status') != '已核对':
            problems.append(f'{code} 尚未核对')
        filename = image.get('file')
        companion = image.get('svg')
        has_png = (isinstance(filename, str) and filename.strip()
                   and Path(filename).suffix.lower()=='.png' and (base/filename).is_file())
        has_svg = (isinstance(companion, dict) and isinstance(companion.get('file'), str)
                   and Path(companion['file']).suffix.lower()=='.svg'
                   and (base/companion['file']).is_file())
        if not has_png or not has_svg:
            if not has_png and not has_svg and isinstance(filename,str) and filename.lower().endswith('.svg') and (base/filename).is_file():
                problems.append(f'{code} 待补 PNG，SVG 应登记在 svg 字段')
            else:
                missing = ' + '.join(k for k,present in [('PNG',has_png),('SVG',has_svg)] if not present)
                problems.append(f'{code} 待补 {missing}')
            continue
        path = base / filename
        svg = base / companion['file']
        try:
            digest = sha256(path.read_bytes()).hexdigest()
            if digest != image.get('sha256', ''):
                problems.append(f'{code} PNG 文件摘要缺失或内容发生变化')
            if digest in hashes:
                problems.append(f'{code} 与 {hashes[digest]} 文件相同，请核对复用编号')
            hashes[digest] = code
            with Image.open(path) as im:
                if im.format!='PNG' or getattr(im, 'is_animated', False):
                    problems.append(f'{code} 需要静态 PNG 原件')
                im.load()
                if list(ImageOps.exif_transpose(im).size) != image.get('size'):
                    problems.append(f'{code} 截图尺寸与核对记录不一致')
            if companion.get('version')!=image['version'] or companion.get('id')!=code:
                problems.append(f'{code} SVG 与主图编号或版本不匹配')
            info=svg_source(svg)[1]
            sidehash=info['sha256']
            if sidehash!=companion.get('sha256'):
                problems.append(f'{code} SVG 文件指纹不符')
            if companion.get('mode') not in ('分层','PNG') or companion.get('status')!='已核对':
                problems.append(f'{code} SVG 用途或核对状态不明确')
            if companion.get('mode')=='PNG' and not str(companion.get('reason') or '').strip():
                problems.append(f'{code} 请记录渲染选用 PNG 的原因')
            if not ratio_ok(info['size'],image.get('size',[])):
                problems.append(f'{code} SVG 和 PNG 比例不匹配')
            if not companion.get('review'):
                problems.append(f'{code} 缺少双格式比对报告')
                continue
            report=json.loads((base/companion['review']).read_text(encoding='utf8'))
            if (report.get('sha256')!=sidehash or report.get('pngSha256')!=digest
                    or report.get('renderSize')!=image['size'] or not isinstance(report.get('visualDiff'),dict)):
                problems.append(f'{code} 双格式比对记录已失效，请重新比对')
        except (OSError, ValueError, SyntaxError, KeyError, TypeError, AttributeError, RecursionError, Image.DecompressionBombError) as e:
            problems.append(f'{code} 无法读取截图 {e}')
    return problems


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mapping', type=Path)
    path = parser.parse_args().mapping
    try:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(data, dict):
            raise ValueError('映射文件需要 JSON 对象')
        errors = validate(data, path.parent)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if errors:
        print('\n'.join(errors), file=sys.stderr)
        sys.exit(1)
    print(f"通过文件与映射检查，共 {len(data['needs'])} 处引用，{len(data['images'])} 组 PNG + SVG。界面内容与局部差异需另行目视核对。")
