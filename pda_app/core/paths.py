"""导出目录解析：Android 导出到用户可见的 Download 目录，Windows 桌面预览用 DTU_DATA_DIR/exports。

Android 9 PDA：优先 /storage/emulated/0/Download/挂丝绑定表（公共目录，文件管理器/USB 直接可见）；
Android 10+ 若受分区存储限制，自动回退到应用外部专属目录
/storage/emulated/0/Android/data/com.peipu.dtubinding/files/exports。
"""

import os
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent  # pda_app
EXPORT_FOLDER = "挂丝绑定表"


def is_android() -> bool:
    return "android" in sys.platform.lower() or hasattr(sys, "getandroidapilevel")


def request_storage_permission() -> None:
    """Android 9 写入公共 Download 需要运行时申请存储权限；非 Android 静默跳过。"""
    if not is_android():
        return
    try:
        from android.permissions import Permission, request_permissions
        request_permissions([Permission.WRITE_EXTERNAL_STORAGE, Permission.READ_EXTERNAL_STORAGE])
    except Exception:
        pass


def _writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except Exception:
        return False


def get_export_dir() -> Path:
    if is_android():
        # 1) 公共 Download 目录（Android 9 首选）
        try:
            from jnius import autoclass
            Environment = autoclass("android.os.Environment")
            downloads = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS)
            d = Path(str(downloads.getAbsolutePath())) / EXPORT_FOLDER
            if _writable(d):
                return d
        except Exception:
            pass
        # 2) 常见公共路径兜底
        for root in (Path("/storage/emulated/0/Download"), Path("/sdcard/Download")):
            d = root / EXPORT_FOLDER
            if _writable(d):
                return d
        # 3) Android 10+ 分区存储：应用外部专属目录（无需权限）
        try:
            from jnius import autoclass
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            ctx = PythonActivity.mActivity
            d = Path(str(ctx.getExternalFilesDir(None).getAbsolutePath())) / "exports"
            if _writable(d):
                return d
        except Exception:
            pass
        for root in (Path("/storage/emulated/0/Android/data/com.peipu.dtubinding/files"),
                     Path("/sdcard/Android/data/com.peipu.dtubinding/files")):
            d = root / "exports"
            if _writable(d):
                return d

    base = Path(os.environ.get("DTU_DATA_DIR", str(APP_DIR / "data")))
    d = base / "exports"
    d.mkdir(parents=True, exist_ok=True)
    return d
