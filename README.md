# 演示动画

按录屏还原已有动作，或根据静态界面原创动效。两者可以在同一镜头先后衔接，也可以同时发生。

**[下载候选安装包 ZIP · RC3](https://github.com/lwyjames/animate-keynote-html/raw/refs/heads/main/downloads/animate-keynote-html-20261229-rc3.zip)**　·　**[工作流指导书](docs/发布会HTML动画制作工作流指导书.md) · [进阶版](docs/发布会HTML动画制作工作流指导书（进阶版）.md)**

无需 GitHub 账号。下载后保留完整 ZIP。此包已做离线检查，ChatGPT 和 WorkBuddy 的实际导入均待验证。

### 1　选择你使用的平台

- [ChatGPT](https://help.openai.com/en/articles/20001066-skills-in-chatgpt)　插件（Plugins）→ Skills → 添加（Add）→ 从电脑上传。确认来源可信，按提示选包，查看扫描结果。
- [WorkBuddy](https://www.codebuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Skills-Market)　技能 → 添加技能 → 上传技能。导入后在“已安装”里确认已开启。

找不到上传入口，先确认账号权限。若平台不接受这个 ZIP，保留提示和文件名反馈给维护者。不用反复下载或手动改包。

### 2　第一次使用

新开对话，选择「演示动画」。若只显示英文，找 `animate-keynote-html`。发送下面这句，有调用提示时核对名称。

```text
做一段 6 秒的清单操作演示，纯黑背景、固定镜头。前 2 秒展示清单，接着用 2 秒勾选第一项并显示结果，最后停留 2 秒。先列三镜、素材缺口和待确认动作，不生成成片。
```

### 3　第一次修改

在同一对话接着发。

```text
只把最后一镜多停 1 秒，前两镜的时间不动。
```

总时长从 6 秒到 7 秒。前两镜不动，最后一镜由 2 秒延至 3 秒。本轮先看文字分镜。

**练习素材**　[播放 6 秒初版](https://github.com/lwyjames/animate-keynote-html/raw/refs/heads/main/docs/practice/list-6s.mp4) · [播放 7 秒修改版](https://github.com/lwyjames/animate-keynote-html/raw/refs/heads/main/docs/practice/list-7s.mp4)

## 更多用法和本地运行说明

把操作流程与同版 UX 做成可离线播放、可按镜号修改的演示。目录名为 `animate-keynote-html`。保留全部相对路径，按宿主支持的方式导入 [SKILL.md](SKILL.md) 所在目录。仅具对话能力时可以梳理分镜，执行构建、检查和导出需文件与脚本环境。

需要源码时，选 main 分支的 Code → Download ZIP。源码包和上面的单项候选包用途不同。仅阅读指导书或做文字练习，无需配置本地制作工具。

## 按动作说明要求

| 你想怎么做 | 直接这样说 |
| --- | --- |
| 参考还原 | “面板打开、收起都按录屏原速，保留原有回弹。” |
| 动效原创 | “根据这组界面原创展开过程，先显示刻度，再强调首个降雨时段。” |
| 混合编排 | “面板运动按录屏，刻度如何显现由你设计。只点一次，面板停稳后再强调降雨。” |

[查看三种情况的素材和完整提问](docs/发布会HTML动画制作工作流指导书.md#1-发起演示确认时长和分镜) · [怎样衔接、同时变化或只改一段](docs/发布会HTML动画制作工作流指导书（进阶版）.md#开始前--参考还原动效原创与混合编排)

有录屏时请注明用来说明流程，还是要还原其中的动作。没有录屏也能先排分镜。正式屏幕用同版 SVG 和 PNG。机框与单供组件由项目提供，嵌在原稿的系统栏保留原位。只做屏内母版可以跳过舞台两项选择。默认静音。Mac 预演可按需使用用户提供并授权的对词音轨。

## 需要可编辑的 Keynote 文稿

请明确要直接交付 `.key`，说清哪些对象要能单独替换，选择自动播放或现场点按。先确认当前环境能否生成并核对文稿。若不能，先了解缺项，再决定是否接受需要自己在 Mac 上运行的生成包。

[第一次委托](docs/发布会HTML动画制作工作流指导书.md#原生-keynote) · [只改停留、保留转场和点按](docs/发布会HTML动画制作工作流指导书（进阶版）.md#七原生-keynote)

## 运行与依赖

| 任务 | 按需准备 |
| --- | --- |
| 基本 HTML 与屏内母版 | Python 3.10+，输入为本地可信项目，简单图层无需联网 |
| [双格式核验](references/paired-ux.md) 与长图 | Pillow，SVG 渲染使用 resvg、rsvg-convert 或 Inkscape 等可用后端，需匹配字体 |
| [动效复用](references/motion-bank.md) | [只读初始库](assets/发布会系统动效库.json)，真实录屏分析需 FFmpeg 和 ffprobe，工程核对见 [AEP](references/aep.md) |
| [试播与导出](references/review.md) | Node.js 18+ 核对时钟，Python Playwright 和 Chromium 试播，可用 CHROMIUM_PATH 指定程序。静音 MP4 另需支持 libx264 的 FFmpeg |
| [原生 Keynote](references/keynote-mac.md) | 直接交付需要可用的原生文稿制作工具。随附的 Mac 自动化方案用 Python、Pillow 和 Bash 备料，实际生成需要装有 Keynote 的 Mac 和自动化权限。放映在目标电脑上复核 |
| [多端交接](references/screen-master.md) | 协议与读取器随附，其他工作流可选。单供组件可按项目规范定位 |

## 独立检查

[参考还原](references/reference-restoration.md)、[动效原创](references/original-design.md)与[混合编排](references/mixed-flow.md)沿用现有屏内母版格式。混合计划的结构检查只用 Python 标准库。以下[虚构示例](examples/mix-plan.json)仅用于维护者复测，包含两项还原、两项原创和三处交接。无需使用者填写计划。

```sh
python3 scripts/check_mix.py examples/mix-plan.json
```

结构检查无法核实来源真实性、动作是否按意图呈现或交接画面是否连贯。请另看实际过程帧。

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

[更新记录](CHANGELOG.md) · [维护者 · 发行前核查清单](docs/release-checklist.md)
