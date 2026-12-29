# 演示动画 · 2026-12-29 RC3

[下载 RC3 单项候选包](https://github.com/lwyjames/animate-keynote-html/raw/refs/heads/main/downloads/animate-keynote-html-20261229-rc3.zip) · [安装与首次修改](../README.md) · [基础版指导书](../docs/发布会HTML动画制作工作流指导书.md) · [进阶版指导书](../docs/发布会HTML动画制作工作流指导书（进阶版）.md)

**建议新用户选择 RC3。** 本次修正了原生 Keynote 的交付说明。优先直接交付可编辑的 `.key`，无法直出时先说明缺项，由你决定是否接受 Mac 生成包。已通过离线结构与示例检查。ChatGPT、WorkBuddy 实际上传和首次调用仍待验证。请核对来源和工作区上传要求。

| 版本 | 字节 | 文件数 | SHA-256 |
| --- | ---: | ---: | --- |
| [RC3](https://github.com/lwyjames/animate-keynote-html/raw/refs/heads/main/downloads/animate-keynote-html-20261229-rc3.zip) | 368,863 | 65 | `5b39124b2005e2c4f3570016f9938d4458f61f6e2fa6920bc265c1a279c3a6d6` |
| [RC2 · 旧版](https://github.com/lwyjames/animate-keynote-html/raw/refs/heads/main/downloads/animate-keynote-html-20261229-rc2.zip) | 365,664 | 65 | `55dfd0e188d2e296db74e361171f023c15f7baa3d74d5cc6e22bb08da058892e` |
| [RC1 · 旧版](https://github.com/lwyjames/animate-keynote-html/raw/refs/heads/main/downloads/animate-keynote-html-20261229-rc1.zip) | 350,127 | 60 | `26033f823e4b0e6931ec3267e96d2161a49623041c66eda2f0efa6b1d06c0465` |

每包只有一个 `animate-keynote-html/` 目录，内含指导书和配套文件。为兼容本地读取器，候选包仅在 `agents/openai.yaml` 的产品清单中省略 `api`，仓库源码声明不变。已安装的副本不会自动更新。

如需回看上一版，使用 [RC2 源码与旧版文档](https://github.com/lwyjames/animate-keynote-html/tree/a44fd7f79a932c99766a6eade7a4fbc2f41767fb)。更新前请保留旧包和项目原稿。本次只更新公开版说明与交付规则，生成脚本保持不变。
