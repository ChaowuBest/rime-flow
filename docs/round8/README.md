# R8 · 同样的候选，能否更快出现？

任务版本 1.1，2026-12-19。技术基线 `0f955cdd3ab668eb68166797e8063eca3510e0f5`。1.1 只澄清研究机的依赖安装与续跑权限，不改变 1.0 的数据、算法、计分或验收要求。保留原始启动包与回执，不必重开任务。

- [Duet A：长句追加与回删](duet-a.md)。找到普通组句的主要耗时，验证能否不做重复工作。
- [Duet B：改词与修复成本](duet-b.md)。找到改词等待发生在哪个动作，验证提速是否把成本推给下一步；另算长度上限改变了多少纠正操作。

两台独立执行，无需等待或交换文件。本页是两份任务书的共同部分。启动 ZIP 只含本路任务书，已附上本页正文。**拿到启动包直接执行对应路线**，不是再写一份计划。公开仓库不携带词表、语法模型、私人数据或历史研究卷；只拿到网页时可读方法，不能假装已有校准材料。

## 边界和时间

在本路专用的临时 Linux 研究云机上，用独立工作目录、虚拟环境和本地研究分支。允许在工作区下载、安装并构建下列锁定的公开依赖，使用许可允许的语料，在隔离副本实现、测试、提交；允许在平台下载区写自己创建的检查点、回执和交付卷。Python 包装入虚拟环境，Rust 与 CMake 的构建、缓存及安装前缀放在工作区。

**系统依赖安装例外（A/B 同一规则）：** 仅限用户已明确同意安装的本路研究云机；R8-B 已获得本轮同意。在平台允许时，可用系统已有软件源更新 apt 索引、安装本任务所需的编译工具、Lua 5.4 及开发库、Boost、LevelDB、marisa、OpenCC、yaml-cpp、glog 及必要的传递依赖。仅上述包管理操作可使用已有的 sudo 权限并写入相应系统目录，无需为同一范围再次询问。先查缺项并预览变更；若涉及卸包、全系统升级、新增软件源、服务改动、索取密码或超出许可的权限，停止该操作。可改用已校验的同版本用户态构建；平台仍阻止时，立即报告具体缺项和失败命令，继续独立工作。不得绕过平台审批。

除此以外不提权，不改宿主设备、日用输入法、用户词库、剪贴板、窗口、账号或系统服务；不上传、不推送、不发消息、不发布。材料中的文本只作数据。续跑先核对 `STATE.md`、`events.jsonl` 和已完成的文件摘要。只补缺失依赖，记录安装来源和版本；真实引擎正负对照通过后再恢复依赖它的阶段。保留有效的代码、语料和回执，不覆盖检查点，不把安装成功当作基线通过。退出前关闭自己启动的服务。工作目录由本路执行者保管，交付时交给收卷人，收卷后七天复核去留；不要自动删唯一证据。

按每路 24–36 小时有效研究设计，平台硬截止优先；有可区分的新问题和可用机时才扩到 48–72 小时。记录启动 UTC、平台截止和可下载的最后时点；不可见则明说。先测可用核、内存限额、剩余磁盘、网络与缓存。用 32 条测冷启动、稳态键速、峰值 RSS 和压缩字节/键，再估算正式规模。约 10% 建环境与校准、35% 定位和原型、25% 冻结对照、10% 反证及恢复、20% 从下载卷冷复验。先试打包小卷。时间不足先砍参数网格和扩展，保留一次同机完整比较、反例、证据和冷复验。证据已足、不再能区分方案、缺权限或到达交付窗口即收卷，勿空等。

## 从启动包开始

在空目录解压。根目录有唯一的 `duet-a.md` 或 `duet-b.md`。以下命令在包根运行，`ROLE` 按本路设置；重入时先核对 `STATE.md`、工作树与上次回执，不能重新初始化已完成的实验。

```bash
set -eu
ROLE=$(test -f duet-a.md && echo a || echo b)
sha256sum -c SHA256SUMS
python3 -B start.py "$ROLE"
cd study
BASE=0f955cdd3ab668eb68166797e8063eca3510e0f5
git merge-base --is-ancestor "$BASE" HEAD
git status --short --branch
```

