# 演示动画

把操作流程与同版 UX 做成可离线播放、可按镜号修改的演示。目录名为 `animate-keynote-html`。保留全部相对路径，按宿主支持的方式导入 [SKILL.md](SKILL.md) 所在目录。仅具对话能力时可以梳理分镜，执行构建、检查和导出需文件与脚本环境。

**[工作流指导书（基础版）](docs/发布会HTML动画制作工作流指导书.md) · [进阶版](docs/发布会HTML动画制作工作流指导书（进阶版）.md)**　从三镜分镜开始，分别核对屏内母版和发布会舞台。

## 试一句

> 请做 6 秒发布会演示，纯黑背景，固定镜头。点开清单后停留 2 秒。打开动作按录屏还原，勾选后的短暂强调请原创。先列分镜和缺少的素材。

录屏用于行为依据。正式屏幕用同版 SVG 和 PNG。机框与单供组件由项目提供，嵌在原稿的系统栏保留原位。只做屏内母版可以跳过舞台两项选择。默认静音。Mac 预演可按需使用用户提供并授权的对词音轨。

## 运行与依赖

| 任务 | 按需准备 |
| --- | --- |
| 基本 HTML 与屏内母版 | Python 3.10+，输入为本地可信项目，简单图层无需联网 |
| [双格式核验](references/paired-ux.md) 与长图 | Pillow，SVG 渲染使用 resvg、rsvg-convert 或 Inkscape 等可用后端，需匹配字体 |
| [动效复用](references/motion-bank.md) | [只读初始库](assets/发布会系统动效库.json)，真实录屏分析需 FFmpeg 和 ffprobe，工程核对见 [AEP](references/aep.md) |
| [试播与导出](references/review.md) | Node.js 18+ 核对时钟，Python Playwright 和 Chromium 试播，可用 CHROMIUM_PATH 指定程序。静音 MP4 另需支持 libx264 的 FFmpeg |
| [Mac Keynote](references/keynote-mac.md) | Python、Pillow、Bash 制作生成包。运行需要装有 Keynote 的 Mac 并允许自动化 |
| [多端交接](references/screen-master.md) | 协议与读取器随附，其他工作流可选。单供组件可按项目规范定位 |

## 独立检查

```sh
python3 scripts/motion_bank.py check assets/发布会系统动效库.json
```

初始快照含 M001@v01 和 M002@v01。缺少匹配条件时只补对应证据。更新动效请另建项目副本。按 [播放器](references/player.md) 准备舞台工程，输出路径选新版本。

```sh
python3 scripts/build.py stage.json stage.html
node scripts/test-clock.cjs stage.html
python3 scripts/check.py stage.html --width 1280 --out frames
```

独立渲染屏幕时按 [母版封装](references/screen-master.md) 生成无舞台工程和事件清单，再执行 `python3 scripts/build.py screen.json master.html --screen events.json`。验证触点、结果和跨设备响应。母版、舞台与原生放映分别记录验收结果。

[更新记录](CHANGELOG.md) · [发行前指导书核查清单](docs/release-checklist.md)
