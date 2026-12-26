"""核心业务规则自测：绕圈行组、二维码解析、本地数据库、表格导出。"""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pda_app" / "core"))
sys.path.insert(0, str(ROOT / "tests"))

from db import Database
from exporter import build_form_rows, export_csv, export_excel, export_table
from helpers import read_table_rows
from qr_parser import parse_qr
from rack import build_groups, group_label, resume_position, spindle_info


class TestRack(unittest.TestCase):
    def test_384_groups(self):
        groups = build_groups(384)
        self.assertEqual(len(groups), 96)
        self.assertEqual(groups[0], [1, 2, 3, 4])
        self.assertEqual(groups[1], [9, 10, 11, 12])
        self.assertEqual(groups[47], [377, 378, 379, 380])
        self.assertEqual(groups[48], [381, 382, 383, 384])
        self.assertEqual(groups[-1], [5, 6, 7, 8])
        flat = [n for g in groups for n in g]
        self.assertEqual(len(flat), 384)
        self.assertEqual(sorted(flat), list(range(1, 385)))

    def test_288_groups(self):
        groups = build_groups(288)
        self.assertEqual(len(groups), 72)
        self.assertEqual(groups[35], [281, 282, 283, 284])
        self.assertEqual(groups[36], [285, 286, 287, 288])
        self.assertEqual(groups[-1], [5, 6, 7, 8])
        flat = [n for g in groups for n in g]
        self.assertEqual(len(flat), 288)
        self.assertEqual(sorted(flat), list(range(1, 289)))

    def test_spindle_info(self):
        self.assertEqual(spindle_info(1), ("内侧", 1, 1))
        self.assertEqual(spindle_info(4), ("内侧", 1, 4))
        self.assertEqual(spindle_info(5), ("外侧", 1, 1))
        self.assertEqual(spindle_info(384), ("外侧", 48, 4))
        self.assertIn("原地转外侧", group_label(47, 384))

    def test_invalid_spindle_count(self):
        for bad in (0, 100, 385, -8):
            with self.assertRaises(ValueError):
                build_groups(bad)


class TestQrParser(unittest.TestCase):
    def test_sample(self):
        data = parse_qr("P4015-368dt/288F-L3-39#-11-2026/12/20/06\r\n")
        self.assertTrue(data.valid)
        self.assertEqual(data.batch, "P4015")
        self.assertEqual(data.spec, "368dt/288F")
        self.assertEqual(data.winder_position, "L3-39#-11")
        self.assertEqual(data.date, "2026/12/20")
        self.assertEqual(data.drop_no, "06")

    def test_invalid_keeps_raw(self):
        data = parse_qr("  UNKNOWN-CODE  ")
        self.assertFalse(data.valid)
        self.assertEqual(data.raw, "UNKNOWN-CODE")


