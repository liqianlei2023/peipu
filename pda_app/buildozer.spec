[app]
title = 挂丝扫码绑定锭位号
package.name = dtubinding
package.domain = com.peipu
source.dir = .
source.include_exts = py,png,jpg,kv,json,ttf,ttc
version = 1.0
requirements = python3,kivy,openpyxl,pyjnius
orientation = portrait
fullscreen = 1
android.permissions = INTERNET,ACCESS_NETWORK_STATE,VIBRATE,CAMERA,WRITE_EXTERNAL_STORAGE,READ_EXTERNAL_STORAGE,WAKE_LOCK,FOREGROUND_SERVICE
android.api = 33
android.minapi = 28
android.sdk = 33
android.ndk = 25b
android.archs = arm64-v8a, armeabi-v7a
android.keystore = false
p4a.branch = master

[buildozer]
log_level = 2
warn_on_root = 1
