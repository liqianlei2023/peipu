"""任务详情与导出页：一台机一张表，导出 Excel/CSV 并上传。"""

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView

from base import (
    GAP, MUTED, PAD, SUCCESS, TEXT_SUB, app, card_box, header, left_label,
    make_button, section_label, show_message,
)
from exporter import export_csv, export_excel, export_table
from sync import upload_task


class TaskDetailScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        root = BoxLayout(orientation="vertical", padding=0, spacing=0)
        self.bar = header("任务详情与导出", subtitle="一机一表", back_to="home")
        root.add_widget(self.bar)

        scroll = ScrollView()
        body = BoxLayout(orientation="vertical", padding=PAD, spacing=PAD, size_hint_y=None)
        body.bind(minimum_height=body.setter("height"))
        scroll.add_widget(body)
        root.add_widget(scroll)

        info_card = card_box(padding=dp(14), spacing=dp(6))
        info_card.add_widget(section_label("任务汇总"))
        self.info = left_label("", height=dp(160), font_size="15sp")
        info_card.add_widget(self.info)
        body.add_widget(info_card)

        path_card = card_box(padding=dp(12), spacing=dp(4))
        path_card.add_widget(section_label("导出文件保存位置"))
        self.path_label = left_label("", height=dp(54), font_size="14sp", color=TEXT_SUB)
        path_card.add_widget(self.path_label)
        body.add_widget(path_card)

        body.add_widget(make_button("导出 Excel", self.do_excel))
        body.add_widget(make_button("导出 CSV", self.do_csv, bg=MUTED))
        body.add_widget(make_button("立即上传表格", self.do_upload, bg=SUCCESS))
        self.add_widget(root)

    def on_enter(self):
        if getattr(self, "task", None):
            self.refresh()

    def load_task(self, task: dict):
        self.task = task
        self.refresh()

    def refresh(self):
        db = app().db
        bindings = db.get_bindings(self.task["id"])
        total = self.task["spindle_count"]
        missing = sorted(set(range(1, total + 1)) - {b["spindle_no"] for b in bindings})
        missing_text = "、".join(str(n) for n in missing[:25]) + ("…" if len(missing) > 25 else "")
        self.info.text = (
            f"机台：{self.task['machine_code']}（{total}锭）\n"
            f"操作员：{self.task['operator']}    开始：{self.task['created_at']}\n"
            f"已绑定：{len(bindings)}/{total}    漏扫：{len(missing)} 个\n"
            f"漏扫锭位：{missing_text or '无'}\n"
            f"同步状态：{'已上传' if self.task['sync_status'] == 'uploaded' else '待上传'}"
        )
        self.bar.subtitle_label.text = f"{self.task['machine_code']} · {total}锭"
        self.path_label.text = str(app().export_dir)

    def do_excel(self, *_):
        try:
            path = export_excel(self.task, app().db.get_bindings(self.task["id"]), app().export_dir)
            show_message("导出成功", f"已生成 Excel 文件：\n{path.name}\n保存位置：{path}", bg=SUCCESS)
        except ImportError:
            show_message("提示", "未安装 openpyxl，已改用 CSV 格式导出")
            self.do_csv()

    def do_csv(self, *_):
        path = export_csv(self.task, app().db.get_bindings(self.task["id"]), app().export_dir)
        show_message("导出成功", f"已生成 CSV 文件：\n{path.name}\n保存位置：{path}", bg=SUCCESS)

    def do_upload(self, *_):
        if not app().server_url:
            show_message("提示", "请先在「同步状态」设置电脑端服务器地址")
            return
        try:
            bindings = app().db.get_bindings(self.task["id"])
            path = export_table(self.task, bindings, app().export_dir)
            upload_task(app().server_url, self.task, bindings, path)
            app().db.mark_task_uploaded(self.task["id"])
            self.task = app().db.get_task(self.task["id"])
            self.refresh()
            show_message("上传成功", "表格已上传到电脑端网页，可在网页列表查看和下载", bg=SUCCESS)
        except Exception as exc:
            show_message("上传失败", f"请检查电脑端服务是否已启动、IP 是否正确：\n{exc}",
                         bg=(0.860, 0.250, 0.250, 1))
