# 验证记录

除单独注明的实验外，结果来自小狼毫 0.17.4 自带的 `rime.dll` 加载隔离的万象 18.4.0，逐键输入后读取候选，没有验证桌面窗口。各组数据来源不同，不能合并成“日常准确率”。

[日用反馈与方案对照](schema-comparison.md)包含 6,592 个新片段、长句逐键延迟、`l` 选“了”和 `reqs` 缩写测试。

## 第三轮合并复测（2026-12-16，基线 `2ab55f3`）

个人词表容错随插件生效。局部重切、编辑未读完的候选和中文错键修正需要显式开启。学习策略沿用 `common`。Windows 复测使用公开英文表 `46d454a4` 和拼音表 `a840a6ba`，摘要为 SHA-256 前八位。普通输入另用旧英文表 `1641578a` 对比历史样本。

### 局部改词

脚本预先知道目标，检查是否一次提交完全一致的文字，计入空格和大小写。旧脚本不会按单引号指定切点。我们先固定脚本换插件，再让脚本使用新按键。

| Windows 隔离引擎 | 旧版与旧脚本 | 开启重切与尾部编辑，旧脚本 | 开启两项功能，新脚本 |
| --- | ---: | ---: | ---: |
| 87 个旧场景，81 种输入 | 85/87 | 86/87 | 87/87 |
| 40 条首行不完整的留出输入 | 35/40 | 未复跑 | 39/40 |

两组用新脚本都没有提前提交或从成功变失败。新脚本能将 `vscode` 拆成 `VS Code`。唯一没改成的是 `tabamaczhongzhuangle`，首选“他爸妈初中装了”，菜单里找不到通向“他把 mac 重装了”的替换。Duet A 在 Linux 的另外 72 例中报告 64 → 69 例成功。数字只反映脚本可完成的操作，不能换算成首选准确率或人的打字速度。

[12 条固定按键](../eval/r3_edit_retest.json)在 Windows 全部通过。另修复指定切点后误按字母导致 Esc 多退一层的问题。组合开启重切、尾部编辑和 `cand.params` 后，24 组随机会话各执行 5 至 24 步，共 399 步，未发现丢字、跨会话干扰或重复提交。超长串开启尾部编辑后会多做查询，尚无可直接比较的窗口延迟数据。

### 中文错键

下表来自 Duet B 冻结版本在 Linux 的首选结果，按忽略空格、大小写的口径计算。每个源子句能派生多种按键。第一组有 161 个来源文件、1,234 个源子句，第二组有 194 个文件、1,083 个源子句。两组均为公开原句片段加模拟错键。第二组只来自 Rust by Example 中文版。旧可选参数为 `zh_typo=12,zh_real=4`。

| 留出集 | 漏键与合法音节误按，旧参数 → 新参数 | 保护组，旧参数 → 新参数 |
| --- | ---: | ---: |
| [第一组](../eval/r3_typo_params/FREEZE.md) | 267 → 532 / 2,465 | 1,364 → 1,360 / 3,174 |
| [第二组](../eval/r3_typo_params/FREEZE2.md) | 241 → 461 / 2,160 | 1,283 → 1,285 / 2,955 |

第一组目标输入新增答对 268 条，答错 3 条。保护组涵盖干净输入、简拼、前缀、英文错键和长串，新增答对 1 条，答错 5 条，其中两条涉及 API 或 Vue 被读成中文，另三条为简拼。更激进的 `zh_side` 方案多错一例，未合入。

合并时修复了 `zh_ctx=2` 在左边仅剩一个字母时仍会给奖励的问题。未用修复后的版本重跑两组完整留出集。Windows [56 条定点回放](r3-typo.md)包含 24 条反例探针和 32 条公开摘句变体。四组参数逐条对照 Linux 首选，224 次比较全部一致。这批用例经过挑选，只用于核对实现。另与旧版对比，默认参数下 56 条回放和 160 条 `dev2` 的候选列表均无差异。

### 个人词表与恢复