class TestDatabaseAndExport(unittest.TestCase):
    def test_flow(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "pda.db")
            try:
                db.save_machine("A03", 384, "1号车间")
                db.save_machine("A05", 288)
                machines = {m["code"]: m for m in db.list_machines(only_active=True)}
                self.assertEqual(machines["A03"]["spindle_count"], 384)

                self.assertTrue(db.verify_user("admin", "123456"))
                self.assertFalse(db.verify_user("admin", "wrong"))

                task = db.create_task("A03", 384, "张三")
                qr = parse_qr("P4015-368dt/288F-L3-39#-11-2026/12/20/06")
                side, col, layer = spindle_info(2)
                db.save_binding(task["id"], 2, 0, side, col, layer, qr.to_dict())
                self.assertEqual(db.find_binding_by_qr(task["id"], qr.raw)["spindle_no"], 2)
                self.assertEqual(db.get_bindings(task["id"])[0]["drop_no"], "06")

                # 修改机台锭位数不影响已建任务
                db.save_machine("A03", 288)
                self.assertEqual(db.get_task(task["id"])["spindle_count"], 384)
                self.assertTrue(db.machine_is_used("A03"))

                db.finish_task(task["id"])
                task = db.get_task(task["id"])
                bindings = db.get_bindings(task["id"])

                # 无论装没装 openpyxl，主表都能按 A4 两页打印版式导出并读回
                for path in (
                    export_csv(task, bindings, tmp),
                    export_table(task, bindings, tmp),
                ):
                    rows = read_table_rows(path)
                    self.assertEqual(len(rows), 140)  # 2 页 × (标题+信息+表头+64 行+3 行落筒)
                    self.assertEqual(len(rows[0]), 9)  # 每页 3 区块 × 3 列
                    for page_start, first_spindle in ((0, 1), (70, 193)):
                        self.assertEqual(rows[page_start][0], "原丝锭位记录跟踪表")
                        info = rows[page_start + 1][0]
                        self.assertIn("机号：A03", info)
                        self.assertIn("投丝日期：2026/12/20", info)
                        self.assertIn("原丝规格：368dt/288F", info)
                        self.assertIn("原丝批号：P4015", info)
                        self.assertIn("投丝班别：________", info)
                        self.assertIn("班次：________", info)
                        self.assertEqual(rows[page_start + 2][:9], [
                            "锭号", "原丝位号及日期", "",
                            "锭号", "原丝位号及日期", "",
                            "锭号", "原丝位号及日期", "",
                        ])
                        self.assertEqual(rows[page_start + 3][0], str(first_spindle))
                        self.assertEqual(rows[page_start + 3][3], str(first_spindle + 64))
                        self.assertEqual(rows[page_start + 3][6], str(first_spindle + 128))
                        self.assertEqual(rows[page_start + 66][6], str(first_spindle + 191))
                        # 末尾 3 行落筒信息：每行一个标签且整行合并
                        for i, label in enumerate(("第一批落筒日期时间", "落筒班别/班次", "第一批落筒重量")):
                            self.assertTrue(rows[page_start + 67 + i][0].startswith(label))
                    # 2 号锭位已绑定：原丝位号及日期落在第 1 页第 1 区块的第 2 数据行
                    self.assertEqual(rows[4][0], "2")
                    self.assertEqual(rows[4][1], "L3-39#-11")
                    self.assertEqual(rows[4][2], "2026/12/20")

                # 显式验证 Excel 路径与「扫码明细」追溯工作表（有 openpyxl 时）
                try:
                    xlsx = export_excel(task, bindings, tmp)
                except ImportError:
                    pass
                else:
                    self.assertEqual(len(read_table_rows(xlsx)), 140)
                    details = read_table_rows(xlsx, "扫码明细")
                    self.assertEqual(len(details), 385)
                    self.assertIn("落次", details[0])
                    self.assertEqual(details[2][9], "2")
                    self.assertEqual(details[2][10], "P4015")
                    self.assertEqual(details[2][12], "L3-39#-11")
                    self.assertEqual(details[2][13], "2026/12/20")
                    self.assertEqual(details[2][14], "06")
            finally:
                db.close()

    def test_288_no_phantom_spindles(self):
        """288 锭导出表不应出现超过 288 的锭号（避免统计员误判为漏扫）。"""
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "pda.db")
            try:
                db.save_machine("A05", 288)
                task = db.create_task("A05", 288, "张三")
                task = db.get_task(task["id"])
                rows = build_form_rows(task, [], tmp)
                # 收集两页所有数据行里的锭号
                spindle_nos = []
                for page_start in (0, 70):
                    for r in rows[page_start + 3:page_start + 67]:
                        for i in range(0, len(r), 3):
                            if r[i]:
                                spindle_nos.append(int(r[i]))
                self.assertEqual(max(spindle_nos), 288)
                self.assertNotIn(289, spindle_nos)
                self.assertNotIn(320, spindle_nos)
            finally:
                db.close()

    def test_a4_print_format(self):
        """A4 两页打印：每页 3 组、标题/信息/表头/落筒按页合并、手动分页符与页宽设置。"""
        try:
            from openpyxl import load_workbook
        except ImportError:
            self.skipTest("未安装 openpyxl")
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            task = {"id": "print-demo", "machine_code": "A03", "spindle_count": 384,
                    "operator": "张三", "created_at": "2026-12-25 12:05:00"}
            bindings = []
            for no in range(1, 385):
                bindings.append({
                    "spindle_no": no, "batch": "P4015", "spec": "368dt/288F",
                    "winder_position": "L3-39#-11", "date_text": "2026/12/20",
                    "drop_no": "06", "qr_raw": "P4015-368dt/288F-L3-39#-11-2026/12/20/06",
                    "scanned_at": "2026-12-25 12:05:00", "remark": "",
                })
            path = export_excel(task, bindings, tmp)
            wb = load_workbook(path)
            ws = wb.active
            self.assertEqual(ws.max_row, 140)
            self.assertEqual(ws.max_column, 9)
            self.assertEqual(ws.page_setup.orientation, "portrait")
            self.assertEqual(str(ws.page_setup.paperSize), str(ws.PAPERSIZE_A4))
            self.assertEqual(ws.page_setup.fitToWidth, 1)
            self.assertEqual(ws.page_setup.fitToHeight, 0)
            self.assertEqual([b.id for b in ws.row_breaks.brk], [70])
            self.assertEqual(ws.print_area, "'原丝锭位记录跟踪表'!$A$1:$I$140")
            merged = {str(r) for r in ws.merged_cells.ranges}
            for expected in ("A1:I1", "A2:I2", "A68:I68", "A69:I69", "A70:I70",
                             "B3:C3", "E3:F3", "H3:I3",
                             "A71:I71", "A72:I72", "A138:I138", "A139:I139", "A140:I140",
                             "B73:C73", "E73:F73", "H73:I73"):
                self.assertIn(expected, merged)

            # 288 锭同样两页，第 2 页仅到 288，超出锭位留空
            task288 = dict(task, spindle_count=288)
            path288 = export_excel(task288, bindings[:288], tmp)
            ws288 = load_workbook(path288).active
            self.assertEqual(ws288.max_row, 140)
            self.assertEqual(ws288["A74"].value, "193")
            self.assertEqual(ws288["D105"].value, "288")  # 第 2 区块 257-320 的第 32 行
            self.assertIsNone(ws288["D137"].value)  # 超出 288 的锭位留空
            self.assertIsNone(ws288["H137"].value)
            self.assertIsNone(ws288["I137"].value)
            self.assertEqual([b.id for b in ws288.row_breaks.brk], [70])
            wb.close()

    def test_resume_progress(self):
        """断点恢复：扫 1、2 号退出后继续应从 3 号开始，重扫低号位不回退，旧库自动迁移。"""
        groups = build_groups(384)
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "pda.db")
            try:
                task = db.create_task("A03", 384, "张三")
                qr = parse_qr("P4015-368dt/288F-L3-39#-11-2026/12/20/06")
                for no in (1, 2):
                    side, col, layer = spindle_info(no)
                    db.save_binding(task["id"], no, 0, side, col, layer, qr.to_dict())
                t = db.get_task(task["id"])
                self.assertEqual(t["last_spindle_no"], 2)
                bound = {b["spindle_no"] for b in db.get_bindings(t["id"])}
                gi, si, next_no = resume_position(groups, t["last_spindle_no"], bound)
                self.assertEqual((gi, si, next_no), (0, 2, 3))

                # 重扫 1 号不应把断点拉回开头
                side, col, layer = spindle_info(1)
                db.save_binding(task["id"], 1, 0, side, col, layer, qr.to_dict())
                self.assertEqual(db.get_task(task["id"])["last_spindle_no"], 2)

                # 拐弯处：扫完 377-380 后接 381-384
                for no in range(377, 381):
                    side, col, layer = spindle_info(no)
                    db.save_binding(task["id"], no, 47, side, col, layer, qr.to_dict())
                bound = {b["spindle_no"] for b in db.get_bindings(task["id"])}
                gi, si, next_no = resume_position(groups, db.get_task(task["id"])["last_spindle_no"], bound)
                self.assertEqual((gi, si, next_no), (48, 0, 381))

                # 全扫完返回 None
                all_bound = set(range(1, 385))
                self.assertEqual(resume_position(groups, 384, all_bound)[2], None)
            finally:
                db.close()

            # 模拟旧版数据库（缺 last_spindle_no 列），重新打开后应自动补列并按明细回填
            import sqlite3
            conn = sqlite3.connect(str(Path(tmp) / "old.db"))
            conn.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, machine_code TEXT, spindle_count INTEGER, "
                         "operator TEXT, status TEXT, sync_status TEXT, created_at TEXT)")
            conn.execute("INSERT INTO tasks VALUES ('t1','A03',384,'张三','in_progress','pending','2026-12-25 10:00:00')")
            conn.execute("CREATE TABLE bindings (task_id TEXT, spindle_no INTEGER, group_index INTEGER, "
                         "side TEXT, column_no INTEGER, layer_no INTEGER, qr_raw TEXT, batch TEXT, spec TEXT, "
                         "winder_position TEXT, date_text TEXT, scanned_at TEXT, remark TEXT)")
            conn.execute("INSERT INTO bindings VALUES ('t1',2,0,'内侧',1,2,'raw','P4015','368dt/288F',"
                         "'L3-39#-11','2026/12/20','2026-12-25 10:01:00','')")
            conn.commit()
            conn.close()
            old_db = Database(Path(tmp) / "old.db")
            try:
                self.assertEqual(old_db.get_task("t1")["last_spindle_no"], 2)
                self.assertEqual(old_db.get_bindings("t1")[0]["drop_no"], "")
            finally:
                old_db.close()

    def test_users_and_export_dir(self):
        """用户管理（新增/改密/删除/最小保留）与导出目录解析。"""
        import os
        import sys
        import tempfile
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pda_app" / "core"))
        from paths import get_export_dir

        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "pda.db")
            try:
                self.assertTrue(db.verify_user("admin", "123456"))
                db.add_user("zhangsan", "8888")
                self.assertTrue(db.verify_user("zhangsan", "8888"))
                self.assertEqual([u["username"] for u in db.list_users()], ["admin", "zhangsan"])
                with self.assertRaises(ValueError):
                    db.add_user("zhangsan", "9999")
                db.change_password("zhangsan", "6666")
                self.assertTrue(db.verify_user("zhangsan", "6666"))
                db.delete_user("zhangsan")
                self.assertEqual(len(db.list_users()), 1)
                with self.assertRaises(ValueError):
                    db.delete_user("admin")
            finally:
                db.close()

        old = os.environ.get("DTU_DATA_DIR")
        os.environ["DTU_DATA_DIR"] = tmp
        try:
            self.assertEqual(get_export_dir(), Path(tmp) / "exports")
            self.assertTrue((Path(tmp) / "exports").is_dir())
        finally:
            if old is None:
                os.environ.pop("DTU_DATA_DIR", None)
            else:
                os.environ["DTU_DATA_DIR"] = old


if __name__ == "__main__":
    unittest.main(verbosity=2)
