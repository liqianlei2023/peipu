"""同步状态页：服务器地址设置、待上传列表、手动立即同步。"""

import threading

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView

from base import (
    PAD, SUCCESS, TEXT_SUB, app, card_box, header, left_label,
    make_button, make_input, section_label, show_message,
)
from sync import sync_pending


class SyncStatusScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        root = BoxLayout(orientation="vertical", padding=0, spacing=0)
        root.add_widget(header("同步状态", subtitle="联网自动上传", back_to="home"))

        scroll = ScrollView()
        body = BoxLayout(orientation="vertical", padding=PAD, spacing=PAD, size_hint_y=None)
        body.bind(minimum_height=body.setter("height"))
        scroll.add_widget(body)
        root.add_widget(scroll)

        url_card = card_box(padding=dp(14), spacing=dp(8))
        url_card.add_widget(section_label("电脑端服务器地址（同一局域网）"))
        self.url = make_input(text="http://192.168.1.100:8000", font_size="17sp")
        url_card.add_widget(self.url)
        url_card.add_widget(make_button("保存地址", self.save_url))
        body.add_widget(url_card)

        info_card = card_box(padding=dp(14), spacing=dp(8))
        info_card.add_widget(section_label("同步概况"))
        self.info = left_label("", height=dp(170), font_size="15sp")
        info_card.add_widget(self.info)
        info_card.add_widget(make_button("立即同步", self.sync_now, bg=SUCCESS))
        body.add_widget(info_card)
        self.add_widget(root)

    def on_enter(self):
        self.url.text = app().server_url
        self.refresh()

    def refresh(self):
        tasks = app().db.list_tasks()
        pending = [t for t in tasks if t["sync_status"] == "pending"]
        uploaded = [t for t in tasks if t["sync_status"] == "uploaded"]
        self.info.text = (
            f"服务器：{app().server_url or '未设置'}\n"
            f"待上传：{len(pending)} 张    已上传：{len(uploaded)} 张\n"
            f"自动同步：联网后每 20 秒检查一次\n"
            + ("\n待上传任务：\n" + "\n".join(
                f"  · {t['machine_code']} {t['created_at']}（{t['status']}）" for t in pending[:8]
            ) if pending else "")
        )

    def save_url(self, *_ , show_tip=True):
        url = self.url.text.strip().rstrip("/")
        if not url.startswith("http://") and not url.startswith("https://"):
            show_message("提示", "服务器地址应以 http:// 开头，例如 http://192.168.1.100:8000")
            return False
        app().server_url = url
        app().db.set_setting("server_url", url)
        self.refresh()
        if show_tip:
            show_message("已保存", f"服务器地址已设为：{url}", bg=SUCCESS)
        return True

    def sync_now(self, *_):
        if not self.save_url(show_tip=False):
            return

        def worker():
            res = sync_pending(app().db, app().server_url, app().export_dir)
            msg = f"上传成功 {res['success']} 张，失败 {res['failed']} 张"
            if res["errors"]:
                msg += "\n" + "\n".join(res["errors"][:3])
            Clock.schedule_once(lambda dt: (self.refresh(), show_message("同步结果", msg,
                                                                         bg=SUCCESS if not res["failed"] else (0.86, 0.25, 0.25, 1))), 0)

        threading.Thread(target=worker, daemon=True).start()
