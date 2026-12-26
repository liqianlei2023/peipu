"""新大陆官方扫码广播接入自测（用假 jnius / p4a 广播桥接模拟 Android 环境）。"""

import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pda_app" / "platform_android"))

import scanner


class FakeIntent:
    def __init__(self, action=None):
        self.action = action
        self.extras = {}

    def putExtra(self, key, value):
        self.extras[key] = value
        return self

    def getStringExtra(self, key):
        value = self.extras.get(key)
        return value if isinstance(value, str) else None

    def getAction(self):
        return self.action

    def getExtras(self):
        return FakeBundle(self.extras)


class FakeBundle:
    def __init__(self, data):
        self.data = data

    def keySet(self):
        return types.SimpleNamespace(toArray=lambda: list(self.data.keys()))

    def get(self, key):
        return self.data.get(key)


class FakeIntentFilter:
    def __init__(self):
        self.actions = []

    def addAction(self, action):
        self.actions.append(action)


class FakeContext:
    RECEIVER_EXPORTED = 2
    VIBRATOR_SERVICE = "vibrator"

    def __init__(self):
        self.registered = []
        self.broadcasts = []

    def registerReceiver(self, *args):
        self.registered.append(args)

    def sendBroadcast(self, intent):
        self.broadcasts.append(intent)


class FakeActivity:
    mActivity = FakeContext()


class FakeP4ABroadcastReceiver:
    """模拟 python-for-android 官方 android.broadcast.BroadcastReceiver 桥接。"""

    instances = []
    fail_start = False

    def __init__(self, callback, actions=None, categories=None):
        self.callback = callback
        self.actions = actions or []
        self.context = FakeActivity.mActivity
        self.receiver = object()
        self.receiver_filter = FakeIntentFilter()
        for action in self.actions:
            self.receiver_filter.addAction(action)
        self.started = False
        FakeP4ABroadcastReceiver.instances.append(self)

    def start(self):
        if self.fail_start:
            raise RuntimeError("SecurityException: RECEIVER_EXPORTED required")
        self.started = True
        self.context.registerReceiver(self.receiver, self.receiver_filter, None, object())


def make_jnius():
    classes = {
        "android.content.Context": FakeContext,
        "org.kivy.android.PythonActivity": FakeActivity,
    }
    mod = types.ModuleType("jnius")
    mod.autoclass = lambda name: classes[name]
    return mod


def make_clock():
    kivy = types.ModuleType("kivy")
    clock = types.ModuleType("kivy.clock")
    logger = types.ModuleType("kivy.logger")
    logger.Logger = types.SimpleNamespace(info=lambda msg: None)

    class Clock:
        @staticmethod
        def schedule_once(fn, timeout=0):
            fn(None)

    clock.Clock = Clock
    kivy.clock = clock
    kivy.logger = logger
    return kivy, clock, logger


