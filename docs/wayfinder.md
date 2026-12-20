# 当前位置

> 本页是项目身份、当前状态、焦点和恢复限制的唯一入口；详细事实由产品需求、架构、路线图、验证报告和语音说明各自维护。

**项目身份**：Rime Flow · 行云输入法，源码仓库 `rime-mixed-input`。主路线是 Rime/万象中英混输与局部改词（`mixed_split` 为键盘混输默认路线，`mixed_input` 仅作对照）；R9 语音输入是同仓库内的 Linux/Fcitx5 实验次路线。`rime-sync` 是个人配置同步仓，不是本项目源码、状态或数据入口。

**项目目标**：在原有 Rime 方案里连续输入中英文，少改选，改一处不重选整句。见[产品需求](product.md)、[概览](overview.md)、[架构](architecture.md)。

更新于 2026-12-20。试用步骤见[构建与安装](setup.md)。

## 当前判断

- **键盘混输**：保留 `mixed_split` + 万象转换 + 64 字母默认上限；`mixed_input` 只作对照；R8-A 不合入。R10-A v1 独立复算也建议保留当前路线和 64，候选数 0；本轮只有切分器诊断与归档复算，尚未跑真实引擎或新留出。
- **R8-B edit**：已收卷。候选为默认关闭的 `mixed_input/revise_fast_menu: true`（新模块 `lua/mixed_revise_menu.lua` + `mixed_split.lua` 接线）。两批留出 P95 分别 56.9→29.0 ms、42.4→17.5 ms，逐键可见差异 0；建议合入（proposed，不是上线授权）。尚未接入安装器文件清单，也未做真实窗口验证。length 结论：不建议自动改默认 64。
- **R8-C**：已收卷，判决**保留 BASE**，不合并候选 Y1（两批留出只有一批越过冻结阈值）。附带发现 librime-lua 每次翻译后全量 GC，约 6 ms/键，属于上游问题，不是本路改动。
- **R9 语音**：仍是 Linux/Fcitx5 实验次路线。隔离短句松键到候选 P95 81 ms、常驻约 460 MiB 只是已有基线；真实口述准确率还没有正式对照结论。
- **R10-B 本机数据**：91 条冻结快照中，9 条是用户唯一不确定、已提供校正稿的条目；其余 82 条用户确认基本可信，可用于后续训练或调参，不需要继续扩样听音。交付包的严格 manifest 仍只列 9 条 `confirmed`，82 条按原任务规则标为 `exclude`；训练或调参另开任务时应基于 91 条快照加 9 条校正生成数据视图，不改原始交付证据。

## 当前焦点

**R8-B edit 收尾**：补齐安装器文件清单，让 `tools/install.py` 安装 `lua/mixed_revise_menu.lua`，并分别做 Windows 小狼毫和 Linux Fcitx5 真实窗口验证，再决定是否默认开启；不以隔离测试代替真实窗口。

**R10-A 后续**：交付包已归档 `.work/round10/accept/`（`r10-duet-a.zip`、`r10-duet-a.cold-receipt.md`、`r10-duet-a.zip.txt`），外层 SHA-256 `f9497dddaadff95d12d9cc6491763cf5d0a633e59b4140d2304d6ace01958070` 与回执一致，卷内 41 项 `SHA256SUMS` 通过。用户已同意安装锁定的系统开发库；可据此开始 v2 引擎证据。静态问题：`lua/mixed_split.lua:627` 与 `:994` 仍写死 64，未跟随 `max_len`；长句上屏英文大小写仍需引擎核实。

**R10-B 数据状态**：`.work/r10-b/delivery/SHA256SUMS` 全部通过；91 行快照的前 90 条前缀摘要与基线一致；9 条用户校正与交付包 9 条 `confirmed` 的文件名、`final_spoken`、`reviewer` 一致；`training-manifest.tsv` 9 行的 WAV 摘要与快照对齐。原始 TSV/WAV 只读，私人录音内容不进入仓库。

**R9 语音准确率**：已有 91 条本地录音（9 条校正）可用于后续调参或训练；目前还没有按更大模型/整句复核对照出的真实准确率结论，速度与内存基线不能代替准确率。

