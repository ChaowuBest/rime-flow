# 项目规则

- 不修改官方 Rime 宿主。默认在隔离目录测试，不动正在日用的输入法。
- 个人词库、输入日志和工作资料不进仓库。引用公开语料时附上来源和许可。
- 改 Rust、Python、脚本或工作流后运行 `tools/check.sh`，CI 用同一个脚本。
- 改输入行为后按 [docs/setup.md](docs/setup.md) 重建，在隔离环境运行 `python -B eval/check_commit.py`。改排序时同时对比混输和纯中文。
