# 行云语音

[Android 行云键盘](../android/README.md)首次打开时可选择是否启用离线语音，也能稍后从设置开启。启用并下载模型后，长按空格说话，松开整句直接上屏；也可以点麦克风，停顿后自动结束。手机端没有逐词确认步骤。

以下操作和延迟数据针对 **Linux Fcitx5 实验版**。按住右 Alt 说话，松开出候选，确认才上屏。功能和延迟测试在隔离环境完成，真实麦克风的效果还在试用。

| 操作 | 结果 |
| --- | --- |
| 按住触发键 | 打开麦克风，边说边显示识别结果 |
| 松开 | 出现一条候选。话音未落时会继续听到静音为止，最多 0.5 秒 |
| 空格、回车 | 上屏。没在选词时按 1 也可以 |
| 左右方向键 | 在词之间移动，列出当前词的同音、近音候选 |
| 上下方向键、数字 | 换当前词。退格删掉当前词，再按一次恢复 |
| Esc | 选词时先恢复原句，再按一次取消 |
| 切换窗口或输入框 | 取消，不留下任何文字 |
| 继续打字 | 放弃候选，按键照常生效 |

密码框不录音。正在打拼音时按触发键不起作用。音频和文字只在内存里，不联网，不写日志，除非打开下面的“保存录音”。

## 安装

需要 Rust、C++20 编译器、Fcitx5 和 PulseAudio 的开发文件（PipeWire 的兼容层也可以）。首次编译会从 sherpa-onnx 的发布页下载它的静态库。

```bash
cd voice
./fetch_model.sh ~/.local/share/rime-flow/voice-model
make -C fcitx5 core
make -C fcitx5 install
```

这会装进当前用户的 `~/.local`，不需要管理员权限。想给所有用户安装，用 root 运行 `make -C fcitx5 install PREFIX=/usr`，模型放到 `/usr/share/rime-flow/voice-model`。

然后重启 Fcitx5。在 KDE Wayland 下它由 KWin 启动，不要用 `fcitx5 -r`，否则会失去与 KWin 的输入法连接。注销再登录，或在“系统设置 → 虚拟键盘”里先选“无”再选回 Fcitx 5。

触发键、模型目录和 Rime 目录在 Fcitx5 配置的“附加组件 → 行云语音”里改。

## Windows 实验版

Windows 上行云语音在系统托盘运行。按住右 Alt，麦克风打开后显示“正在听…”，听到的文字随即替换这行提示。预览跟随系统光标，应用没有提供光标时显示在窗口下方。松开并完成识别后才出现整句候选。空格、回车或整句状态下的 1 确认上屏。切换窗口或输入框会取消语音。小狼毫正在显示拼音候选时不启动录音，UI 自动化报告为密码框的输入框也不录音。

使用小狼毫时，整句和逐词候选显示在小狼毫的候选框里，确认后由小狼毫上屏。这需要混输插件的 `lua/mixed_voice.lua`（随 `tools/install.py` 安装）。其他输入法和英文键盘使用行云语音自己的候选窗。两种窗口都保留退格删词前的选项和编号，按数字可直接选回对应词，再按退格恢复原词。小狼毫始终高亮一项，因此用〔已删〕标明删除位置。

