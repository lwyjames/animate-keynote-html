#!/bin/bash
# macOS /bin/bash 3.2. The generated package needs only Keynote and macOS.
set -euo pipefail
cd -P -- "$(dirname "$0")"
mode=Auto
check=0
pages=__COUNT__
target=default
while [ "$#" -gt 0 ]; do
    case "$1" in
        --live) mode=Live ;;
        __PHOTOCASE__
        --until) shift; pages=${1:-0} ;;
        --classic) target=com.apple.iWork.Keynote ;;
        --modern) target=com.apple.Keynote ;;
        --check) check=1 ;;
        -h|--help) echo 'Build.command [--live] [--until N]__PHOTOHELP__ [--check] [--classic | --modern]'; exit 0 ;;
        *) echo "未知选项 $1" >&2; exit 2 ;;
    esac
    if [ "$#" -gt 0 ]; then shift; fi
done
if [ "$check" = 1 ]; then mode=Check; fi
if ! [[ "$pages" =~ ^[1-9][0-9]{0,5}$ ]] || [ "$pages" -gt __COUNT__ ]; then
    echo '请为 --until 指定 1 到 __COUNT__ 的页码。' >&2; exit 2
fi
if [ "$(uname -s)" != Darwin ] || [ ! -x /usr/bin/osascript ]; then
    echo '请在安装 Keynote 讲演的 Mac 上运行。' >&2; exit 2
fi
for part in Source/Build.applescript __ASSETS__; do
    if [ ! -s "$part" ]; then echo "缺少 $part，请完整解压后再试。" >&2; exit 3; fi
done
mkdir -p "$PWD/Output"
dest=$(/usr/bin/mktemp -d "$PWD/Output/$(date +%Y%m%d-%H%M%S)-XXXXXX")
deck="$dest/Keynote-$mode-$pages.key"
report="$dest/Build.log"
src="$PWD/Source/Build.applescript"
if [ "$target" != default ]; then
    /usr/bin/sed "s/application \"Keynote\"/application id \"$target\"/g" "$src" > "$dest/Selected.applescript"
    src="$dest/Selected.applescript"
fi
echo "Keynote  ·  __WIDTH__ × __HEIGHT__  ·  $mode  ·  $pages 页" | /usr/bin/tee "$report"
echo "本次输出目录  $dest"
echo '如系统提示，请允许终端控制 Keynote。运行期间请勿编辑新文稿。'
if ! /usr/bin/osascript -l AppleScript "$src" "$PWD/Assets" "$deck" "$mode" "$pages" 2>&1 | /usr/bin/tee -a "$report"; then
    echo "未完成，请检查 $report" >&2
    if /usr/bin/grep -q -- '-1743' "$report"; then
        echo '请在系统设置 → 隐私与安全性 → 自动化中允许终端控制 Keynote。' >&2
    fi
    if [ -e "$deck" ]; then echo "已保留待核对的文稿 $deck"; fi
    exit 4
fi
if [ "$mode" = Check ]; then echo '检查结束，没有生成演示文稿。'; exit 0; fi
if [ ! -e "$deck" ]; then echo '没有在目标位置找到文稿，请检查 Keynote 窗口。' >&2; exit 5; fi
echo "文稿位置  $deck"
if /usr/bin/grep -q 'WARN' "$report"; then echo "请查看 $report 中的 WARN 项。"; fi
echo '请从第 1 页开始放映。'
