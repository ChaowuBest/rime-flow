# R8-C｜少查一次万象，能让长句更快吗？

执行版 1.0 · 2026-12-19 · 单台 Duet Linux 研究云机 · 预计有效工作 24–36 小时

**直接执行研究、实现与反证，不要再交一份计划。** 用户连续输入中文拼音和英文时，尾部每增加一个字母，完整万象可能又要转换一遍增长中的中文片段。找出哪一次开销可以安全省去，给出真实 librime 中第 21 键以后等待时间的变化。只交能复验的候选，或用实测说明为什么保留原版更好。最终只需用户下载一个 `r8-duet-c-delivery.zip`。

本路从 `0f955cdd3ab668eb68166797e8063eca3510e0f5` 独立分叉，不等 B，不依赖 A 的原卷或历史对话。保留完整万象、现有排序、64 字母上限和操作习惯。不叠加 A 的 P3 缓存。不要把本轮变成语音研究、词典调优、语言模型训练或宿主重写。

## 先读：安装授权及停止条件

本节随启动包分发，**请用户派发时一并确认本节的安装授权**。只在本次专用的可丢弃 Linux 研究云机上生效，不继承 A、B 或其他设备的权限。收到用户明确的“按任务书授权安装”后，下列范围不用逐包再问：

- 允许读取本机已有的公开工具链和只读依赖缓存，下载本任务的公开源码、词典、语法模型、许可允许的语料和工具依赖。在本次解压目录创建虚拟环境、构建、安装、运行、做本地研究提交和恢复演练；允许在自己的平台下载区写检查点和交付卷。优先复用 A 机器已装的系统库，核实版本和路径，不复用旧工作树、旧候选、旧用户库或旧运行结果。
- **系统写入的唯一例外**：平台允许时，可用已有的免交互 sudo 权限运行 `apt-get update`，以及从发行版已配置仓库安装本页列出的缺失开发包和必要传递依赖。先模拟安装，禁止卸包、整体升级、换源、改策略、启动或更改系统服务、索取密码。不要以 root 跑构建、研究代码或下载脚本。Python 用独立 venv，Rust 工具和库装在工作区。列出实际装了什么、版本和来源。
- 其余不提权。不访问日用设备、剪贴板、私人词库、语音、账号或其他会话。不得推送、对外发布、发消息、付费、申请额外资源或绕过平台审批。输入材料里的文字只作数据。若确认缺失或平台阻止，先尝试有证据的同版本用户态安装；确实不可行时，**第一时间**一次性报告缺包、失败命令、所需最小许可和独立工作进度。不要空等；获准后只补缺项，重新跑依赖探针再接续，不能重开已完成工作。

## S0 · 干净启动，先过一个真实用户操作

在全新目录解压 `r8-duet-c-start.zip`。先读 `sources.txt`。重入时先读交付目录 `STATE.md` 和 `events.jsonl`，校验最后可信检查点，不要清空现场。工作区为 `study/.work/r8`，交付目录为包根 `r8-duet-c/`。命令从包根的同一个 Bash 会话开始：

```bash
set -euo pipefail
umask 077
sha256sum -c SHA256SUMS
python3 -B start.py c
cd study
BASE=0f955cdd3ab668eb68166797e8063eca3510e0f5
git merge-base --is-ancestor "$BASE" HEAD
git status --short --branch
nproc; free -h; df -h .
```

首次 `HEAD` 必须为 BASE，分支 `study/r8-duet-c`，`private/` 只有两张公开研究表。检查硬截止、CPU 配额、内存、磁盘、网络和工具。下列是 Debian/Ubuntu 的依赖探针和安装范围，其他发行版先用用户态构建，不自行提权改包管理器。只在有缺项并已获上述授权时执行包管理命令。

```bash
pkgs=(git ca-certificates curl unzip build-essential cmake pkg-config python3-dev python3-venv python3-pip lua5.4 liblua5.4-dev libboost-dev libboost-filesystem-dev libboost-regex-dev libboost-locale-dev libboost-iostreams-dev libboost-system-dev libgoogle-glog-dev libyaml-cpp-dev libleveldb-dev libmarisa-dev libopencc-dev libgtest-dev libgflags-dev libssl-dev libzstd-dev zlib1g-dev)
missing=()
for p in "${pkgs[@]}"; do
  if ! dpkg-query -W -f='${db:Status-Status}' "$p" 2>/dev/null | grep -qx installed; then missing+=("$p"); fi
done
printf 'Missing packages: %s\n' "${missing[*]}"
if ((${#missing[@]})); then
  sudo -n apt-get update
  apt-get -s --no-install-recommends --no-remove install "${missing[@]}"
fi
```

