"""给 buildozer 使用的 python-for-android 打补丁（无人值守 / 新版 Python 兼容）。

已修复的两个坑
--------------
1. ``pythonforandroid/build.py``（run_pymodules_install）
   p4a 建好 Android 构建 venv 后调用 venv 里的 pip；当 hostpython 为 Python 3.14
   时会因 pip 子模块与 PYTHONPATH 上目标 site-packages 的 pip 串味而报
   ``ImportError: cannot import name 'capture_logging'``。
   处理：pip 调用前清空 ``PYTHONPATH``。

2. ``pythonforandroid/recipe.py``（PyProjectRecipe.build_arch，kivy 等配方走这里）
   p4a 用 ``python -m build --wheel`` 构建配方 wheel；pypa/build 默认会再建一个
   隔离虚拟环境，而该环境里的 python 是从 hostpython 复制来的（没有正常的
   lib-dynload 搜索路径），导入标准库会直接崩：
       ModuleNotFoundError: No module named 'math'
       ERROR Backend 'setuptools.build_meta:__legacy__' is not available.
   处理：给 ``python -m build`` 加 ``--no-isolation --skip-dependency-check``，
   让 build 直接用当前（p4a 已准备好的）hostpython 环境构建——该环境里
   build / setuptools / wheel / cython 都已由 p4a 装好。
   同时把 ``wheel`` 加进 install_hostpython_prerequisites 的包列表，保证
   --no-isolation 时构建后端与 bdist_wheel 都在位。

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

# (文件相对路径, 原文, 替换后)
REPLACEMENTS: list[tuple[str, str, str]] = [
    (
        "pythonforandroid/build.py",
        "source venv/bin/activate && pip install -U pip",
        "source venv/bin/activate && PYTHONPATH= pip install -U pip",
    ),
    (
        "pythonforandroid/build.py",
        "venv/bin/pip install Cython",
        "PYTHONPATH= venv/bin/pip install Cython",
    ),
    (
        "pythonforandroid/recipe.py",
        (
            '        build_args = [\n'
            '            "-m",\n'
            '            "build",\n'
            '            "--wheel",\n'
            '            "--config-setting",\n'
        ),
        (
            '        build_args = [\n'
            '            "-m",\n'
            '            "build",\n'
            '            "--wheel",\n'
            '            "--no-isolation",\n'
            '            "--skip-dependency-check",\n'
            '            "--config-setting",\n'
        ),
    ),
    (
        "pythonforandroid/recipe.py",
        'packages=["build[virtualenv]", "pip", "setuptools"] + self.hostpython_prerequisites',
        'packages=["build[virtualenv]", "pip", "setuptools", "wheel"] + self.hostpython_prerequisites',
    ),
]


def patch(p4a_dir: Path) -> int:
    touched: dict[str, str] = {}
    changed = 0
    for rel, old, new in REPLACEMENTS:
        target = p4a_dir / rel
        if rel not in touched:
            if not target.exists():
                print(f"[patch_p4a] 未找到 {target}，跳过（p4a 尚未下载？）")
                touched[rel] = ""
                continue
            touched[rel] = target.read_text(encoding="utf-8")
        text = touched[rel]
        if not text:
            continue
        if new in text:
            print(f"[patch_p4a] 已打过补丁：{rel} :: {old.strip().splitlines()[0][:44]}")
            continue
        if old not in text:
            print(f"[patch_p4a] 未匹配到原文（p4a 版本可能已更新）：{rel} :: {old.strip().splitlines()[0][:44]}")
            continue
        touched[rel] = text.replace(old, new, 1)
        changed += 1
        print(f"[patch_p4a] 已打补丁：{rel} :: {new.strip().splitlines()[0][:44]}")

    for rel, text in touched.items():
        if text:
            (p4a_dir / rel).write_text(text, encoding="utf-8")

    print(f"[patch_p4a] 完成，本次修改 {changed} 处")
    return 0


def main(argv: list[str]) -> int:
    p4a_dir = Path(argv[1]) if len(argv) > 1 else DEFAULT_P4A_DIR
    return patch(p4a_dir)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