需要 Python 3、Rust，以及 MSVC 生成工具或 [llvm-mingw](https://github.com/mstorsjo/llvm-mingw)。不装 Visual Studio 时用 llvm-mingw 和 gnullvm 工具链，并把 llvm-mingw 的 `bin` 放进 `PATH`：

```powershell
winget install MartinStorsjo.LLVM-MinGW.UCRT
rustup toolchain install stable-x86_64-pc-windows-gnullvm
python -B -X utf8 voice/windows/install.py install --toolchain stable-x86_64-pc-windows-gnullvm
```

不需要管理员权限。安装器编译核心和前端，连同 sherpa-onnx 的 DLL 复制到 `%LOCALAPPDATA%\rime-flow\voice`，下载并校验模型到 `%LOCALAPPDATA%\rime-flow\voice-model`（已下载的压缩包用 `--model-archive` 复用），设为登录时启动并立即运行。核心加载模型约 10 秒，之后常驻约 400 MiB。`check` 检查安装状态，`uninstall` 移除程序和开机启动，加 `--remove-model` 同时删除模型。

触发键、核心、模型、Rime 目录和录音目录在 `%APPDATA%\rime-flow\voice.ini` 里改，托盘菜单“设置…”直接打开它，改完从托盘退出再重新启动。需要用右 Alt 操作快捷键或用 AltGr 输入符号时，可以把触发键改成 `RCtrl`、`F13` 等。词库读取 `%APPDATA%\Rime`，规则与下一节相同。

如果 Windows 收到了右 Alt 的按下事件，却没收到松开事件，普通打字也会触发 Alt 快捷键。行云语音只拦截自己接管的按键对应的松开事件。即使录音期间有一次重复按下传给了 Windows，也会让 Windows 收到松开事件，同时结束录音。`voice/windows/tests/gui.py` 覆盖了漏掉首次按下和漏掉重复按下两种情况。

`voice/windows/tests/gui.py` 用脚本化的核心在真实窗口里检查自绘候选窗和小狼毫候选框两条路径的上屏、逐词改、失焦作废、继续打字和 Esc 取消。它会抢占焦点、切换测试窗口的键盘语言并模拟按键约半分钟，运行期间不要操作电脑。`eval/voice_rime.py` 不开窗口，直接用小狼毫的 `rime.dll` 在用户目录的副本里检查 `lua/mixed_voice.lua`。

## 词库

语音自动读 Fcitx5 的 Rime 用户目录（`~/.local/share/fcitx5/rime`），不用另外登记：

| 文件 | 用途 |
| --- | --- |
| `mixed-input/terms.tsv` | 专名和术语，识别时优先考虑。与行云打字共用，改完下一句就生效 |
| `mixed_birds.dict.yaml` | 鸟类词库；模型词表能编码的词条进入识别热词，全部词条进入逐词替换，单个汉字鸟名也会读取 |
| `dicts/*.dict.yaml` 和目录下的其他 `*.dict.yaml` | 选词时的中文候选，例如万象词典和从其他输入法导入的词。重启 Fcitx5 后生效 |
| `mixed-input/english.tsv` | 选词时拼写相近的英文候选 |

总被听错的专名，在 `terms.tsv` 里加一行，用 Tab 分隔写法、读音和权重，例如 `Slay the Spire`、`slaythespire`、`2`。语音只看写法。“Slay the Spire” 常被听成 “Slade Spire”，因为连读时两者几乎一样，只有词表能区分。两个字母以内的英文和单个汉字会被忽略，最多 2000 行。大量普通词放进来没有明显好处。

常见科技专名的写法另有一份公共名单 [`data/tech_names.txt`](../data/tech_names.txt)，编进语音核心，各平台都生效：模型逐字母写出的 `C P U`、拆开的 `git hub` 会写成 `CPU`、`GitHub`。只有字母完全对上才改写，听错的词（例如 `GITHB`）不猜。名单里没有的连续大写字母也会合并，`A B C` 这种按顺序数的选项除外。`terms.tsv` 里带大写的写法优先于公共名单。公共名单不作为识别热词：在 62 句合成语音上，加进热词只多对 1 处。

语音侧仍只读取 `terms.tsv` 第一列，最多 2000 行、1 MiB；它额外接受大小写和常见工程符号，例如 `C++`、`C#`、`.NET`、`path/to`。sherpa 的 `:`、`#`、`@` 保留标记不直接进入内联热词，`/` 词以等价的空格短语参与识别，原始写法仍用于逐词替换。除 `mixed_birds.dict.yaml` 外，其他 `dict.yaml` 只用于逐词替换，不参与识别热词。模型词表里没有的生僻鸟字无法作为热词编进识别，例如 `𫛭`；这类词只在有逐词替换界面时作为候选出现。领域词表（AI、代码工程和网络热词）仍需扩充，深蓝词库转换格式的解码列为长期支持。

卸载用 `make -C fcitx5 uninstall`，再删除模型目录并重启 Fcitx5。不影响拼音输入。

## 进展与性能取向

录音、流式识别、词表、选词、防误投、保存录音、个人词库符号接入、语气助词清洗、长语音关闭逐词候选和候选窗常显都已实现。当前不再把更大的模型作为方向，重点是扩充 AI、代码工程和网络热词词表，并用本机 91 条录音和 9 条校正做回归核对；真实麦克风、真实窗口和语音独立开关仍待验证或实现。识别结果超过 20 个 Unicode 码点（提案阈值，仍需真实录音校准）后只做整句确认，1、空格和回车都可以提交，短语音继续左右键按词替换；选词时复用同一候选列表，不再闪动。

取舍顺序是速度、准确率、内存。短句从松键到候选的 P95 要在 100 ms 以内，现在是 81 ms。常驻内存约 460 MiB，400 到 500 MiB 都可以接受，不为省内存牺牲准确率。

桌面语音的独立开关还没做，计划见[路线图](../ROADMAP.md#r9-voice--桌面实验与-android-正式前端)。

## 保存录音

默认关闭。在配置的“保存录音和识别结果的目录”里填一个目录，之后每条出了候选的语音都会存成一个 16 kHz WAV，并在 `recordings.tsv` 里加一行：文件名、秒数、`accept`（上屏）或 `reject`（放弃）、识别结果，最后一列 `spoken` 是实际说的话：上屏前改过词的自动填入改后的句子，其余留空待核对。出候选前就取消的不保存。文件只有本人可读，只存在本机，不会自动删除，每小时语音约 115 MB。

上屏不等于识别正确，拿来当测试集之前要先核对并填好 `spoken`。语音核心在候选显示和提交前会清理明确的填充词；原始识别结果仍写入 `recognized`，自动清洗不算用户改词，不会填入 `spoken`。

## 可复用接口

`voice/core` 同时是 Linux 语音进程的底座和可被其他 harness/agent 直接依赖的 Rust crate。它不依赖 Android、PulseAudio 或候选窗口，前端只需提供归一化的 16 kHz 单声道 `f32` 帧：

```rust
use rime_flow_voice::{Asr, Options, Session};

let asr = Asr::load(&model_dir, &Options {
    threads: 2,
    rime: Some(rime_dir),
    hotword_score: 2.0,
})?;
let mut session = Session::start(&asr);
session.accept(&pcm_frame)?; // partial text is returned when it changes
session.release()?;
while !session.poll_tail(&tail_frame)? {}
let text = session.finish()?;
```

`Session` 拒绝无效顺序，例如未 `release` 就 `finish`，或释放后继续 `accept`。Android JNI 已经依赖这个 crate；Linux 的 stdin/stdout 行协议保持不变。这样外部 harness 可以直接重放 PCM、检查 partial/final 文本和取消边界，不需要启动 Android 输入法或 PulseAudio。

## 结构

- `core/`：共享的 Rust 识别库与桌面进程。库负责流式会话、词表、清洗和选词；进程负责录音与 stdin/stdout 协议。第一次使用时启动，之后常驻，连同万象词典约占 460 MiB 内存。协议见 `core/src/main.rs` 开头。
- `fcitx5/`：按键、候选、确认、取消。
- `windows/`：Windows 托盘前端，按键逻辑在 `src/session.rs`，与 `fcitx5/` 一一对应，可在任何系统上单元测试。
- `android/`：Android JNI 桥。行云键盘在输入法进程内录音，调用 `core/` 的识别、词表和清洗逻辑，只返回整句，不生成桌面端的逐词候选。
- `tests/`：在独立的 Fcitx5、虚拟麦克风和会话总线里运行，不接触正在使用的输入法。

```bash
export MODEL=模型目录 AUDIO=录音目录
tests/sandbox.sh 新目录 cases.py confirm        # 还有 focus、failure、terms、rime（需设 RIME）、speed，以及需设 KEEP=1 的 keep、revise
tests/sandbox.sh 新目录 cases.py panel          # 与 Windows 共用 tests/panel.txt 的改词和恢复用例
NO_FCITX=1 tests/sandbox.sh 新目录 windows.py niri firefox
```

`AUDIO` 需要 `zh`、`en`、`yue`、`long`（约 27 秒）、`zero`（静音）、`noise`、`click` 七个 16 kHz 单声道 WAV。`speed` 要在空闲的机器上单独运行。

代码为 GPL-3.0-or-later。[X-ASR](https://github.com/Gilgamesh-J/X-ASR) 模型和 [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) 为 Apache-2.0。
