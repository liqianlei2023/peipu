"""Newland AIDC 硬件扫码接入（Android 9+）。

主通道：新大陆官方「API 广播」模式（模式 3）。
App 启动时通过 ACTION_BAR_SCANCFG 主动把扫描引擎切到 API 广播输出，
再监听官方广播 nlscan.action.SCANNER_RESULT，从 SCAN_BARCODE1 取条码。
不依赖设备出厂设置、输入焦点或 Kivy/SDL2 的键盘事件，避免「有滴声但无数据」。

兼容通道：
- 键盘模拟模式（模式 2）：由 Kivy 层 Window.on_key_down 捕获键盘输入 + 回车。
- 其它厂商广播 action：保留常见兼容项，便于外接或换机时排障。

摄像头扫码作为备用（需集成解码库并动态申请 CAMERA 权限，本临时方案默认走硬件扫描头）。
"""

import time
from typing import Callable

LAST_SCAN = {"text": "", "ts": 0.0}
LAST_SOURCE = {"name": "待检测（已启用新大陆官方广播）"}

# 新大陆官方 API（Newland Android PDA API Handbook / ScanDemo）
NEWLAND_SCAN_RESULT_ACTION = "nlscan.action.SCANNER_RESULT"
NEWLAND_SCAN_CFG_ACTION = "ACTION_BAR_SCANCFG"
NEWLAND_SCAN_MODE_API = 3  # 1=填入EditText(出厂默认) 2=模拟键盘 3=API广播

BROADCAST_ACTIONS = [
    NEWLAND_SCAN_RESULT_ACTION,
    "com.newland.scanner.action.SCAN_RESULT",
    "android.intent.action.SCANRESULT",
    "com.symbol.datawedge.api.RESULT_ACTION",
]
EXTRA_KEYS = [
    "SCAN_BARCODE1",
    "SCAN_BARCODE2",
    "barcode",
    "data",
    "scannerdata",
    "value",
    "code",
    "android.intent.extra.TEXT",
]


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


def mark_scan_source(name: str) -> None:
    """记录最近一次扫码来源，供扫码页提示与现场排障。"""
    LAST_SOURCE["name"] = name


def _schedule_on_main(fn: Callable[[], None]) -> None:
    """Android 广播回调运行在系统主线程，切回 Kivy 主线程再更新界面。"""
    try:
        from kivy.clock import Clock

        Clock.schedule_once(lambda dt: fn(), 0)
    except Exception:
        fn()


def configure_newland_scanner() -> bool:
    """下发新大陆官方配置广播，把扫描引擎切到 API 广播输出（模式 3）。

    严格遵循官方手册：
    - ACTION_BAR_SCANCFG 一次最多 3 个参数，这里只发 1 个（EXTRA_SCAN_MODE=3）；
    - 绝不发送 EXTRA_SCAN_POWER，避免改动设备「开启扫码」总开关；
    设备端已勾选开启扫码时，本广播只切换输出方式，不会关闭扫描引擎。
    非 Android 环境静默返回 False。
    """
    try:
        from jnius import autoclass

        Intent = autoclass("android.content.Intent")
        context = autoclass("org.kivy.android.PythonActivity").mActivity
        intent = Intent(NEWLAND_SCAN_CFG_ACTION)
        intent.putExtra("EXTRA_SCAN_MODE", NEWLAND_SCAN_MODE_API)
        context.sendBroadcast(intent)
        return True
    except Exception:
        return False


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


def install_broadcast_receiver(on_scan: Callable[[str], None]):
    """注册 Android 广播接收器（仅 Android 环境生效）。

    返回值必须由调用方长期持有，否则 PythonJavaClass 可能被 GC 回收导致漏收广播。
    """
    try:
        from jnius import autoclass, PythonJavaClass, java_method

        IntentFilter = autoclass("android.content.IntentFilter")
        Context = autoclass("android.content.Context")
        context = autoclass("org.kivy.android.PythonActivity").mActivity

        class ScanReceiver(PythonJavaClass):
            __javainterfaces__ = ["android/content/BroadcastReceiver"]

            @java_method("(Landroid/content/Context;Landroid/content/Intent;)V")
            def onReceive(self, ctx, intent):
                try:
                    # 新大陆广播带 SCAN_STATE（ok/fail）：失败帧不处理
                    try:
                        state = intent.getStringExtra("SCAN_STATE")
                    except Exception:
                        state = None
                    if state is not None and str(state).lower() != "ok":
                        return
                    for key in EXTRA_KEYS:
                        try:
                            value = intent.getStringExtra(key)
                        except Exception:
                            continue
                        if not value:
                            continue
                        code = str(value).replace("\r", "").replace("\n", "").strip()
                        if code and dedup_scan(code):
                            action = ""
                            try:
                                action = str(intent.getAction() or "")
                            except Exception:
                                pass
                            mark_scan_source(f"广播 · {action or NEWLAND_SCAN_RESULT_ACTION}")
                            _schedule_on_main(lambda text=code: on_scan(text))
                            return
                except Exception:
                    return

        receiver = ScanReceiver()
        for action in BROADCAST_ACTIONS:
            filt = IntentFilter(action)
            try:
                if hasattr(Context, "RECEIVER_EXPORTED"):  # Android 13+ 必须显式声明
                    context.registerReceiver(receiver, filt, Context.RECEIVER_EXPORTED)
                else:
                    context.registerReceiver(receiver, filt)
            except Exception:
                try:
                    context.registerReceiver(receiver, filt, 2)
                except Exception:
                    pass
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
