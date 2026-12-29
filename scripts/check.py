"""Smoke-test, sample and optionally encode deterministic frames from player.html."""
import argparse,os,shutil,subprocess
from pathlib import Path
from playwright.sync_api import sync_playwright
p=argparse.ArgumentParser()
p.add_argument('html',type=Path)
p.add_argument('--out',type=Path,default=Path('frames'))
p.add_argument('--times',type=float,nargs='+')
p.add_argument('--width',type=int,default=960)
p.add_argument('--mp4',type=Path,help='silent H.264, at --width and score fps')
a=p.parse_args()
a.out.mkdir(parents=True,exist_ok=True)
with sync_playwright() as pw:
    custom=os.environ.get("CHROMIUM_PATH")
    try:b=pw.chromium.launch(executable_path=custom) if custom else pw.chromium.launch()
    except Exception:
        if custom:raise
        exe=shutil.which('google-chrome') or shutil.which('chromium')
        if not exe:raise
        b=pw.chromium.launch(executable_path=exe)
    page=b.new_page(offline=True)
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('request',lambda r:errors.append(r.url) if r.url.startswith(('http:','https:')) else None)
    page.goto(a.html.resolve().as_uri()+'?t=0')
    page.wait_for_function('window.demo && demo.ready',timeout=20000)
    D,fps,w,h=page.evaluate('[demo.duration,demo.fps,score.width,score.height]')
    size=dict(width=a.width,height=round(a.width*h/w/2)*2)
    page.set_viewport_size(size)
    def frame(t):
        assert 0<=t<=D
        page.evaluate('t=>demo.seek(t)',t)
        return page.screenshot()
    ts=a.times or [round(D*i/8,4) for i in range(9)]
    for t in ts:
        (a.out/('%07.3f.png'%t)).write_bytes(frame(t))
    t=D*.56
    ref=frame(t)
    frame(D);frame(.01)
    assert ref==frame(t),'Seek mismatch'
    page.set_viewport_size(dict(width=800,height=600))
    frame(D*.63)
    assert page.evaluate('''()=>{let r=stage.getBoundingClientRect();return r.left>=-1&&r.top>=-1&&r.right<=801&&r.bottom<=601}''')
    page.set_viewport_size(size)
    page.keyboard.press('r')
    page.wait_for_function('demo.time > 0 && demo.playing')
    page.keyboard.press('Space')
    assert not page.evaluate('demo.playing')
    if a.mp4:
        with subprocess.Popen(['ffmpeg','-loglevel','error','-y','-f','image2pipe','-framerate',str(fps),'-i','-','-an','-c:v','libx264','-crf','16','-pix_fmt','yuv420p','-movflags','+faststart',str(a.mp4)],stdin=subprocess.PIPE) as ff:
            for i in range(round(D*fps)):ff.stdin.write(frame(i/fps))
            ff.stdin.close()
            assert ff.wait()==0
    b.close()
    assert not errors,errors
    print('PASS offline, seek, fit, replay, pause',size,D,fps)
