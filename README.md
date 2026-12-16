# Rime Mixed Input

**让 Rime 读懂一句话里的中文拼音和英文，也认得你常用的名字。**

Rime Mixed Input 是一个支持本地个性化学习的中英文混输插件。你可以连续敲完一句话，最后按一次空格。换输入法时，过去积累的词条和用词偏好也可以带过来。

| 连续输入 | 首选候选 | 条件 |
| --- | --- | --- |
| `bangwocheckyixia` | 帮我 check 一下 | 基础词库 |
| `zhegeconfigrationyouwenti` | 这个 configuration 有问题 | 基础词库，自动改正错拼 |
| `wozaiyongherdr` | 我在用 herdr | 加入 `herdr` |
| `dakaiyunlingapi` | 打开云翎 API | 加入“云翎” |

[路线图与待实现事项](ROADMAP.md) · [验证记录](docs/verification.md) · [架构](docs/architecture.md) · [首次参与](contributor.md) · [贡献指南](CONTRIBUTING.md)

## 为什么要做这个插件

一个工具名可以出现在几百句话里。没教过时，`wozaiyongherdr` 会变成“我在用 her Dr”。把 `herdr` 加入个人词表后，含这个名字的其他句子也能正确上屏。用户只教了一个词，没有逐句教。

我们希望用户能自己保管、迁移和修正这份积累。

- **连续混输。** 插件只判断哪些字母是英文，中文片段仍由万象转换，所以你的词库、语法模型和调频继续生效。正常中文输入不受影响。
- **句中改词。** 可以照常从头逐段选，也可以按 **Ctrl+R**，用拼音开头或方向键定位句中的词。比如把“用 python 写个脚本吧这个 API 测一下”中的“吧”改成“把”，其余文字和空格保持原样。详见[长句局部改词](docs/revision.md)。
- **迁移已有词汇。** 从微软拼音导出记录、Rime 词典与用户快照、术语表或指定的 Markdown 笔记中整理候选词。先由用户复核，再加载到本机。
- **离线学习。** 选过的英文专名在其他句子里也会靠前，弃选则降权。`my`、`you` 等常见功能词不会获得正向加分。默认只留在内存里。插件不写回 Rime 用户库，不收集按键历史。

## 当前能用到什么程度

**这是源码原型。** 句中改词和长句提速已在小狼毫 0.17.4 自带的引擎和万象 18.4.0 隔离副本中验证，尚未在应用窗口里试用。无需替换宿主 DLL。上一轮在留出集上，口语混合句整句首选正确率为 61.4%，技术文档混合句为 58.7%，原版万象都是 0%。1038 条正常中文里，原版答对的没有一条变差。各轮条件和失败样例见[验证记录](docs/verification.md)。

已知限制：

- 只处理 64 个以内小写字母组成的全拼输入串，中间有标点、数字或双拼时不介入。
- 英文词本身也是合法拼音时仍会判错，例如 `womenyongrustzhongxiele` 的首选是“我们涌入身体中邪了”，正确切分排在第二。
- 英文大小写按公共词表决定，`Pod` 会写成 `pod`。把习惯写法加入个人词表可以改正。
- 拼音打错一键时，仍可能把中文误读成英文。[拼音错键修正](eval/typo_README.md)默认关闭，实验参数会增加内存和延迟。
- 只有当前候选能覆盖全部输入、光标在末尾时才能整句改词。焦点候选会显示完整句子，长句的候选窗宽度还需实测。

## 构建和验证

以下命令在仓库根目录运行，需要 Rust MSVC x64 工具链、Python 3.12 x64 和 `pypinyin`。首次构建要联网取得 Cargo 锁定的源码依赖，使用时全程离线。

