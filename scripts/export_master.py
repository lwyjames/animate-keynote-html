"""Attach reviewed metadata to a clean, seekable, single-screen player. Never execute input HTML."""
import argparse
import json
import re
from pathlib import Path
from screen_master import MARK,check,read_master,validate


def attach(doc, m):
    validate(m)
    check(MARK not in doc and len(re.findall('</html>',doc,re.I))==1,'需要独立、尚未封装的完整 HTML')
    check('demo' in doc and 'seek' in doc and 'ready' in doc, '缺少可定位播放器')
    check(not re.search(r'<(?:audio|video|iframe|object|embed)\b|\b(?:src|href)\s*=\s*["\x27](?:https?:|//|file:)',doc,re.I),
          '请先检查外链、音视频或嵌入页，使用离线干净的屏幕')
    payload=json.dumps(m,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<',r'\u003c')
    check('window.screenTrack' not in doc,'保留 screenTrack 名称给母版时钟')
    clock=(Path(__file__).resolve().parents[1]/'assets/screen-clock.js').read_text(encoding='utf8')
    pos=re.search(r'</body\s*>|</html>', doc, re.I).start()
    return doc[:pos]+MARK+payload+'</script>\n<script>'+clock+'</script>\n'+doc[pos:]


def write(doc,m,path):
    html=attach(doc,m)
    with Path(path).open('x',encoding='utf8',newline='') as f:
        f.write(html)
    _,digest=read_master(path)
    print(m['project'],m['version'],m['device'],len(m['events']),'events',digest)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('clean',type=Path)
    p.add_argument('events',type=Path)
    p.add_argument('output',type=Path)
    args=p.parse_args()
    write(args.clean.read_text(encoding='utf-8-sig'),json.loads(args.events.read_text(encoding='utf-8-sig')),args.output)
