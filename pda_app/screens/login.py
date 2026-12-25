"""登录页：简单账号密码，离线可登录。"""

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.checkbox import CheckBox
from kivy.uix.screenmanager import Screen

from base import (
    MUTED, PAD, TEXT_SUB, app, card_box, flat_button_style, header,
    left_label, make_button, make_input, section_label, show_message,
)


class LoginScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        root = BoxLayout(orientation="vertical", padding=PAD, spacing=PAD)
        root.add_widget(header("挂丝扫码绑定锭位号", subtitle="加弹车间 · 离线可用"))

        card = card_box(padding=dp(18), spacing=dp(10))
        card.add_widget(section_label("账号登录"))
        card.add_widget(left_label("账号", height=dp(26), font_size="15sp", color=TEXT_SUB))
        user_row = BoxLayout(spacing=dp(6), size_hint_y=None, height=dp(54))
        self.username = make_input(text="admin", font_size="20sp")
        user_row.add_widget(self.username)
        clear_btn = flat_button_style(
            Button(text="清空", size_hint_x=None, width=dp(62), font_size="15sp", bold=True),
            MUTED,
        )
        clear_btn.bind(on_press=lambda *_: setattr(self.username, "text", ""))
        user_row.add_widget(clear_btn)
        card.add_widget(user_row)
        card.add_widget(left_label("密码", height=dp(26), font_size="15sp", color=TEXT_SUB))
        self.password = make_input(font_size="20sp", password=True)
        card.add_widget(self.password)

        remember_row = BoxLayout(size_hint_y=None, height=dp(44), spacing=PAD)
        self.remember = CheckBox(active=True, size_hint_x=None, width=dp(44), color=(0.145, 0.388, 0.922, 1))
        remember_row.add_widget(self.remember)
        remember_row.add_widget(left_label("记住登录状态", font_size="16sp"))
        card.add_widget(remember_row)

        card.add_widget(make_button("登 录", self.do_login))
        root.add_widget(card)

        root.add_widget(BoxLayout())  # 弹簧
        root.add_widget(left_label("首次使用默认账号：admin / 123456；切换用户可直接改账号或点「清空」",
                                   height=dp(32), font_size="13sp", color=TEXT_SUB))
        root.add_widget(left_label("临时方案 · 本地离线可用 · 无需角色权限", height=dp(28),
                                   font_size="13sp", color=TEXT_SUB))
        self.add_widget(root)

    def on_enter(self):
        db = app().db
        self.username.text = db.get_setting("last_user", "admin")
        self.password.text = ""
        self.remember.active = db.get_setting("remember_user", "1") == "1"

    def do_login(self, *_):
        db = app().db
        user = self.username.text.strip()
        pwd = self.password.text
        if not db.verify_user(user, pwd):
            show_message("登录失败", "账号或密码不正确，请重试", bg=(0.86, 0.25, 0.25, 1))
            return
        app().current_user = user
        db.set_setting("remember_user", "1" if self.remember.active else "0")
        db.set_setting("last_user", user if self.remember.active else "")
        self.manager.current = "home"