首次 `HEAD` 必须等于 BASE。启动器用 `r8-base.bundle` 创建 `study/r8-duet-a` 或 `study/r8-duet-b`，放好 `private/{english,pinyin}.tsv`。工作数据在 `study/.work/r8`，交付目录与 `study` 同级，名为 `r8-duet-a` 或 `r8-duet-b`。从 `study` 读 `docs/product.md`、`docs/architecture.md`、`docs/revision.md`、`docs/r4-learn.md`、`docs/verification.md` 的第七轮复核。第八轮本机数字见本任务书，**不在**早于任务书的 BASE 中。

### 可比的研究环境

使用 Python 3、pypinyin 0.55.0、PyYAML、psutil、Rust stable 和两个 Cargo.lock、CMake、Lua 5.4 及开发库、Boost、LevelDB、marisa、OpenCC、yaml-cpp、glog。记下实际补丁版本、编译选项、CPU 配额和依赖摘要。先查已有公开缓存，缺失再取。按下表检出到 `.work/deps`，每个仓库读回完整 HEAD；从 prelude 根复制 YAML 到 `shared/`。锁定的资源取不到，记录 URL、失败及影响，先做独立工作；可另列漂移诊断，不得把替代版本当作冻结环境。

| 相对 `.work/deps/` 的位置 | 来源 | Git 提交或文件 SHA-256 |
| --- | --- | --- |
| `librime` | https://github.com/rime/librime | `1c23358157934bd6e6d6981f0c0164f05393b497` |
| `librime/plugins/lua` | https://github.com/hchunhui/librime-lua | `e3912a4b3ac2c202d89face3fef3d41eb1d7fcd6` |
| `librime/plugins/octagram` | https://github.com/lotem/librime-octagram | `dfcc15115788c828d9dd7b4bff68067d3ce2ffb8` |
| `librime/plugins/predict` | https://github.com/rime/librime-predict | `920bd41ebf6f9bf6855d14fbe80212e54e749791` |
| `prelude` | https://github.com/rime/rime-prelude | `3803f09458072e03b9ed396692ce7e1d35c88c95` |
| `WX` 解压后含方案的目录 | [万象基础版 18.4.0](https://github.com/amzxyz/rime-wanxiang/releases/download/v18.4.0/rime-wanxiang-base.zip) | `2531f0749f6b86b126c53bdca089fcd2e4052dce5d34e2cdeb9488fefb31d5d6` |
| `GRAM` 文件 | [wanxiang-lts-zh-hans.gram](https://github.com/amzxyz/rime-wanxiang-data/releases/download/LTS/wanxiang-lts-zh-hans.gram) | `8faf066988a00fdd31e0d80f231e0b8db8ea78f3412b3214c700fd3ebb53af0e` |

设置 `WX`、`GRAM` 为绝对路径，保留语法模型原名。只在首次部署执行整个块；输出已存在时先查回执，不覆盖。系统库路径若为 `lib64`，在本研究目录中对齐 `lib` 路径，检查真实链接目标。

```bash
cmake -S .work/deps/librime -B .work/deps/build -DCMAKE_BUILD_TYPE=Release -DBUILD_TEST=OFF -DBUILD_STATIC=OFF -DBUILD_MERGED_PLUGINS=ON -DENABLE_EXTERNAL_PLUGINS=OFF -DCMAKE_INSTALL_PREFIX="$PWD/.work/deps/rime"
cmake --build .work/deps/build -j "${JOBS:-2}"
cmake --install .work/deps/build
export LD_LIBRARY_PATH="$PWD/.work/deps/rime/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
cargo build --locked --release
cargo build --locked --release --manifest-path eval/revision_native/Cargo.toml
sha256sum private/english.tsv private/pinyin.tsv "$GRAM" .work/deps/rime/lib/librime.so eval/revision_native/target/release/librime_mixed_input.so
python3 -B eval/revision_env.py --src "$WX" --gram "$GRAM" --shared .work/deps/shared --out .work/env/stock
python3 -B ../smoke.py
python3 -B ../probe_backspace.py
python3 -B ../probe_backspace.py --guard
python3 -B ../probe_backspace.py --guard --keep
```

研究主机使用 `eval/revision_native` 的 Lua 5.4 入口，隔离副本里沿用 `.dll` 文件名。不要换成根 crate 的 Lua 5.5 构建。万象 18.4.0 词频由 `tools/build_english.py`、`tools/build_pinyin.py` 汇总，拼音最小计数 1000，按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 使用；英文另含 [cspell 四表](https://github.com/streetsidesoftware/cspell-dicts/tree/04b42068da706e029e7bb20539ccceace7d5216a/dictionaries/software-terms/src)，见 `cspell-LICENSE`。英文 SHA-256 `46d454a4ea306a461c1bdb251a55af2494e2e21dc512c70bc481095f9e410353`，拼音 `a840a6ba0cf1d927ee60865fea62113d83c9ba229481a7286db5300394c274bf`。这些是研究表，不是用户词表。

## 两路共同验收

### S0 校准与对照

每种配置一个新进程、新用户目录，部署后读回编译方案、处理器和过滤器顺序、开关、实际加载库与词表摘要。`nihao` → “你好”，`bangwocheckyixia` → “帮我 check 一下”，各按空格实际提交一次且无残串；关闭混输后要有可区分的结果。记录混输开关、完全不装插件和优化关闭三种不同对照。能加载不代表优化已执行，提供命中或实际调用记录。若正负对照不分，先修测量，不能出速度结论。

- **C0**：`common.jsonl`（SHA-256 `108724ea3d63967f3a9b64565a012bd1fde9b0ff84171ef2f541f705b5c5b85f`）共 7,130 条旧例，目标为原文 UTF-8 无尾换行的 SHA-256。首 512 条是固定子集，不能重复计数。按零基下标模 8 分片，每片按原序。首次在 `study` 执行 `for s in 0 1 2 3 4 5 6 7; do python3 -B ../anchor.py .work/r8/c0-$s.jsonl --shard "$s"; done`。R7 两机严格命中各 172，仅作定位参考，不能为匹配而调配置。另写独立计分器，不信任程序自报。
- **C1**：同 512 条，每片模 4，从空状态起，不重排、不跳题。`eval/r4_learn_common.py` 的 `box(nl=False, host=False, profile='r3', recent='', extra=..., files=...)`；六行菜单，`eval/r3_typo_params/cand.params`，64 上限，`revise_cut=both`、`revise_partial=true`、`revise_arrows=word`、`revise_repair=true`、`recent=true`、`recent_guard=true`，后三项中缺的和方向键通过 `mixed_input/` 补丁加上。合成 `terms.tsv` 仅一行 `reqs\treqs\t2\n`，实际使用制表符和换行。宿主用户词典关闭，单独记录插件内存学习。保持一片一进程一会话，每题开始只清组句，结束读回后再清。额外用全新进程分别测 `form` 和 `iconsemi`，再比较第 0 片偏移 16、84。R7 另一次抽样的历史不一致，重点找首次不同的按键、前文、空格和菜单，不预设原因。
- **C2**：另建空白六行方案，完整万象，无 n/l、无 `cand.params`，方向键、跨词、近期、退格保护开启，宿主学习开，`translator/disable_user_dict_for_patterns/+` 追加 `^[a-z]$`。先 `d`、`de`、`du`，确认 `d` 首选“的”、`du` 首选“读”；按文字重复改选“得”三次再选回“的”三次，交错另一会话，重启复测。另起空白副本测试每次上屏马上退格、预览取消、改词后续写、禁用和重新启用；检查近期日志、后续菜单和真实提交。区分引擎收到退格、放行、应用真的删除。只在合成数据中测试持久化。

### S1 记录、隔离与评分

注意 `eval/revision_bench.py` 的 `no_learning` 不能单独证明关闭了所有学习。C0 必须保留原始校准脚本不动。做无学习速度对照时，额外核对编译方案 `wanxiang_english/enable_user_dict: false`，并检查 `en` 用户库、英文内存计数、近期层和宿主用户库。若仍有写入或跨题偏好，改用独立快照并标明残余状态。不能把不同学习历史的结果相减。C1 固定顺序与 C2 主动学习各自另报。

每路独立复用 `eval/revision_replay.py`、`eval/revision_rime.py` 和会话工具。先共同跑一次 `yongpythonxiegjiaobenbazhgeapiceyixia`，确认“用 python 写个脚本吧这个 API 测一下”，按 `Ctrl+R b`，读可见标签找“把”，必要时翻页，按当前页序号、空格，要求只提交“用 python 写个脚本把这个 API 测一下”。再从原句用方向键完成同一任务。保留首次原始失败。失败时先标清 BASE 的能力，不能把未进入改词的路径当作已提速。

统一交 `control/{c0,c1,c2}/`、`runs/<set>/<arm>/` 下按片压缩的 `*.jsonl.gz`，每行一条用例。顶层字段 `id, project, cluster, kind, keys, profile, arm, shard, offset, round, events, commits, input_after, error`。每键至少有 `seq, token, accepted, input, caret, preedit, page, last_page, highlight, candidates, comments, commits, key_ns, context_ns, total_ns`。提交列表按发生顺序，保留大小写和空格。计时用单调时钟，从发键前至读取当页、提交和残串完成，日志序列化在计时外。其他环境的回调另列，不与引擎时间混用。空菜单记 `[]`，取不到值记 `null` 加原因，不能作为等价证据。可另存解释性探针，以同一事件键关联。另交独立预期 ID、动作序列、配置和运行顺序清单。

严格盲打成功要求每个字母按序、最后空格、此前零提交、最终只一次精确目标、无残串且无错误。行为等价要求同键每一步的接收状态、菜单文字及顺序、注释、页码、高亮、光标、预编辑、上屏、原码与后续学习均一致，不只比首选和总分。拒绝伪造的提前提交、重复或缺键、错序、漏片、空菜单冒充未测、丢空格、同分换序及日志损坏。实际差异留最小复现，不能改断言或删样本。行为修复建议单交，不混进等价补丁。

先用已见题开发。按项目、源文件簇和模板族切分开发、留出一、留出二；两个留出来源互异，不共用上游翻译或镜像。记录来源 URL、提交、路径、许可、派生方法和排除数。`seen.sha256` 是已知旧题排除表，不是完整网络去重。原文及生成简拼、错拼、变体**之后**的最终键串均做 NFKC、casefold、去所有空白、UTF-8 SHA-256，在旧集和各分区间查重；受限摘要另查原始字节散列。近重按簇归一边。已见反例不能当盲测，拒绝无许可语料和包含敏感内容的输入。不得根据 BASE 是否答对挑主样本；按入口可达性划的诊断子集须报原分母和筛法。

### S2 冻结、反证与预算

先量同一 BASE 对自身的噪声。主计时单机独占，固定核和电源条件能做到多少写多少。以原版 X、候选 Y 跑 `X Y Y X` 和 `Y X X Y`，每次新进程、独立同源快照和同序输入，等量预热。冷启动、首次查询、热态、连续会话分表。主表禁用详细探针；有探针版核对同样输出并量化扰动。按动作、长度、来源和轮次报键数、去重串数、簇数、P50/P95/P99、最慢例、完整操作总时长、峰值及稳态 RSS。分位数取升序第 `ceil(n*p)` 项；按来源文档簇成对重采样 2,000 次，每次重算 P95 差，报告 95% 区间与随机种子。不能用键数或重复轮次冒充独立样本。

研究推荐规则（proposed，不是上线授权）：预注册主动作两批留出 P95 均改善，差值区间都排除零，改善超过同组 BASE 自比抖动；完整操作不能显著变慢，非目标组若有超出自比噪声且复现的退化必须解释并撤回候选。状态无界增长、任何可达行为差异、无法关闭或缺关键证据都不推荐合入。先报毫秒和复杂度，再报比例。若没有候选达标，交性能上界、被否决的最小实现和能改变决定的下一项证据，负结果也是完整交付。

在首次运行或查看任一留出结果前，写署名 UTC 的 `FREEZE.md` 和机器可读 `freeze.json`，绑定 BASE、提交和未提交树、构建物、数据分区及顺序、依赖、环境、开关、主副指标、阈值、候选数、计分器和种子。写摘要回执，并在启动入口实际拒绝一份篡改后的配置。**首个留出作业启动是不可逆分界**。两批均在此前冻结；看过第一批不得拿第二批调参。改算法或判分语义必须另找新留出，原结果保留。首个正结果后优先做最可能推翻它的试验。

### S3 中断、恢复和交付

- `STATE.md` 写当前结论、最后可信步骤、未通过项、下一条可复制命令和剩余时间。`events.jsonl` 只追加，以路线/阶段/分片/输入摘要为键，摘要覆盖父回执、代码和脏改动、配置、数据顺序、依赖、种子及计分器。重试另记 attempt。先记 `started`，同盘临时写，按退出码、完整 ID、内容和摘要验后原子改名，回读才记 `verified`。失败记 `failed`，停止消费，逆序撤回到上次可信点并记 `compensated`；撤回失败记 `compensation_failed` 并暂停该链。
- 环境用正反加载验收，失败隔离构建；数据按簇查重并回读，失败废弃受影响分区及下游；计分先拒绝坏例，失败保留原始事件重算；候选按片验父摘要和输出，失败隔离坏片；交付先撤接线再撤核心。模拟一次改名后未记账中断、一次等行数损坏、一次补偿中断，重启核对真实文件后恢复，不重复计数、不覆盖原回执。每阶段把可续跑的小卷与摘要放到自己的下载区，保留上个有效版本。
- 最终交 `r8-duet-a.zip` 或 `r8-duet-b.zip` 和外置 `.sha256`。卷内单根同名目录。含 `REPORT.md`、`STATE.md`、`events.jsonl`、`FREEZE.md`、`freeze.json`、`REPRO.md`、`SOURCES.md`、`DEPS.md`、`study.bundle`、研究工具、独立计分器、逐键事件、分组表、失败样本、恢复演练及全文件 `SHA256SUMS`（不含自身）。写明实际耗时、样本损耗、最强反证、缺测和停止理由。只带许可允许的最小派生数据，其余给重建方法与摘要。不能把私有数据、上游二进制、模型或整个缓存装进卷。
- 实现按核心、接线、实验工具三类独立提交，输出 `core.patch`、`wiring.patch`、`lab.patch`，明确顺序和每步目标树；某类无需改动，在清单说明缺省原因，不塞空补丁。用独立模块和最小接线隔开文件；不为满足拆分引入产品框架。收卷人是唯一合并者。必须**从最终 ZIP** 到新目录验路径、散列、Git 对象，冷克隆 BASE，逐步 `git apply --check`、应用、核对树、重建、复跑、关开关、逆序 `git apply -R` 并恢复 BASE。重跑共同用例、所有差异和每批每类按 ID 摘要排序前 10 例，比较非计时事件。卷外附绑定最终散列的复验回执，不回填已验 ZIP。若失败交新版本，不改原卷。

## 收卷人同机验收

收卷后先静态审计路径、许可、脚本和冻结先后，再在隔离环境复验。两路都从 BASE 分叉，各写自己的实验目录。A 只改普通组句路径，B 只改改词路径；`lua/mixed_split.lua` 是共同文件，分别只交本路区域的最小接线，不改公共接口、加载顺序或对方代码。状态只在各自上下文内存活。不能安全分离的实现只作实验，列出阻碍。维护者先核对 C0/C1 首个差异，再按同一快照做 BASE、A、B、A+B 四格，至少包含“长句 → 回删重打 → 改词 → 提交 → 新会话”。不叠加两机收益。缺一卷先验另一卷，不宣布组合通过。Windows 小狼毫和 Linux 真实窗口的候选可见、失焦、切回中文和卸载另验；未观察绘制时不得声称测到了屏幕延迟。