Claude Desktop 的[学习实验](../eval/r3_personal_README.md)使用 64 个英文名，每个配 12 个句型。合并版在 Windows 复测 768 句，首选严格命中依次为未导入未学习 417 句、模拟选过一次 444 句、仅导入 741 句、导入后再选一次 762 句。单独调低首次拒绝的惩罚未达到预设收益。

Claude CLI 的加载修复通过了 8 个共享用例和 12 个独立用例。错误行不再停用基础混输，损坏的文件不会被插件写回。隔离安装、占用 DLL 时尝试升级、停止后升级、手改损坏、修复、重复卸载均已复测。单独卸载检查中配置恢复，56 句候选与安装前全部相同。

### 已有首位处理器的万象方案

在带 `engine/processors/@before 0: lua_processor@*slash_direct` 的万象方案副本中，安装器原来用 `@after 0` 插入改词处理器。实际部署后 `wanxiang.super_processor` 排在改词之前。按 Ctrl+R、`b`、`2` 会立即提交，聚焦 `vscode` 后单引号会写进输入串。

改用 `@before 1` 后，编译顺序为 `slash_direct` → `mixed_hooks*P` → `wanxiang.super_processor`。用已部署配置的副本逐键回放，`/` 仍直接上屏。输入 `wozaiyongvscode`，再按 Ctrl+R、`v`、两次单引号、`5`，预编辑变为“我在用 VS Code”，空格才整句提交。用 `b`、`2` 选“把”也能留在改词模式。副本未复制用户学习数据库，候选序号可能随个人记录变化。

### 复测入口

按[构建指南](setup.md)准备 DLL 和基础词表，按 `eval/revision_env.py` 准备 `.work/env/stock`。在含有基线提交的检出中运行。改词脚本显式打开[两个试验选项](r3-edit.md)，不修改日常配置。

```powershell
python -B eval/r3_edit_retest.py --env .work/env/stock
python -B eval/r3_edit_bench.py base .work/base.jsonl --player orig
python -B eval/r3_edit_bench.py proto .work/old-player.jsonl --player orig
python -B eval/r3_edit_bench.py proto .work/new-player.jsonl --player r3
python -B eval/r3_edit_bench.py base .work/base-partial.jsonl --player orig --set r3 --cases eval/r3_edit_partial_heldout.json
python -B eval/r3_edit_bench.py proto .work/new-partial.jsonl --player r3 --set r3 --cases eval/r3_edit_partial_heldout.json
python -B eval/r3_personal_terms.py
python -B eval/r3_personal_terms.py --hidden
python -B eval/r3_personal_lifecycle.py
```

## 四路合并复测（2026-12-16，基线 `ab837fb`）

### 能否把句子改对

在 Windows 上用 `eval/revision_bench.py` 对比原来的逐段选择与加入 Ctrl+R 后的操作。两组使用同一份词表和新版 DLL，旧组加载 `ab837fb` 的 Lua。脚本知道目标和候选位置，严格比较一次提交的文字、大小写和句内空格。结果反映按键能否完成任务，不能推算真人输入速度或首选准确率。

| 场景 | 原流程 | 合并版 |
| --- | ---: | ---: |
| 手写开发场景 | 21/28 | 27/28 |
| 已在开发期看过的技术句 | 51/59 | 58/59 |
| 总计 | 72/87 | 85/87 |

87 个场景含 81 种输入串。46 个场景需要改动，合并版完成其中 44 个，未发生提前上屏。与旧流程配对，14 个新增成功，1 个从成功变为失败。以下三项为当时的限制。`tests/test_revision_known_failures.py` 同时验证默认行为和第三轮开启新选项后的结果。

- `zaishelllizhixing` 的“理智型”在改词菜单八页内找不到“里执行”。在新会话中按 Esc 退出后仍能逐段选出“在 shell 里执行”。
- `vscode` 作为一个词时不能直接拆成 `VS Code`，两组都失败。
- `bangwobaocunyixiafile` 的首选没有覆盖全部字母。改词被拒绝，脚本靠逐段选词完成了这一个场景，计入成功。

`Ctrl+R → b → 2 → 空格` 将“用 python 写个脚本吧这个 API 测一下”中的“吧”改成“把”。另测翻页返回、已选前缀、撤销、双会话和宿主在选词期间调用 `RimeCommitComposition`。每行候选携带整句，宿主强制提交时也没有只上屏当前词。这个设计可能让候选窗更宽，仍需在前端验证。

