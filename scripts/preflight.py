"""Probe the task directory without installing packages, opening inputs or sending data."""
import argparse
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess


def run(cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=12)
        return r.stdout.strip() if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def binary(name):
    for root in [Path.cwd(), *Path.cwd().parents]:
        path = shutil.which(name, path=str(root / 'node_modules' / '.bin'))
        if path:
            return path
    return shutil.which(name)


def probe(test_browser=False):
    node = shutil.which('node')
    result = {'node': run([node, '--version']) if node else None}
    packages = ['gsap', 'three', 'remotion', '@remotion/renderer', '@remotion/cli', 'hyperframes']
    # Resolving a package entry does not execute that package or invoke npx.
    js = '''const mods = JSON.parse(process.argv[1]);
    console.log(JSON.stringify(mods.filter(m=>{try{require.resolve(m);return true}catch{return false}})))'''
    raw = run([node, '-e', js, json.dumps(packages)]) if node else None
    result['resolved_modules'] = json.loads(raw) if raw else []
    result['local_or_path_binaries'] = {k: binary(k) for k in ('hyperframes', 'remotion', 'ffmpeg', 'ffprobe')}
    result['python_packages'] = {k: importlib.util.find_spec(k) is not None for k in ('playwright', 'PIL')}
    result['chromium'] = 'untested'
    if test_browser:
        result['chromium'] = 'unavailable'
        if result['python_packages']['playwright']:
            try:
                from playwright.sync_api import sync_playwright
                with sync_playwright() as pw:
                    for path in dict.fromkeys([None, shutil.which('google-chrome'), shutil.which('chromium')]):
                        try:
                            b = pw.chromium.launch(executable_path=path, timeout=10000)
                            try:
                                page = b.new_page(offline=True)
                                page.set_content('<main>offline</main>')
                                if page.locator('main').inner_text(timeout=3000) == 'offline':
                                    result['chromium'] = 'offline smoke test passed'
                                    break
                            finally:
                                b.close()
                        except Exception:
                            continue
            except Exception:
                result['chromium'] = 'probe failed'
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--browser', action='store_true', help='also test an offline blank document in Playwright')
    print(json.dumps(probe(p.parse_args().browser), ensure_ascii=False, indent=2))
