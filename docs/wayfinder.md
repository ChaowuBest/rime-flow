# 当前位置

> 本页是项目身份、当前状态、焦点和恢复限制的唯一入口；详细事实由产品需求、架构、路线图、验证报告和语音说明各自维护。

**项目身份**：Rime Flow · 行云输入法，源码仓库 `rime-mixed-input`。主路线是 Rime/万象中英混输与局部改词（`mixed_split` 为键盘混输默认路线，`mixed_input` 仅作对照）；R9 语音输入是同仓库内的 Linux/Fcitx5 实验次路线。`rime-sync` 是个人配置同步仓，不是本项目源码、状态或数据入口。

**项目目标**：在原有 Rime 方案里连续输入中英文，少改选，改一处不重选整句。见[产品需求](product.md)、[概览](overview.md)、[架构](architecture.md)。

更新于 2026-12-20。试用步骤见[构建与安装](setup.md)。

## 当前判断

- **键盘混输**：保留 `mixed_split` + 万象转换 + 64 字母默认上限；`mixed_input` 只作对照；R8-A 不合入。R10-A v1 独立复算也建议保留当前路线和 64，候选数 0；但本轮未构建真实引擎、未打开新留出，不能当作引擎或产品验收。
- **R9 语音**：仍是 Linux/Fcitx5 实验次路线。隔离短句松键到候选 P95 81 ms、常驻约 460 MiB 只是已有基线；真实口述准确率尚未证明。[选型依据](round9/voice-base.md)、[语音说明](../voice/README.md)。
- **R10-B 本机数据**：91 条冻结快照中，用户提供的 9 条校正稿与交付包 9 条 `confirmed` 完全对齐，并进入 9 行训练 manifest；其余 82 条未改基线标为 `exclude`，不构成已确认训练真值。本轮未训练模型，训练需要另行授权。
- **R8-B / R8-C**：交付包已在用户下载目录，但尚未归档到 `.work/round8/accept/` 并完成收卷验收；验收前不写通过，不与 R8-A 叠加收益。

## 当前焦点

**R10-A 收卷与后续**：交付包已取回 `.work/round10/accept/`（`r10-duet-a.zip`、`r10-duet-a.cold-receipt.md`、`r10-duet-a.zip.txt`），外层 SHA-256 `f9497dddaadff95d12d9cc6491763cf5d0a633e59b4140d2304d6ace01958070` 与回执一致，卷内 41 项 `SHA256SUMS` 通过。报告结论：保持 64 默认，不推荐局部候选。证据来自切分器诊断与 R8-B 归档复算，不是引擎回放；真实引擎构建卡在系统开发库安装同意，smoke、关闭对照、C0/C1/C2、两个新留出和引擎延迟均未做。静态问题：`lua/mixed_split.lua:627` 与 `:994` 仍写死 64，未跟随 `max_len`；长句上屏英文大小写仍需引擎核实。

**R10-B 数据状态**：`.work/r10-b/delivery/` 的 `SHA256SUMS` 全部通过，冻结快照 91 行、前 90 条前缀摘要与基线一致；`review.tsv`、`audio-review.tsv` 各 91 行，`decision` 为 9 `confirmed` + 82 `exclude`；9 条 manifest 的 `spoken`、审阅者、WAV 摘要与 `audio-review.tsv`/`raw/wav.tsv` 一一对应。用户提供的 `/home/yongzhao/下载/review-2026-12-20-r10-b-human.tsv` 9 行的文件名、`final_spoken`、`reviewer` 和 `decision` 与交付包 9 条 `confirmed` 一致。原始 TSV/WAV 只读，私人录音内容不进入仓库。

**R8-B / R8-C 待收卷**：`/home/yongzhao/下载/` 有 `r8-duet-b.zip`（SHA-256 与其 `.txt` 一致）、`r8-duet-b.cold-receipt.md` 和 `r8-duet-c-delivery.zip`（内含 `r8-duet-c.zip` 及 `coldcheck-receipt.json`）。尚未归档到项目 `.work/round8/accept/`，也未读报告完成验收。

**R9 语音准确率**：已有 9 条听音确认样本，仍不足以给出真实口述准确率或模型对比结论。继续语音方向时，先明确下一轮样本/听音范围，再比较更大的模型和松键后的整句复核；速度与内存基线不能代替准确率。

