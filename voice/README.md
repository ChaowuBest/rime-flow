# 行云语音

按住右 Alt 说话，松开出候选，确认才上屏。离线识别中英混说，目前只有 Linux 的 Fcitx5 版本。**这是第一版，测试都在隔离环境完成，真实麦克风的效果还在试用。**

| 操作 | 结果 |
| --- | --- |
| 按住触发键 | 打开麦克风，边说边显示识别结果 |
| 松开 | 出现一条候选。话音未落时会继续听到静音为止，最多 0.5 秒 |
| 空格、回车或 1 | 上屏 |
| Esc、切换窗口或输入框 | 取消，不留下任何文字 |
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

触发键、模型目录和个人词表在 Fcitx5 配置的“附加组件 → 行云语音”里改。词表填行云已有的 `terms.tsv` 路径，中英文词都会用来提高命中，两个字母以内的英文和单个汉字会被忽略。词表改动后，重启 Fcitx5 或重新保存配置才生效。

卸载用 `make -C fcitx5 uninstall`，再删除模型目录并重启 Fcitx5。不影响拼音输入。

## 保存录音

默认关闭。在配置的“保存录音和识别结果的目录”里填一个目录，之后每条出了候选的语音都会存成一个 16 kHz WAV，并在 `recordings.tsv` 里加一行：文件名、秒数、`accept`（上屏）或 `reject`（放弃）、识别结果，最后一列 `spoken` 留空，供你填实际说的话。出候选前就取消的不保存。文件只有本人可读，只存在本机，不会自动删除，每小时语音约 115 MB。

上屏不等于识别正确，拿来当测试集之前要先核对并填好 `spoken`。

## 结构

- `core/`：录音、流式识别、词表。独立进程，第一次使用时启动，之后常驻，约占 280 MiB 内存。协议见 `core/src/main.rs` 开头。
- `fcitx5/`：按键、候选、确认、取消。
- `tests/`：在独立的 Fcitx5、虚拟麦克风和会话总线里运行，不接触正在使用的输入法。

```bash
export MODEL=模型目录 AUDIO=录音目录
tests/sandbox.sh 新目录 cases.py confirm        # 还有 focus、failure、keep（需设 KEEP=1）、rime（需设 RIME）、speed
NO_FCITX=1 tests/sandbox.sh 新目录 windows.py niri firefox
```

`AUDIO` 需要 `zh`、`en`、`yue`、`long`（约 27 秒）、`zero`（静音）、`noise`、`click` 七个 16 kHz 单声道 WAV。`speed` 要在空闲的机器上单独运行。

代码为 GPL-3.0-or-later。[X-ASR](https://github.com/Gilgamesh-J/X-ASR) 模型和 [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) 为 Apache-2.0。
