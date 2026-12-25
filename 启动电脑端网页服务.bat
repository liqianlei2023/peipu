@echo off
chcp 65001 >nul
cd /d "%~dp0server"
echo 正在启动加弹挂丝扫码绑定表格服务...
echo 启动后在本机浏览器打开 http://127.0.0.1:8000
echo 其他电脑或 PDA 请打开 http://本电脑IP:8000
python server.py
pause
