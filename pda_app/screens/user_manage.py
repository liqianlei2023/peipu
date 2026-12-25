"""用户管理：新增账号、改密、删除账号、退出登录（无角色权限，仅简单登录）。"""

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView

from base import (
    CARD_ALT, DANGER, GAP, MUTED, PAD, TEXT_SUB, app, ask_confirm,
    card_box, flat_button_style, header, left_label, make_button,
    make_input, make_spinner, section_label, show_message, SolidBox,
)


class UserManageScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        root = BoxLayout(orientation="vertical", padding=0, spacing=0)
        self.bar = header("用户管理", subtitle="简单登录 · 无角色权限", back_to="home")
        root.add_widget(self.bar)

        scroll = ScrollView()
        body = BoxLayout(orientation="vertical", padding=PAD, spacing=PAD, size_hint_y=None)
        body.bind(minimum_height=body.setter("height"))
        scroll.add_widget(body)
        root.add_widget(scroll)

        add_card = card_box(padding=dp(14), spacing=dp(8))
        add_card.add_widget(section_label("新增用户"))
        add_card.add_widget(left_label("账号", height=dp(24), font_size="14sp", color=TEXT_SUB))
        self.new_username = make_input(font_size="18sp")
        add_card.add_widget(self.new_username)
        add_card.add_widget(left_label("密码（至少 4 位）", height=dp(24), font_size="14sp", color=TEXT_SUB))
        self.new_password = make_input(font_size="18sp", password=True)
        add_card.add_widget(self.new_password)
        add_card.add_widget(make_button("新增用户", self.add_user))
        body.add_widget(add_card)

        pwd_card = card_box(padding=dp(14), spacing=dp(8))
        pwd_card.add_widget(section_label("修改密码"))
        self.pwd_user = make_spinner("请选择账号", font_size="17sp")
        pwd_card.add_widget(self.pwd_user)
        self.pwd_new = make_input(hint_text="新密码（至少 4 位）", font_size="17sp", password=True)
        pwd_card.add_widget(self.pwd_new)
        pwd_card.add_widget(make_button("保存新密码", self.change_password, bg=MUTED))
        body.add_widget(pwd_card)

        list_card = card_box(padding=dp(12), spacing=dp(8))
        list_card.add_widget(section_label("已有账号（当前登录账号不可删除）"))
        list_scroll = ScrollView(size_hint_y=None, height=dp(170))
        self.list_box = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None)
        self.list_box.bind(minimum_height=self.list_box.setter("height"))
        list_scroll.add_widget(self.list_box)
        list_card.add_widget(list_scroll)
        body.add_widget(list_card)

        body.add_widget(make_button("退出登录 / 切换用户", self.logout, bg=DANGER))
        self.add_widget(root)

    def on_enter(self):
        self.refresh()

    def refresh(self):
        db = app().db
        users = db.list_users()
        self.pwd_user.values = [u["username"] for u in users]
        if users and self.pwd_user.text not in self.pwd_user.values:
            self.pwd_user.text = users[0]["username"]
        self.list_box.clear_widgets()
        for u in users:
            row = SolidBox(spacing=dp(6), size_hint_y=None, height=dp(48),
                           padding=[dp(10), dp(4)], background_color=CARD_ALT)
            label = u["username"] + ("（当前登录）" if u["username"] == app().current_user else "")
            row.add_widget(left_label(label, font_size="16sp"))
            if u["username"] != app().current_user:
                btn = flat_button_style(Button(text="删除", size_hint_x=None, width=dp(66),
                                               font_size="15sp", bold=True), MUTED)
                btn.bind(on_press=lambda *_ , name=u["username"]: self.confirm_delete(name))
                row.add_widget(btn)
            self.list_box.add_widget(row)

    def add_user(self, *_):
        username = self.new_username.text.strip()
        password = self.new_password.text
        try:
            app().db.add_user(username, password)
        except ValueError as exc:
            show_message("新增失败", str(exc), bg=DANGER)
            return
        self.new_username.text = ""
        self.new_password.text = ""
        self.refresh()
        show_message("新增成功", f"账号 {username} 已创建，可用于登录", bg=(0.086, 0.620, 0.345, 1))

    def change_password(self, *_):
        username = self.pwd_user.text
        password = self.pwd_new.text
        try:
            app().db.change_password(username, password)
        except ValueError as exc:
            show_message("修改失败", str(exc), bg=DANGER)
            return
        self.pwd_new.text = ""
        show_message("修改成功", f"账号 {username} 的密码已更新", bg=(0.086, 0.620, 0.345, 1))

    def confirm_delete(self, username: str):
        ask_confirm("删除账号", f"确定删除账号 {username}？删除后该账号无法登录。",
                    lambda: self.do_delete(username), yes_text="删除")

    def do_delete(self, username: str):
        try:
            app().db.delete_user(username)
        except ValueError as exc:
            show_message("删除失败", str(exc), bg=DANGER)
            return
        self.refresh()
        show_message("已删除", f"账号 {username} 已删除")

    def logout(self, *_):
        app().logout()
