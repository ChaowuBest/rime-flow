# R3-B 冻结记录（开封留出集之前写定）

冻结时间：2026-12-16 11:45 UTC。冻结之后只跑一次留出集，不再改代码、参数、数据或判据。

- 代码提交：`ace856d`（分支 `study/r3-duet-b`，基于 `2ab55f3e7c24f9c86b0ea380090341970e413c31`）
- Linux 原生模块（`eval/revision_native` 构建）sha256：`747e3d6b0c9d684486e6963a441ba1da322d62dcd921145a16b231a112735783`
- 基线模块（BASE 构建）sha256：`069225aefa8be2ceb7e9553a0caea7ab5d216d898052fdef682fc0afc01f7054`
- 正式 Lua `lua/mixed_split.lua` sha256：`ebf9118dc9547a5b70340ddcc4aa69ddcfb62131029378874377a941ea813ce3`
- 数据清单 `.work/r3/cases.jsonl`（由 `eval/r3_typo_build.py` 生成，盐 `r3-duet-b-v1`）sha256：
  `e50afdeac24008ddf9e59c4e4b10b3b14a12c8b3f86a65691c5d79f8e070cab8`；dev 2974 条、held 7254 条
- 参数文件 sha256：cand `e02fd79d…6e61`，old（`eval/typo_main.params`）`f4c4d2e0…a6ec5`，其余见 `SHA256SUMS`
- 噪声种子：组哈希决定（无全局随机）；耗时测试种子 20261216

## 候选

`zh_typo=12,zh_real=0,zh_bound=-6,zh_ctx=2,zh_keep=4,zh_slots=2`

## 留出集变体（各一次，no-commit 集合模式，正式 Lua）

def、old、cand、cand-globalbound、cand-real4、only-missing、only-legal（= cand 去掉漏键奖励，
与 cand-nobound 参数完全相同，只跑一次）、cand-nokeep、cand-noslots。另外 def 用 BASE 模块再跑一次，
逐行比对默认输出。

## 判据（写定）

主指标是首选是否等于期望（`gold_top`），按来源分组配对，自助法 95% 区间以组为单位重采样。

- P1（收益）：目标池 = {miss, legal} × {zh, mixed}。cand 对 old 的配对首选正确率差，区间下限 > 0。
- P2（伤害）：保护池 = {clean, abbrev, prefix, entypo, long21, long41, long65}。cand 对 old
  回退条数 ≤ 保护池条数的 0.5%，且没有任何一个保护集合的配对差区间上限 < 0。
- P3（默认不变）：def 在 BASE 模块与候选模块上的输出逐行相同。

P1、P2、P3 都满足才建议合并为可选开关；默认值无论如何保持 `zh_typo=0`。
次要报告（不进判据）：对 def 的差、各集合与长度段、消融、commit 模式（会学英文词，各例不独立）、
旧域数据 `.work/r3/old.jsonl` test 段作迁移检查。
