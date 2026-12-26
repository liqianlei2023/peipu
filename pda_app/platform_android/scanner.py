"""Newland AIDC 硬件扫码接入（Android 9+）。

设备端设置一次即可（扫描设置 → 输出模式 → 广播输出）：
    Action      = nlscan.action.SCANNER_RESULT
    条码1 Extra = SCAN_BARCODE1
APP 不再下发任何扫描配置广播，不改动设备「开启扫码」开关，零干扰。

接收实现使用 python-for-android 官方 android.broadcast.BroadcastReceiver：
它内部通过 Java 类 GenericBroadcastReceiver（真正的 BroadcastReceiver 子类）
加独立 HandlerThread 桥接，并支持完整带点的自定义 action；
相比手写 PythonJavaClass 代理，可避免 ART 上「注册成功但 onReceive 不回调」的问题。

诊断：所有注册结果与收到的广播原文写入 kivy Logger 和导出目录下的 scan_diag.log，
现场排障只需查看该文件，界面不显示任何通道提示。
"""

import os
import time
from pathlib import Path
from typing import Callable

LAST_SCAN = {"text": "", "ts": 0.0}
LAST_SOURCE = {"name": "未检测到扫码广播"}

# 新大陆官方 API（Newland Android PDA API Handbook / ScanDemo）
NEWLAND_SCAN_RESULT_ACTION = "nlscan.action.SCANNER_RESULT"

# 首个为新大陆官方字段，其余为兼容兜底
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

# 仅这些明确表示失败的状态才丢弃；其余状态（含空值、ok、1）一律放行
FAIL_STATES = {"fail", "failed", "error", "0", "false", "ng", "no"}
DIAG_FILENAME = "scan_diag.log"
DIAG_MAX_BYTES = 200_000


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
    """记录最近一次扫码来源并写诊断日志，不再占用界面空间。"""
    LAST_SOURCE["name"] = name
    _diag(f"扫码来源：{name}")


def _diag_dir() -> Path | None:
    """诊断日志目录：优先 DTU_DATA_DIR，其次与导出表格同目录（USB 可见）。"""
    base = os.environ.get("DTU_DATA_DIR")
    if base:
        return Path(base)
    try:
        from paths import get_export_dir

        return get_export_dir()
    except Exception:
        return None


def _diag(message: str) -> None:
    """把关键信息同时写到 logcat（Kivy Logger）和本机诊断文件。"""
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {message}"
    try:
        from kivy.logger import Logger

        Logger.info("DTUScan: " + line)
    except Exception:
        print("DTUScan:", line)
    try:
        folder = _diag_dir()
        if folder is None:
            return
        folder.mkdir(parents=True, exist_ok=True)
        log = folder / DIAG_FILENAME
        with log.open("a", encoding="utf-8") as fp:
            fp.write(line + "\n")
        if log.stat().st_size > DIAG_MAX_BYTES:
            log.write_text(line + "\n", encoding="utf-8")
    except Exception:
        pass


def _schedule_on_main(fn: Callable[[], None]) -> None:
    """p4a 广播回调运行在独立 HandlerThread，切回 Kivy 主线程再更新界面。"""
    try:
        from kivy.clock import Clock

        Clock.schedule_once(lambda dt: fn(), 0)
    except Exception:
        fn()


def _describe_extras(intent) -> str:
    """把广播携带的全部字段拼成可读文本，便于一次定位固件差异。"""
    try:
        extras = intent.getExtras()
        if not extras:
            return "(无)"
        parts = []
        for key in extras.keySet().toArray():
            try:
                value = extras.get(key)
            except Exception:
                value = None
            if isinstance(value, bytes):
                value = value.decode("utf-8", "replace")
            parts.append(f"{key}={value}")
        return ", ".join(parts) or "(空)"
    except Exception:
        return "(读取失败)"


def _extract_code(intent) -> str:
    """按官方字段优先提取条码；兼容 String 与 byte[] 等非 String Extra。"""
    for key in EXTRA_KEYS:
        try:
            value = intent.getStringExtra(key)
        except Exception:
            continue
        if value:
            code = str(value).replace("\r", "").replace("\n", "").strip()
            if code:
                return code
    try:
        extras = intent.getExtras()
        if extras:
            for key in EXTRA_KEYS:
                try:
                    value = extras.get(key)
                except Exception:
                    continue
                if value is None:
                    continue
                if isinstance(value, bytes):
                    value = value.decode("utf-8", "replace")
                code = str(value).replace("\r", "").replace("\n", "").strip()
                if code:
                    return code
    except Exception:
        pass
    return ""


def _on_broadcast(context, intent, on_scan: Callable[[str], None]) -> None:
    """处理一条扫码广播，成功后回调 Kivy 主线程的 on_scan。"""
    try:
        action = ""
        try:
            action = str(intent.getAction() or "")
        except Exception:
            pass
        state = ""
        try:
            state = str(intent.getStringExtra("SCAN_STATE") or "").strip().lower()
        except Exception:
            pass
        _diag(f"收到广播 action={action} SCAN_STATE={state or '(无)'} extras={_describe_extras(intent)}")
        if state in FAIL_STATES:
            _diag("判定为失败帧，忽略")
            return
        code = _extract_code(intent)
        if not code:
            _diag("未提取到条码字段，忽略")
            return
        if not dedup_scan(code):
            _diag("重复帧，已去重")
            return
        mark_scan_source(f"广播 · {action or NEWLAND_SCAN_RESULT_ACTION}")
        _schedule_on_main(lambda text=code: on_scan(text))
    except Exception as exc:
        _diag(f"处理广播异常：{exc}")


def install_broadcast_receiver(on_scan: Callable[[str], None]):
    """用 p4a 官方桥接注册广播接收器；返回对象需由调用方强引用持有。

    返回 None 表示注册失败，诊断原因已写入 scan_diag.log。
    """
    try:
        from android.broadcast import BroadcastReceiver as P4ABroadcastReceiver
    except Exception as exc:
        _diag(f"p4a 官方广播模块不可用，无法注册：{exc}")
        return None

    try:
        receiver = P4ABroadcastReceiver(
            lambda ctx, intent: _on_broadcast(ctx, intent, on_scan),
            actions=BROADCAST_ACTIONS,
        )
        receiver.start()
        _diag(f"已通过 p4a 官方 BroadcastReceiver 注册 {len(BROADCAST_ACTIONS)} 个 Action")
        return receiver
    except Exception as exc:
        _diag(f"官方 start() 注册失败：{exc}，尝试 RECEIVER_EXPORTED 降级")
        try:
            from jnius import autoclass

            Context = autoclass("android.content.Context")
            receiver.context.registerReceiver(
                receiver.receiver, receiver.receiver_filter, Context.RECEIVER_EXPORTED
            )
            receiver._is_registered = True
            _diag("RECEIVER_EXPORTED 降级注册成功")
            return receiver
        except Exception as exc2:
            _diag(f"降级注册也失败：{exc2}")
            return None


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
