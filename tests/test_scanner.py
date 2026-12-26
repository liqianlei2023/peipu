"""新大陆官方扫码广播接入自测（用假 jnius/Kivy 模拟 Android 环境）。"""

import sys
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
        return self.extras.get(key)

    def getAction(self):
        return self.action


class FakeIntentFilter:
    def __init__(self, action):
        self.action = action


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


def make_jnius(with_exported=True):
    context_cls = FakeContext if with_exported else type("LegacyContext", (), {
        "VIBRATOR_SERVICE": "vibrator",
        "__init__": FakeContext.__init__,
        "registerReceiver": FakeContext.registerReceiver,
        "sendBroadcast": FakeContext.sendBroadcast,
    })
    classes = {
        "android.content.Intent": FakeIntent,
        "android.content.IntentFilter": FakeIntentFilter,
        "android.content.Context": context_cls,
        "org.kivy.android.PythonActivity": FakeActivity,
    }
    mod = types.ModuleType("jnius")
    mod.autoclass = lambda name: classes[name]
    mod.PythonJavaClass = type("PythonJavaClass", (), {})
    mod.java_method = lambda sig: (lambda fn: fn)
    return mod


def make_clock():
    kivy = types.ModuleType("kivy")
    clock = types.ModuleType("kivy.clock")

    class Clock:
        @staticmethod
        def schedule_once(fn, timeout=0):
            fn(None)

    clock.Clock = Clock
    kivy.clock = clock
    return kivy, clock


class TestNewlandScanner(unittest.TestCase):
    def setUp(self):
        scanner.LAST_SCAN.update({"text": "", "ts": 0.0})
        scanner.LAST_SOURCE["name"] = "待检测"
        self._saved_modules = {k: sys.modules.get(k) for k in ("jnius", "kivy", "kivy.clock")}
        sys.modules["jnius"] = make_jnius()
        kivy, clock = make_clock()
        sys.modules["kivy"] = kivy
        sys.modules["kivy.clock"] = clock
        FakeActivity.mActivity = FakeContext()

    def tearDown(self):
        for key, value in self._saved_modules.items():
            if value is None:
                sys.modules.pop(key, None)
            else:
                sys.modules[key] = value

    def test_official_action_and_extra(self):
        """必须使用新大陆官方广播 Action 与数据字段。"""
        self.assertEqual(scanner.BROADCAST_ACTIONS[0], "nlscan.action.SCANNER_RESULT")
        self.assertEqual(scanner.EXTRA_KEYS[0], "SCAN_BARCODE1")
        self.assertEqual(scanner.NEWLAND_SCAN_CFG_ACTION, "ACTION_BAR_SCANCFG")
        self.assertEqual(scanner.NEWLAND_SCAN_MODE_API, 3)

    def test_configure_switches_to_api_mode(self):
        """启动配置广播必须把扫描引擎切到 API 广播输出（模式 3）。"""
        self.assertTrue(scanner.configure_newland_scanner())
        sent = FakeActivity.mActivity.broadcasts
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0].action, "ACTION_BAR_SCANCFG")
        self.assertEqual(sent[0].extras["EXTRA_SCAN_POWER"], 1)
        self.assertEqual(sent[0].extras["EXTRA_SCAN_MODE"], 3)
        self.assertEqual(sent[0].extras["EXTRA_SCAN_AUTOENT"], 0)

    def test_receiver_registers_official_action_and_android13_flags(self):
        receiver = scanner.install_broadcast_receiver(lambda text: None)
        self.assertIsNotNone(receiver)
        registered = FakeActivity.mActivity.registered
        self.assertTrue(any(args[1].action == "nlscan.action.SCANNER_RESULT" for args in registered))
        self.assertTrue(all(len(args) == 3 and args[2] == 2 for args in registered))

    def test_receiver_falls_back_on_android9(self):
        sys.modules["jnius"] = make_jnius(with_exported=False)
        receiver = scanner.install_broadcast_receiver(lambda text: None)
        self.assertIsNotNone(receiver)
        self.assertTrue(all(len(args) == 2 for args in FakeActivity.mActivity.registered))

    def test_receiver_delivers_barcode_and_skips_fail_state(self):
        got = []
        receiver = scanner.install_broadcast_receiver(got.append)
        # 找到动态注册的 BroadcastReceiver 实例
        reg = FakeActivity.mActivity.registered[0]
        self.assertEqual(reg[1].action, "nlscan.action.SCANNER_RESULT")

        fail_intent = FakeIntent("nlscan.action.SCANNER_RESULT")
        fail_intent.putExtra("SCAN_STATE", "fail")
        fail_intent.putExtra("SCAN_BARCODE1", "P4015-368dt/288F-L3-39#-11-2026/12/20/06")
        receiver.onReceive(FakeActivity.mActivity, fail_intent)
        self.assertEqual(got, [])

        ok_intent = FakeIntent("nlscan.action.SCANNER_RESULT")
        ok_intent.putExtra("SCAN_STATE", "ok")
        ok_intent.putExtra("SCAN_BARCODE1", "P4015-368dt/288F-L3-39#-11-2026/12/20/06\r\n")
        receiver.onReceive(FakeActivity.mActivity, ok_intent)
        self.assertEqual(got, ["P4015-368dt/288F-L3-39#-11-2026/12/20/06"])
        self.assertIn("nlscan.action.SCANNER_RESULT", scanner.LAST_SOURCE["name"])

        # 35ms 内重复同码去重
        receiver.onReceive(FakeActivity.mActivity, ok_intent)
        self.assertEqual(len(got), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
