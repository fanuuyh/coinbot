# 第三方依赖和素材

运行依赖由包管理器安装。源码、wheel 和发行附件不重新分发依赖的 wheel、Android SDK Platform-Tools 或第三方应用安装包。每个依赖仍按其自带许可证和声明使用。

| 许可 | `requirements.lock.txt` 中的运行依赖 |
| --- | --- |
| MIT | adbutils、blinker、charset-normalizer、PyYAML、uiautomator2、urllib3 |
| MIT-CMU | Pillow |
| BSD-2-Clause | decorator |
| BSD-3-Clause | Click、Flask、idna、itsdangerous、Jinja2、lxml、MarkupSafe、Werkzeug |
| Apache-2.0 | deprecation、Requests、retry2 |
| Apache-2.0 OR BSD-2-Clause | packaging |
| MPL-2.0 | certifi |

上表以发行构建所安装包的许可证和元数据为依据。个别依赖的二进制发行包含其他组件，例如 Pillow 的图像库和 lxml 的 XML 库。相关许可与声明随各自的 Python 包分发。开发依赖仅用于测试、扫描和构建，固定版本见 `requirements-dev.lock.txt`。

快捷方式图标由 `make_icon.py` 绘制几何图形生成。工作台演示图由本项目界面和虚构数据生成。应用名称只用于标识支持的任务入口。没有使用第三方应用截图、标志、字体文件或实机数据作为发行素材。
