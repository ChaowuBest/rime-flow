# Rime Mixed Input

在 Rime 万象拼音里连续输入中文拼音和英文，按一次空格整句上屏。插件在本地识别英文、修正错拼，中文仍由万象转换。可以导入已有词表，让工具名和人名在新句子里也能被认出来。

| 连续输入 | 首选示例 |
| --- | --- |
| `bangwocheckyixia` | 帮我 check 一下 |
| `zhegeconfigrationyouwenti` | 这个 configuration 有问题 |
| `wozaiyongherdr` | 我在用 herdr（已导入 `herdr`） |

整句里只有一个词不对？按 **Ctrl+R** 定位，或开启[方向键按词移动](docs/r4-edit.md)。[跨词改选](docs/r5.md)和[近期学习](docs/r4-learn.md)可按需开启。

[构建与安装](docs/setup.md) · [个人词表](docs/setup.md#本地个性化) · [局部改词](docs/revision.md) · [产品需求](docs/product.md) · [路线图](ROADMAP.md)

## 准确率与测试集

早期留出集按说话人、来源句和文档项目与调参数据分开。下表按整句计，忽略空格和英文大小写。

| 混输测试集 | 原版万象首选 | 插件首选 | 插件前六候选 |
| --- | ---: | ---: | ---: |
| ASCEND 口语，236 句 | 0% | 61.4% | 69.1% |
| React 中文文档，300 句 | 0% | 58.7% | 65.3% |

要求大小写和空格也一致时，文档首选命中率为 **26.3%**。另测 ASCEND 和 Tatoeba 的 1,038 条正常中文，万象原本答对的 787 条全部保留。中文错键仍可能被误读成英文，实验性拼音纠错默认关闭。

## Benchmark

在 Windows 小狼毫 0.17.4、万象 18.4.0 的隔离副本上，对比合并前的插件 `ab837fb` 和合并版 `4dbc79f`。

| 测量项目 | 合并前 | 合并后 |
| --- | ---: | ---: |
| 长混输第 21–64 键，P95 / P99 | 22.7 / 30.0 ms | **17.2 / 21.8 ms** |
| 脚本按目标改词成功，含大小写和句内空格 | 72/87 | **85/87** |

延迟测试每轮 173 条输入、5,250 步，三轮的前六候选、翻页、高亮、预编辑和上屏结果均与旧版一致。计时包含取候选，不含窗口绘制。改词测试使用 28 个手写场景和 59 条技术句，脚本预先知道目标。

第三轮开启[局部重切](docs/r3-edit.md)后，能使用新按键的脚本完成 **87/87** 个旧场景，另 40 个首选只读到一半的场景完成 **39/40**。尚未在真实窗口验证。另见[公开原句与错键测试](docs/r3-typo.md)。

[完整结果与复现](docs/verification.md) · [架构](docs/architecture.md)

欢迎到 [Issues](https://github.com/Yongzhaooo/rime-mixed-input/issues) 提交能复现的错句，写明输入法版本、按键顺序、期望和实际上屏的文字，并隐去私人内容。也欢迎分享可再分发的词表、算法和其他 Rime 方案的[对照结果](docs/schema-comparison.md)。

## 许可

项目源代码按 [GPL-3.0-or-later](LICENSE) 分发。对照用的旧解码器依赖 [Rust AI 拼音输入法](https://github.com/hellomyworkid-tech/rust-ai-pinyin-ime/tree/11a8493f30812a12e2ea3d04f2449e0e2009f16f) 的 `ime-core` 与 `ime-lexicon`，具体修订见 `Cargo.lock`。[测试语料摘录](docs/r3-typo.md#评测数据来源)沿用来源许可。仓库不含第三方词库、用户数据、上游二进制或模型。分发编译产物时须另行核对对应源码、依赖许可与数据授权。
