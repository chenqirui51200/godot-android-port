# Godot Android Port · Minis Skill

这是为 [Minis（OpenMinis）](https://github.com/OpenMinis/OpenMinis) 开发的社区技能，可在 Android ARM64 手机上将 Godot 4.8 源工程导出为可验签的 APK。

还没安装 Minis？先从 [Minis 官方发布页下载 Android 应用](https://github.com/OpenMinis/OpenMinis/releases)，再按下方说明导入技能。

[下载 v0.9.7 预发布包](https://github.com/chenqirui51200/godot-android-port/releases/tag/v0.9.7) · [使用说明](godot-android-port/SKILL.md) · [工具来源](godot-android-port/scripts/toolchain.json) · [反馈问题](https://github.com/chenqirui51200/godot-android-port/issues/new/choose)

**English:** A community skill for Minis on Android (ARM64, Alpine Linux / PRoot). Inspect Godot projects and export non-Gradle APKs locally. Import the URL below in Settings → Skills, or use the versioned ZIP from Releases. Review the scripts first. [English instructions](godot-android-port/SKILL.md).

## 安装

这是 Minis 技能，不是 APK 或编辑器插件。在「设置 → Skills → 导入」选择 GitHub 链接，粘贴下面一整行：

```text
https://github.com/chenqirui51200/godot-android-port/blob/main/godot-android-port/SKILL.md
```

固定版本请从 Releases 下载 `godot-android-port-0.9.7.zip` 并选择从文件导入。不要选自动生成的 **Source code**。可用同页 `SHA256SUMS` 校验。导入会替换同名技能，先备份本地修改。脚本在设备上运行，安装前请审阅，不要运行来路不明的工程。

## 试一试

把有权使用的源工程放到可访问的目录，按需给 Minis 一条指令：

> 用 godot-android-port 只读检查我提供的工程，列出版本、主场景、输入动作和触屏风险。不要导入、下载或构建。

> 我已审查工程及工具脚本。请在新目录导出 ARM64 测试 APK，使用一次性测试密钥，核验清单、签名和 SHA-256。不要安装到手机。

## 适用范围

| 情况 | 处理方式 |
| --- | --- |
| Godot 4.8 标准版、GDScript、干净工程 | 非 Gradle 模板导出，ARM64 |
| 其他版本、C#、原生扩展、addons、已有导出预设、AAB | 转人工评估，不自动升级或覆盖 |
| 只要评估 | 停在 `qa.py inspect`，无需下载引擎 |

首次 `setup` 下载约 170 MiB，请为解包、工程副本和 APK 另留空间。仓库不分发引擎、模板、第三方工程或签名材料。**一次性测试密钥不能用于后续升级。**

## v0.9.7 · 预发布

- 预检区分阻断、复核与仅静态通过。检查主场景、自动加载、预载依赖、版本与插件覆盖、嵌套工程和 LFS 占位符。
- 使用 `--raw` 逐个声明原始数据；动态路径须人工列全。声明资源在签名前后均核对 SHA-256。`--expect` 支持核对启动断言。
- 分开检查引擎错误与程序输出；签名前重验阶段退出码、日志、资源和断言。签名先在私有目录验证，可与独立提供的策略比对，通过后才生成候选文件。
- 增加触屏适配、黑屏与性能排查、验收交接指南。静态输入线索、无头测试、设备实测单独记录。没有自动保证可玩性。

### v0.9.7 新增

- 识别更多 `ConfigFile`、`Image`、跨行读取、场景切换与资源导入问题；区分原始数据、间接加载和应用内存档。二进制场景及需复核的工程不会强行转换。
- 工具缓存除了核对单个文件，还核对完整清单与 SDK 路径。即使有旧 APK，也不要复用上个版本的构建目录。
- 签名前阅读 `package-audit.json`；签名时保持原路径、源码和暂存目录不变。核对原始数据、载荷、清单和构建记录；如提供独立策略，在签名前检查预期证书、权限、SDK、方向，签名后再核验成品。
- [首次运行小工程](godot-android-port/references/first-run.md) · [资源预检](godot-android-port/references/triage.md) · [触屏适配](godot-android-port/references/gameplay.md) · [排错](godot-android-port/references/diagnostics.md) · [真机与交接](godot-android-port/references/acceptance.md)

### 本地复核

```sh
python3 -IB tools/check.py
python3 -IB tools/boundary.py
python3 -IB tools/signals.py
python3 -IB tools/edge.py
```

Linux / Python 3.10+，上述检查无需引擎。签名策略是可选的，不代替人工审核。反馈请附脱敏复现步骤和首条异常，不要上传密钥、令牌、工程包或设备完整日志。

## 开源协议 · License

Copyright © 2026 chenqirui51200

本仓库的原创脚本、技能说明和文档采用 [Mozilla Public License 2.0（MPL-2.0）](LICENSE)。允许商用和修改。对外分发时，受 MPL 约束的文件及其修改须按 MPL-2.0 提供源码；独立文件可以使用其他协议。

仅使用本技能导出 APK，不会使你的游戏自动适用 MPL-2.0。Godot、Minis、第三方工具和游戏素材仍遵循各自的许可。

> This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0. If a copy of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
