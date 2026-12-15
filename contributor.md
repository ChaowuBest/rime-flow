# 第一次参与 Rime Mixed Input

一条能复现的错句就很有用。可以先提交例子，也可以挑选[路线图](ROADMAP.md)中的任务。提交代码的流程见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 用一个词测试两句话

按 [README](README.md) 构建命令行工具并准备基础词库即可，无需注册输入法。用一个不含 `terms.tsv` 的测试目录运行下面的命令。示例用 `private/`，已有个人词表时请换成新的测试目录并复制基础词库。

```powershell
'wozaiyongherdr', 'bangwodakaiherdr' | .\target\release\mixed-query.exe private
```

1. 记下两行输出。空行表示插件没有给出额外候选。在完整输入法中，万象仍能提供自己的候选。
2. 按 README 的本地个性化步骤只加入 `herdr`，不用加入整句。再次运行同一命令，检查能否得到“我在用 herdr”和“帮我打开 herdr”。
3. 再试一句没有用来调权的例子，如 `qingchongqiherdr`。最后移走测试词表，重新运行原命令，检查是否回到第一步的结果。

也可以直接运行 `python -B tools/check.py private/merged_lexicon.bin`。它会在临时目录自动比较基础词库、个人词条、同音词权重和回退结果。

## 怎样报告问题

在 [Issues](https://github.com/Yongzhaooo/rime-mixed-input/issues) 中说明是命令行候选、输入法首选还是实际提交的文字有误。下面是一个可以直接改写的例子。

```text
测试环境    Windows x64，万象 18.4.0，小狼毫 0.17.4
输入步骤    连打 wozhengzaiyongdocker，末尾按一次空格
预期上屏    我正在用 Docker
实际上屏    我正再用 Docker
个人词表    未启用
对照结果    请补充关闭插件后、或仅运行命令行时的输出
```

如果只在特定应用里出现，请补充应用版本和是否切换过焦点。如果只在个人词表下出现，请用虚构名称写出最小词表，附上必要的读音和权重。不要上传真实笔记、输入历史、词库快照或带有私人内容的截图。

## 从哪里读代码

| 你观察到的现象 | 先看这里 |
| --- | --- |
| 导入后词条缺失、重复或读音有误 | [导入工具](tools/prepare.py)和[导入测试](tests/test_prepare.py) |
| 命令行已经切错了中英文边界 | [Rust 候选生成](src/lib.rs)和[解码测试](tools/check.py) |
| 命令行正确，小狼毫的候选顺序不同 | [Lua 翻译器](lua/mixed_input.lua)和[隔离测试](tools/check_weasel.py) |
| 插件加载、会话销毁或内存占用异常 | [Lua 与 Rust 接口](src/lua.rs)和[架构说明](docs/architecture.md) |
