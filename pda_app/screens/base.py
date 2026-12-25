"""PDA 界面统一视觉规范与通用控件（浅色高对比、纯色控件、戴手套可点按）。

注意：Kivy 默认 Button / Spinner / Popup 带深色纹理，background_color 会与纹理相乘导致
按钮发暗、弹窗黑底深字看不清。本模块统一把 background_normal / background 置空，
使配色所见即所得。
"""

from kivy.core.window import Window
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.properties import ListProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner, SpinnerOption
from kivy.uix.textinput import TextInput

# ---------- 配色（浅色工业风，高对比） ----------
BG = (0.955, 0.965, 0.980, 1)          # 页面底色 #F4F6FA
CARD = (1, 1, 1, 1)                    # 卡片白
CARD_ALT = (0.925, 0.945, 0.975, 1)    # 浅蓝灰底
BORDER = (0.84, 0.88, 0.94, 1)         # 描边

PRIMARY = (0.145, 0.388, 0.922, 1)     # 主蓝 #2563EB
PRIMARY_DARK = (0.094, 0.270, 0.680, 1)
SUCCESS = (0.086, 0.620, 0.345, 1)     # 成功绿 #169E58
WARNING = (0.910, 0.450, 0.100, 1)     # 警示橙 #E8731A
DANGER = (0.860, 0.250, 0.250, 1)      # 危险红 #DB4040
MUTED = (0.420, 0.490, 0.580, 1)       # 次要灰蓝 #6B7D94

TEXT = (0.070, 0.100, 0.160, 1)        # 主文字 #121A29
TEXT_SUB = (0.300, 0.360, 0.460, 1)    # 次文字 #4D5C75
WHITE = (1, 1, 1, 1)

# 兼容旧模块引用的别名
BLUE, GREEN, GRAY, LIGHT = PRIMARY, SUCCESS, MUTED, CARD_ALT

# ---------- 尺寸与字号 ----------
PAD = dp(12)
GAP = dp(8)
BTN_H = dp(54)
LABEL_H = dp(34)
TITLE_H = dp(60)
HEADER_H = dp(58)

FONT_TITLE = "22sp"
FONT_SECTION = "16sp"
FONT_SIZE = "17sp"
FONT_SMALL = "14sp"
FONT_BTN = "17sp"


def app():
    from kivy.app import App
    return App.get_running_app()


class SolidBox(BoxLayout):
    """可绘制纯色背景的 BoxLayout（Kivy 原生 BoxLayout 不渲染 background_color）。"""

    background_color = ListProperty([1, 1, 1, 1])

    def __init__(self, **kwargs):
        bg = kwargs.pop("background_color", CARD)
        super().__init__(**kwargs)
        self.background_color = bg
        with self.canvas.before:
            self._bg_color = Color(*self.background_color)
            self._bg_rect = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync_bg, size=self._sync_bg,
                  background_color=self._sync_bg)

    def _sync_bg(self, *_):
        self._bg_color.rgba = self.background_color
        self._bg_rect.pos = self.pos
        self._bg_rect.size = self.size


def flat_button_style(widget: Button, bg: tuple, fg: tuple = WHITE):
    """去掉 Kivy 默认按钮纹理，使背景色准确显示。"""
    widget.background_normal = ""
    widget.background_down = ""
    widget.background_disabled_normal = ""
    widget.background_disabled_down = ""
    widget.border = (0, 0, 0, 0)
    widget.background_color = bg
    widget.color = fg
    return widget


def title_label(text: str) -> Label:
    lbl = Label(
        text=text, size_hint_y=None, height=TITLE_H,
        font_size=FONT_TITLE, bold=True, halign="left", valign="middle",
        color=TEXT,
    )
    lbl.bind(width=lambda instance, w: setattr(instance, "text_size", (w, None)))
    return lbl


def section_label(text: str, height=LABEL_H) -> Label:
    lbl = Label(
        text=text, size_hint_y=None, height=height,
        font_size=FONT_SECTION, bold=True, halign="left", valign="middle",
        color=PRIMARY_DARK,
    )
    lbl.bind(width=lambda instance, w: setattr(instance, "text_size", (w, None)))
    return lbl


def left_label(text: str, height=LABEL_H, font_size=FONT_SIZE,
               color=TEXT, bold=False) -> Label:
    lbl = Label(
        text=text, size_hint_y=None, height=height, font_size=font_size,
        bold=bold, halign="left", valign="middle", color=color,
    )
    lbl.bind(width=lambda instance, w: setattr(instance, "text_size", (w, None)))
    return lbl


