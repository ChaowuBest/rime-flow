# Rime Mixed Input

**让 Rime 读懂一句话里的中文拼音和英文，也认得你常用的名字。**

Rime Mixed Input 是一个支持本地个性化学习的中英文混输插件。你可以连续敲完一句话，最后按一次空格。换输入法时，过去积累的词条和用词偏好也可以带过来。

| 连续输入 | 上屏示例 | 条件 |
| --- | --- | --- |
| `zhongwenandenglishhunshu` | 中文 and English 混输 | 基础词库 |
| `yongpythonxiegejiaoben` | 用 Python 写个脚本 | 基础词库 |
| `wozaiyongherdr` | 我在用 herdr | 加入 `herdr` |
| `bangwodakaiherdr` | 帮我打开 herdr | 复用同一个词条 |

[路线图与待实现事项](ROADMAP.md) · [验证记录](docs/verification.md) · [架构](docs/architecture.md) · [首次参与](contributor.md) · [贡献指南](CONTRIBUTING.md)

## 为什么要做这个插件

一个工具名可以出现在几百句话里。第一次输入 `bangwodakaiherdr` 时，基础解码器把 `herdr` 拆成了 `herd 人`。把 `herdr` 加入个人词表后，“帮我打开 herdr”和“我在用 herdr”都能正确上屏。用户只教了一个词，两句都没教过。

我们希望用户能自己保管、迁移和修正这份积累。项目围绕三件事展开。

- **连续混输。** 小狼毫负责按键、候选窗和上屏，万象保留原来的候选。插件在同一串字母里寻找拼音和英文的分界，最多额外提供一个完整的混合句。
- **迁移已有词汇。** 从微软拼音导出记录、Rime 词典与用户快照、术语表或指定的 Markdown 笔记中整理候选词。先由用户复核，再加载到本机。
- **离线学习，随时撤销。** 当前用词频调整英文名称和中文同音词的排序。移走个人词表并重新加载即可撤销。插件不写回 Rime 用户库，不收集按键历史，也不需要云服务或大模型。根据日常选词持续学习仍在规划中。

## 当前能用到什么程度

**这是源码原型。** 已在 Windows x64 上，用官方小狼毫 0.17.4 自带的 librime 1.13.1、Lua 5.4 和万象 18.4.0 做过隔离测试，无需替换宿主 DLL。在 23 条手选技术混输句中，基础插件一次上屏命中 20 条，导入个人术语后命中 21 条。样本包含已知失败用例，不能据此推算日常准确率。

目前只处理 6 到 64 个小写英文字母组成的全拼输入串。混合句里的英文错拼仍可能被当成拼音，已有用户词频也会影响首选。测试进程加载插件后私有内存增加约 555 MiB。桌面应用中的候选窗定位、重载和长时间稳定性还需要验证。建议先在隔离环境运行下面的例子。

## 构建和验证

以下命令在仓库根目录运行，需要 Rust MSVC x64 工具链和 Python 3.12 x64。使用 Python 预处理无拼音的中文词条和运行测试还需要 `pypinyin`。首次构建要联网取得 Cargo 锁定的源码依赖。解码和词条处理全程离线。

