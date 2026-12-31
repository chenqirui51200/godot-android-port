# Godot Android Port · Minis Skill

在 Android ARM64 手机上，从 Godot 4.8 源工程导出可验签的 APK。

[下载 v0.9.5 预发布包](https://github.com/chenqirui51200/godot-android-port/releases/tag/v0.9.5) · [使用说明](godot-android-port/SKILL.md) · [工具来源](godot-android-port/scripts/toolchain.json) · [反馈问题](https://github.com/chenqirui51200/godot-android-port/issues/new/choose)

**English:** A community skill for Minis on Android (ARM64, Alpine Linux / PRoot). Inspect Godot projects and export non-Gradle APKs locally. Import the URL below in Settings → Skills, or use the versioned ZIP from Releases. Review the scripts first. [English instructions](godot-android-port/SKILL.md).

## 安装

这是 Minis 技能，不是 APK 或编辑器插件。在「设置 → Skills → 导入」选择 GitHub 链接，粘贴下面一整行：

```text
https://github.com/chenqirui51200/godot-android-port/blob/main/godot-android-port/SKILL.md
```

固定版本请从 Releases 下载 `godot-android-port-0.9.5.zip` 并选择从文件导入。不要选自动生成的 **Source code**。可用同页 `SHA256SUMS` 校验。导入会替换同名技能，先备份本地修改。脚本在设备上运行，安装前请审阅，不要运行来路不明的工程。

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

## v0.9.5 · 预发布

- 识别多行 InputMap 和触屏线索，静态扫描不会标为实测通过。
- 分开记录标准输出、错误输出和阶段退出码。普通 `ERROR:` 文本提示复核，脚本和引擎错误仍拦截。
- 默认复用可信的 `/var/minis/shared/godot-cache`，补充手工路线及授权后真机测试步骤。

本版在 ARM64 上完成离线工具检查、受控样例导入、无窗口启动、APK 导出、临时签名、v2/v3 和清单核验。未重跑整套真机测试；可安装、可启动和可触控是三件事。

仓库检查：`python3 -IB tools/check.py`（Python 3.10+，Linux，无需引擎）。反馈时请提供脱敏后的复现步骤和首条异常，不要上传私钥、令牌、未授权源码或完整设备日志。