def make_button(text: str, on_press=None, bg=PRIMARY, size_hint_x=1,
                height=BTN_H, font_size=FONT_BTN, fg=WHITE) -> Button:
    btn = flat_button_style(
        Button(
            text=text, size_hint_y=None, height=height, size_hint_x=size_hint_x,
            font_size=font_size, bold=True,
        ),
        bg, fg,
    )
    if on_press:
        btn.bind(on_press=on_press)
    return btn


def make_input(hint_text: str = "", text: str = "", font_size="18sp",
               height=BTN_H, password=False, multiline=False) -> TextInput:
    ti = TextInput(
        text=text, hint_text=hint_text, password=password, multiline=multiline,
        font_size=font_size, size_hint_y=None, height=height,
        background_normal="", background_active="", background_disabled_normal="",
        background_color=CARD, foreground_color=TEXT, cursor_color=PRIMARY,
        hint_text_color=TEXT_SUB, border=(0, 0, 0, 0), padding=[dp(12), dp(10)],
    )
    return ti


class FlatSpinnerOption(SpinnerOption):
    """下拉选项同样使用纯色浅底深字，避免默认黑底。"""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        flat_button_style(self, CARD, TEXT)
        self.font_size = FONT_SIZE
        self.height = dp(50)


def make_spinner(text: str = "", values=None, font_size="18sp",
                 height=BTN_H, bg=CARD, fg=TEXT, **kwargs) -> Spinner:
    sp = Spinner(
        text=text, values=values or [], font_size=font_size,
        size_hint_y=None, height=height, option_cls=FlatSpinnerOption,
        **kwargs,
    )
    flat_button_style(sp, bg, fg)
    return sp


def card_box(orientation="vertical", padding=dp(12), spacing=dp(8),
             bg=CARD, height=None, size_hint_y=None, **kwargs) -> SolidBox:
    """带 1dp 描边的白色卡片容器（Kivy 无原生边框，用外层描边色模拟），默认随内容自适应高度。"""
    outer = SolidBox(orientation="vertical", size_hint_y=size_hint_y,
                     height=height or 0, padding=dp(1), spacing=0,
                     background_color=BORDER)
    inner = SolidBox(orientation=orientation, padding=padding, spacing=spacing,
                     background_color=bg,
                     size_hint_y=None if size_hint_y is None and height is None else 1,
                     **kwargs)
    if size_hint_y is None and height is None:
        inner.bind(minimum_height=inner.setter("height"))
        outer.bind(minimum_height=outer.setter("height"))
    outer.add_widget(inner)
    return outer


def header(title: str, subtitle: str = "", right_text: str = "",
           back_to: str | None = None) -> SolidBox:
    """页面顶部蓝色导航栏：返回按钮 + 标题 + 右侧信息。"""
    bar = SolidBox(orientation="horizontal", size_hint_y=None, height=HEADER_H,
                   padding=[dp(6), dp(4)], spacing=dp(6), background_color=PRIMARY)
    if back_to:
        back = flat_button_style(Button(text="‹ 返回", size_hint_x=None, width=dp(84),
                                        font_size="16sp", bold=True), PRIMARY_DARK, WHITE)
        back.bind(on_press=lambda *_: setattr(app().sm, "current", back_to))
        bar.add_widget(back)
    title_box = BoxLayout(orientation="vertical")
    t = Label(text=title, font_size="19sp", bold=True, color=WHITE,
              halign="left", valign="middle")
    t.bind(width=lambda i, w: setattr(i, "text_size", (w, None)))
    title_box.add_widget(t)
    if subtitle:
        s = Label(text=subtitle, font_size="12sp", color=(0.86, 0.92, 1, 1),
                  halign="left", valign="middle")
        s.bind(width=lambda i, w: setattr(i, "text_size", (w, None)))
        title_box.add_widget(s)
    bar.add_widget(title_box)
    r = Label(text=right_text, size_hint_x=None, width=dp(110), font_size="13sp",
              color=WHITE, halign="right", valign="middle")
    r.bind(width=lambda i, w: setattr(i, "text_size", (w, None)))
    bar.add_widget(r)
    bar.title_label = t
    bar.subtitle_label = s if subtitle else None
    bar.right_label = r
    return bar


def ui_scale() -> float:
    """按屏幕尺寸自适应缩放系数：小屏 PDA 自动收紧字号、内边距与按钮高度。"""
    w, h = Window.width, Window.height
    if w < dp(360) or h < dp(560):
        return 0.84
    if w < dp(440) or h < dp(680):
        return 0.92
    return 1.0


