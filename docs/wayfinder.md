# 当前位置

> 本页是项目身份、当前状态、焦点和恢复限制的唯一入口；详细事实由产品需求、架构、路线图、验证报告和语音说明各自维护。

**项目身份**：Rime Flow · 行云输入法，源码仓库名为 `rime-mixed-input`。主路线是 Rime/万象中英混输与局部改词（`mixed_split` 为键盘混输默认路线，`mixed_input` 仅作对照）；R9 语音输入是同仓库内的 Linux/Fcitx5 实验次路线。`rime-sync` 是个人配置同步仓，不是本项目的源码、状态或数据入口。

**项目目标**：在原有 Rime 方案里连续输入中英文，少改选，改一处不重选整句。见[产品需求](product.md)、[概览](overview.md)和[架构](architecture.md)。

更新于 2026-12-20。试用步骤见[构建与安装](setup.md)。

## 当前判断

- **键盘混输**：保留切分加万象转换（`mixed_split`）、完整万象和 64 字母默认上限；旧联合解码器（`mixed_input`）只作对照。R8-A 的长句重复分词研究不合入。
- **R8-B / R8-C**：两条独立研究 lane，各自以交付卷和收卷复验为准；在收到并验收前不写通过，隔离包通过不等于真实窗口或产品通过，收益也不与 R8-A 叠加猜测。
- **R9 语音**：仍是 Linux/Fcitx5 实验次路线。隔离短句松键到候选 P95 81 ms、常驻约 460 MiB 只是已有基线；真实口述准确率尚未由本机录音证明。见[语音说明](../voice/README.md)与[选型依据](round9/voice-base.md)。

## 当前焦点

**R9 语音准确率**：先用本机保存、人工核对的真实录音建立短/长语音样本，区分 ASR 错误、选词错误、热词缺失和语气词问题。完成条件是样本 owner、真值核对规则和按错误类型的对照结果可复核；若真实窗口或数据权限不满足，停在隔离证据并记录缺口，不把准确率结论外推。速度 P95 81 ms、常驻约 460 MiB 只作为已有隔离基线，不能代替准确率。

**R10 任务包已准备，待派发/收卷**：两个 ZIP 与各自包内 `PROMPT.md`、`TASK.md` 位于 `.work/r10-delivery/`，校验清单为 `.work/r10-delivery/SHA256SUMS`。Duet-A 包 `.work/r10-delivery/tmp-2026-12-20-r10-duet-a.zip`（包内 `r10-duet-a/PROMPT.md`）面向网页 Duet，包含固定源码基线 `61b7620`、公开数据、启动脚本和混合输入边界研究合同；Duet-B 包 `.work/r10-delivery/tmp-2026-12-20-r10-duet-b.zip`（包内 `r10-duet-b/PROMPT.md`）只给本机 Astra low，直接读取本机语音目录，ZIP 不含私人录音。两包可并行；项目记录中尚未见派发或收卷结果，不能把“已准备”写成“已派发/已完成”。

**R10-B 数据边界**：任务启动时重新冻结当前 live 录音与 WAV 清单；旧的 90 条 Astra low 校对只在前缀逐字节一致（前缀 SHA-256 `46dccf01189b24bbf07f0f03fb9ac5fffb67844395a9d4083420b0c1e5e52e10`）时复用，新增记录补校。未实际听音确认的记录不得进入训练 manifest；在收卷验收前，训练真值不视为已形成。

**待确认的本机 R10-B 产物**：本机 `.work/r10-b/delivery/` 现有一份未被收卷验收的产物（`REPORT.md`、`summary.json`、`SHA256SUMS` 等，自校验通过），声称已处理 91 条并有 9 条人工 `confirmed`。它属于未入库的本地执行状态，不计为项目完成或准确率结论；人工听音依据不在仓库内，验收前须核对任务书边界、原始录音只读、前缀一致性和第 91 条补校。

