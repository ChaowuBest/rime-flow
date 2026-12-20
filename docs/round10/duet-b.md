# R10-B · 本机语音校对与训练数据构建

任务书 v1.1 · 2026-12-20 · 本机 Astra low / 研究数据 lane

## 交付目标

把行云语音当前已保存的实际使用记录整理成**可审计的校对候选集和音频对齐训练清单**，不把模型猜测冒充真值。

当前已知状态：

- 已建立一个 90 条记录的冻结快照；其 SHA-256 为 `46dccf01189b24bbf07f0f03fb9ac5fffb67844395a9d4083420b0c1e5e52e10`；
- 快照对应的 90 个 WAV 都存在；任务生成时 live 目录已经追加到 91 条，因此执行时必须重新冻结当前完整文件，不能把 90 条快照当作 live 终点；
- Astra low 已对 90 条快照做一轮文本校对，输出 90 行；其中 9 行提出了修正，81 行保持原识别文本；
- 90 行都仍是 `needs_audio`，没有一行经过音频真值确认；快照之后新增的行必须补做 low 校对；
- 原始录音、原始识别和 `recordings.tsv` 不得覆盖。

当前项目的产品路线是：先核对真实录音，再比较更大的模型和松键后的整句复核。速度 P95 81 ms、常驻约 460 MiB 是隔离基线，不替代真实口述准确率。参见 `docs/wayfinder.md:15,19`、`voice/README.md:51-59`。

## 固定数据入口

**只在当前 Linux 工作站由本机 Astra low 执行。** 这是本机数据任务，不是网页沙盒任务，不需要上传 ZIP，也不允许把录音、识别文本、校对文本或 `recordings.tsv` 传到云端、Bench、Git、其他机器或第三方 API。执行器可以读取本机文件、运行本地脚本和生成本机 sidecar，但不得改变原始数据。

```text
WAV_DIR=/home/yongzhao/.local/share/rime-flow/recordings
RAW_TSV=/home/yongzhao/.local/share/rime-flow/recordings/recordings.tsv
LOW_REVIEW=/home/yongzhao/.local/share/rime-flow/recordings/review-2026-12-20.tsv
LOW_SUMMARY=/home/yongzhao/.local/share/rime-flow/recordings/review-2026-12-20-summary.txt
```

先前已冻结的基线输入：

- `recordings.tsv` 前 90 条（含表头）SHA-256：`46dccf01189b24bbf07f0f03fb9ac5fffb67844395a9d4083420b0c1e5e52e10`；
- 基线数据行：90；字段：`file, seconds, outcome, recognized, spoken`；
- 基线 WAV 数量：90；
- `spoken` 当前全部为空；
- 基线 Astra low sidecar：9 条中等置信度候选、81 条低置信度未改文本。

任务启动时要对 live 目录重新冻结一次。新的冻结文件必须包含当时完整的 `recordings.tsv` 和对应 WAV 清单；若文件仍在追加，允许复制快照后继续，但后续只处理快照。旧 sidecar 只有在前 90 条逐字节一致时才能复用；新增行必须单独校对，不能丢弃或混入旧 freeze。

## 任务边界

- 代码基线：`61b7620`；源码只读，不修改默认分支和日用 Fcitx5。
- 允许写入：`/home/yongzhao/.local/share/rime-flow/recordings/` 下带 `r10-` 或 `review-` 前缀的新 sidecar，以及任务自己的 `.work/r10-b/` 和交付目录。
- 禁止修改：`recordings.tsv`、WAV、用户词库、Fcitx5 配置、模型文件、源码、其他 lane 文件。
- 不训练、不发布、不推送；本任务默认只生成本机校对结果、音频确认队列和训练 manifest。训练需要另行授权和独立任务。
- 只使用本地 `terms.tsv`、Rime `*.dict.yaml`、`mixed-input/english.tsv` 和现有离线模型作为辅助证据。
- Astra low 只能生成文本候选；没有音频语义能力时，不得声称“听清了”或把候选标成 verified。

## 进入与冻结

先执行并记录：

```bash
set -eu
ROOT=/home/yongzhao/Projects/Opensource/rime-mixed-input
W=$ROOT/.work/r10-b
mkdir -p "$W"
python3 - <<'PY'
from pathlib import Path
import hashlib
p=Path('/home/yongzhao/.local/share/rime-flow/recordings/recordings.tsv')
print('rows=', len(p.read_text(encoding='utf-8').splitlines()) - 1)
print('sha256=', hashlib.sha256(p.read_bytes()).hexdigest())
PY
find /home/yongzhao/.local/share/rime-flow/recordings -maxdepth 1 -type f -name '*.wav' | sort > "$W/wav-list.txt"
sha256sum "$W/wav-list.txt"
```

建立只读快照：先把 live `recordings.tsv` 和匹配 WAV 清单复制到 `$W/raw/`，再对复制物做全部后续处理。不要要求 live 文件在整个任务期间保持不变；若进程继续追加，新增记录留到下一轮。快照必须与 `recordings.tsv` 的 `file` 列一一对应，并记录每个 WAV 的路径、大小、SHA-256、采样率、声道数和时长。发现缺失、重复、非 16 kHz 单声道或摘要变化时，停止数据链并报告，不自行补齐或替换。

在首次生成或读取校对结果前写 `FREEZE.md` 和 `freeze.json`，绑定：原始 TSV SHA-256、WAV 清单摘要、代码基线、模型目录摘要、词库摘要、Astra low 版本/运行入口、列定义、排序和评分规则。数据冻结后不改变评分语义。