## 下一步顺序

 1. **R8-B edit 落地前检查**：补 `tools/install.py` 文件清单和对应安装/卸载测试；做 Windows 小狼毫和 Linux Fcitx5 真实窗口验证，检查默认关闭与开启的回退；通过后再决定是否默认开启。R8-C 保留 BASE，不合并。
 2. **R10-A v2**：在隔离研究环境安装已获同意的系统开发库，按 REPORT/REPRO 构建锁定引擎；先跑 `smoke.py` 与关闭对照，再在同一批 137 条长句上比较 64/120 与“120 + Lua 上限跟随 `max_len`”。不改默认 64，不打开新留出，直到另有冻结。
 3. **R10-B / 语音推进**：不再安排扩样听音；若继续语音方向，另开训练或调参任务，使用 91 条快照和 9 条校正生成完整数据视图，再比较更大模型与松键后的整句复核。保留撤销和失焦不投递，不调用云端或上传录音。
 4. **R9 独立开关**：尚未实现（见[架构](architecture.md#语音输入)与[路线图](../ROADMAP.md#r9-voice--第一版只做-linux)）；关闭后释放触发键、退出语音核心，普通打字不受影响。

## 恢复与消歧门禁

1. 先运行 `git rev-parse --show-toplevel`、`git status --short --branch` 和 `git rev-parse HEAD`，确认当前仓库确为 Rime Flow；`rime-sync` 只作排除项。
2. 以本页为唯一状态入口，再进入[路线图](../ROADMAP.md)、[产品需求](product.md)、[架构](architecture.md)、[验证记录](verification.md)、[语音说明](../voice/README.md)或对应 round 任务书；不要用相邻项目的 README 代替，也不要寻找第二份状态摘要。
3. 需要录音时先读 [`voice/README.md`](../voice/README.md) 确认保存目录 owner、只读边界和允许写入的 sidecar 前缀；用户给出的绝对路径保持原样；扫描只能核对已确认的 owner，不能用扫描结果反推项目归属。不扫描、不修改、不复制私人录音。
4. 每个“通过”保留环境、输入、版本和范围：隔离测试、真实窗口、真实麦克风和长期使用分开。缺证据时写缺证据，不改路线来掩盖。
5. 研究交付卷、`.work/` 目录和其他会话未提交的本地产物都不是 Git 历史或项目完成证据；接收前核对 `SHA256SUMS`、收卷记录、数据边界和人工依据。
6. 本仓库是公开仓库；推送和对外发布需用户单独授权。

## 数据 owner 与边界

- 日常输入法录音由用户配置的保存录音目录持有，本机当前为 `~/.local/share/rime-flow/recordings/`。先读 [`voice/README.md`](../voice/README.md)，再扫描；录音、识别文本、校对结果和 `recordings.tsv` 不进 Git、Bench、云端或其他机器。原始 `recordings.tsv` 与 WAV 只读，任何新 sidecar 只能使用任务允许的 `r10-`/`review-` 前缀和本机任务目录。
- R10-B 任务包不含私人录音，只允许在当前 Linux 工作站由本机执行；R10-A 使用固定源码基线、公开数据和公开语料，不读取个人输入日志或语音录音。R10-B 的确认文本属于私人数据，只保存在本机交付目录，不复制进仓库。
- R10-A 收卷在 `.work/round10/accept/`；R8 收卷在 `.work/round8/accept/`（A、B、C 三个交付包及回执）；`.work/` 已被 Git 忽略，不是 Git 历史或路线入口。

## 已保留的恢复基线

- R8-A 主卷复核：两批合并 P95 未稳定超过自比噪声，结论是不合入 P3；原卷 SHA-256 `78bfce3523389da8f51f4095ea4c612c9a1ba1eff752fdda8a176bee9c53f311`。
- R8-B：edit 建议合入（默认关，安装器与真实窗口仍缺）；length 不建议改默认 64。
- R8-C：保留 BASE 不合并；librime-lua 全量 GC 约 6 ms/键列作上游线索。
- R9 语音：隔离短句松键到候选 P95 81 ms、常驻约 460 MiB；真实口述准确率尚未证明，语音独立开关尚未实现。
- R10-A v1：保持 `mixed_split` + 万象转换 + 64 默认，不推荐局部候选；引擎证据待 v2；收卷 ZIP SHA-256 `f9497dddaadff95d12d9cc6491763cf5d0a633e59b4140d2304d6ace01958070`。
- R10-B 旧 90 条前缀 SHA-256 `46dccf01189b24bbf07f0f03fb9ac5fffb67844395a9d4083420b0c1e5e52e10`；只有前缀逐字节一致时才复用旧 Astra low 校对。
- Windows 小狼毫安装：部署命令必须直接运行 `WeaselDeployer.exe /deploy`；PowerShell `Start-Process` 传参不是部署。
