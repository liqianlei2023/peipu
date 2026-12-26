[app]
title = 挂丝扫码绑定锭位号
package.name = dtubinding
package.domain = com.peipu
source.dir = .
source.include_exts = py,png,jpg,kv,json,ttf,ttc
version = 1.0
requirements = python3,kivy,android,openpyxl,pyjnius
orientation = portrait
fullscreen = 1
android.permissions = INTERNET,ACCESS_NETWORK_STATE,VIBRATE,CAMERA,WRITE_EXTERNAL_STORAGE,READ_EXTERNAL_STORAGE,WAKE_LOCK,FOREGROUND_SERVICE
android.api = 33
android.minapi = 28
android.sdk = 33
android.ndk = 25b
android.archs = arm64-v8a, armeabi-v7a
# 云端/无人值守构建必须为 True：否则 buildozer 会打印 SDK 许可全文并等待键盘输入 y，CI 中直接失败
android.accept_sdk_license = True
p4a.branch = master
# 固定 python-for-android 到 Python 3.11.13 时代的最后一个 master 提交（2025-10，3.14 成为默认之前）。
# 2026 版 p4a 默认 Python 3.14.2，在 GitHub Actions 上会出现 venv 内 pip 文件混版
# （ImportError: cannot import name 'capture_logging'），无法完成纯 Python 模块安装步骤。
p4a.commit = 3762c88c56e3443efb8eba2a02a2604b680240fd

[buildozer]
log_level = 2
warn_on_root = 1
