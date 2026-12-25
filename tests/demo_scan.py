"""模拟扫码流程演示：无需 PDA、无需装包，直接看绕圈行组与二维码解析效果。

运行：python tests/demo_scan.py
"""

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pda_app" / "core"))

from db import Database
from exporter import export_table
from qr_parser import parse_qr
from rack import build_groups, group_label, spindle_info
from sync import upload_task

SAMPLE_CODES = [
    "P4015-368dt/288F-L3-39#-11-2026/12/20/06",
    "P4015-368dt/288F-L3-39#-12-2026/12/20/06",
    "P4015-368dt/288F-L3-39#-13-2026/12/20/06",
    "P4015-368dt/288F-L3-39#-14-2026/12/20/06",
    "P4016-368dt/288F-L3-40#-1-2026/12/20/07",
    "P4016-368dt/288F-L3-40#-2-2026/12/20/07",
    "P4016-368dt/288F-L3-40#-3-2026/12/20/07",
    "P4016-368dt/288F-L3-40#-4-2026/12/20/07",
]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        db = Database(Path(tmp) / "demo.db")
        db.save_machine("A03", 384)
        db.save_machine("A05", 288)
        print("机台配置：", [(m["code"], m["spindle_count"]) for m in db.list_machines()])
        print("默认登录：admin / 123456 ->", db.verify_user("admin", "123456"))
        print()

        task = db.create_task("A03", 384, "张三")
        groups = build_groups(384)
        print(f"新建任务：A03 / 384锭 / 共 {len(groups)} 个行组")
        print("前 3 组：", groups[:3])
        print("拐弯处：", groups[47], "→", groups[48])
        print("末组：", groups[-1], "\n")

        print("--- 模拟连续扫码（前 2 组，共 8 次）---")
        for i, code in enumerate(SAMPLE_CODES):
            group_index, slot_index = divmod(i, 4)
            spindle_no = groups[group_index][slot_index]
            qr = parse_qr(code + "\r\n")
            side, col, layer = spindle_info(spindle_no)
            db.save_binding(task["id"], spindle_no, group_index, side, col, layer, qr.to_dict())
            print(
                f"第 {i+1:>2} 扫 → {group_label(group_index, 384):<26} "
                f"绑定 {spindle_no:>3} 号（{side}第{col}列第{layer}层）"
                f" | 批号={qr.batch} 规格={qr.spec} 卷绕机位={qr.winder_position} 日期={qr.date} 落次={qr.drop_no}"
            )

        print("\n--- 异常码容错演示 ---")
        bad = parse_qr("BAD-CODE-NO-DATE\r\n")
        print("原文：", repr(bad.raw), "解析成功：", bad.valid, "→ 保留原文并弹窗手填\n")

        print("--- 重复码校验演示 ---")
        dup = db.find_binding_by_qr(task["id"], SAMPLE_CODES[0])
        print(f"扫到已用码 → 提示：该码已绑定在 {dup['spindle_no']} 号锭位，是否改绑？\n")

        db.finish_task(task["id"])
        task = db.get_task(task["id"])
        bindings = db.get_bindings(task["id"])
        out = export_table(task, bindings, ROOT / "示例输出")
        print("已导出表格：", out)

        server = "http://127.0.0.1:8000"
        try:
            res = upload_task(server, task, bindings, out)
            db.mark_task_uploaded(task["id"])
            print(f"已上传到 {server}：{res}（打开网页即可看到本条演示记录）")
        except Exception as exc:
            print(f"网页服务未启动，跳过上传（{type(exc).__name__}）。双击「启动电脑端网页服务.bat」后可上传。")
        db.close()


if __name__ == "__main__":
    main()
