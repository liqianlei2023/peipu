"""加弹挂丝扫码绑定锭位号 PDA 客户端入口（Python + Kivy，Android 9+）。

打包：在 WSL2/Linux 中执行 buildozer android debug
"""

import os
import sys
import threading
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR / "core"))
sys.path.insert(0, str(APP_DIR / "platform_android"))
sys.path.insert(0, str(APP_DIR / "screens"))

from font_setup import setup_chinese_font

setup_chinese_font()  # 必须在创建任何界面控件之前，覆盖 Kivy 默认字体以支持中文

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.screenmanager import ScreenManager
from kivy.uix.textinput import TextInput

from db import Database
from paths import get_export_dir, request_storage_permission
from scanner import (
    configure_newland_scanner,
    dedup_scan,
    install_broadcast_receiver,
    mark_scan_source,
    show_foreground_notification,
    vibrate,
)
from sync import sync_pending

from screens.login import LoginScreen
from screens.home import HomeScreen
from screens.machine_config import MachineConfigScreen
from screens.user_manage import UserManageScreen
from screens.scan import ScanScreen
from screens.task_detail import TaskDetailScreen
from screens.sync_status import SyncStatusScreen


class BindingApp(App):
    title = "挂丝扫码绑定锭位号"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._wedge_buf = ""
        self._scan_receiver = None
        self._syncing = False
        self.current_user = ""
        self.active_task = None
        self.db: Database | None = None
        self.server_url = ""
        self.sm: ScreenManager | None = None

    def build(self):
        Window.clearcolor = (0.955, 0.965, 0.980, 1)  # 统一浅色背景：配套深色文字与纯色控件
        base = Path(os.environ.get("DTU_DATA_DIR", str(APP_DIR / "data")))
        base.mkdir(parents=True, exist_ok=True)
        self.db = Database(base / "pda.db")
        self.server_url = self.db.get_setting("server_url", "http://192.168.1.100:8000")
        request_storage_permission()  # Android 9 访问公共 Download 目录
        self.export_dir = get_export_dir()

        self.sm = ScreenManager()
        for screen in (
            LoginScreen(name="login"),
            HomeScreen(name="home"),
            MachineConfigScreen(name="machine_config"),
            UserManageScreen(name="user_manage"),
            ScanScreen(name="scan"),
            TaskDetailScreen(name="task_detail"),
            SyncStatusScreen(name="sync_status"),
        ):
            self.sm.add_widget(screen)

        Window.bind(on_key_down=self._on_key_down)
        Clock.schedule_interval(self._auto_sync, 20)
        show_foreground_notification()
        # 强引用持有 receiver，防止 PythonJavaClass 被 GC 回收导致广播静默失效
        self._scan_receiver = install_broadcast_receiver(self.dispatch_scan)
        # 延迟 1 秒下发官方配置，等系统扫描服务就绪；把引擎切到 API 广播输出（模式 3）
        Clock.schedule_once(lambda dt: configure_newland_scanner(), 1.0)
        return self.sm

    # ---------- 键盘模拟模式：全局捕获扫描头输入 ----------
    def _on_key_down(self, window, key, scancode, codepoint, modifiers):
        focused = getattr(Window, "focused_widget", None)
        if isinstance(focused, TextInput):
            self._wedge_buf = ""
            return False

        if key in (40, 13):  # Enter：扫描结束符
            text = self._wedge_buf
            self._wedge_buf = ""
            if text and dedup_scan(text):
                mark_scan_source("键盘模拟")
                self.dispatch_scan(text)
            return False
        if key == 8:  # Backspace
            self._wedge_buf = self._wedge_buf[:-1]
            return False
        if codepoint and len(codepoint) == 1:
            self._wedge_buf += codepoint
        elif 32 <= key <= 126:
            self._wedge_buf += chr(key)
        return False

    def dispatch_scan(self, text: str) -> None:
        """把扫码结果交给当前扫码页处理，并给出震动反馈。"""
        # 仅在扫码页且非暂停状态才处理，避免在其它页面误扫静默绑定到旧任务
        if self.sm.current != "scan":
            return
        screen = self.sm.get_screen("scan")
        if hasattr(screen, "on_scan"):
            if screen.on_scan(text):
                vibrate()

    def _auto_sync(self, dt) -> None:
        if self._syncing or not self.server_url:
            return
        self._syncing = True

        def worker():
            try:
                sync_pending(self.db, self.server_url, self.export_dir)
            except Exception:
                pass
            finally:
                self._syncing = False

        threading.Thread(target=worker, daemon=True).start()

    def logout(self):
        """退出登录 / 切换用户：只清空当前会话，本机任务与扫码数据全部保留。"""
        self.current_user = ""
        self.active_task = None
        self._wedge_buf = ""
        if self.sm:
            home = self.sm.get_screen("home")
            home.operator.text = ""
            scan = self.sm.get_screen("scan")
            scan.task = None
            self.sm.current = "login"

    def on_stop(self):
        if self.db:
            self.db.close()


if __name__ == "__main__":
    BindingApp().run()