### 普通输入和延迟

用 `eval/perf_bench.py` 在纯净万象副本中交错运行旧版与合并版各三轮。每轮为 160 条 `dev2` 历史样本加 13 条[合成诊断脚本](../eval/cases/perf-diagnostics.jsonl)，共 5,250 步。三轮分别核对相同的按键顺序、前六项候选、页码、高亮、预编辑和上屏，差异均为零。曾有 4 条输入因合并连续英文词后仍按旧下标替换中文而丢失候选，现有 Lua 回归测试覆盖。

下表为处理按键加读取一次菜单的毫秒数。先取同一步三轮的中位数，再计算分位数。每格按 P50 / P95 / P99 排列。窗口绘制不在计时范围内。

| 输入与位置 | 字母键数 | 旧版 | 合并版 |
| --- | ---: | --- | --- |
| 混输第 21–64 键 | 1,200 | 9.0 / 22.7 / 30.0 | 8.7 / 17.2 / 21.8 |
| 中文第 21–64 键 | 589 | 6.1 / 14.2 / 18.3 | 6.2 / 13.7 / 17.2 |
| 全部第 1–10 键 | 1,711 | 4.4 / 6.3 / 9.0 | 4.6 / 6.4 / 8.8 |

长混输的慢键改善明显，逐键配对的平均耗时减少 1.18 ms，中位差为增加 0.09 ms。另用 `eval/run.py` 和 `eval/report.py` 将上述 160 条与纯万象比较。两组混输各 40 条，口语和文档的宽松首选命中分别为 25、19 条，纯万象均为 0。80 条中文里原本正确的 62 条全部保留。这批数据用于回归，已多次查看。

### 默认设置与恢复

- **中文错键默认关闭。** Duet B 报告的 Linux 单键合成错键测试中，纯中文首选命中从 13/200 到 63/200，混输从 11/200 到 66/200。简拼有 1 条退化，会话内存增加约 19 MiB。云端英文词表与本机不同，未在 Windows 重跑这组完整样本。本机用[可选参数](../eval/typo_README.md)验证 `yongpythonxiegejoaobenceyixzhegeapi` 得到“用 python 写个脚本测一下这个 API”，再改成 `Python` 也能整句上屏。长串 `buzhidaoshibushiwanxiangpinyinghasihiyoudianxingnengwenti` 仍会选错汉字。
- **常见英文功能词不加正分。** 个人词表专项实验报告中，学习 536 个混合句后，900 条中文里首选新增英文的数量从 17 降到 1。本次复测了 `my project` 只给 `project` 加分、GPU 选择迁移、导入、按词撤销和恢复。暂未合入放宽首次弃选惩罚的实验策略。
- **安装与版本错配。** 隔离安装后再卸载，配置复原，56 条输入的候选差异为零。早期占位测试只覆盖部署、升级和翻页，遗漏了选词时数字键被万象提前处理的情况。新版注册文件保留时，移走或回退 `mixed_split.lua` 仍能正常输入中文。不要单独删除仍被方案引用的 `mixed_hooks.lua`。

### 本轮复测命令

先按[构建指南](setup.md)准备 DLL、基础词表和 `.work/env/stock`。`b1` 在改词脚本中指旧版 Lua，需要本地 Git 包含 `ab837fb`。性能脚本可用下列公开诊断集单独验证，完整计时还需要本地的 160 条样本。

```powershell
python -B eval/revision_bench.py b1 .work/revision-b1.jsonl --set all
python -B eval/revision_bench.py proto .work/revision-proto.jsonl --set all
python -B eval/perf_bench.py --env .work/env/stock --cases eval/cases/perf-diagnostics.jsonl --out .work/perf-diag --run merged=on:. --rounds 3
python -B eval/personal_demo.py --policy common
python -B eval/check_commit.py
python -B eval/check_install.py .work/env/stock --per-set 8
```

## 第二轮（2026-12-15，提交 `988e76a`）

### 数据

