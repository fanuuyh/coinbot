@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if not defined COINBOT_CONFIG (
    set "COINBOT_CONFIG=config.yaml"
    if not exist "config.yaml" (
        copy "config.example.yaml" "config.yaml" >nul || exit /b 2
        echo 已创建 config.yaml。填写 adb devices -l 显示的序列号并启用设备后，再运行 start.bat。
        pause
        exit /b 2
    )
)
if not exist "%COINBOT_CONFIG%" (
    echo 找不到 COINBOT_CONFIG 指定的文件。
    pause
    exit /b 2
)
if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv || exit /b 1
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --require-hashes -q -r requirements.lock.txt || exit /b 1
".venv\Scripts\python.exe" run.py run %*
exit /b %ERRORLEVEL%
