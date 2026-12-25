"""Kivy 中文字体初始化：Windows 桌面预览与 Android PDA 均自动选用系统中文字体。

Kivy 默认字体 Roboto/DejaVuSans 不含中文字形，界面会显示方块/乱码。
本模块在 App 启动前覆盖默认字体别名，全局生效，无需逐个控件设置 font_name。
"""

import os
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent

# 优先使用随包附带字体（若以后打包了开源中文字体），其次按平台查找系统自带字体
CANDIDATES = [
    str(APP_DIR / "assets" / "DroidSansFallback.ttf"),
    str(APP_DIR / "assets" / "NotoSansCJK-Regular.ttc"),
    # Android / Linux 常见 CJK 字体
    "/system/fonts/DroidSansFallback.ttf",
    "/system/fonts/DroidSansFallbackFull.ttf",
    "/system/fonts/NotoSansCJK-Regular.ttc",
    "/system/fonts/NotoSansCJKsc-Regular.otf",
    "/system/fonts/NotoSansCJKsc-Regular.ttc",
    "/system/fonts/noto_sans_cjk_regular.ttf",
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    # Windows 自带中文字体（优先单文件 TTF）
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\Deng.ttf",
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simsun.ttc",
]


def find_chinese_font() -> str | None:
    for path in CANDIDATES:
        if path and os.path.isfile(path):
            return path
    # Windows 非默认盘符兜底
    windir = os.environ.get("WINDIR", r"C:\Windows")
    for name in ("simhei.ttf", "Deng.ttf", "msyh.ttc", "simsun.ttc"):
        p = os.path.join(windir, "Fonts", name)
        if os.path.isfile(p):
            return p
    return None


BOLD_CANDIDATES = [
    str(APP_DIR / "assets" / "DroidSansFallback.ttf"),
    r"C:\Windows\Fonts\Dengb.ttf",
    r"C:\Windows\Fonts\msyhbd.ttc",
]


def find_bold_font() -> str | None:
    for path in BOLD_CANDIDATES:
        if path and os.path.isfile(path):
            return path
    windir = os.environ.get("WINDIR", r"C:\Windows")
    for name in ("Dengb.ttf", "msyhbd.ttc"):
        p = os.path.join(windir, "Fonts", name)
        if os.path.isfile(p):
            return p
    return None


def setup_chinese_font() -> str | None:
    """覆盖 Kivy 默认字体为支持中文的字体；返回字体路径，找不到返回 None。"""
    from kivy.core.text import LabelBase

    font_path = find_chinese_font()
    if not font_path:
        print("[字体] 未找到中文字体，界面中文可能显示为方块", file=sys.stderr)
        return None

    try:
        LabelBase.register(
            name="Roboto",
            fn_regular=font_path,
            fn_bold=find_bold_font() or font_path,
        )
        print(f"[字体] 已启用中文字体：{font_path}")
    except Exception as exc:
        print(f"[字体] 注册失败 {font_path}: {exc}", file=sys.stderr)
        return None
    return font_path
