"""扫码绑定页（核心）：绕圈行组自动推进，每组连扫 4 次自动填位，不用选列表。"""

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

from base import (
    BORDER, CARD, CARD_ALT, GAP, GREEN, MUTED, PAD, PRIMARY, PRIMARY_DARK,
    SUCCESS, TEXT, TEXT_SUB, WARNING, WHITE, app, ask_confirm, card_box,
    flat_button_style, header, left_label, make_button, make_input,
    section_label, show_message, _styled_popup, popup_size_hint, ui_scale, SolidBox,
)
from exporter import export_table
from qr_parser import parse_qr
from rack import build_groups, group_label, resume_position, spindle_info
from scanner import LAST_SOURCE, configure_newland_scanner

CARD_IDLE = (0.915, 0.938, 0.972, 1)
CARD_ACTIVE = PRIMARY
CARD_DONE = SUCCESS
CARD_DONE_TEXT = WHITE


class ScanScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.task = None
        self.groups: list[list[int]] = []
        self.group_index = 0
        self.slot_index = 0
        self.paused = False

        root = BoxLayout(orientation="vertical", padding=0, spacing=0)
        self.bar = header("扫码绑定", subtitle="请沿挂丝架绕一圈连续扫码", back_to="home")
        root.add_widget(self.bar)

        scroll = ScrollView()
        body = BoxLayout(orientation="vertical", padding=PAD, spacing=PAD, size_hint_y=None)
        body.bind(minimum_height=body.setter("height"))
        scroll.add_widget(body)
        root.add_widget(scroll)

        # 进度与当前行组卡片
        info = card_box(padding=dp(12), spacing=dp(6))
        self.status = left_label("请先从首页新建或选择任务", height=dp(50), font_size="16sp", bold=True)
        info.add_widget(self.status)
        bar_bg = SolidBox(size_hint_y=None, height=dp(8), padding=0,
                          background_color=BORDER)
        self.progress_fill = SolidBox(size_hint_x=0, size_hint_y=None, height=dp(8),
                                      background_color=SUCCESS)
        bar_bg.add_widget(self.progress_fill)
        info.add_widget(bar_bg)
        body.add_widget(info)

        # 当前 4 个锭位卡片
        self.group_title = section_label("当前行组 4 个锭位（点击卡片可补扫 / 重扫）", height=dp(28))
        body.add_widget(self.group_title)
        cards_card = card_box(padding=dp(6), spacing=dp(6))
        self.cards_row = BoxLayout(spacing=dp(6), size_hint_y=None, height=dp(140))
        self.cards: list[Button] = []
        for i in range(4):
            card = flat_button_style(
                Button(text=f"{i+1}\n待扫", font_size="14sp", bold=True,
                       halign="center", valign="middle"),
                CARD_IDLE, TEXT,
            )
            card.bind(width=lambda inst, w: setattr(inst, "text_size", (w, None)))
            card.bind(on_press=lambda *_ , idx=i: self.select_slot(idx))
            self.cards.append(card)
            self.cards_row.add_widget(card)
        cards_card.add_widget(self.cards_row)
        body.add_widget(cards_card)

        # 提示条（含扫码通道指示，便于现场确认广播/键盘链路）
        tip_box = SolidBox(size_hint_y=None, height=dp(62), padding=[dp(10), dp(4)],
                           background_color=CARD_ALT)
        self.tip = left_label("扫描头对准二维码自动绑定；也可在下方手工录入条码",
                              height=dp(36), font_size="14sp", color=PRIMARY_DARK)
        tip_box.add_widget(self.tip)
        self.channel_label = left_label(f"扫码通道：{LAST_SOURCE['name']}",
                                        height=dp(20), font_size="11sp", color=TEXT_SUB)
        tip_box.add_widget(self.channel_label)
        body.add_widget(tip_box)

        # 手工录入卡片
        manual_card = card_box(padding=dp(8), spacing=dp(6))
        manual = BoxLayout(spacing=dp(6), size_hint_y=None, height=dp(52))
        self.manual_input = make_input(
            hint_text="手工输入条码后按回车，或点右侧「录入绑定」",
            font_size="14sp", height=dp(52),
        )
        self.manual_input.size_hint_x = 0.70
        self.manual_input.bind(on_text_validate=self.on_manual_submit)
        manual.add_widget(self.manual_input)
        manual.add_widget(make_button("录入绑定", self.on_manual_submit,
                                      bg=(0.125, 0.545, 0.850, 1),
                                      size_hint_x=0.30, font_size="15sp"))
        manual_card.add_widget(manual)
        body.add_widget(manual_card)

        # 行组导航
        nav = BoxLayout(spacing=GAP, size_hint_y=None, height=dp(50))
        nav.add_widget(make_button("上一组", self.prev_group, bg=MUTED, height=dp(50), font_size="15sp"))
        nav.add_widget(make_button("跳过本组", self.skip_group, bg=MUTED, height=dp(50), font_size="15sp"))
        nav.add_widget(make_button("下一组", self.next_group, bg=MUTED, height=dp(50), font_size="15sp"))
        body.add_widget(nav)

        # 暂停 / 结束并导出
        action = BoxLayout(spacing=GAP, size_hint_y=None, height=dp(54))
        self.pause_btn = make_button("暂停扫码", self.toggle_pause, bg=WARNING, font_size="16sp")
        action.add_widget(self.pause_btn)
        action.add_widget(make_button("结束并导出表格", self.finish_task, bg=SUCCESS, font_size="16sp"))
        body.add_widget(action)
        self.add_widget(root)

    # ---------- 任务加载与进度恢复 ----------
    def load_task(self, task: dict, resumed: bool = False):
        self.task = task
        self.groups = build_groups(task["spindle_count"])
        bound = {b["spindle_no"] for b in app().db.get_bindings(task["id"])}
        self.group_index, self.slot_index, next_spindle = resume_position(
            self.groups, task.get("last_spindle_no", 0), bound
        )
        self.paused = False
        self.pause_btn.text = "暂停扫码"
        self.refresh()
        if resumed:
            if next_spindle is None:
                self.tip.text = f"任务已全部扫完（{len(bound)}/{task['spindle_count']}），请点「结束并导出表格」"
            else:
                self.tip.text = (
                    f"已恢复上次进度：已扫 {len(bound)}/{task['spindle_count']}，"
                    f"下一锭 {next_spindle} 号（点「返回」可暂存，点「结束并导出」即完成任务）"
                )

    def refresh(self):
        if not self.task:
            return
        # 全部扫完后 group_index 会等于组数，此处兜底防止越界
        if self.group_index >= len(self.groups):
            self.group_index = len(self.groups) - 1
            self.slot_index = 3
        db = app().db
        bound = {b["spindle_no"]: b for b in db.get_bindings(self.task["id"])}
        total = self.task["spindle_count"]
        done = len(bound)
        group = self.groups[self.group_index]
        label = group_label(self.group_index, total)
        self.status.text = (
            f"机台 {self.task['machine_code']}（{total}锭）  已扫 {done}/{total}（{done/total*100:.1f}%）\n"
            f"当前：{label}"
        )
        self.bar.subtitle_label.text = label
        self.group_title.text = (
            f"当前行组 4 个锭位 · 下一锭 {group[self.slot_index]} 号（点击卡片可补扫 / 重扫）"
        )
        if self.group_index == len(self.groups) // 2:
            self.tip.text = "内侧已到头，下一组原地转外侧，继续绕回起点"
        self.progress_fill.size_hint_x = max(done / total, 0.001)
        for i, spindle in enumerate(group):
            card = self.cards[i]
            b = bound.get(spindle)
            if b:
                card.background_color = CARD_DONE
                card.color = CARD_DONE_TEXT
                card.text = (
                    f"{spindle} ✓\n{b.get('batch','')}\n{b.get('spec','')}\n{b.get('winder_position','')}"
                )
            else:
                active = (i == self.slot_index)
                card.background_color = CARD_ACTIVE if active else CARD_IDLE
                card.color = WHITE if active else TEXT_SUB
                card.text = f"{spindle}\n" + ("▶ 当前待扫" if active else "待扫")

    def on_enter(self):
        # 每次进入扫码页再幂等下发一次官方配置，防止设备重启或扫描服务复位后退回默认模式
        configure_newland_scanner()
        self.refresh_channel()

    def refresh_channel(self):
        self.channel_label.text = f"扫码通道：{LAST_SOURCE['name']}"

    # ---------- 扫码处理 ----------
    def select_slot(self, index: int):
        if not self.task:
            return
        self.slot_index = index
        self.refresh()
        self.tip.text = f"已选 {self.groups[self.group_index][index]} 号锭位，请扫码"

    def on_manual_submit(self, *_):
        text = self.manual_input.text.strip()
        if not text:
            return
        self.manual_input.text = ""
        self.manual_input.focus = False
        if self.paused:
            self.tip.text = "扫码已暂停（点「继续扫码」后再录入）"
            return
        self.on_scan(text)

    def on_scan(self, text: str) -> bool:
        """处理一次扫码，返回 True 表示已成功绑定（用于触发震动反馈）。"""
        self.refresh_channel()
        if not self.task or self.paused:
            return False
        if self.group_index >= len(self.groups):
            show_message("提示", "本机台已全部扫完，请点「结束并导出表格」")
            return False
        target = self.groups[self.group_index][self.slot_index]
        qr = parse_qr(text)
        db = app().db

        previous = db.find_binding_by_qr(self.task["id"], qr.raw)
        if previous and previous["spindle_no"] != target:
            ask_confirm(
                "重复二维码",
                f"该二维码已绑定在 {previous['spindle_no']} 号锭位，是否改绑到 {target} 号？",
                lambda: self.do_bind(target, qr.to_dict()) if qr.valid else self.open_manual_popup(target, qr.raw),
            )
            return False

        if not qr.valid:
            self.open_manual_popup(target, qr.raw)
            return False
        self.do_bind(target, qr.to_dict())
        return True

    def do_bind(self, spindle_no: int, qr_data: dict):
        db = app().db
        side, col, layer = spindle_info(spindle_no)
        db.save_binding(
            self.task["id"], spindle_no, self.group_index, side, col, layer, qr_data
        )
        self.tip.text = (
            f"已绑定 {spindle_no} 号：批号 {qr_data.get('batch','')} · "
            f"规格 {qr_data.get('spec','')} · 卷绕机锭位 {qr_data.get('winder_position','')}"
        )
        self.advance()
        self.refresh()

    def advance(self):
        self.slot_index += 1
        if self.slot_index >= 4:
            self.slot_index = 0
            self.group_index += 1
            if self.group_index >= len(self.groups):
                # 已扫完所有锭位，停在末组，避免后续 refresh 越界
                self.group_index = len(self.groups) - 1
                self.slot_index = 3
                show_message("全部完成", "本机台所有锭位已扫完，请点「结束并导出表格」", bg=SUCCESS)
                return

    def open_manual_popup(self, spindle_no: int, raw: str):
        from kivy.core.window import Window

        scale = ui_scale()
        pad = dp(10) * scale
        gap = dp(6) * scale
        btn_h = dp(46) * scale
        content = BoxLayout(orientation="vertical", padding=pad, spacing=gap)
        content.add_widget(section_label(f"二维码格式异常，请补录 {spindle_no} 号锭位信息",
                                         height=dp(28) * scale))
        content.add_widget(left_label(f"原文：{raw}", height=dp(34) * scale,
                                      font_size="13sp", color=TEXT_SUB))

        fields_box = BoxLayout(orientation="vertical", spacing=gap, size_hint_y=None)
        fields_box.bind(minimum_height=fields_box.setter("height"))
        fields = {}
        for label, key in [("批号", "batch"), ("规格", "spec"), ("卷绕机锭位号", "winder_position"),
                           ("日期", "date"), ("落次", "drop_no")]:
            fields_box.add_widget(left_label(label, height=dp(22) * scale,
                                             font_size="13sp", color=TEXT_SUB))
            ti = make_input(font_size="15sp", height=dp(40) * scale)
            fields[key] = ti
            fields_box.add_widget(ti)
        fields_scroll = ScrollView(do_scroll_x=False, bar_width=dp(4))
        fields_scroll.add_widget(fields_box)
        content.add_widget(fields_scroll)

        popup = _styled_popup(
            "手动补录", content,
            size_hint=popup_size_hint(dp(420), Window.height * 0.76, max_h_ratio=0.80),
        )

        def save(_):
            data = {"raw": raw, **{k: v.text.strip() for k, v in fields.items()}, "valid": False}
            popup.dismiss()
            self.do_bind(spindle_no, data)

        row = BoxLayout(spacing=pad, size_hint_y=None, height=btn_h)
        row.add_widget(make_button("取消", lambda *_: popup.dismiss(), bg=MUTED,
                                   height=btn_h, font_size="15sp"))
        row.add_widget(make_button("保存并绑定", save, height=btn_h, font_size="15sp"))
        content.add_widget(row)
        popup.open()

    # ---------- 导航与结束 ----------
    def prev_group(self, *_):
        if self.group_index > 0:
            self.group_index -= 1
            self.slot_index = 0
            self.refresh()

    def next_group(self, *_):
        if self.group_index < len(self.groups) - 1:
            self.group_index += 1
            self.slot_index = 0
            self.refresh()

    def skip_group(self, *_):
        self.next_group()
        if self.groups:
            self.tip.text = f"已跳过上一组，当前 {group_label(self.group_index, self.task['spindle_count'])}"

    def toggle_pause(self, *_):
        self.paused = not self.paused
        self.pause_btn.text = "继续扫码" if self.paused else "暂停扫码"
        self.pause_btn.background_color = PRIMARY if self.paused else WARNING
        self.tip.text = "扫码已暂停（点击继续恢复）" if self.paused else "扫码已恢复"

    def finish_task(self, *_):
        if not self.task:
            return
        db = app().db
        bindings = db.get_bindings(self.task["id"])
        total = self.task["spindle_count"]
        missing = sorted(set(range(1, total + 1)) - {b["spindle_no"] for b in bindings})
        if missing:
            def do_finish():
                self._finalize()
            preview = "、".join(str(n) for n in missing[:20]) + ("…" if len(missing) > 20 else "")
            ask_confirm(
                "存在漏扫",
                f"还有 {len(missing)} 个锭位未绑定：{preview}\n"
                "确定结束并导出？结束后本任务即完成，不再出现在「进行中任务」列表。",
                do_finish, yes_text="结束并导出",
            )
        else:
            self._finalize()

    def _finalize(self):
        db = app().db
        db.finish_task(self.task["id"])
        task = db.get_task(self.task["id"])
        bindings = db.get_bindings(self.task["id"])
        path = export_table(task, bindings, app().export_dir)
        detail = self.manager.get_screen("task_detail")
        detail.load_task(task)
        self.manager.current = "task_detail"
        show_message("导出成功", f"已生成表格：\n{path.name}\n保存位置：{path.parent}",
                     bg=SUCCESS)

    def back_home(self, *_):
        self.manager.current = "home"
