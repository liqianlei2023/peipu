"""机台基础配置：自定义机台号与锭位数，首页下拉选择。"""

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView

from base import (
    CARD_ALT, GAP, MUTED, PAD, PRIMARY, TEXT, TEXT_SUB, WARNING, app,
    ask_confirm, card_box, flat_button_style, header, left_label,
    make_button, make_input, make_spinner, section_label, show_message, SolidBox,
)


class MachineConfigScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        root = BoxLayout(orientation="vertical", padding=0, spacing=0)
        root.add_widget(header("机台基础配置", subtitle="机台号与锭位数", back_to="home"))

        scroll = ScrollView()
        body = BoxLayout(orientation="vertical", padding=PAD, spacing=PAD, size_hint_y=None)
        body.bind(minimum_height=body.setter("height"))
        scroll.add_widget(body)
        root.add_widget(scroll)

        form = card_box(padding=dp(14), spacing=dp(8))
        form.add_widget(section_label("新增 / 编辑机台"))
        form.add_widget(left_label("机台号（自定义，如 A03 / 1#）", height=dp(26), font_size="14sp", color=TEXT_SUB))
        self.code = make_input(font_size="18sp")
        form.add_widget(self.code)
        form.add_widget(left_label("锭位数（必须是 8 的倍数）", height=dp(26), font_size="14sp", color=TEXT_SUB))
        row = BoxLayout(spacing=GAP, size_hint_y=None, height=dp(54))
        self.spindle = make_spinner("384", values=["384", "288", "192", "240", "自定义"],
                                    font_size="18sp", size_hint_x=0.5)
        self.spindle_custom = make_input(hint_text="自定义锭位数", font_size="17sp")
        row.add_widget(self.spindle)
        row.add_widget(self.spindle_custom)
        form.add_widget(row)
        form.add_widget(left_label("备注（可选）", height=dp(26), font_size="14sp", color=TEXT_SUB))
        self.note = make_input(hint_text="如 1号车间 / 备用机", font_size="17sp")
        form.add_widget(self.note)
        form.add_widget(make_button("保存机台", self.save_machine))
        body.add_widget(form)

        list_card = card_box(padding=dp(12), spacing=dp(8))
        list_card.add_widget(section_label("已配置机台（已使用机台不可删除，只能停用）"))
        list_scroll = ScrollView(size_hint_y=None, height=dp(280))
        self.list_box = BoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None)
        self.list_box.bind(minimum_height=self.list_box.setter("height"))
        list_scroll.add_widget(self.list_box)
        list_card.add_widget(list_scroll)
        body.add_widget(list_card)
        self.add_widget(root)

    def on_enter(self):
        self.refresh()

    def refresh(self):
        db = app().db
        self.list_box.clear_widgets()
        for m in db.list_machines():
            row = SolidBox(spacing=dp(6), size_hint_y=None, height=dp(56),
                           padding=[dp(8), dp(4)], background_color=CARD_ALT)
            status = "启用" if m["active"] else "停用"
            note_text = f"  ·  {m['note']}" if m.get("note") else ""
            row.add_widget(left_label(f"{m['code']}  ·  {m['spindle_count']}锭  ·  {status}{note_text}",
                                      font_size="16sp"))
            edit = flat_button_style(Button(text="编辑", size_hint_x=None, width=dp(66),
                                            font_size="15sp", bold=True), MUTED)
            edit.bind(on_press=lambda *_: self.fill_form(m))
            toggle = flat_button_style(Button(text="停用" if m["active"] else "启用",
                                              size_hint_x=None, width=dp(66),
                                              font_size="15sp", bold=True), WARNING)
            toggle.bind(on_press=lambda *_: self.toggle_active(m))
            row.add_widget(edit)
            row.add_widget(toggle)
            self.list_box.add_widget(row)

    def fill_form(self, machine: dict):
        self.code.text = machine["code"]
        self.spindle.text = str(machine["spindle_count"]) if str(machine["spindle_count"]) in self.spindle.values else "自定义"
        self.spindle_custom.text = "" if self.spindle.text != "自定义" else str(machine["spindle_count"])
        self.note.text = machine.get("note", "") or ""

    def toggle_active(self, machine: dict):
        code = machine["code"]
        new_active = not bool(machine["active"])
        if not new_active:
            ask_confirm("停用机台", f"停用 {code} 后首页将不再显示，历史表格不受影响。确定停用？",
                        lambda: (app().db.set_machine_active(code, False), self.refresh()))
        else:
            app().db.set_machine_active(code, True)
            self.refresh()

    def save_machine(self, *_):
        code = self.code.text.strip()
        if not code:
            show_message("提示", "请输入机台号")
            return
        try:
            raw = self.spindle_custom.text.strip() if self.spindle.text == "自定义" else self.spindle.text
            count = int(raw)
            note = self.note.text.strip()
            app().db.save_machine(code, count, note)
        except (ValueError, TypeError) as exc:
            show_message("输入有误", str(exc))
            return
        self.code.text = ""
        self.spindle_custom.text = ""
        self.note.text = ""
        self.refresh()
        show_message("已保存", f"机台 {code}（{count}锭）已保存", bg=(0.086, 0.620, 0.345, 1))
