# R9 语音底座：调研与选型

2026-12-19。**语音不以 Vinput 为底座，改用 sherpa-onnx 加 X-ASR 中英流式模型，由行云自己写一个小的 Rust 语音核心和 Fcitx5 薄插件。** Vinput 只作参考和对照。以下数据来自本机隔离环境、公开音频和一次性原型，没有测真实麦克风和屏幕绘制。

## Vinput 原版为什么不行

按[任务书](claude-vinput.md)验证了 Vinput v3.0.1（`72865a6d`）：

- 单个识别结果直接上屏，没有开关能改成先确认。
- 推理中从 A 切到 B，文字写进 B，12/12 次；关闭 A 后写进 B，4/4 次。
- 松键后 500 ms 内和推理中按 Esc 都无效。
- 密码框照常采音并上屏。
- 源码里有固定的 500 ms 松键等待，没有设置项。
- 热词对 SenseVoice 无效。

约 80 行的探针证明，只用它的公开识别接口就能做到单候选确认、绑定起始输入框和丢弃迟到结果。

## 延迟

从松键算起，单位 ms。短句各 21 次，长句各 5 次。

| 路径 | 终点 | 短句 P50 | 短句 P95 | 27 秒长句 P50 |
| --- | --- | ---: | ---: | ---: |
| Vinput 原版 | 直接上屏 | 706 | 818 | 未测 |
| 探针 + Vinput 服务（SenseVoice 整句） | 可确认候选 | 90 | 106 | 326 |
| 探针 + X-ASR 480 ms 流式 | 可确认候选 | 65 | 82 | 63 |

提速主要来自去掉固定等待，其次是边说边识别，所以长句松键后不会变慢。这不代表模型本身快十倍。

480 ms 流式模型收尾要补 1 秒以上的静音数据，补 0.5 秒会漏掉句尾。表中按补 1.2 秒计，这是计算量，不是实际等待。

## 准确率

6 条中英混读共 333 个字词，SenseVoice 错 31 处，X-ASR 480 ms 流式错 22 到 26 处，X-ASR 整句版错 20 处。样本很小，只作诊断。[一份第三方评测](https://github.com/Miri-Labs/MoMo-Agent/pull/2)在 ASCEND 和 CS-Dialogue 上得到的混合错误率，流式版为 14.0% 和 7.5%，SenseVoice 为 14.5% 和 8.2%。

## 底座比较

| 底座 | 判断 |
| --- | --- |
| [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) + 自有 Rust 核心 | **采用。** Apache-2.0，有 Rust 接口，支持 Windows、Linux 和安卓 |
| [Vinput](https://github.com/vinput-universe/vinput) | GPL-3.0，许可可用。识别服务要改成流式，前端要改确认和取消，还要持续合并上游 |
| VoCoType-linux | GPL-3.0，已有单条确认界面，最终结果仍靠松键后整句识别 |
| [Handy](https://github.com/cjpais/Handy) | MIT，Rust，是独立听写工具，不是输入法前端 |
| [CapsWriter-Offline](https://github.com/HaujetZhao/CapsWriter-Offline) | MIT，Python，热词思路可借鉴，不保证 Linux 兼容 |

[X-ASR](https://github.com/Gilgamesh-J/X-ASR) 为 Apache-2.0，只支持中英，项目较新。更换模型不应影响前端。

## 会推翻这个选择的情况

- 常用应用切换窗口时不发失焦事件，绑定输入框就挡不住误投。
- 话音未落就松键会丢句尾，而补救所需的等待吃掉了提速。
