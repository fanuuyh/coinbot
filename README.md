# 金币任务工作台

CoinBot 是一个 Windows 本地工作台。它通过 USB 和 ADB 在 Android 手机上编排签到、宝箱、看视频以及应用内奖励广告，在浏览器中显示每台设备的进度和已核实到账。每台手机可以单独暂停或恢复。

![工作台演示截图，所有设备和金额均为示例](docs/workbench-demo.png)

*截图来自工作台的模拟数据。设备、截图内容和金额均为示例。*

## 快速开始

1. 安装 Windows 10 或 11 上的 Python 3.11 或 3.12，并把 Google 的 [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools) 加入 PATH。
2. 用 USB 连接手机，在手机上启用并授权 USB 调试。运行 `adb devices -l`，确认设备状态为 `device`。
3. 把 `config.example.yaml` 复制为 `config.yaml`。将示例序列号换成自己的设备序列号，设置 `enabled: true`，可按同样格式添加其他设备。
4. 双击 `start.bat`，或在 PowerShell 运行 `./start.bat`。脚本会创建本地 Python 虚拟环境并安装锁定版本的依赖。浏览器访问 [本机工作台](http://127.0.0.1:18765)。

首次执行 `start.bat` 时，如果缺少配置，脚本会复制示例。填写并启用设备后再次启动。退出时可在工作台点「全部停止」，或者运行 `stop.bat`。

准备好依赖后，也可以使用命令行检查连接或试跑一个应用。观察模式会打开应用和读取界面，但不会领取、滑动或点击应用界面。

```powershell
.\.venv\Scripts\python.exe run.py doctor
.\.venv\Scripts\python.exe run.py run --observe --apps douyin_lite
```

## 配置与任务顺序

| 设置 | 作用 |
| --- | --- |
| `devices` | 本地设备序列号、显示别名和启用状态 |
| `apps` 与 `schedule.app_order` | 应用开关和轮转顺序 |
| `budget.per_app_seconds` 或应用的 `minutes` | 单个应用的时间预算 |
| `schedule.rounds` | 示例默认跑一轮。设置为 `0` 并启用 `repeat_ads_only` 时，先跑每日任务，再轮转广告任务 |
| `runtime.dashboard_port` | 本机看板端口，默认 `18765` |
| `runtime.screenshot_on_error` | 是否在异常或安全暂停时保留记录截图 |

每日任务包括签到、检查可开的宝箱及优先执行看视频。单次「看广告得金币」核实少于 10 金币后，本次运行跳过该设备上该应用的这项任务。未核实到账的记录显示在「待核实」。持续模式会在跨日后的下一次应用切换时重新安排每日任务。

`--config` 可以指定配置路径，也可参照 `.env.example` 在 shell 设置 `COINBOT_CONFIG`。例如在 PowerShell 运行 `$env:COINBOT_CONFIG = 'config.local.yaml'`。脚本直接读环境变量，配置文件仍使用 YAML。

## 常见问题

- **设备显示 `unauthorized` 或 `offline`**。解锁手机确认 USB 调试授权，检查数据线和 USB 模式后再运行 `adb devices -l`。
- **界面上有任务，工作台找不到**。活动入口和文案因应用版本、设备和账号而异。运行观察模式检查当前页面，提 Issue 时附最少且脱敏的复现信息。
- **看到了领取回执，为什么显示待核实**。工作台读取前后余额，确认余额变化稳定后才计入「本次到账」。
- **需要人工验证**。工作台会暂停该设备。请在手机上检查应用提示，处理后通过看板恢复。
- **端口已占用**。修改 `runtime.dashboard_port`，启动、访问和停止时使用同一份配置。
- **可以容器运行吗**。发布版使用 Windows 脚本启动。USB 调试和 Windows 屏幕文字识别由宿主机提供。

## 维护和支持

项目按需维护，适合自行部署和调试。普通问题与功能建议请提交 [GitHub Issue](https://github.com/fanuuyh/coinbot/issues)，安全问题按 [SECURITY.md](SECURITY.md) 报告。参与开发请看 [CONTRIBUTING.md](CONTRIBUTING.md)。

项目源码和自制素材采用 [MIT 许可证](LICENSE)。安装的依赖及素材来源见 [第三方说明](THIRD_PARTY_NOTICES.md)。另见 [本地数据和遥测](PRIVACY.md) 与 [变更记录](CHANGELOG.md)。