在仓库根目录创建 `private/` 目录。从 [Rust AI 拼音 v0.2.0](https://github.com/hellomyworkid-tech/rust-ai-pinyin-ime/releases/tag/v0.2.0) 的 Windows x64 压缩包提取 `data/compiled/merged_lexicon.bin` 到本项目的 `private/` 目录。无须启动安装程序。引擎会检查词库 SHA-256。请只使用可信文件，运行中不要覆盖词库。

```powershell
$env:PYTHONUTF8='1'
$env:PYTHONIOENCODING='utf-8'
python -m pip install pypinyin==0.55.0
cargo build --locked --release
python -B -m unittest discover -s tests
python -B tools/check.py private/merged_lexicon.bin
'zhongwenandenglishhunshu', 'yongpythonxiegejiaoben' | .\target\release\mixed-query.exe private
```

命令行按行输出插件候选，空行表示交回原方案。要验证小狼毫能否实际提交候选，请在已部署万象的机器上继续运行以下测试。

```powershell
python -B tools/check_weasel.py 'C:\Program Files\Rime\weasel-0.17.4' "$env:APPDATA\Rime" private/merged_lexicon.bin
```

该脚本在临时目录复制已部署的 `build`、`lua`、`opencc` 和语法文件，跳过 `*.userdb` 目录。请使用自己信任、尚未安装此插件的万象配置，复制的 Lua 脚本会在测试进程中执行。测试结束后清理临时目录，不注册输入法。

## 本地个性化

第一次试用可以在 `private/glossary.txt` 中只写一行 `herdr`，运行以下命令生成待审核词表。

```powershell
python -B tools/prepare.py --terms private/glossary.txt --out private/review.tsv
```

检查输出中的词、拼音和权重。首次使用时将审核后的文件另存为 `private/terms.tsv`。若已有同名文件，请先备份并合并需要保留的词条。再次运行命令行即可对比两句话的变化。

```powershell
'wozaiyongherdr', 'bangwodakaiherdr' | .\target\release\mixed-query.exe private
```

移走 `terms.tsv` 并重启测试进程即可回退。

### 从多种来源整理词条

先将获准处理的资料放在 Git 忽略的 `private/` 下。每次只选择需要的文件，先检查输出再启用。命令不会覆盖已有文件。

```powershell
python -B tools/prepare.py --terms private/glossary.txt --notes private/glossary.md --out private/review-notes.tsv
```

可组合、重复指定以下参数。文件编码为 UTF-8。

| 参数 | 输入和处理 |
|---|---|
| `--terms` | 每行一个术语，可用 Tab 追加分音节全拼和正整数权重。缺读音时自动标注，复核多音字。|
| `--notes` | 从指定 Markdown 文件中收集同一文件内至少出现两次的单反引号英文标识符。仅做轻量提取，可能含非术语或私密内容。|
| `--dict` | 读取带 `...` 头部分隔符的 Rime 文本词典，采用词、空格分隔读音、整数权重的列序。可接 [mspinyin-to-rime-sync](https://github.com/Yongzhaooo/mspinyin-to-rime-sync) 转出的已审核词典。|
| `--ih` | 读取微软拼音 IH 的已解码 CSV，要求 `word,timestamp_raw,input_count`。同词取最新记录，同时间取较高档，支持 1 至 4 档。不会直接解析微软的 `.dat`。|
| `--userdb` | 读取万象同步的文本快照，列序为分音节拼音、词、`c=...` 元数据。非正计数按删除处理，同词不从其他输入复活。|

增量文件每行依次为词、连写小写拼音或小写英文、正整数权重，列间为 Tab。最多 2000 行，保留 2 到 4 个常用汉字组成的词或 4 到 24 个英文字母组成的名称。不同来源的同词同码取最大权重。该工具不脱敏，原始资料、复核清单与词库都不应提交。

## 接入边界

`tools/check_weasel.py` 展示了临时接入过程。Lua 翻译器放在 Rime 用户目录下的 `lua/mixed_input.lua`。与 `lua/` 并列的 `mixed-input/` 存放 `rime_mixed_input.dll`、`merged_lexicon.bin` 和可选的 `terms.tsv`。在方案的 `engine/translators` 中增加 `lua_translator@*mixed_input`，保留已有翻译器。`mixed_input_off` 为真时不产生候选。若直接测试现有万象，应合并配置，避免与已有的 `@before 0` 补丁重复。DLL 与词库按 Lua 虚拟机缓存，更新文件后须重新启动宿主。删除该翻译器配置并重新部署可禁用插件。

## 参与项目

欢迎带着一条输错的句子来。先看[首次参与指南](contributor.md)，了解怎样用合成词条复现问题。准备提交代码时，请阅读[贡献指南](CONTRIBUTING.md)。

## 许可

项目源代码按 [GPL-3.0-or-later](LICENSE) 分发。依赖 [Rust AI 拼音输入法](https://github.com/hellomyworkid-tech/rust-ai-pinyin-ime/tree/11a8493f30812a12e2ea3d04f2449e0e2009f16f) 的 `ime-core` 与 `ime-lexicon`，具体修订见 `Cargo.lock`。本仓库只提供源码，不含第三方词库、用户数据、上游二进制或模型。分发编译产物时须另行核对对应源码、依赖许可与数据授权。