词表由两份公开资料生成，放在 Git 忽略的 `private/`：[万象拼音](https://github.com/amzxyz/rime-wanxiang) 18.4.0 的 `dicts/`（CC BY 4.0），以及 [cspell-dicts](https://github.com/streetsidesoftware/cspell-dicts) 中 software-terms 的文本词表（MIT）。

```powershell
$env:PYTHONUTF8='1'
python -m pip install pypinyin==0.55.0 psutil
cargo build --locked --release
python -B tools/build_english.py <万象目录>/dicts/en.dict.yaml --terms <software-terms 词表...>
python -B tools/build_pinyin.py <万象目录>/dicts/zi.dict.yaml <万象目录>/dicts/jichu.dict.yaml --min-count 1000
python -B -m unittest discover -s tests
'bangwocheckyixia' | .\target\release\mixed-query.exe private --split
```

最后一条命令输出切分结果，方括号里是交给万象转换的拼音。要验证真实引擎的上屏，先用 `eval/env.py` 部署一份隔离的万象，再运行 `python -B eval/check_commit.py`。

## 本地个性化

在 `private/glossary.txt` 中每行写一个词，生成待审核词表：

```powershell
python -B tools/prepare.py --terms private/glossary.txt --out private/review.tsv
```

检查词、拼音和权重后另存为 `private/terms.tsv`，安装时用 `--terms` 传入。英文名由插件读取。中文词会生成独立的 Rime 词典包 `mixed_terms.dict.yaml`，在纯中文输入里同样有效。

`tools/prepare.py` 可组合、重复指定以下参数，文件编码为 UTF-8，命令不会覆盖已有文件。

| 参数 | 输入和处理 |
|---|---|
| `--terms` | 每行一个术语，可用 Tab 追加分音节全拼和正整数权重。缺读音时自动标注，请复核多音字。|
| `--notes` | 从指定 Markdown 文件中收集同一文件内至少出现两次的单反引号英文标识符。可能含非术语或私密内容。|
| `--dict` | 读取带 `...` 头部分隔符的 Rime 文本词典，列序为词、空格分隔读音、整数权重。可接 [mspinyin-to-rime-sync](https://github.com/Yongzhaooo/mspinyin-to-rime-sync) 转出的已审核词典。|
| `--ih` | 读取微软拼音 IH 的已解码 CSV，要求 `word,timestamp_raw,input_count`。同词取最新记录。不会直接解析微软的 `.dat`。|
| `--userdb` | 读取万象同步的文本快照。非正计数按删除处理，同词不从其他输入复活。|

词表最多 2000 行，保留 2 到 4 个汉字的词、4 到 24 个字母的英文名，以及 `GPU` 这类含大写的三字母名。大小写冲突时取权重较高的写法，删除记录不区分大小写。该工具不脱敏，原始资料、复核清单与词表都不应提交。

`tools/profile_terms.py` 可在新建的隔离副本里预览、导入、按词撤销和恢复。先用 `python -B eval/personal_demo.py --policy common` 体验合成词的完整流程。这个工具只用于试验副本。

## 安装与卸载

目前只建议在万象用户目录的副本上试用。

```powershell
python -B tools/install.py install <Rime 用户目录> --terms private/terms.tsv
python -B tools/install.py uninstall <Rime 用户目录>
```

安装器在 `wanxiang.custom.yaml` 末尾写入带标记的配置，用 `mixed-input/installed.tsv` 记录插件文件的哈希。升级时重跑 `install`，省略 `--terms` 可保留已装的个人词表。旧版没有哈希清单，升级前请备份自行改过的插件文件。不要只替换 DLL 或删除 Lua。安装、升级和卸载后都要重新部署 Rime。

卸载移除标记块及内容未改动的插件文件，保留修改过的词表和学习记录。遇到文件占用时，退出小狼毫后重试。只想关闭改词或长句优化，可在方案补丁中分别设置 `mixed_input/revise: false` 或 `mixed_input/defer: false`。

方案菜单里的“混输关”和万象自带的“英文关”都会停用混输候选。若要跨重启记住选择，在方案补丁里设 `mixed_input/remember: true`，插件只把英文词和正负计数写入 `mixed-input/learned.tsv`。

## 参与项目

欢迎带着一条输错的句子来。先看[首次参与指南](contributor.md)，了解怎样用合成词条复现问题。准备提交代码时，请阅读[贡献指南](CONTRIBUTING.md)。

## 许可

项目源代码按 [GPL-3.0-or-later](LICENSE) 分发。对照用的旧解码器依赖 [Rust AI 拼音输入法](https://github.com/hellomyworkid-tech/rust-ai-pinyin-ime/tree/11a8493f30812a12e2ea3d04f2449e0e2009f16f) 的 `ime-core` 与 `ime-lexicon`，具体修订见 `Cargo.lock`。本仓库只提供源码，不含第三方词库、用户数据、上游二进制或模型。分发编译产物时须另行核对对应源码、依赖许可与数据授权。