## 工作步骤

### B0：复用并核验 Astra low 校对

如果 `LOW_REVIEW` 存在且摘要与冻结输入一致，直接复用，不重写原文件；否则在本机调用 **Astra low** 重新校对全部记录。

校对规则：

- 保留原始 `recognized`；
- 只改明显的中文/英文专名、产品名、技术名词、大小写和空格；
- 不改普通语法，不根据常识编造整句；
- 每条写 `reviewed`、`confidence`、`reason`、`status`；
- `status=needs_audio` 是默认状态；只有音频被实际核对后才能进入 verified；
- `terms.tsv` 只作为名词/热词证据，不能把词表命中当作音频真值；
- 中文候选还要区分 Rime 词典提供的候选和 low 的文本推断；英文候选区分 `terms.tsv` 与 `english.tsv` 来源。

校对输出必须满足：一行一条记录，保留原字段和顺序，输入 90 行则输出 90 行，不能嵌入制表符或换行。

### B1：建立音频核对队列

按以下优先级排序，不改变原始 ID：

1. Astra low 改动的 9 条；
2. 含中英文混说、专名、代码名、大小写或空格的条目；
3. 其余 81 条低置信度条目；
4. 作为控制组的识别文本未被改动且上下文清楚的条目。

输出 `audio-review.tsv`，至少包含：

```text
file	seconds	outcome	recognized	reviewed	final_spoken	decision	reviewer	reason
```

`decision` 只能是：`pending`、`confirmed`、`unclear`、`exclude`。不能用 `accept` 代替 `confirmed`；`accept` 只是用户上屏了候选，不证明识别正确。

如果执行环境没有音频听辨能力，完成 B1 的队列和播放入口后停止 B2，不得批量填写 `final_spoken`。可以提供本地离线播放/逐条确认脚本，但脚本必须只读 WAV、只写新的 sidecar，不改原始记录。

### B2：生成训练 manifest

只有 `decision=confirmed` 的条目进入 `training-manifest.tsv`。`unclear`、`exclude`、`pending` 不得进入训练集。

manifest 至少包含：

```text
file	wav_sha256	seconds	outcome	recognized	spoken	source	verified_by
```

要求：

- `spoken` 是实际音频内容，不是 low 的建议文本；
- 保留中英文大小写、空格和标点约定；
- 记录 `recognized` 与 `spoken` 的差异类型：ASR 错误、名词错误、空格/大小写、语气词/标点、其他；
- 按录音会话或时间分组切分，禁止把同一语句的相邻片段随机拆到 train/test；
- 不复制 WAV 到仓库，不把私人音频塞进 archive；manifest 只保存经用户允许的本机路径或稳定文件名和 SHA-256。

本任务不默认训练模型。只有在 verified 样本数量和分布足够、并且用户另行授权训练时，才另开训练任务；本任务最多交付训练 manifest 和训练可行性报告。

## 验收

必须验证：

1. 原始 `recordings.tsv` SHA-256 不变；
2. WAV 数量、文件摘要和输入行一一对应；
3. Astra low sidecar 与原始记录逐行对齐；
4. `audio-review.tsv` 覆盖全部 90 条且保留顺序；
5. `training-manifest.tsv` 只包含 `confirmed`，每一行有对应 WAV 和 `spoken`；
6. 一个已确认中文专名、一个已确认英文专名、一个不应修改的控制样本能在报告中追溯；
7. 任何没有音频证据的行都不会进入训练 manifest；
8. 重新运行脚本不会重复追加或覆盖既有人工确认。

最小反例：把 Astra low 的一个错误建议故意标成未确认，训练 manifest 必须拒绝该行；删除对应 WAV 或修改其摘要，校验必须失败；把同一语句拆到不同数据集时，切分检查必须拒绝。

## 输出与恢复

每阶段写 `STATE.md`，事件追加到 `events.jsonl`。输出先写临时文件，检查行数、ID、SHA-256 和字段后原子改名，再写 `verified`。至少演练：

1. 写完校对输出、尚未写 verified 时中断；
2. 保持行数不变但破坏一个 WAV 摘要；
3. 训练 manifest 写到一半时中断，重跑不得重复或覆盖已确认行。

交付目录必须包含：

```text
REPORT.md
STATE.md
events.jsonl
FREEZE.md
freeze.json
review.tsv
audio-review.tsv
training-manifest.tsv
REPRO.md
SOURCES.md
summary.json
SHA256SUMS
```

报告必须分别给出：原始识别错误数、Astra low 建议数、音频确认数、unclear 数、排除数、可训练行数；列出仍需用户听音的数量。若没有任何音频确认，结论必须是“校对候选已准备，训练真值未形成”，不能写成训练完成。

## 时间预算与停止条件

按 12–24 小时设计：10% 冻结和文件核验，25% low 校对/候选整理，35% 音频核对队列和可用性检查，20% manifest/切分/恢复演练，10% 冷复验。时间不足保留冻结、完整校对候选、原始摘要和未确认清单，不降低真值标准。

遇到以下情况停止数据链：

- 本机路径不可访问或 TSV/WAV 摘要变化；
- 用户数据权限不清楚；
- 无法保持原始数据只读；
- 无法实际听辨却被要求填写真值；
- 需要上传、联网模型、训练、发布或修改日用输入法；
- 训练样本数量不足以支持后续训练结论。

报告先写可训练行数和最强不确定项，再写候选修正和下一步。