## 下一步顺序

 1. **收卷 R8-B / R8-C**：把下载目录中的 `r8-duet-b.zip`、`r8-duet-c-delivery.zip` 及回执归档到 `.work/round8/accept/`，按 [duet-b.md](round8/duet-b.md) 分别验收 edit 与 length，按 [duet-c.md](round8/duet-c.md) 核对两批主指标、关闭回退和交付身份，再单独决定是否合入；不叠加 R8-A。
 2. **R10-A v2（待你决定）**：若要补引擎证据，先确认允许安装锁定的系统开发库；按 REPORT 的复现步骤构建引擎，只做 v2：`smoke.py` 与关闭对照，以及在 137 条长句上比较 64/120 与“120 + Lua 上限跟随 `max_len`”。不改默认 64，不打开新留出，直到另有冻结。
 3. **R10-B 推进决定**：本轮 9 条 `confirmed` 已形成 manifest，82 条 `exclude` 不提供真值；若继续语音准确率或训练，先决定是否安排更多听音确认，训练另开授权任务。
 4. **R9 处理策略**：在准确率样本后比较短语音候选与长语音整句复核；保留撤销和失焦不投递，记录新增等待和内存成本；不调用云端或上传录音。
 5. **R9 独立开关**：尚未实现（见[架构](architecture.md#语音输入)与[路线图](../ROADMAP.md#r9-voice--第一版只做-linux)）；关闭后释放触发键、退出语音核心，普通打字不受影响。

## 恢复与消歧门禁

1. 先运行 `git rev-parse --show-toplevel`、`git status --short --branch` 和 `git rev-parse HEAD`，确认当前仓库确为 Rime Flow；`rime-sync` 只作排除项。
2. 以本页为唯一状态入口，再进入[路线图](../ROADMAP.md)、[产品需求](product.md)、[架构](architecture.md)、[验证记录](verification.md)、[语音说明](../voice/README.md)或对应 round 任务书；不要用相邻项目的 README 代替，也不要寻找第二份状态摘要。
3. 需要录音时先读 [`voice/README.md`](../voice/README.md) 确认保存目录 owner、只读边界和允许写入的 sidecar 前缀；用户给出的绝对路径保持原样；扫描只能核对已确认的 owner，不能用扫描结果反推项目归属。不扫描、不修改、不复制私人录音。
4. 每个“通过”保留环境、输入、版本和范围：隔离测试、真实窗口、真实麦克风和长期使用分开。缺证据时写缺证据，不改路线来掩盖。
5. 研究交付卷、`.work/` 目录和其他会话未提交的本地产物都不是 Git 历史或项目完成证据；接收前核对 `SHA256SUMS`、收卷记录、数据边界和人工依据，不把未验收的本地状态写成项目状态。
6. 本仓库是公开仓库；推送和对外发布需用户单独授权。

## 数据 owner 与边界

- 日常输入法录音由用户配置的保存录音目录持有，本机当前为 `~/.local/share/rime-flow/recordings/`。先读 [`voice/README.md`](../voice/README.md)，再扫描；录音、识别文本、校对结果和 `recordings.tsv` 不进 Git、Bench、云端或其他机器。原始 `recordings.tsv` 与 WAV 只读，任何新 sidecar 只能使用任务允许的 `r10-`/`review-` 前缀和本机任务目录。
- R10-B 任务包不含私人录音，只允许在当前 Linux 工作站由本机执行；R10-A 使用固定源码基线、公开数据和公开语料，不读取个人输入日志或语音录音。R10-B 的 9 条确认文本属于私人数据，只保存在本机交付目录，不复制进仓库。
- R10-A 收卷在 `.work/round10/accept/`；R8-A 收卷在 `.work/round8/accept/`（`r8-duet-a.zip`、`r8-duet-a.zip.txt`、`coldcheck-receipt.json`）；R8-B/R8-C 交付包尚在用户下载目录；`.work/` 已被 Git 忽略，不是 Git 历史或路线入口。

## 已保留的恢复基线

- R8-A 主卷复核：两批合并 P95 未稳定超过自比噪声，结论是不合入 P3；原卷 SHA-256 `78bfce3523389da8f51f4095ea4c612c9a1ba1eff752fdda8a176bee9c53f311`。
- R9 语音：隔离短句松键到候选 P95 81 ms、常驻约 460 MiB；真实口述准确率仍未证明，语音独立开关尚未实现。
- R10-A v1：保持 `mixed_split` + 万象转换 + 64 默认，不推荐局部候选；未跑引擎、未开新留出，依赖安装等待同意；收卷 ZIP SHA-256 `f9497dddaadff95d12d9cc6491763cf5d0a633e59b4140d2304d6ace01958070`。
- R10-B 旧 90 条前缀 SHA-256 `46dccf01189b24bbf07f0f03fb9ac5fffb67844395a9d4083420b0c1e5e52e10`；只有前缀逐字节一致时才复用旧 Astra low 校对。
- Windows 小狼毫安装：部署命令必须直接运行 `WeaselDeployer.exe /deploy`；PowerShell `Start-Process` 传参不是部署。
