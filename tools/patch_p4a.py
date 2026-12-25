"""给 buildozer 下载的 python-for-android 打补丁：修复 p4a 内部 pip 版本串味。

背景
----
p4a 的 ``run_pymodules_install``（pythonforandroid/build.py）在创建 Android 构建 venv 后，
把目标 site-packages 写进 ``PYTHONPATH`` 再调用 venv 里的 pip：

    base_env["PYTHONPATH"] = ctx.get_site_packages_dir(arch)
    ... "source venv/bin/activate && pip install -U pip" ...

hostpython 为 Python 3.14 时（p4a 2026 系列默认），venv 自带 pip 与 PYTHONPATH 上的 pip
子模块版本不一致，于是报：

    ImportError: cannot import name 'capture_logging' from 'pip._internal.utils.logging'

处理
----
调用 pip 时清空 PYTHONPATH（``PYTHONPATH= pip install ...``），让 pip 完全来自 venv。

用法
----
    python tools/patch_p4a.py [p4a目录]
默认目录：pda_app/.buildozer/android/platform/python-for-android
可重复执行（已打过补丁会跳过）。
"""

from __future__ import annotations

import sys
from pathlib import Path

DEFAULT_P4A_DIR = Path("pda_app/.buildozer/android/platform/python-for-android")

# (原文, 替换后) —— 只替换 pip 调用处的环境，其他逻辑不动
REPLACEMENTS: list[tuple[str, str]] = [
    (
        "source venv/bin/activate && pip install -U pip",
        "source venv/bin/activate && PYTHONPATH= pip install -U pip",
    ),
    (
        "venv/bin/pip install Cython",
        "PYTHONPATH= venv/bin/pip install Cython",
    ),
]


def patch(p4a_dir: Path) -> int:
    target = p4a_dir / "pythonforandroid" / "build.py"
    if not target.exists():
        print(f"[patch_p4a] 未找到 {target}，跳过（p4a 尚未下载？）")
        return 0

    text = target.read_text(encoding="utf-8")
    changed = 0
    for old, new in REPLACEMENTS:
        if new in text:
            print(f"[patch_p4a] 已打过补丁：{old[:48]}")
            continue
        if old not in text:
            print(f"[patch_p4a] 未匹配到原文（p4a 版本可能已更新）：{old[:48]}")
            continue
        text = text.replace(old, new)
        changed += 1

    if changed:
        target.write_text(text, encoding="utf-8")
    print(f"[patch_p4a] 完成，本次修改 {changed} 处 -> {target}")
    return 0


def main(argv: list[str]) -> int:
    p4a_dir = Path(argv[1]) if len(argv) > 1 else DEFAULT_P4A_DIR
    return patch(p4a_dir)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
