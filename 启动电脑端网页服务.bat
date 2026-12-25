@echo off
setlocal
cd /d "%~dp0server"
if not exist "server.py" (
  echo [错误] 未找到 server\server.py，请确认 server 文件夹与 bat 在同一目录
  pause
  exit /b 1
)
where python >nul 2>nul
if errorlevel 1 (
  echo [错误] 未检测到 python 命令，请先安装 Python 3.10 或更高版本并勾选 Add python.exe to PATH
  pause
  exit /b 1
)
echo 正在启动加弹挂丝扫码绑定表格服务...
echo 启动后在本机浏览器打开 http://127.0.0.1:8000
echo 其他电脑或 PDA 请打开 http://本电脑IP:8000
echo 关闭本窗口即停止服务
python server.py
pause
