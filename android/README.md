# 行云输入法 for Android

一个 APK，装好就能用，不需要另装插件或用电脑推词库。它由固定版本的
[fcitx5-android](https://github.com/fcitx5-android/fcitx5-android) 加一份小补丁构建，内置 Rime、
万象词库和本项目的混输插件。包名 `io.github.yongzhaooo.rimeflow`，可以和 Trime 版、官方 Fcitx5 并存。

首次打开可以选“启用”或“暂不启用”[离线语音](#语音)，以后可以从设置首页更改。暂停维护的 Trime 版见 [trime.md](trime.md)。

## 二次开发说明

行云输入法基于 [fcitx5-android](https://github.com/fcitx5-android/fcitx5-android)（小企鹅输入法安卓版）二次开发，
**不是官方版本**。遇到问题请在[本仓库](https://github.com/Yongzhaooo/rime-flow/issues)反馈，不要打扰原项目。
首次打开 App 和“关于”页会显示同样的说明。

| 组成 | 用途 | 许可 |
| --- | --- | --- |
| [fcitx5-android](https://github.com/fcitx5-android/fcitx5-android) | 键盘、候选和输入法框架 | LGPL-2.1-or-later |
| [librime](https://github.com/rime/librime)、[librime-lua](https://github.com/hchunhui/librime-lua) | 输入引擎，固定为 1.17.0，由 [build-librime.sh](fcitx5/build-librime.sh) 按上游配方编译 | BSD-3-Clause |
| [fcitx5-rime](https://github.com/fcitx/fcitx5-rime) | 连接 Rime 与 Fcitx | LGPL-2.1-or-later、GPL-2.0-or-later |
| [万象拼音](https://github.com/amzxyz/rime-wanxiang) v18.4.0 | 内置中文词库和方案，本项目附加了少量配置 | CC BY 4.0 |
| [chinese-ime-lm](https://github.com/metasequoiaime/chinese-ime-lm) `rerank-6x256` | 8.4 MB 整句模型，构建时下载。训练语料为 C4、FineWeb-2（ODC-BY）、LCCC（MIT）和合成对话，署名保留在模型文件头 | Apache-2.0 |
| [cspell-dicts](https://github.com/streetsidesoftware/cspell-dicts) | 英文术语 | MIT |
| [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) 与 X-ASR 模型 | 离线语音识别，模型另行下载 | Apache-2.0 |
| 本项目的混输插件、语音前端和补丁 | 中英混输、就地改词、语音 | GPL-3.0-or-later |

组合后的 App 按 [GPL-3.0-or-later](../LICENSE) 分发，其余第三方库见 App 内“关于 → 开源许可”。源码就是固定的上游版本
（[source.lock](fcitx5/source.lock)）加本仓库的补丁和插件，按[构建](#构建)可以自己编出 APK。再次修改并分发时，
请保留这些署名，换掉包名、名称和签名，并按 GPL-3.0 公开源码。

## 隐私

打字、候选学习和语音识别都在手机上完成，输入内容、录音和剪贴板不会上传，也没有统计或崩溃上报。联网权限只用于下载
语音模型，下载站能看到你的 IP 地址。麦克风只在按住空格或点麦克风时使用。

## 改了什么

补丁在 [fcitx5/flow.patch](fcitx5/flow.patch)，只包含：

- 名称、包名、图标和版本号；
- 把 Rime 编进主程序，去掉用不到的拼音、五笔引擎和模型；
- 首次启动默认启用 Rime。首次构建中文词库时显示“正在准备中文词库…”，完成后再显示字母键，避免把拼音误传给编辑器；
- 上滑输入键面副字符（上游默认下滑），逗号和句号键上滑与点按相同，中文出“，。”，英文出 `,.`，按键振动默认开启（上游默认跟随系统）；
- 键位参照讯飞输入法 26 键：副字符在字母上方，左下是“符”“123”，中文状态下 Shift 的位置是“分词”
  （长按输入一个大写字母），右下是“中”或“英”，点按切换；
- “符”里除常用标点外，标签往左滑还有单位、希腊字母、带调拼音和注音、欧洲语言字母、音标、日文假名、韩文字母、
  俄文和花体（`input/picker/FlowSymbols.kt`）。用过的会出现在最左边的“最近使用”；韩文只有字母，不能拼成整字；
- 表情和颜文字改成上下连续滑动（上游按页左右翻），表情每行 8 个，删除键在底排；
- 工具栏第一个按钮打开主题、键盘、简繁、标点和混输，不再展开底座全部开关。聊天表情从面板选取，输入中文词时不额外插入表情候选；
- 设置首页保留语音、主题、键盘、剪贴板、输入法切换和高级设置。高级设置可调整按键预览和空格滑动移动光标；
- 滑出的符号和数字直接上屏，不会被 Rime 当成选词或翻页；
- 工具栏常驻，去掉撤销和重做，加入表情和麦克风；
- 默认主题 FlowLight / FlowDark 跟随系统深浅色：白色字母键、青绿色功能键，配色、键宽、行距和圆角按用户在用的
  讯飞皮肤截图量取（1440×3200、600 dpi）。可选择本地背景图片、独立开关边框，不提供主题包导入导出；
- 键盘底部左侧是切换输入法（点按或长按，长按“符”也可以），右侧是剪贴板。导航栏较高（36 dp 以上）或横屏时不显示
  这一条，因为原生 Android 会在那里画自己的切换键。

小米自带的切换面板只列出系统写死的几个输入法（讯飞、搜狗、百度的小米版等），不会出现行云输入法。从别的输入法切过来，
用控制中心的“切换输入法”按钮：Android 13 及以上首次打开 App 时由系统弹窗询问是否添加，设置页也能再次添加；
Android 7 到 12 需在控制中心的编辑页手动拖入。

内置的 Rime 配置在 [fcitx5/rime/](fcitx5/rime)。

## 语音

按住空格说话，松开上屏，上滑取消；也可以点工具栏的麦克风，说完停顿或点“结束”。密码框和隐私模式下不录音。

模型是 X-ASR 480 ms（Apache-2.0，共 169 MB）。只有明确启用后，缺少模型时才会在 Wi-Fi 下自动下载，进度显示在设置、键盘顶部和通知栏；用移动网络时
先询问。关闭语音会停止下载和录音，保留已有文件，再次开启可从断点继续。联网权限只用于下载模型，录音和文字不会上传。

下载源是 ModelScope（3 个仓库）、Hugging Face 和 hf-mirror，都由第三方维护。App 先各取一小段测速，从最快的下载，
失败或太慢就换下一个。hf-mirror 会把大文件转到 Hugging Face 的服务器，所以国内主要靠 ModelScope。每个文件的大小和
SHA-256 写死在 `VoiceModel.kt` 里，校验不符就删掉换源。换模型或增减下载源都改这个文件。

没有网络时也可以手动放入，文件名须与 `VoiceModel.kt` 一致。先在行云设置中开启离线语音，让 App 创建模型目录。用 adb 建的目录 App 读不到：

```bash
adb push <模型目录>/. /sdcard/Android/data/io.github.yongzhaooo.rimeflow/files/voice-model/
```

arm64 包在 x86 模拟器里加载语音库会崩溃（转译环境的问题），测语音请用 `BUILD_ABI=x86_64` 的包。

## 构建

推送到 `main` 且改到相关文件时，[GitHub Actions](../.github/workflows/android-apk.yml) 自动构建并上传
`rime-flow-android-arm64`；推送 `v*` 标签时，由 [release.yml](../.github/workflows/release.yml) 附到 Release。版本号取提交数，新包可以直接覆盖旧包。
正式签名密钥存在 GitHub Secrets 里，维护者另有离线备份；应用标识和这把密钥不变，新版就能直接覆盖升级。本地包用别的密钥签名，只适合试用，换成 CI 包时要先卸载。
签名使用仓库的 `SIGNING_KEY`、`KEY_STORE_PASSWORD` 和 `ALIAS`，密钥口令须与密钥库口令相同。

本地构建需要 `ANDROID_HOME`（NDK 28.0.13004108、CMake 3.31.6、Build Tools 36.1.0、Platform 36）、
JDK 21、带 Android 目标的 Rust、gettext 和 extra-cmake-modules：

本地签名通过 `SIGN_KEY_FILE`、`SIGN_KEY_PWD`、`SIGN_KEY_ALIAS` 传入，不设则得到未签名的包。

```bash
android/fcitx5/build.sh                    # arm64 APK，输出到 .work/android-out/
BUILD_ABI=x86_64 android/fcitx5/build.sh   # 模拟器
```

改补丁时，用 `build.sh --prepare` 得到源码树，在 `.work/f5a-src` 里改完后运行：

```bash
git -C .work/f5a-src add -N app/src/main/java app/src/main/res
git -C .work/f5a-src diff --ignore-submodules --binary > android/fcitx5/flow.patch
```

## 验证已构建的 APK

[功能取舍与测试责任](features.md)列出设置、手势和工具栏的目标范围。常规 `tools/check.sh` 不需要手机或 SDK。只检查包内依赖时可运行 `python3 -B android/fcitx5/check_apk.py <apk> --abi arm64-v8a`。它检查输入引擎、语音运行库、词表、脚本、模型的完整性及原生库架构，不证明能在 Android 里输入。

在有 KVM 的 Linux 上，用构建所用的 JDK、`ANDROID_HOME` 和 Android SDK 命令行工具验证**已签名**的 APK：

```bash
sdkmanager 'emulator' 'platform-tools' 'system-images;android-35;google_apis;x86_64'
tools/check.sh android .work/android-out/rime-flow-android-arm64.apk arm64-v8a
tools/check.sh android .work/android-out/rime-flow-android-x86_64.apk x86_64
```

x86_64 检查创建独立的无头模拟器，默认用 5582 端口（可设 `FLOW_EMULATOR_PORT`），不选用已连接的手机。测试用独立编辑器接收真实键盘输入，按控件文字、标识和实时边界操作。依次测试默认竖屏、从设置关闭边框、缩小后的横屏、横屏切深色、切换到系统键盘并覆盖安装后重新选中行云。每次验证混输候选与空格上屏、点选候选、中英切换、26 个字母、退格、上滑、数字、符号、手选表情、最近使用和返回键盘，并检查“笑哭”“点赞”的可见候选。覆盖安装同一个包不代表已验证从旧版升级。

键盘高度百分比是期望值。窗口较小时，键盘会给候选和输入框留出空间，也会避免字母和副字符挤在一起。回归从设置页交叉保存横竖屏的两个极值，分别打开真实编辑器检查行高、候选点击和上屏，再恢复默认值。高级页的按键预览和空格滑动分别检查开关、重进和恢复。

先离线检查未选择、拒绝及重启后的状态，再让模拟器接入 Wi-Fi，通过本机拒绝连接的代理检查启用前、启用后和关闭后的模型请求。只记录探测或下载动作，不记录输入内容。这个检查不证明实际下载速度或语音识别效果。

要验证跨版本升级，在 x86_64 命令前设置 `FLOW_UPGRADE_FROM=/绝对路径/旧版.apk`。旧包必须为同一应用、更小的版本号、相同签名。检查在一次性模拟器中安装旧版、关闭边框、点选中文，再覆盖安装新版，确认仍为无边框、语音需要选择、混输和手选表情可用。脚本不替换任何包的签名。

同一入口也运行[剪贴板加密试验](../docs/verification.md#android-剪贴板加密试验2026-12-22)。只对测试编辑器的合成库写入、重启和读回，测试结束删除该库和试验密钥。通过不代表行云已加密现有用户数据。

Android Actions 并行检查同一提交的两个包。arm64 包核对签名、架构和资源后上传；原生 x86_64 包用于模拟器输入，不作为发布包。两项都通过才允许 Release。PR 和模拟器用临时签名，标签上的 arm64 包必须使用正式证书。截图、检查结果和包摘要保存在 `.work/android-check/`，Actions 单独保留 7 天，不附到 Release。

截图检查“分词”“符”“123”“中”和退格键区域的明暗对比，低于 3:1 时拦截，防止按键能点但字或图标几乎消失。区域内最亮和最暗像素的比值只能筛出明显问题，不代表通过无障碍审计。自选背景、其他主题和高级设置仍需分别验收。

## 个人数据

用户目录是 `/sdcard/Android/data/io.github.yongzhaooo.rimeflow/files/data/rime`。同名文件优先于内置文件，
升级不会改动这里。个人词表要和 `english.tsv`、`pinyin.tsv` 一起放在其中的 `mixed-input/`。
卸载 App 会删除整个目录，请先备份。
