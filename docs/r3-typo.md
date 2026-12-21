# R3 中文错键：漏键与合法音节误按的实验开关

> 2026-12-21 起，安装器和 APK 用 `data/segment.params` 打开其中一组参数，见[整句模型](sentence-model.md)。下文的“默认关闭”指没有这个文件时的行为。

本页说明 `src/segment.rs` 里 R3 新增的实验开关。开关都写在 `mixed-input/segment.params`，默认关闭，
不写参数时输出和改前逐行相同（`cargo test` 中 `r3_switches_are_inert_by_default`）。所有开关都要先用
`zh_typo>0` 打开中文错键路径才会生效；`zh_typo=0` 时连目标拼音表和删除索引都不建。

| 开关 | 默认 | 作用 |
|---|---|---|
| `zh_real` | 无穷 | 旧开关。打出的字母本身能读成整音节时也允许修正，再加这个代价；无穷表示不修。 |
| `zh_word` | 无穷 | 打出的字母本身就是拼音词时也允许修正，在 `zh_real` 之外再加的代价。实验里没有效果。 |
| `zh_bound` | 0 | 漏键修正的奖励（负数更便宜），只在这处是唯一读不通的地方时给。 |
| `zh_ctx` | 0 | 配合 `zh_bound`。0 要求整句其余部分都能读成整音节；正数要求缺口两侧至少各这么多字母能读，位于句首或句尾的一侧除外，句子贴着英文时也能触发，但缺口本身是英文词（如 `ui`）时不给。 |
| `zh_keep` | `-margin` | 只改拼音、不含英文的读法，比原样拼音好过这个值就返回（默认要明显更好）。 |
| `zh_slots` | 0 | 返回的 k 个切分里，只改拼音的读法最多占几个；0 不限。防止修正读法把英文读法挤出去。 |
| `zh_abbr` | 0 | 打出的字母能读成整音节加单个声母（简拼）时给修正加价。实验里伤真修正，不建议用。 |
| `zh_width` | 0 | 修正时每个格子多留的路径。实验里没有效果。 |

修正过的拼音块仍写成 `P:起:止:改后字母`，起止是原输入里的字母下标，区间 `[起,止)` 可追溯。

试用时将 `eval/r3_typo_params/cand.params` 的内容放进隔离副本的 `mixed-input/segment.params` 并重启。恢复原参数文件即可撤销。原来没有该文件时移走试验文件。

```
zh_typo=12,zh_real=0,zh_bound=-6,zh_ctx=2,zh_keep=4,zh_slots=2
```

消融与冻结清单见 `eval/r3_typo_params/ablations.txt` 和 `eval/r3_typo_params/FREEZE.md`。
两轮留出集结果和 Windows 复测见[验证记录](verification.md)。

## 评测数据来源

`eval/r3_typo_build.py` 从三个公开仓库的固定提交取句子，按来源文件分组后去重，再按组哈希
（盐 `r3-duet-b-v1`）分成开发集和留出集，最后才加噪声，所以同一句话的变体不会同时出现在两边。
仓库保留[复测输入和原句](../eval/r3_typo_windows_cases.jsonl)及[四组 Linux 首选](../eval/r3_typo_windows_expected.jsonl)。`retest-00` 至 `23` 为反例探针，`24` 至 `55` 来自下列公开语料。32 个用例对应 29 个源文件中的 30 个不同片段。

`source` 的前缀对应下表的固定版本目录，余下部分是相对路径。提取子句时去掉标记和标点，统一空格。`expect` 保留子句，`clean_keys` 为按目标转换的完整字母，`keys` 为实际回放的输入，可能有漏键、简拼或英文错键。候选由引擎生成。摘录沿用来源许可。

| 前缀 | 版本与来源 | 许可 |
| --- | --- | --- |
| `vue/` | [Vue 中文文档](https://github.com/vuejs-translations/docs-zh-cn/tree/bde5cf17d6a8f6b05af91a14d4f1834e82446d89/src)，Copyright (c) 2019-present, Yuxi (Evan) You and Vue documentation contributors | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| `rustbook/` | [Rust 程序设计语言中文版](https://github.com/rust-lang-cn/book-cn/tree/cde74c448e301ce8ac7960a0d3dc879efd83635d/src) | 选用 MIT，声明见下文 |
| `chatterbot/` | [ChatterBot 中文语料](https://github.com/gunthercox/chatterbot-corpus/tree/eec45b284424c9784a5baab78368b1a9ff3b656f/chatterbot_corpus/data/chinese) | BSD-3-Clause，声明见下文 |

## Windows 复测

在[隔离环境](setup.md)中构建 release DLL 后执行。`eval/run.py` 的 `b1` 表示插件，核对脚本从参数文件摘要区分四组设置。脚本逐条检查编号、按键和首选，忽略空格及英文字母大小写。

```powershell
$cases = 'eval/r3_typo_windows_cases.jsonl'
python -B eval/run.py --cases $cases --variant b1 --split retest --out .work/def.jsonl
python -B eval/run.py --cases $cases --variant b1 --split retest --params eval/typo_main.params --out .work/old.jsonl
python -B eval/run.py --cases $cases --variant b1 --split retest --params eval/r3_typo_params/cand.params --out .work/cand.jsonl
python -B eval/run.py --cases $cases --variant b1 --split retest --params eval/r3_typo_params/cand-globalbound.params --out .work/cand-globalbound.jsonl
python -B eval/r3_typo_retest.py eval/r3_typo_windows_expected.jsonl .work/def.jsonl .work/old.jsonl .work/cand.jsonl .work/cand-globalbound.jsonl
```

## 摘录许可声明

### Rust 中文书

```text
MIT License

Copyright (c) 2017 Rust 中文翻译项目组
Copyright (c) 2017-2018 Rust 中文社区
Copyright (c) 2010 The Rust Project Developers

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

### ChatterBot

```text
Copyright (c) 2017, Gunther Cox All rights reserved.

Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met:

    Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.

    Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer in the documentation and/or other materials provided with the distribution.

    Neither the name of chatterbot nor the names of its contributors may be used to endorse or promote products derived from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```