| 用途 | 内容 |
| --- | --- |
| 调参（`dev`、`holdout`、`dev2`） | ASCEND 对话、Tatoeba 中文、Kubernetes 中文文档、手写技术句。第一轮的 `holdout` 已被看过，降为调参数据 |
| 报告（`fresh`） | ASCEND 中另外 5 位说话人、另外的 Tatoeba 来源句、React 中文文档。参数冻结后只运行一次 |

`fresh` 与调参数据没有相同的说话人、对话搭档、来源句或文档项目。错键与简拼由 Tatoeba 句子变换而来，不是额外的独立样本。数据许可：ASCEND CC BY-SA 4.0，Tatoeba CC BY 2.0 FR，两份文档 CC BY 4.0。

### 准确率

忽略空格和大小写，括号内是前六个候选命中率。

| 混合句 | 条数 | 原版万象 | 旧解码器 | 上一版 `84d6af7` | 当前 |
| --- | ---: | ---: | ---: | ---: | ---: |
| ASCEND 口语 | 236 | 0%（0%） | 33.9%（33.9%） | 59.7%（61.4%） | 61.4%（69.1%） |
| React 文档 | 300 | 0%（0%） | 44.3%（44.3%） | 56.3%（59.3%） | 58.7%（65.3%） |

- 当前版与旧解码器逐句配对：口语多对 76 句、少对 11 句，文档多对 63 句、少对 20 句，差异明显大于随机波动。
- 当前版比上一版的首选提升还不能确认：口语 +6/−2，文档 +10/−3，符号检验 p 分别为 0.29 和 0.09。前六命中率提高 6 到 8 个百分点，主要来自新增的备选写法。
- 要求大小写和空格也完全一致时，文档句旧解码器为 34.7%，当前为 26.3%。差距主要来自 `React`、`Pod` 一类专名的大小写。

| 中文输入 | 条数 | 原版答对后变差 | 首选新出现英文 |
| --- | ---: | ---: | ---: |
| ASCEND 中文 | 438 | 0/345 | 0% |
| Tatoeba 中文 | 600 | 0/442 | 0.2%（1 条） |
| 简拼 | 267 | 0/101 | 0.7% |
| 纯首字母 | 71 | 0/10 | 1.4% |
| 打错一键 | 300 | 0/34 | 7.3% |

加入 7 个虚构个人词（中文 4 个、英文 3 个）后，1574 条无关句子的首选没有变化。

### 内存与延迟

160 条调参句，三个版本轮流单独运行三轮，取中位数。含取得第一页候选的时间，不含窗口绘制。

| | 启动 | 会话私有内存 | 每键中位数 | 每键 P95 |
| --- | ---: | ---: | ---: | ---: |
| 原版万象 | 502 ms | 45 MiB | 5.0 ms | 13.2 ms |
| 旧解码器 | 823 ms | 510 MiB | 8.1 ms | 20.2 ms |
| 当前 | 546 ms | 67 MiB | 5.9 ms | 21.4 ms |

同一按键与原版相比，中文句中位数多 0.5 ms、P95 多 1.7 ms，混合句中位数多 0.9 ms、P95 多 12.0 ms。时间几乎都花在万象转换较长的拼音片段上。原先“P95 低于 5 ms、冷启动低于 200 ms”的目标，原版万象自己也达不到，改用相对原版的增量衡量。延迟一行测的是减少查询后的版本，在 `fresh` 的 2212 句上与 `988e76a` 相比只有 2 句首选不同，且两版都不对，上面的准确率不变。旧解码器一行与另两行的当前数据不是同一批运行，原版万象两批的结果相近。

### 记住选择（离线模拟）

用调参数据随机排序，用户每次选中正确的混合句。同一英文词再次出现时，文档句首选从 43.8% 升到 61.6%，口语从 61.2% 升到 64.5%。代价是打错一键时的误抢从 6.5% 升到 10.7%，简拼从 0.7% 升到 2.4%。这是模拟，不是真实使用记录。

### 安装与撤销

在一份真实日常方案的临时副本上（启用模糊音、已有导入词包和另一个 Lua 翻译器，不含学习记录），420 条句子中正常中文首选没有变化。卸载后配置逐字节复原，全部候选与安装前一致。

