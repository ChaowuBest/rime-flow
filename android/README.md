# 行云输入法 for Android

一个 APK，装好就能用，不需要另装插件或用电脑推词库。它由固定版本的
[fcitx5-android](https://github.com/fcitx5-android/fcitx5-android) 加一份小补丁构建，内置 Rime、
万象词库和本项目的混输插件。包名 `io.github.yongzhaooo.rimeflow`，可以和 Trime 版、官方 Fcitx5 并存。

语音离线识别，模型首次使用时自动下载，见[语音](#语音)。暂停维护的 Trime 版见 [trime.md](trime.md)。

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
- 首次启动默认启用 Rime；
- 上滑输入键面副字符（上游默认下滑），逗号和句号键上滑与点按相同，中文出“，。”，英文出 `,.`，按键振动默认开启（上游默认跟随系统）；
- 键位参照讯飞输入法 26 键：副字符在字母上方，左下是“符”“123”，中文状态下 Shift 的位置是“分词”
  （长按输入一个大写字母），右下是“中”或“英”，点按切换；
- “符”里除常用标点外，标签往左滑还有单位、希腊字母、带调拼音和注音、欧洲语言字母、音标、日文假名、韩文字母、
  俄文和花体（`input/picker/FlowSymbols.kt`）。用过的会出现在最左边的“最近使用”；韩文只有字母，不能拼成整字；
- 表情和颜文字改成上下连续滑动（上游按页左右翻），表情每行 8 个，删除键在底排；
- 工具栏第一个按钮打开的面板只放主题、键盘、简繁、标点和混输，万象方案的其余开关收在“全部功能”里，
  并换成看得懂的名称（`input/status/RimeOptions.kt`）；
- 滑出的符号和数字直接上屏，不会被 Rime 当成选词或翻页；
- 工具栏常驻，去掉撤销和重做，加入表情和麦克风；
- 默认主题 FlowLight / FlowDark 跟随系统深浅色：白色字母键、青绿色功能键，配色、键宽、行距和圆角按用户在用的
  讯飞皮肤截图量取（1440×3200、600 dpi）；
- 键盘底部左侧是切换输入法（点按或长按，长按“符”也可以），右侧是剪贴板。导航栏较高（36 dp 以上）或横屏时不显示
  这一条，因为原生 Android 会在那里画自己的切换键。

小米自带的切换面板只列出系统写死的几个输入法（讯飞、搜狗、百度的小米版等），不会出现行云输入法。从别的输入法切过来，
用控制中心的“切换输入法”按钮：Android 13 及以上首次打开 App 时由系统弹窗询问是否添加，设置页也能再次添加；
Android 7 到 12 需在控制中心的编辑页手动拖入。

内置的 Rime 配置在 [fcitx5/rime/](fcitx5/rime)。

## 语音

按住空格说话，松开上屏，上滑取消；也可以点工具栏的麦克风，说完停顿或点“结束”。密码框和隐私模式下不录音。

模型是 X-ASR 480 ms（Apache-2.0，共 169 MB），缺少时在 Wi-Fi 下自动下载，进度显示在键盘顶部和通知栏；用移动网络时
先询问。中断后从断点继续。联网权限只用于下载模型，录音和文字不会上传。

下载源是 ModelScope（3 个仓库）、Hugging Face 和 hf-mirror，都由第三方维护。App 先各取一小段测速，从最快的下载，
失败或太慢就换下一个。hf-mirror 会把大文件转到 Hugging Face 的服务器，所以国内主要靠 ModelScope。每个文件的大小和
SHA-256 写死在 `VoiceModel.kt` 里，校验不符就删掉换源。换模型或增减下载源都改这个文件。

没有网络时也可以手动放入，文件名须与 `VoiceModel.kt` 一致。目录必须由 App 自己创建，用 adb 建的目录 App 读不到：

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

## 个人数据

用户目录是 `/sdcard/Android/data/io.github.yongzhaooo.rimeflow/files/data/rime`。同名文件优先于内置文件，
升级不会改动这里。个人词表要和 `english.tsv`、`pinyin.tsv` 一起放在其中的 `mixed-input/`。
卸载 App 会删除整个目录，请先备份。
