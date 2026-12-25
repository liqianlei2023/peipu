"""Newland AIDC 硬件扫码接入（Android 9+）。

支持两种模式，按现场设备设置选用：
1. 键盘模拟模式（推荐，零 SDK 依赖）：扫描引擎把条码当作键盘输入 + 回车。
   由 Kivy 层的 Window.on_key_down 统一捕获，不依赖输入框焦点，避免漏码。
2. 广播模式：通过 pyjnius 注册 BroadcastReceiver，按设备配置的 action 接收。
   常见 Newland action 见 BROADCAST_ACTIONS，可在机台设置中扩充。

摄像头扫码作为备用（需安装zxing/camera 权限，本临时方案默认走硬件扫描头）。
"""

import time
from typing import Callable

LAST_SCAN = {"text": "", "ts": 0.0}
BROADCAST_ACTIONS = [
    "com.newland.scanner.action.SCAN_RESULT",
    "android.intent.action.SCANRESULT",
    "com.symbol.datawedge.api.RESULT_ACTION",
]
EXTRA_KEYS = ["barcode", "data", "scannerdata", "value", "code"]


def dedup_scan(text: str, interval: float = 0.35) -> bool:
    """键盘模拟与广播双路同时启用时做去重；返回 True 表示应处理本次扫描。"""
    text = (text or "").strip()
    if not text:
        return False
    now = time.time()
    if text == LAST_SCAN["text"] and now - LAST_SCAN["ts"] < interval:
        return False
    LAST_SCAN["text"] = text
    LAST_SCAN["ts"] = now
    return True


def vibrate(duration_ms: int = 120) -> None:
    """扫码成功触觉反馈；非 Android 环境静默忽略。"""
    try:
        from jnius import autoclass

        context = autoclass("org.kivy.android.PythonActivity").mActivity
        vibrator = context.getSystemService(context.VIBRATOR_SERVICE)
        if vibrator:
            vibrator.vibrate(duration_ms)
    except Exception:
        pass


def install_broadcast_receiver(on_scan: Callable[[str], None]) -> None:
    """注册 Android 广播接收器（仅 Android 环境生效，需现场确认 action）。"""
    try:
        from jnius import autoclass, PythonJavaClass, java_method

        IntentFilter = autoclass("android.content.IntentFilter")
        context = autoclass("org.kivy.android.PythonActivity").mActivity

        class ScanReceiver(PythonJavaClass):
            __javainterfaces__ = ["android/content/BroadcastReceiver"]

            @java_method("(Landroid/content/Context;Landroid/content/Intent;)V")
            def onReceive(self, ctx, intent):
                for key in EXTRA_KEYS:
                    try:
                        value = intent.getStringExtra(key)
                        if value and dedup_scan(value):
                            on_scan(value)
                            return
                    except Exception:
                        continue

        receiver = ScanReceiver()
        for action in BROADCAST_ACTIONS:
            context.registerReceiver(receiver, IntentFilter(action))
        return receiver
    except Exception:
        return None


def show_foreground_notification(title: str = "挂丝扫码服务", text: str = "离线保存与自动上传运行中") -> None:
    """常驻通知，降低 Android 9 后台限制导致自动上传中断的概率。"""
    try:
        from jnius import autoclass

        context = autoclass("org.kivy.android.PythonActivity").mActivity
        Notification = autoclass("android.app.Notification")
        NotificationChannel = autoclass("android.app.NotificationChannel")
        NotificationManager = autoclass("android.app.NotificationManager")
        PendingIntent = autoclass("android.app.PendingIntent")
        Intent = autoclass("android.content.Intent")
        manager = context.getSystemService(context.NOTIFICATION_SERVICE)
        channel_id = "dtu_binding_sync"
        if manager and hasattr(NotificationManager, "IMPORTANCE_LOW"):
            channel = NotificationChannel(channel_id, title, NotificationManager.IMPORTANCE_LOW)
            manager.createNotificationChannel(channel)
        intent = PendingIntent.getActivity(context, 0, Intent(context, context.getClass()), 0)
        builder = Notification.Builder(context, channel_id) if manager else Notification.Builder(context)
        builder.setContentTitle(title).setContentText(text).setSmallIcon(
            context.getApplicationInfo().icon
        ).setContentIntent(intent).setOngoing(True)
        if manager:
            manager.notify(1001, builder.build())
    except Exception:
        pass
