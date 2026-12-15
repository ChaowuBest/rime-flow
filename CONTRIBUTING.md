# 贡献指南

初次参与请先看[示例与问题报告模板](contributor.md)。[路线图](ROADMAP.md)列出了待实现事项及验证方法。欢迎提交合成测试用例、文档修正和代码改动。

## 从问题到合并

1. 从最新 `main` 建立短分支，使用能概括改动的名字，例如 `fix/mixed-boundary`。外部贡献者把分支推到自己的 fork，向本仓库的 `main` 发起拉取请求。
2. 修复输入问题时，先给出按键序列、期望结果和修改前的实际输出。涉及学习策略时，说明导入了哪些合成词，以及哪些句子没有用于调参。
3. 提交说明写清改动行为与原因，可参考 `fix: preserve English corrections in mixed input`。拉取请求列出测试环境、已运行的检查、结果和未覆盖的平台。若改变配置或数据格式，说明现有用户如何升级和撤销。
4. 维护者审核公开内容、测试结果与许可后决定是否合并和发布。当前没有自动发布流程。检查失败时在原分支修正并复测，合并后按需要清理自己的分支。

## 本地检查

先按 [README](README.md) 准备工具和基础词库。提交前检查格式、编译警告及差异。

```powershell
cargo fmt --check
cargo clippy --locked --all-targets -- -D warnings
git diff --check
git diff --cached --check
```

按改动范围补充验证。涉及多项时分别验证。

| 变更 | 如何验证 |
| --- | --- |
| 导入和去重 | `python -B -m unittest discover -s tests`，覆盖有效输入、错误格式和删除记录 |
| 解码或排序 | `cargo build --locked --release` 后运行 `python -B tools/check.py private/merged_lexicon.bin`，比较加载词表前后和撤销后的结果 |
| Lua、Windows 原生接口或加载流程 | 重新构建后按 README 运行 `tools/check_weasel.py`，核对混输、中文、回车和会话退出 |
| 说明和示例 | 检查相对链接和命令，使用空白测试目录复现有改动的例子 |

## 文档、数据与许可

- 使用方法写在 [README](README.md)，计划和完成状态写在[路线图](ROADMAP.md)，组件边界写在[架构文档](docs/architecture.md)，实验条件、失败样例和限制写在[验证记录](docs/verification.md)。
- 公开测试只用合成数据。不要提交个人词条、工作资料、输入日志、编译词库或 DLL。检查暂存内容和待推送的完整提交历史，确认没有把私有文件留在早期提交里。
- 项目使用 [GPL-3.0-or-later](LICENSE)。引入外部代码、词库或样例时说明来源、版本与使用许可。
- 使用编程助手时，由任务负责人复核改动范围、数据来源和发布权限。默认在隔离目录测试，未经授权不改日用输入法配置、不替他人推送或发布。
