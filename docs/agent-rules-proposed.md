# 待确认的 Agent 规则

以下改动经维护者确认后再写入 [AGENTS.md](../AGENTS.md)。

- 2026-12-21：把“改 Rust 后运行 `cargo fmt --check`……，改 Python 后运行 `python -B -m unittest discover -s tests`”一条换成“改 Rust、Python、脚本或工作流后运行 `tools/check.sh`，CI 用同一个脚本”。理由：检查范围不变并有增加，本地与 CI 只维护一处。
