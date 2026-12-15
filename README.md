# Rime Mixed Input

在小狼毫的万象全拼中增加本地中英文整句候选。连续输入 `zhongwenandenglishhunshu` 后按一次空格，可以得到“中文 and English 混输”。给本地词表加上 `herdr` 后，`wozaiyongherdr` 可得到“我在用 herdr”。

**可行性原型。** 已在 Windows x64 上通过小狼毫 0.17.4 自带的 librime 1.13.1、Lua 5.4 和万象 18.4.0 隔离测试。无需替换宿主 DLL。加载后进程私有内存约增加 555 MiB，真实应用中的候选窗、重载和长时间稳定性仍待验证。建议先在隔离环境运行。

## 构建和验证

需要 Rust MSVC x64 工具链、Python 3.12 x64。使用 Python 预处理无拼音的中文词条和运行测试还需要 `pypinyin`。首次构建要联网取得 Cargo 锁定的源码依赖。解码和词条处理全程离线。

单独从 [Rust AI 拼音 v0.2.0](https://github.com/hellomyworkid-tech/rust-ai-pinyin-ime/releases/tag/v0.2.0) 的 Windows x64 压缩包提取 `data/compiled/merged_lexicon.bin` 到本项目的 `private/` 目录。无须启动安装程序。引擎会检查词库 SHA-256。请只使用可信文件，运行中不要覆盖词库。

```powershell
$env:PYTHONUTF8='1'
$env:PYTHONIOENCODING='utf-8'
python -m pip install pypinyin==0.55.0
cargo build --locked --release
python -B -m unittest discover -s tests
python -B tools/check.py private/merged_lexicon.bin
python -B tools/check_weasel.py 'C:\Program Files\Rime\weasel-0.17.4' "$env:APPDATA\Rime" private/merged_lexicon.bin
```

最后一项在临时目录复制已部署的 `build`、`lua`、`opencc` 和语法文件，跳过 `*.userdb` 目录。请使用自己信任、尚未安装此插件的万象配置，复制的 Lua 脚本会在测试进程中执行。测试结束后清理临时目录，不注册输入法。

## 本地个性化

先将获准处理的资料放在 Git 忽略的 `private/` 下。每次只选择需要的文件，先检查输出再启用。命令不会覆盖已有文件。

```powershell
python -B tools/prepare.py --terms private/glossary.txt --notes private/glossary.md --out private/review.tsv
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

确认后将 `review.tsv` 另存为 `private/terms.tsv`，在项目根目录运行以下命令。命令行仅输出插件提供的额外候选，空行表示交回原方案。移走 `terms.tsv` 并重启测试进程即可回退。

```powershell
'wozaiyongherdr', 'bangwodakaiherdr', 'dakaiyunlingapi' | .\target\release\mixed-query.exe private
```

## 接入边界

`tools/check_weasel.py` 展示了临时接入过程。Lua 翻译器放在用户目录的 `lua/mixed_input.lua`，同级的 `mixed-input/` 存放 `rime_mixed_input.dll`、`merged_lexicon.bin` 和可选的 `terms.tsv`。在方案的 `engine/translators` 中增加 `lua_translator@*mixed_input`，保留已有翻译器。`mixed_input_off` 为真时不产生候选。若直接测试现有万象，应合并配置，避免与已有的 `@before 0` 补丁重复。DLL 与词库按 Lua 虚拟机缓存，更新文件后须重新启动宿主。删除该翻译器配置并重新部署可禁用插件。

适用范围、失败样例与复测条件见[架构](docs/architecture.md)和[验证记录](docs/verification.md)。

## 许可

项目源代码按 [GPL-3.0-or-later](LICENSE) 分发。依赖 [Rust AI 拼音输入法](https://github.com/hellomyworkid-tech/rust-ai-pinyin-ime/tree/11a8493f30812a12e2ea3d04f2449e0e2009f16f) 的 `ime-core` 与 `ime-lexicon`，具体修订见 `Cargo.lock`。本仓库只提供源码，不含第三方词库、用户数据、上游二进制或模型。分发编译产物时须另行核对对应源码、依赖许可与数据授权。