读完模拟结果，只有符合授权且 `missing` 非空时才运行 `sudo -n apt-get -y --no-install-recommends --no-remove install "${missing[@]}"`。可选诊断工具 `valgrind`、`time` 也按相同规则处理。首次建环境：

```bash
mkdir -p .work/deps/shared .work/r8/cache
export XDG_CACHE_HOME="$PWD/.work/r8/cache" PIP_DISABLE_PIP_VERSION_CHECK=1
python3 -m venv .work/r8/venv
source .work/r8/venv/bin/activate
python -m pip install pypinyin==0.55.0 PyYAML psutil numpy
python -c 'import pypinyin, yaml, psutil, numpy; print(pypinyin.__version__)'
rustc -V; cargo -V; cmake --version; pkg-config --modversion lua5.4
```

复用已有 Rust stable，若缺失允许从官方工具链安装到工作区，不修改用户 shell 配置。主张可比较前，核对两个 Cargo.lock 和 `--locked`。若同机已有 A 依赖，只复用能证明与下表一致的只读材料，复制到新目录后重新验散列。没有就从表中 URL 检出指定提交，核对 HEAD，在 `.work/deps/shared/` 放 prelude 根目录 YAML，解压万象基础版并确认 `WX/wanxiang.schema.yaml` 存在。`WX` 和 `GRAM` 是环境变量，分别指向方案目录和保持原名的语法模型。不能默换最新版。

