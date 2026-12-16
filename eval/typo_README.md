# 中文错键修正的复测入口

正式 Lua 已能读取修正后的拼音。`typo_*` 文件用于复现实验，`typo_lua/mixed_split.lua` 是带诊断选项的实验副本，不随插件安装。

## 默认行为

默认不开启中文错键路径，见 `cargo test` 中的 `chinese_typo_path_is_off_by_default`。试验副本的 `mixed-input/segment.params` 可以使用以下参数。

```
zh_typo=12,zh_real=4
```

启用后，切分行里被改过的拼音块写成 `P:起:止:改后字母`。正式 Lua 每个改过的块减 1 分，实验副本可用 `MIXED_W_FIX=-1` 复现这个设置。旧版 Lua 无法读取这个字段。参数文件无效会使混输加载失败，移除文件并重启即可恢复默认设置。

## Linux 真实引擎复测（无需 Windows）

1. 编 librime 1.13.1（1c23358）+ librime-lua e3912a4 + octagram dfcc151 + predict 920bd41，装到一个前缀。
2. `python eval/typo_env.py --lib PREFIX/lib/librime.so --src 解压的rime-wanxiang-base --gram wanxiang-lts-zh-hans.gram --out ENV`，部署原样万象 18.4.0 + LTS gram。
3. `cargo build --locked --release --manifest-path eval/revision_native/Cargo.toml`，得到和改词评测共用的 Linux 版 Lua 模块。
4. 单条探测：`python -B eval/typo_probe.py --lib PREFIX/lib/librime.so --env ENV --variant b1 --lua eval/typo_lua/mixed_split.lua --params eval/typo_main.params --keys eval/typo_regress_keys.txt`（W.fix 用环境变量 `MIXED_W_FIX=-1`）。
5. 评测集：`sh eval/typo_fetch_docs.sh DOCS`，`python -B eval/typo_build.py --docs DOCS --out cases.jsonl`
   （应得 sha256 `0a0dd216…51c15`），`python -B eval/typo_run.py --lib PREFIX/lib/librime.so --env ENV --variant b1 --name main --params eval/typo_main.params --w-fix -1 --cases cases.jsonl --split dev --out runs/dev-main.jsonl`。
   测试集需要 `--open-test`，本实验已开封过一次，复测只用于复现。
6. 报告：`typo_report.py`（分层与自助法区间）、`typo_strata.py`（按长度与真词错）、`typo_errors.py`
   （错在哪一层）、`typo_recover.py`（干净原句对时错键句是否也对）。

`typo_regress_keys.txt` 只是开发回归用例（任务书里的反例和几条英文词），不算盲测。

## Windows 复测入口

按项目说明准备好词表和隔离的万象副本，再运行下面的命令。参数只会复制到本次回放目录。省略 `--params` 可跑默认对照。

```powershell
cargo build --locked --release
python -B eval/revision_replay.py proto tests/revision_scenarios.json .work/revision-typo.jsonl --params eval/typo_main.params
python -B -m unittest tests.test_revision_engine.RevisionLearningTest
```
