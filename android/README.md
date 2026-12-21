# 行云输入法 for Android

一个 APK，装好就能用，不需要另装插件或用电脑推词库。它由固定版本的
[fcitx5-android](https://github.com/fcitx5-android/fcitx5-android) 加一份小补丁构建，内置 Rime、
万象词库和本项目的混输插件。包名 `io.github.yongzhaooo.rimeflow`，可以和 Trime 版、官方 Fcitx5 并存。

语音离线识别，模型首次使用时自动下载，见[语音](#语音)。暂停维护的 Trime 版见 [trime.md](trime.md)。

## 改了什么

补丁在 [fcitx5/flow.patch](fcitx5/flow.patch)，只包含：

- 名称、包名、图标和版本号；
- 把 Rime 编进主程序，去掉用不到的拼音、五笔引擎和模型；
- 首次启动默认启用 Rime；
- 上滑输入键面副字符（上游默认下滑），按键振动默认开启（上游默认跟随系统）；
- 键位参照讯飞输入法 26 键：副字符在字母上方，左下是“符”“123”，中文状态下 Shift 的位置是“分词”
  （长按输入一个大写字母），右下是“中/英”；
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
`rime-flow-android-arm64`；推送 `v*` 标签时附到 Release。版本号取提交数，新包可以直接覆盖旧包。
正式签名密钥只在 GitHub Secrets 里。本地包用别的密钥签名，只适合试用，换成 CI 包时要先卸载。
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