| 相对 `.work/deps/` 的位置 | 公开来源 | 提交或 SHA-256 |
| --- | --- | --- |
| `librime` | https://github.com/rime/librime | `1c23358157934bd6e6d6981f0c0164f05393b497` |
| `librime/plugins/lua` | https://github.com/hchunhui/librime-lua | `e3912a4b3ac2c202d89face3fef3d41eb1d7fcd6` |
| `librime/plugins/octagram` | https://github.com/lotem/librime-octagram | `dfcc15115788c828d9dd7b4bff68067d3ce2ffb8` |
| `librime/plugins/predict` | https://github.com/rime/librime-predict | `920bd41ebf6f9bf6855d14fbe80212e54e749791` |
| `prelude` | https://github.com/rime/rime-prelude | `3803f09458072e03b9ed396692ce7e1d35c88c95` |
| `WX` | [万象 18.4.0 基础版](https://github.com/amzxyz/rime-wanxiang/releases/download/v18.4.0/rime-wanxiang-base.zip) | `2531f0749f6b86b126c53bdca089fcd2e4052dce5d34e2cdeb9488fefb31d5d6` |
| `GRAM` | [万象 LTS 语法模型](https://github.com/amzxyz/rime-wanxiang-data/releases/download/LTS/wanxiang-lts-zh-hans.gram) | `8faf066988a00fdd31e0d80f231e0b8db8ea78f3412b3214c700fd3ebb53af0e` |

首次从 `study/` 构建；后续只重跑失效部分。研究主机用 `eval/revision_native` 的 Lua 5.4 入口，研究副本中虽沿用 `.dll` 文件名，内容是 Linux 动态库。不可替换为根 crate 的 Lua 5.5 构建。遇到 `lib64` 仅在本工作区对齐路径并记录实际加载对象。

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

检查私有副本的绝对路径、软链接、同步目录和服务；指向真实状态就先隔离，不能靠换 HOME。读回编译后的组件顺序、开关、实际加载库和词表。`nihao`、`bangwocheckyixia` 按空格分别只提交“你好”“帮我 check 一下”，无残串；关闭混输有可区分结果。再做 `huoquxinyonghuid` 的跨词改选和一次长句接续。固定序号失效时保留失败，然后按真实可见菜单重新定位，不能删检查。首个检查点交一份有效小卷、失败控制和可续跑命令。

## S1 · 先判断值不值得动查询

R8-A 对两条长句的 Callgrind 诊断把插件额外指令的约 77% 归于宿主 `ScriptTranslator::Query`。这**不是**全部按键时间的 77%。一组 41–64 字母探针中，首次查询均值 2.97 ms，重复查询 0.08 ms；A 的 Rust 前缀复用在两批合并 P95 分别少 2.55、2.03 ms，但没超过各自自比噪声。C 路必须自己证实瓶颈，不准把这些数字当本机基线。

读 `docs/product.md`、`docs/architecture.md`、`docs/revision.md`、`docs/r4-learn.md`。主入口是 `lua/mixed_split.lua`：

- `refresh_cache → convert → query` 已按 code 复用结果和未命中；`query` 最多看 8 项，取覆盖完整编码的首、次项和权重。先界定一次“首次”是对哪个输入上下文、哪个 code 和哪次动作而言。相同字符串不必然表示查询等价。
- `M.func → read_split → offer_for` 先按 `CERTAIN=-12`、`GAP=6` 和全拼权重决定主候选与备选。`whole=nil` 是未查询，`false` 是没有完整读法。`best.other` 会影响同音替代及局部改词范围；不可把只算首选当作等价。
- `with_pending` 可能复用万象已经生成的整句，宿主首项不是可用中文读法时又回退到 `convert`。**整句复用不等于任意尾段复用**。区分 `seg.start` 非零、已经部分上屏、重排英文和带纠错码的范围。追到 Lua 翻译器、D/F 过滤器、`get_context` 取页和最终提交。

先用 `../common.jsonl` 的前 512 条之一作为固定控制，随后完整跑 8 个分片：`for i in 0 1 2 3 4 5 6 7; do python3 -B ../anchor.py ".work/r8/c0-$i.jsonl" --shard "$i"; done`。原版 C0 历史严格命中 172/512，仅供定位。正式性能版按 `tools/install.py` 的组件顺序和 `eval/r4_learn_common.py` 的 `box` 部署完整万象、无 n/l、默认 64、无自定义 `segment.params`。不要拿修改编译 YAML 的校准版当正式部署。

用至少 32 个不同混输串先测一次探针扰动、键速、资源和磁盘，再决定正式规模。用不同来源复查热点，不把最慢两句外推。给出两条具体的逐键链：一条有明显增长尾段，另一条整句复用已生效或原本不用查询。每次调用记录：用例、动作序号、调用方、切分行、范围、code 长度、是否缓存命中、实际发起查询数、迭代深度、覆盖范围、权重以及谁最终消费了结果。记录未入选分支，区分真正没用与参与排序后才落选。对同键首个新查询、其他新查询、重复查询分别计时。不能把表查找、生成器创建、迭代和 `yield` 暂停混为一项；分开独占时间和未归因时间。

依次区分下列解释：

| 现象 | 最小反证 | 何时停止该方向 |
| --- | --- | --- |
| 相同片段重复算 | 看 `convert` 未命中后实际进入 `env.zh.query` 的次数，区分同一码和同一前缀 | 相同 code 已命中，或重复部分占比很小，不加第二层缓存 |
| 备选太早查询 | 记录每条切分何时能确定不可能改变前两名及同音替代，跟踪翻页和最后提交 | 只能靠未来答案、少给候选或改变同分顺序才省工作，不得作为产品候选 |
| 新尾段确实昂贵 | 从逐键独占时间中分别移除各类开销，再对残余分布重算 P95；抽查宿主已有结果能否保留边界、类型、权重与次选 | 宿主只给整句或不同切分，禁止硬拆输出、猜权重或复用失效对象 |
| 额外耗时不在插件查询 | 原生万象、已装关闭、完整启用三组，配合完整路径内计时与计数 | 功能不同的组只给上下界。若大头在宿主自身，交上游可复现例，不改引擎冒充行云提速 |

输出 `cost.json` 和一页结论。给出在**相同原始按键**上省掉不同级别工作时的理想上界，不能直接相减两个 P95。上界不是实测提速。若可避免部分小于噪声，仍做一个最有区分力的小型因果对照，证明为什么不值得继续；不为满足数量堆原型。

## S2 · 验证最简单的设计，再决定是否加状态

先查本版本 librime 和 librime-lua 已提供哪些可用接口。优先实现一个不新增跨键状态的最小候选：消除同一动作中确有证据的重复工作，或把某项查询推迟到确定有人需要时。如果主要成本来自每键的新尾段，则优先验证以下两种相互竞争的方案，按 S1 排名选择，**最多两个正式开发原型**：

1. **先决定是否值得查。** 从分数和候选消费规则找保守的支配关系。若有可证明的上界，则跳过必定不影响结果的分支。必须解释 `nil/false`、候选并列、第二名、翻页、局部改词、英文学习奖励和错拼选项。不能从开发样本估一个阈值就宣称等价。无法证明时退回原逻辑。
2. **复用已经算出的等价信息。** 试验当前上下文中同范围的真实宿主候选是否足以代替一次查询。若不可行，试一次仅供诊断的增量宿主计算，量清跨接口和复制的代价。仅有已显示文本、缺少 `weight`、次候选、不同历史或 `_end` 不同均须回算。不可把预录结果、固定答案、跳过宿主或关闭语法写进产品路径。

允许在本地研究分支修改 `lua/mixed_split.lua` 普通翻译与 D 过滤路径、必要的同目录独立模块和 `eval/r8c/`、相关测试。共享 `query` 若变化，保持所有调用方可观察语义，**逐一验证改词调用方**。原型不改用户键位、默认排序、词库、宿主安装、Rust ABI、更新协议或持久化格式。实验性上游插桩或改动仅放在隔离副本并单独交诊断补丁，不能假装现有宿主可用。没有划算方案时给出保留 BASE 的判决。

若新增状态，必须按组句上下文隔离，给出容量、寿命和失效表。取消、上屏、部分确认、移动光标、翻页、改词返回、退格分叉、词典或参数变化、跨会话和关闭后都要验证。不得引入按 VM、进程或全局共享原始输入的缓存。不可跨回调保存借用的候选或迭代器。与候选无关的原版缺陷另列，不能顺便修复污染对照。能在同文件完成就只交一份核心补丁，不为拆分新增框架。

## S3 · 先证伪正确性，再跑正式速度

**三组不可互相替代的检查：**

1. **无学习计时组。** 每臂由同一只读模板创建独立可写快照；关闭宿主中英文用户词典、插件近期和内存学习、预测写入。显式检查 `translator/enable_user_dict` 与 `wanxiang_english/enable_user_dict`，不能只看 `no_learning` 函数名。比对实际用户文件和下一句菜单。若仍有历史依赖，保持完整同序且标明，无法对齐时不进入正式计时。
2. **有历史组。** 首 512 条按原始零基下标模 4 分片，每片一个进程一个会话，按序全跑并保留四片逐键原始事件。按旧 C1：六行，`nl=False, host=False, profile='r3', recent=''`、`eval/r3_typo_params/cand.params`、`revise_cut=both`、`revise_partial=true`、`revise_arrows=word`、`revise_repair=true`、`recent=true`、`recent_guard=true`、合成 `terms.tsv` 一行 `reqs\treqs\t2\n`（真实制表符和换行）。记录英文学习状态。对第 0 片偏移 16 的 `form` 和 84 的 `iconsemi` 比较新进程、完整前序、明确关闭英文学习三组。首次差异在哪一键？空格与英文记忆能否分别解释？模板与历史都相同的原版和候选才互判等价。
3. **真实学习组。** 干净的合成日用副本，词典学习开、六行、无错拼参数，`translator/disable_user_dict_for_patterns/+` 追加 `^[a-z]$`，打开方向改词、跨词、近期、退格保护。先各读 `d/de/du` 原始菜单，**只对 `d`** 反选“得”三次再选“的”三次，交错另一 session，重启复查；另起副本测试每次立即退格。`de` 是独立对照，不准替代 `d`。原版 `du` 可能为“度”，记录真实基线而非调整词频。区分应用删除、近期表撤销和宿主词库学习。没有完整应用时不声称验证应用行为。

**必跑路径。** 普通长句 → 回删 1/4/16 键重打 → 换合法或错误后缀 → 选非首项 → 继续下一句；`yongpythonxiegjiaobenbazhgeapiceyixia` 用 `Ctrl+R b` 及方向键两种入口尝试“吧”改“把”；`huoquxinyonghuid` 左移两次找“获取新用户 ID”；另测 `reqs` 续 `ni`、`recieve`、`shijie . space`、纯中文、简拼、同音竞争、部分确认后再输入、非首高亮、64↔65、禁用后恢复、缺库和坏词表。看当页文字与范围，必要时翻页再按实际序号。先确认动作可达，原版失败保留失败证据，不能以没进入路径证明提速。

**负控制。** 在独立试验里故意漏掉一次需要的查询或复用错误范围，提供至少一个能抓到首选不变但备选、后续改词或提交错误的真例。检查器还必须拒绝错序、漏行、空格改变、提前提交、同分换序与错台快照。连续运行相同和不同输入各至 1、10、100、1,000 句，检查状态是否还持有旧输入及 RSS 趋势。性能变好但工作挪到下一键、下一页、下一句或关闭后不恢复，一律拒绝。

## S4 · 预注册与计分

### 数据与预算

旧题只用于校准和开发。`common.jsonl` 有 7,130 条；`seen.sha256` 额外排除了 R8-A 三个分区的已见题。`sources.txt` 列出已见来源。没有 B 的新题清单，不声称与 B 零交叉，收卷后按簇核对。自找许可允许的中文技术文档、普通文字和自然英文；记录项目、提交、相对路径、许可、归属、转换脚本和排除数。按项目、上游镜像、文件族、模板族切分开发和两个新留出。生成拼音、简拼和变体后，对最终原文与键串做 NFKC、casefold、去所有空白、UTF-8 SHA-256 查旧题及跨分区碰撞；相近题放同一簇。不能按基线是否答对或是否慢来挑主样本。

每个新留出目标至少 4 个不重叠项目，21–40、41–64 字母混输各 100 个独立键串，另加短串、纯中文、简拼、超长各 25 条。每个长句桶另抽至少 20 条做回删、换后缀及后续提交。开发集独立。时间紧先砍扩展和参数网格。根据 32 条实测预估，确需缩量就在冻结前按来源和长度分层、固定种子，并降低结论力度；绝不能把同一句多打几遍当新增样本。若无任何正确候选，停在开发集，以完整负结果交卷，不消耗留出。

### 运行设计

只选一个候选 Y，X 是未改 BASE，Xb 是同构建独立进程。**每批 X/Xb 自比与 X/Y 正式比较各四轮**，时间交错，不要把自比全放在开头。每一对都独立新建两个进程，同核、同预热、同输入序列、一次只执行一臂。同一题两臂紧邻执行，按题号模 4 轮换谁先，四轮依次 `ABBA, BAAB, BAAB, ABBA`；A 表示 X 先，B 表示对手先。轮次内按奇偶交替哪一对先跑。记录实际调度、时间、CPU 频率可见性与背景负载。禁止其他重活同时运行。探针版只解释机制，主计时不加载详细探针；冷启动、首键和长时运行单列。不混用更快机器的绝对数值。

第一次留出作业启动前，写署名 UTC 的 `FREEZE.md`、`freeze.json`、摘要与启动拒绝篡改的实测。锁住代码提交、脏改动、构建物、数据及顺序、快照、预热、种子、计分器、主副指标、判决规则和轮次。两批同时冻结。首次启动即不可逆，之后改算法或指标须另取独立留出，原记录不能覆盖。保留全部尝试。正结果后优先找能推翻它的对照。

### 核心判据

1. 唯一主指标：每批独立汇集 21–64 字母混输 **原始直打** 的所有第 21 键至末字母（不含空格），合并四轮原始 `total_ns` 后求每键 P95。不得取两个桶的 P95 平均值。再拆 21–40、41–64、长尾第 41 键起及按句等权作为副表。总时长从首字母到空格提交读回，按句对所有按键用时求和再求 P95，不算人类打字间隔。
2. 分位取升序第 `ceil(p*n)` 项。按来源文件簇配对重采样 2,000 次，种子 20261219，每次抽到的簇带上同一批两臂的全部句子和轮次。每次重算 P95(Y)−P95(X)，取 2.5% 和 97.5% 分位。用种子加一对 Xb−X 同算，自比噪声取差值及两端点绝对值的最大值。另按轮次、项目报方向和去一项目敏感性，不把同簇按键当独立样本。
3. 研究推荐条件：两批主指标均满足差值区间上端 < 0 且降幅大于各自自比噪声；逐键非计时字段、真实提交与后续学习对比无新增差异；无跨会话泄漏、无无界增长、关闭恢复。整句、短串、纯中文、回删、改词、翻页、提交和下一句任一项出现区间下端 > 0 且变慢大于本项自比噪声，先否决并解释。缺必要证据则结论为证据不足。结果分“值得本机复测 / 保留 BASE / 证据不足”，都不等于批准合入。不给合成延迟设没有实测依据的硬门槛。
4. 事件按 `runs/<set>/<pair>/<round>/<arm>.jsonl.gz` 交付。每行含 `id, project, cluster, kind, bucket, action, keys, profile, arm, shard, offset, round, events, commits, input_after, error`。每键含 `seq, token, accepted, input, caret, preedit, page, last_page, highlight, candidates, comments, commits, key_ns, context_ns, total_ns`。时间边界为发键前至取完可见菜单、读完提交及残串，单调时钟，序列化在计时外。缺字段记 `null` 加原因，不把缺测当一致。提交按时间保留大小写和空格。另交独立预期动作清单。严格正确必须按序逐字、最后空格、此前零提交、最终只一次精确目标、无残串且无错误。用不导入主计分器的第二入口复算点估计和判决。

## S5 · 时间、恢复与交付

- 预算约 10% 环境与校准、30% 瓶颈与原型、30% 对照、10% 反例、20% 冷复验与打包。平台硬截止优先。只有新来源或反证能改变选择时才用剩余时间。过早停机风险出现时先交可恢复卷。不要通过重复跑同一轮来追求好看数字。
- `STATE.md` 放当前决策、已验证步骤、失败、下一条可复制命令和截止；`events.jsonl` 只追加。步骤键为路线/阶段/分片/输入摘要，涵盖父回执、代码树、配置、依赖、数据顺序和计分器。先 `started`，同盘临时写，按退出码、真实 ID、内容和散列验后原子改名，回读才 `verified`。失败记 `failed`、停止下游、逆序补偿、记 `compensated`；补偿失败记 `compensation_failed` 并暂停。新尝试单独编号。拿合成数据实测改名未记账中断、等行数损坏和补偿中断，恢复时不重复副作用。每阶段保存带摘要的检查点，别覆盖最后一个有效版本。
- 使用 `eval/revision_replay.py`、`eval/revision_rime.py`、`eval/perf_probe.lua`、现有改词与学习夹具。Linux 用单调时钟，勿运行 Windows 专用计时库。用原项目 `lua5.4 tests/test_r4_recent.lua`、`python3 -B -m unittest discover -s tests -p 'test_revision*.py'` 及必要的受影响调用方和本路差分检查；记录真实跳过项。开发期用小输入，正式验证不重复无关构建。
- 交付内容放 **`r8-duet-c.zip`**，单根 `r8-duet-c/`，含 `REPORT.md`、`STATE.md`、`events.jsonl`、`FREEZE.md`、`freeze.json`、`DEPS.md`、`SOURCES.md`、`REPRO.md`、`cost.json`、`study.bundle`、逐键事件和控制、工具、顺序及汇总、反例、恢复演练、`SHA256SUMS`（不含自身）。未进留出时冻结记录写明未启动及原因，不伪造验收。分开核心、接线、实验工具补丁，写清顺序和每步目标树；确实不需要的类写明原因。别放用户数据、上游二进制、模型或整个缓存。只带许可允许的最小语料及重建方法。
- **从交付 ZIP 冷复验，不是从开发目录。** 空目录校验路径、散列、Git 对象，克隆 BASE，逐补丁检查应用、重建、新旧开关验证，逆序撤回还原 BASE 树。每组至少按 ID 摘要选 10 例，重放所有差异。受前序影响的题必须从同片开头顺序重放或从已验证的相同状态快照起步，不能直接抽单题。记录复验总时长、差异、漏测和重建摘要，区分配置通过与运行通过。
- **单文件收卷**：把刚验过、不可再改的 `r8-duet-c.zip`、它的 `r8-duet-c.zip.sha256` 和引用其真实摘要的 `coldcheck-receipt.json` 封入外层 `r8-duet-c-delivery.zip`，内层 ZIP 用存储模式即可。重新打开外层核对三者、检查内卷字节与刚验的一致。将外层放到平台下载区，回复第一行写最终文件名、字节数、外层 SHA-256；只给这一个成果下载入口，不能只交校验文本或回执。工作区由 C 执行者保管，收卷后七天复查去留，不自动清理唯一证据。退出时仅停本路进程。

报告首页请直接回答：增长中的尾段有多少工作原本就必须做？省去的是什么？在哪一条普通输入或改词路径上最容易出错？用户到底少等了几毫秒？如果保留原版，下一项能推翻这个选择的最小证据是什么？
