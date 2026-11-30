# 参与贡献

可以先从带 `good first issue` 的 Issue 入手。改动前先在 Issue 描述要修复的现象和复现步骤，PR 请注明测试、适用的应用版本及当前验证限制。参与本项目即表示遵守 [行为准则](CODE_OF_CONDUCT.md)。

在 Windows PowerShell 使用 Python 3.11 或 3.12。单元测试运行模拟界面，不用接入真机。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements.lock.txt -r requirements-dev.lock.txt
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m build --no-isolation
```

改动依赖时同时更新对应的依赖声明和锁文件，保留校验哈希。新增界面测试优先用形状、文案和金额均可公开的虚构数据。提交前清除设备序列号、账号信息、日志和实机截图。

维护者发布时先更新版本与 [变更记录](CHANGELOG.md)，待默认分支检查通过后再打同版本的 Git 标签并创建 Release。
