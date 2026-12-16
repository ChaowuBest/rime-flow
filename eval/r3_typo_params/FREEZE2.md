# R3-B 第二个留出集 held2 的冻结记录（开跑之前写定）

第一个留出集 held 已在 `cb04896` 冻结后开封一次（结果见交付包 REPORT.md）。看过 held 之后提出了两个问题：
(1) 保守版 cand-globalbound（去掉 `zh_ctx`）是否比 cand 更好；(2) 看过 held 回退后加的 `zh_side` 是否有用。
held 已被看过，不能再回答这两个问题，所以另建 held2，只跑一次。

- 数据：`eval/r3_typo_build2.py`，来源 github.com/rust-lang-cn/rust-by-example-cn 提交
  `94ef6ea187d7de79e569ce59e8250090e8be2289`（MIT / Apache-2.0），盐 `r3-duet-b-held2`；先排除 held/dev 与前几轮的
  所有干净子句（文字或字母相同即丢），再造错键。194 组；干净中文 635、混输 448 条。
  清单 sha256 `52cc01e6db6f854e9fd8953513d6d70f28d9bc59d26225196fd4b780a87917dc`。
- 模块：def、old、cand、cand-globalbound 用冻结模块 `747e3d6b…`；cand-side4 用加了 `zh_side` 的模块
  `b14b264c0ff9026ef2b2762d6f90b38337d3a1d29ad316c40211a0d43375e120`（补丁 sha256 `81b5c6d57b6d19e35bdcc96e2ca177bd211cb846b498c1f8276aea892de8c3f2`，不在候选补丁里；
  它在 `zh_side=0` 时与冻结模块在 dev 上输出相同）。
- 参数：cand、cand-globalbound 同 FREEZE.md；cand-side4 = cand + `zh_side=4`（仅限交付包里的实验模块，主线不支持 `zh_side`）。
- 模式：no-commit 集合模式，正式 Lua。

## 判据（写定）

- H1：cand、cand-globalbound 各自对 old 复核 FREEZE.md 的 P1、P2。
- H2：cand 对 cand-globalbound 的目标池配对差，区间下限 > 0 才算"cand 多出的收益在新数据上成立"；
  同时报告两者在全部池里对 old 的回退条数。若 H2 不成立，推荐给 Windows 的首选改为 cand-globalbound。
- H3：cand-side4 对 cand，目标池区间下限 > 0 且任何池回退不增加，才把 `zh_side` 列为建议；否则保持为负结果。
