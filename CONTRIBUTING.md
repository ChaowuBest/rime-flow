# 贡献指南

报告问题请附[复现步骤](contributor.md)。欢迎使用允许转载的公开原句，注明来源、版本、许可和改动。个人词库、输入日志和工作资料留在本地。

从最新 `main` 建短分支，提交说明写清改动和原因。外部贡献者从 fork 向 `main` 提交 PR，列出测试环境、结果和未验证项。维护者审核后合并。使用助手时由任务负责人复核，发布和修改日用配置需获授权。

提交前运行 `git diff --check` 和 `git diff --cached --check`。Rust 改动跑 `cargo fmt --check`、`cargo clippy --locked --all-targets -- -D warnings` 和 `cargo test --locked`。按改动范围运行 `python -B -m unittest discover -s tests`。涉及输入行为时按[构建指南](docs/setup.md)重建，在隔离环境运行 `python -B eval/check_commit.py`，排序改动同时对比混输和纯中文。

[架构](docs/architecture.md) · [验证记录](docs/verification.md) · [路线图](ROADMAP.md) · [源码许可](LICENSE)