def popup_size_hint(content_w: float, content_h: float,
                    max_w_ratio: float = 0.88, max_h_ratio: float = 0.60) -> tuple[float, float]:
    """按内容所需尺寸与屏幕尺寸计算弹窗 size_hint，避免固定比例在大/小屏上失衡。"""
    max_w = min(Window.width * max_w_ratio, dp(460))
    max_h = Window.height * max_h_ratio
    w = min(max(dp(260), content_w), max_w, Window.width * 0.96)
    h = min(max(dp(150), content_h), max_h, Window.height * 0.94)
    return (w / Window.width, h / Window.height)


def _auto_label(text: str, font_size: str, color=TEXT) -> Label:
    """高度随换行内容自适应，放在 ScrollView 内可滚动查看长文本。"""
    lbl = Label(
        text=text, font_size=font_size, color=color,
        halign="left", valign="top", size_hint_y=None, line_height=1.22,
    )
    lbl.bind(width=lambda i, w: setattr(i, "text_size", (max(w - dp(4), dp(80)), None)))
    lbl.bind(texture_size=lambda i, ts: setattr(i, "height", max(ts[1], dp(24))))
    return lbl


def _message_body(text: str, font_size: str) -> ScrollView:
    scroll = ScrollView(size_hint=(1, 1), do_scroll_x=False, bar_width=dp(4))
    scroll.add_widget(_auto_label(text, font_size))
    return scroll


def _measure_text_height(text: str, font_size: str, avail_w: float,
                         max_h: float) -> float:
    """用 Kivy 实际字形排版测量文本高度，避免估算偏差导致裁切或留白过多。"""
    # 用略窄宽度测量并留余量，容纳 Kivy 换行差异，保证长路径不被裁切
    probe = Label(
        text=text, font_size=font_size, halign="left", valign="top",
        line_height=1.22, text_size=(max(avail_w * 0.85, dp(80)), None),
    )
    probe.texture_update()
    return min(max(probe.texture_size[1] * 1.65 + dp(28), dp(44)), max_h)


def _styled_popup(title: str, content: BoxLayout, size_hint=(0.88, 0.45)) -> Popup:
    scale = ui_scale()
    popup = Popup(
        title=title, content=content, size_hint=size_hint,
        title_size=f"{18 * scale:.0f}sp", title_color=TEXT, separator_color=PRIMARY,
        separator_height=dp(2), overlay_color=(0.06, 0.10, 0.18, 0.55),
    )
    popup.background = ""
    popup.background_color = CARD
    return popup


def show_message(title: str, text: str, on_close=None, bg=PRIMARY) -> Popup:
    scale = ui_scale()
    pad = dp(10) * scale
    gap = dp(8) * scale
    btn_h = dp(46) * scale
    font = f"{16 * scale:.0f}sp"
    max_text_h = Window.height * 0.40
    popup_w = min(dp(420), Window.width * 0.88)
    est_text_h = _measure_text_height(text, font, popup_w - pad * 2, max_text_h)

    content = BoxLayout(orientation="vertical", padding=pad, spacing=gap)
    content.add_widget(_message_body(text, font))
    ok = make_button("确定", lambda *_: (popup.dismiss(), on_close() if on_close else None),
                     bg=bg, height=btn_h, font_size=font)
    content.add_widget(ok)

    content_h = est_text_h + btn_h + pad * 2 + gap + dp(52) * scale
    popup = _styled_popup(title, content, size_hint=popup_size_hint(popup_w, content_h,
                                                                    max_h_ratio=0.65))
    popup.open()
    return popup


def ask_confirm(title: str, text: str, on_yes, yes_text="确定") -> Popup:
    scale = ui_scale()
    pad = dp(10) * scale
    gap = dp(8) * scale
    btn_h = dp(46) * scale
    font = f"{16 * scale:.0f}sp"
    max_text_h = Window.height * 0.40
    popup_w = min(dp(420), Window.width * 0.88)
    est_text_h = _measure_text_height(text, font, popup_w - pad * 2, max_text_h)

    content = BoxLayout(orientation="vertical", padding=pad, spacing=gap)
    content.add_widget(_message_body(text, font))
    row = BoxLayout(spacing=pad, size_hint_y=None, height=btn_h)
    content_h = est_text_h + btn_h + pad * 3 + gap + dp(52) * scale
    popup = _styled_popup(title, content, size_hint=popup_size_hint(popup_w, content_h,
                                                                    max_h_ratio=0.65))
    row.add_widget(make_button("取消", lambda *_: popup.dismiss(), bg=MUTED,
                               height=btn_h, font_size=font))
    row.add_widget(make_button(yes_text, lambda *_: (popup.dismiss(), on_yes()),
                               bg=PRIMARY, height=btn_h, font_size=font))
    content.add_widget(row)
    popup.open()
    return popup