### 错误分布

调参数据按原因拆分：切分边界错误占 3% 到 6%，中文同音错误占 9% 到 30%，正确结果存在但没排第一占 9% 到 23%。典型失败：

- `xiancomitzaipush` 得到“现场 omit 在 push”。
- `zhegefuncitonyoubug` 得到“这个 function you bug”。
- `zhongwenandenglishhunshu` 得到“中文 and english 混熟”。
- 没有个人词条时，`wozaiyongherdr` 得到“我在用 her Dr”。

### 复现

```powershell
python -B eval/fetch_public.py
python -B eval/build_sets.py
python -B eval/run.py --variant base --split fresh --out .work/results/base.jsonl
python -B eval/run.py --variant b1 --split fresh --out .work/results/b1.jsonl
python -B eval/report.py .work/results/base.jsonl .work/results/b1.jsonl
python -B eval/check_commit.py
python -B eval/check_install.py .work/env/stock
```

`run.py` 只读取来源目录，每次在独占的临时副本里运行，并记录提交、文件哈希和参数。第一轮的结果文件有重复编号，`report.py` 按出现顺序配对。

## 附：旧解码器的可行性验证

2026-12-15，在 Windows x64 上调用小狼毫 0.17.4 自带的 `rime.dll`，加载万象 18.4.0 配置副本。测试用例逐字输入，混输句在末尾按一次空格。对照组保留原方案的独立英文纠错 Lua 模块，未复制个人学习记录。这里的结果来自输入引擎，没有验证桌面应用或真实键盘。

| 例句 | 不加个人词条 | 只加词条，不提供例句 |
|---|---|---|
| `zhongwenandenglishhunshu` | 中文 and English 混输 | 中文 and English 混输 |
| `wozaiyongherdr` | 我在用户而当然 | 我在用 herdr |
| `bangwodakaiherdr` | 帮我打开 herd 人 | 帮我打开 herdr |
| `dakaiyunlingapi` | 打开云岭 API | 打开云翎 API |
| `chakanmuqiaolog` | 查看木桥 log | 查看沐桥 log |

- 23 个手选技术混输句，忽略空格和英文大小写，原方案命中 0 句，启用混输后命中 20 句，导入术语后命中 21 句。`herdr` 是已知失败用例，不能把改善当成独立准确率估计。`wozhengzaiyongdocker` 仍出现“我正再用 Docker”，`xianruntestzaitijiao` 仍出现“鲜润 test 在提交”。
- 四类合成输入共生成七个词条，包含 `herdr`、`Qivora`、`Lunoza`、云翎、星烙、沐桥和青澜。观察到 20 句提交结果改变，其中含上表的 `herdr` 用例。重复使用同一词的句子不能算作独立术语。仅交换两对同音词的权重，命令行解码器的五句结果随之改变。英文名的处理和中文词偏好彼此独立。
- 57 组中文对照中 56 组首选相同，`qingchongqi` 从“请从其”变为“请重启”。连续测试会影响会话记忆，不能据此归因。44 个英文错拼与原方案首选一致（忽略两端空格），没有验证混合句内英文纠错。重复使用已经学过旧首选的测试目录时，原句仍可能优先显示“中文案等理顺数”。
- 按键处理每组 1838 次，在一次顺序测量中，原方案、混输、混输加词条的中位数分别约 4.1、4.9、5.1 毫秒，P95 分别约 10.9、13.7、14.0 毫秒。不含应用绘制。样本量和机器状态不足以推出通用性能保证。
- 独立进程加载后私有内存约从 47 MiB 增至 602 MiB。同进程增加四个会话未观察到同等增量。销毁会话并调用 RimeFinalize 后，插件测试进程回落至约 17.5 MiB。当前基础词库在加载时展开成内存对象，需评估紧凑存储后再考虑默认启用。
- 缺 DLL、增量行格式错误或关掉翻译器时，测试可回到万象。使用 `tools/check.py` 复查基础解码、权重交换和撤销，用 `tools/check_weasel.py` 复查真实 DLL 的选词、上屏和回车。两项脚本是小规模回归检查，未包含全部手选句。
