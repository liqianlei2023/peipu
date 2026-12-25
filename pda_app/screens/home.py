"""首页：机台下拉选择、新建挂丝任务、进行中任务、功能入口。"""

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView

from base import (
    CARD_ALT, GAP, MUTED, PAD, PRIMARY, TEXT, TEXT_SUB, app, ask_confirm,
    card_box, flat_button_style, header, left_label, make_button,
    make_input, make_spinner, section_label, show_message,
)
from rack import build_groups, resume_position


class HomeScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        root = BoxLayout(orientation="vertical", padding=0, spacing=0)
        self.bar = header("挂丝扫码绑定", subtitle="首页 / 任务入口")
        root.add_widget(self.bar)

        scroll = ScrollView()
        body = BoxLayout(orientation="vertical", padding=PAD, spacing=PAD, size_hint_y=None)
        body.bind(minimum_height=body.setter("height"))
        scroll.add_widget(body)
        root.add_widget(scroll)

        self.status_label = left_label("", height=dp(30), font_size="14sp", color=TEXT_SUB)

        # 新建任务卡片
        form = card_box(padding=dp(14), spacing=dp(8))
        form.add_widget(section_label("新建挂丝任务"))
        form.add_widget(left_label("机台号（下拉选择）", height=dp(26), font_size="14sp", color=TEXT_SUB))
        self.machine_spinner = make_spinner("请选择机台", font_size="18sp")
        form.add_widget(self.machine_spinner)
        form.add_widget(left_label("操作员", height=dp(26), font_size="14sp", color=TEXT_SUB))
        self.operator = make_input(font_size="18sp")
        form.add_widget(self.operator)
        form.add_widget(make_button("新建挂丝任务", self.new_task))
        body.add_widget(form)

        # 功能入口卡片
        nav_card = card_box(padding=dp(10), spacing=dp(8))
        nav_card.add_widget(section_label("功能入口"))
        nav = BoxLayout(orientation="vertical", spacing=GAP,
                        size_hint_y=None, height=dp(108))
        row1 = BoxLayout(spacing=GAP, size_hint_y=None, height=dp(50))
        for text, target in (("机台配置", "machine_config"),
                             ("用户管理", "user_manage")):
            row1.add_widget(make_button(
                text, lambda *_ , t=target: setattr(self.manager, "current", t),
                bg=MUTED, height=dp(50), font_size="15sp"))
        row2 = BoxLayout(spacing=GAP, size_hint_y=None, height=dp(50))
        row2.add_widget(make_button(
            "同步状态", lambda *_ : setattr(self.manager, "current", "sync_status"),
            bg=MUTED, height=dp(50), font_size="15sp"))
        row2.add_widget(make_button(
            "切换用户", self.confirm_switch_user, bg=PRIMARY,
            height=dp(50), font_size="15sp"))
        nav.add_widget(row1)
        nav.add_widget(row2)
        nav_card.add_widget(nav)
        body.add_widget(nav_card)

        # 进行中任务卡片
        task_card = card_box(padding=dp(12), spacing=dp(8))
        task_card.add_widget(section_label("进行中任务（点击进入，从上次断点继续）"))
        self.task_area = ScrollView(size_hint_y=None, height=dp(66))
        self.task_box = BoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None)
        self.task_box.bind(minimum_height=self.task_box.setter("height"))
        self.task_area.add_widget(self.task_box)
        task_card.add_widget(self.task_area)

        task_card.add_widget(section_label("已完成任务（点击进入，可重新导出 / 上传）"))
        self.finished_area = ScrollView(size_hint_y=None, height=dp(66))
        self.finished_box = BoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None)
        self.finished_box.bind(minimum_height=self.finished_box.setter("height"))
        self.finished_area.add_widget(self.finished_box)
        task_card.add_widget(self.finished_area)
        body.add_widget(task_card)

        body.add_widget(self.status_label)
        self.add_widget(root)

    def on_enter(self):
        db = app().db
        machines = db.list_machines(only_active=True)
        self.machine_spinner.values = [f"{m['code']}（{m['spindle_count']}锭）" for m in machines]
        if machines and (self.machine_spinner.text not in self.machine_spinner.values):
            self.machine_spinner.text = self.machine_spinner.values[0]
        elif not machines:
            self.machine_spinner.text = "请选择机台"
        self.operator.text = self.operator.text.strip() or app().current_user
        self.bar.right_label.text = f"登录人：{app().current_user}"
        self.refresh_tasks()

    def _task_row(self, t: dict, count: int, next_spindle, on_press,
                  finished: bool = False) -> Button:
        total = t["spindle_count"]
        line1 = f"{t['machine_code']}（{total}锭）  已扫 {count}/{total}"
        if finished:
            line2 = f"结束 {t.get('finished_at') or t['created_at']}  ·  " \
                    f"{'已上传' if t['sync_status'] == 'uploaded' else '待上传'}"
        else:
            line2 = f"下一锭 {next_spindle} 号  ·  {t['created_at']}"
        btn = flat_button_style(
            Button(text=f"{line1}\n{line2}", size_hint_y=None,
                   height=dp(66), font_size="15sp", halign="left", valign="middle"),
            CARD_ALT, TEXT,
        )
        btn.bind(width=lambda i, w: setattr(i, "text_size", (w - dp(16), None)))
        btn.bind(on_press=on_press)
        return btn

    def refresh_tasks(self):
        db = app().db
        tasks = db.list_tasks()
        pending = sum(1 for t in tasks if t["sync_status"] == "pending")
        self.status_label.text = f"待上传：{pending} 张   服务器：{app().server_url or '未设置'}"

        self.task_box.clear_widgets()
        self.finished_box.clear_widgets()
        in_progress = [t for t in tasks if t["status"] == "in_progress"]
        finished = [t for t in tasks if t["status"] == "finished"]
        if not in_progress:
            self.task_box.add_widget(left_label("暂无进行中任务", height=dp(44), font_size="15sp", color=TEXT_SUB))
        for t in in_progress:
            bound = {b["spindle_no"] for b in db.get_bindings(t["id"])}
            _, _, next_spindle = resume_position(
                build_groups(t["spindle_count"]), t.get("last_spindle_no", 0), bound
            )
            self.task_box.add_widget(self._task_row(
                t, len(bound), next_spindle or "已扫完",
                lambda *_ , tid=t["id"]: self.resume_task(tid),
            ))
        if not finished:
            self.finished_box.add_widget(left_label("暂无已完成任务", height=dp(44), font_size="15sp", color=TEXT_SUB))
        for t in finished[:20]:
            count = len(db.get_bindings(t["id"]))
            self.finished_box.add_widget(self._task_row(
                t, count, None,
                lambda *_ , task=t: self.open_finished_task(task),
                finished=True,
            ))
        self.task_area.height = min(dp(74) * max(1, len(in_progress)), dp(222))
        self.finished_area.height = min(dp(74) * max(1, min(len(finished), 20)), dp(222))

    def confirm_switch_user(self, *_):
        ask_confirm(
            "切换用户",
            "切换后需要重新输入账号和密码。\n"
            "进行中的任务、已扫数据与导出文件都会保留在本机，重新登录后可以继续进行。",
            lambda: app().logout(),
            yes_text="切换用户",
        )

    def open_finished_task(self, task: dict):
        self.manager.get_screen("task_detail").load_task(task)
        self.manager.current = "task_detail"

    def new_task(self, *_):
        if not self.machine_spinner.text or self.machine_spinner.text == "请选择机台":
            show_message("提示", "请先在「机台配置」中添加机台")
            return
        code = self.machine_spinner.text.split("（")[0]
        machine = next((m for m in app().db.list_machines(only_active=True) if m["code"] == code), None)
        if not machine:
            show_message("提示", "机台不存在或已停用，请刷新选择")
            return
        task = app().db.create_task(code, machine["spindle_count"], self.operator.text or app().current_user)
        app().active_task = task
        self.manager.get_screen("scan").load_task(task)
        self.manager.current = "scan"

    def resume_task(self, task_id: str):
        task = app().db.get_task(task_id)
        if not task:
            return
        app().active_task = task
        self.manager.get_screen("scan").load_task(task, resumed=True)
        self.manager.current = "scan"