class TestNewlandScanner(unittest.TestCase):
    def setUp(self):
        scanner.LAST_SCAN.update({"text": "", "ts": 0.0})
        scanner.LAST_SOURCE["name"] = "未检测到扫码广播"
        FakeP4ABroadcastReceiver.instances = []
        self._tmp = tempfile.TemporaryDirectory()
        self._saved_env = os.environ.get("DTU_DATA_DIR")
        os.environ["DTU_DATA_DIR"] = self._tmp.name
        self._saved_modules = {
            k: sys.modules.get(k)
            for k in ("jnius", "kivy", "kivy.clock", "kivy.logger", "android", "android.broadcast")
        }
        sys.modules["jnius"] = make_jnius()
        kivy, clock, logger = make_clock()
        sys.modules["kivy"] = kivy
        sys.modules["kivy.clock"] = clock
        sys.modules["kivy.logger"] = logger
        android = types.ModuleType("android")
        broadcast = types.ModuleType("android.broadcast")
        broadcast.BroadcastReceiver = FakeP4ABroadcastReceiver
        android.broadcast = broadcast
        sys.modules["android"] = android
        sys.modules["android.broadcast"] = broadcast
        FakeActivity.mActivity = FakeContext()

    def tearDown(self):
        if self._saved_env is None:
            os.environ.pop("DTU_DATA_DIR", None)
        else:
            os.environ["DTU_DATA_DIR"] = self._saved_env
        self._tmp.cleanup()
        for key, value in self._saved_modules.items():
            if value is None:
                sys.modules.pop(key, None)
            else:
                sys.modules[key] = value

    def test_official_action_and_extra_no_config_broadcast(self):
        """监听新大陆官方 Action/字段，且 APP 不下发任何设备配置广播。"""
        self.assertEqual(scanner.BROADCAST_ACTIONS[0], "nlscan.action.SCANNER_RESULT")
        self.assertEqual(scanner.EXTRA_KEYS[0], "SCAN_BARCODE1")
        self.assertFalse(hasattr(scanner, "configure_newland_scanner"))
        self.assertFalse(hasattr(scanner, "NEWLAND_SCAN_CFG_ACTION"))

    def test_buildozer_includes_android_module(self):
        """打包依赖必须显式包含 android，否则真机缺少 android.broadcast 模块。"""
        spec = (ROOT / "pda_app" / "buildozer.spec").read_text(encoding="utf-8")
        req_line = next(line for line in spec.splitlines() if line.startswith("requirements ="))
        self.assertIn("android", [x.strip() for x in req_line.split("=", 1)[1].split(",")])

    def test_registers_via_p4a_bridge(self):
        """必须通过 p4a 官方桥接注册，且包含官方 Action。"""
        receiver = scanner.install_broadcast_receiver(lambda text: None)
        self.assertIsNotNone(receiver)
        self.assertEqual(len(FakeP4ABroadcastReceiver.instances), 1)
        br = FakeP4ABroadcastReceiver.instances[0]
        self.assertTrue(br.started)
        self.assertIn("nlscan.action.SCANNER_RESULT", br.actions)
        registered = FakeActivity.mActivity.registered
        self.assertEqual(len(registered), 1)
        self.assertIn("nlscan.action.SCANNER_RESULT", registered[0][1].actions)
        self.assertEqual(FakeActivity.mActivity.broadcasts, [])
        log = (Path(self._tmp.name) / scanner.DIAG_FILENAME).read_text(encoding="utf-8")
        self.assertIn("p4a 官方 BroadcastReceiver", log)

    def test_start_failure_falls_back_to_exported_flag(self):
        """Android 13+ 缺 flag 导致 start() 失败时，降级用 RECEIVER_EXPORTED 注册。"""
        FakeP4ABroadcastReceiver.fail_start = True
        try:
            ok = scanner.install_broadcast_receiver(lambda text: None)
        finally:
            FakeP4ABroadcastReceiver.fail_start = False
        self.assertIsNotNone(ok)
        registered = FakeActivity.mActivity.registered[-1]
        self.assertEqual(len(registered), 3)
        self.assertEqual(registered[2], FakeContext.RECEIVER_EXPORTED)

    def test_delivers_barcode_skips_fail_state_and_dedups(self):
        """失败帧忽略，ok 帧或无状态帧都能送达回调，重复帧去重。"""
        got = []
        scanner.install_broadcast_receiver(got.append)
        callback = FakeP4ABroadcastReceiver.instances[0].callback

        fail_intent = FakeIntent("nlscan.action.SCANNER_RESULT")
        fail_intent.putExtra("SCAN_STATE", "fail")
        fail_intent.putExtra("SCAN_BARCODE1", "P4015-368dt/288F-L3-39#-11-2026/12/20/06")
        callback(FakeActivity.mActivity, fail_intent)
        self.assertEqual(got, [])

        ok_intent = FakeIntent("nlscan.action.SCANNER_RESULT")
        ok_intent.putExtra("SCAN_STATE", "ok")
        ok_intent.putExtra("SCAN_BARCODE1", "P4015-368dt/288F-L3-39#-11-2026/12/20/06\r\n")
        callback(FakeActivity.mActivity, ok_intent)
        self.assertEqual(got, ["P4015-368dt/288F-L3-39#-11-2026/12/20/06"])
        self.assertIn("nlscan.action.SCANNER_RESULT", scanner.LAST_SOURCE["name"])

        # 去重
        callback(FakeActivity.mActivity, ok_intent)
        self.assertEqual(len(got), 1)

        # 无 SCAN_STATE 字段时也应放行（避免固件不带状态导致丢帧）
        scanner.LAST_SCAN.update({"text": "", "ts": 0.0})
        no_state = FakeIntent("nlscan.action.SCANNER_RESULT")
        no_state.putExtra("SCAN_BARCODE1", "P4015-368dt/288F-L3-39#-11-2026/12/20/12")
        callback(FakeActivity.mActivity, no_state)
        self.assertEqual(got[-1], "P4015-368dt/288F-L3-39#-11-2026/12/20/12")

    def test_byte_array_extra_and_diagnostic_log(self):
        """条码以 byte[] 携带或全部字段异常时，能兜底提取并记录诊断日志。"""
        got = []
        scanner.install_broadcast_receiver(got.append)
        callback = FakeP4ABroadcastReceiver.instances[0].callback

        intent = FakeIntent("nlscan.action.SCANNER_RESULT")
        intent.putExtra("SCAN_BARCODE1", b"P4015-368dt/288F-L3-39#-11-2026/12/20/07")
        intent.putExtra("SCAN_STATE", "ok")
        callback(FakeActivity.mActivity, intent)
        self.assertEqual(got, ["P4015-368dt/288F-L3-39#-11-2026/12/20/07"])

        log = (Path(self._tmp.name) / scanner.DIAG_FILENAME).read_text(encoding="utf-8")
        self.assertIn("收到广播 action=nlscan.action.SCANNER_RESULT", log)
        self.assertIn("SCAN_BARCODE1=", log)


if __name__ == "__main__":
    unittest.main(verbosity=2)