## 下一步顺序

 1. **派发 Duet-A**：把 `.work/r10-delivery/tmp-2026-12-20-r10-duet-a.zip` 连同包内 `r10-duet-a/PROMPT.md`、`TASK.md` 交给网页 Duet，等待 R10-A 研究交付包；不把研究结果直接写入默认路线。
 2. **确认 R10-B 状态**：先判断本机 `.work/r10-b/delivery/` 是否为正式交付并收卷验收（核对原始 `recordings.tsv`/WAV 只读、90 条前缀、第 91 条补校、训练 manifest 只听音确认）；若不算交付，则按 `.work/r10-delivery/tmp-2026-12-20-r10-duet-b.zip` 与包内 `PROMPT.md` 在本机派发或恢复，没有音频听辨能力时只交付 pending 队列。
 3. **R9 处理策略**：在准确率样本后比较短语音候选与长语音整句复核；保留撤销和失焦不投递，记录新增等待和内存成本；不调用云端或上传录音。
 4. **R8-B 局部改词**：任务书为 [docs/round8/duet-b.md](round8/duet-b.md)；本地尚无其交付卷。收到后按合同分别验收 edit（候选与学习不变、提速是否把成本推给下一步）和 length（64 与 120 的修复成本），并保留真实窗口缺口。
 5. **R8-C 万象片段查询**：启动包 `.work/round8/dispatch/r8-duet-c-start.zip` 已准备但尚未见派发/交付记录；派发时一并确认本路安装授权，收到 `r8-duet-c-delivery.zip` 并独立收卷验收后，再单独决定是否合入；不与 R8-A 叠加。
 6. **R9 独立开关**：尚未实现（见[架构](architecture.md#语音输入)与[路线图](../ROADMAP.md#r9-voice--第一版只做-linux)）；关闭后释放触发键、退出语音核心，普通打字不受影响。

## 恢复与消歧门禁

1. 先运行 `git rev-parse --show-toplevel`、`git status --short --branch` 和 `git rev-parse HEAD`，确认当前仓库确为 Rime Flow；`rime-sync` 只作排除项。
2. 以本页为唯一状态入口，再进入[路线图](../ROADMAP.md)、[产品需求](product.md)、[架构](architecture.md)、[验证记录](verification.md)、[语音说明](../voice/README.md)或对应 round 任务书；不要用相邻项目的 README 代替，也不要寻找第二份状态摘要。
3. 需要录音时先读 [`voice/README.md`](../voice/README.md) 确认保存目录 owner、只读边界和允许写入的 sidecar 前缀；用户给出的绝对路径保持原样；扫描只能核对已确认的 owner，不能用扫描结果反推项目归属。不扫描、不修改、不复制私人录音。
4. 每个“通过”保留环境、输入、版本和范围：隔离测试、真实窗口、真实麦克风和长期使用分开。缺证据时写缺证据，不改路线来掩盖。
5. 研究交付卷、`.work/` 目录和其他会话未提交的本地产物都不是 Git 历史或项目完成证据；接收前核对 `SHA256SUMS`、收卷记录、数据边界和人工依据，不把未验收的本地状态写成项目状态。
6. 本仓库是公开仓库；推送和对外发布需用户单独授权。

## 数据 owner 与边界

- 日常输入法录音由用户配置的保存录音目录持有，本机当前为 `~/.local/share/rime-flow/recordings/`。先读 [`voice/README.md`](../voice/README.md)，再扫描；录音、识别文本、校对结果和 `recordings.tsv` 不进 Git、Bench、云端或其他机器。原始 `recordings.tsv` 与 WAV 只读，任何新 sidecar 只能使用任务允许的 `r10-`/`review-` 前缀和本机任务目录。
- R10-B 任务包不含私人录音，只允许在当前 Linux 工作站由本机执行；R10-A 使用固定源码基线、公开数据和公开语料，不读取个人输入日志或语音录音。
- R8-A 收卷保存在 `.work/round8/accept/`（`r8-duet-a.zip`、`r8-duet-a.zip.txt`、`coldcheck-receipt.json`），R8-C 启动包在 `.work/round8/dispatch/`；`.work/` 已被 Git 忽略，不是 Git 历史或路线入口。

## 已保留的恢复基线

- R8-A 主卷复核：两批合并 P95 未稳定超过自比噪声，结论是不合入 P3；原卷 SHA-256 `78bfce3523389da8f51f4095ea4c612c9a1ba1eff752fdda8a176bee9c53f311`。
- R9 语音：隔离短句松键到候选 P95 81 ms、常驻约 460 MiB；真实口述准确率仍未证明，语音独立开关尚未实现。
- Windows 小狼毫安装：部署命令必须直接运行 `WeaselDeployer.exe /deploy`；PowerShell `Start-Process` 传参不是部署。
- R8/R10 研究交付物与本地任务目录只作本地证据；不把个人录音或研究卷复制进仓库或 Bench。
