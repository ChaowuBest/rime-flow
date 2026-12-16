# 第三轮 · 选词学习实验

问题：学会一个英文词后，哪些句子变好，哪些中文被带偏，拒绝一次要付出多少代价。学习实验只在隔离副本中修改 Lua，正式插件继续使用 `common`。

## 冻结记录（打开测试组之前提交）

| 项目 | 固定值 |
| --- | --- |
| 对照 | `common`，与基线 `2ab55f3` 的学习规则相同 |
| 唯一候选 | `soft`：只拒绝过一次的词扣一半分，第二次起与现在相同 |
| 一并报告 | `off`、`patient`、`place` |
| 测试数据 | `r3_personal_data.py` 的 `test` 组：64 个英文名、8 个功能词、8 个中文名、12 个句型，公开中文短句 3000 条。与开发组及更早的实验没有共同的词、句型或来源句 |
| Tatoeba 中文表 | SHA-256 `e13c15b50df202991359aefc0a4efef5b2dd12ee5978789fefdf3d34f88d51b5` |
| 基础英文表、拼音表 | `46d454a4…`、`a840a6ba…` |

只有以下各条同时成立，才建议把默认规则换成 `soft`，否则维持 `common`：

1. 拒绝一次后，其他句子丢掉的词比 `common` 少。
2. 长流程（12 条、每条 600 句）在误按率 3% 和 10% 下，平均每条至少少选 1 次，并且 12 条中至少 9 条更好。
3. 中文首选出现英文的次数不增加。

开发组已经淘汰两种规则。`diff` 只奖励与首选不同的词，它拿走了平时确认攒下的正分，确认过一次的词再被拒绝一次时，误伤从 19 句升到 71 句。`place` 让拒绝先只对相同的相邻字母生效，误选只在原处得到修复，误按率 10% 时 12 条长流程中有 9 条比现状差。

## 第二次冻结：宿主学习开启时

选词规则的测试组结果出来之后，才开始研究宿主用户词典。这部分只用开发组定稿，测试组还没有跑过宿主实验。打开前写下的预期：

1. 误选一次整句中文后，`common` 下再改选 12 次，混输句也回不到首位。对误选的中文按一次 `Ctrl+Delete`，最多再选一次就恢复。
2. `rise` 让选过的英文词越过宿主短语。只要它让任何一句已记住的中文丢掉首位，就不推荐。
3. `shown` 只在混输真的排在首位时才算弃选。如果长流程平均差距不到 1 次，只记录为语义不一致，不建议本轮改动。

## 测试组结果

两次冻结的预期都成立，默认规则维持 `common`。64 个英文名、每个 12 句，共 768 句，按大小写和空格都正确计：

| 条件 | 首选正确 | 按词平均变化（百分点） |
| --- | ---: | ---: |
| 不导入、不学习 | 417 | 对照 |
| 只选过一次 | 444 | +3.5 |
| 只导入 | 741 | +42.2 |
| 导入后再选一次 | 762 | +44.9 |
| 只拒绝过一次 | 304 | −14.7 |
| 导入后拒绝一次 | 620 | +26.4 |

| 冻结条件 | 结果 |
| --- | --- |
| `soft` 拒绝一次后误伤更少 | 成立，429 句中丢 33 句，`common` 丢 122 句 |
| `soft` 每条长流程至少少选 1 次，且 9/12 更好 | 不成立。误按率 3% 时平均少 0.3 次、2/12 更好，10% 时少 0.7 次、4/12 更好 |
| 中文首选的英文不增加 | 成立，两者相同 |
| 宿主学习开启时误选修不回来 | 33 个词中 30 个改选 12 次仍不恢复，`Ctrl+Delete` 后全部恢复，最多再选一次 |
| `rise` 不抢已记住的中文 | 不成立，46 句中丢 3 句，开发组 57 句中丢 8 句 |
| `shown` 长流程收益 | 0 |

计数 1、2、3 的即时效果完全相同，大小只决定要拒绝几次才会翻转。随机抽测试组输入逐键重打 646 次，候选与表格全部一致。

## 复跑

需要 `.work/env/stock`、`private/` 两张基础表、release DLL，以及 `.work/data/tatoeba-cmn.tsv`（`eval/fetch_public.py` 可取）。`--half dev` 换成 `test` 即测试组。

```powershell
New-Item -ItemType Directory -Force .work/r3
python -B eval/r3_personal_table.py --half dev --what names --out .work/r3/dev-names.jsonl
python -B eval/r3_personal_table.py --half dev --what names --imported --out .work/r3/dev-names-imp.jsonl
python -B eval/r3_personal_table.py --half dev --what zh --out .work/r3/dev-zh.jsonl
python -B eval/r3_personal_table.py --half dev --what zh --imported --out .work/r3/dev-zh-imp.jsonl
python -B eval/r3_personal_report.py .work/r3 --half dev
python -B eval/r3_personal_events.py --half dev
python -B eval/r3_personal_stream.py --half dev --seeds 12
python -B eval/r3_personal_host.py --half dev
python -B eval/r3_personal_terms.py --hidden
python -B eval/r3_personal_lifecycle.py
```
