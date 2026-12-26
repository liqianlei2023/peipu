"""端到端自测：PDA 导出表格 → 上传 → 电脑端网页接口查询/预览/下载。"""

import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pda_app" / "core"))
sys.path.insert(0, str(ROOT / "server"))
sys.path.insert(0, str(ROOT / "tests"))

from db import Database
from exporter import export_table
from helpers import read_table_rows
from qr_parser import parse_qr
from rack import spindle_info
from sync import upload_task
import server as srv


class TestE2E(unittest.TestCase):
    def test_upload_list_preview_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            srv.DATA_DIR = tmp / "server_data"
            srv.UPLOAD_DIR = srv.DATA_DIR / "uploads"
            srv.DB_PATH = srv.DATA_DIR / "server.db"
            srv.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

            httpd = ThreadingHTTPServer(("127.0.0.1", 0), srv.Handler)
            port = httpd.server_address[1]
            base = f"http://127.0.0.1:{port}"
            threading.Thread(target=httpd.serve_forever, daemon=True).start()

            try:
                db = Database(tmp / "pda.db")
                try:
                    db.save_machine("A03", 384)
                    task = db.create_task("A03", 384, "张三")
                    qr = parse_qr("P4015-368dt/288F-L3-39#-11-2026/12/20/06")
                    side, col, layer = spindle_info(2)
                    db.save_binding(task["id"], 2, 0, side, col, layer, qr.to_dict())
                    db.finish_task(task["id"])
                    task = db.get_task(task["id"])
                    bindings = db.get_bindings(task["id"])
                    path = export_table(task, bindings, tmp / "exports")

                    res = upload_task(base, task, bindings, path)
                    self.assertTrue(res["ok"])
                    db.mark_task_uploaded(task["id"])

                    with urllib.request.urlopen(base + "/api/tasks") as r:
                        items = json.loads(r.read().decode("utf-8"))["items"]
                    self.assertEqual(len(items), 1)
                    self.assertEqual(items[0]["machine_code"], "A03")
                    self.assertEqual(items[0]["scanned_count"], 1)
                    self.assertEqual(items[0]["complete_rate"], "0.3%")

                    with urllib.request.urlopen(base + f"/api/tasks/{task['id']}") as r:
                        detail = json.loads(r.read().decode("utf-8"))
                    self.assertEqual(detail["bindings"][0]["spec"], "368dt/288F")
                    self.assertEqual(detail["bindings"][0]["drop_no"], "06")

                    with urllib.request.urlopen(base + f"/api/tasks/{task['id']}/download") as r:
                        content = r.read()
                    saved = tmp / ("downloaded" + Path(items[0]["file_name"]).suffix)
                    saved.write_bytes(content)
                    rows = read_table_rows(saved)
                    self.assertEqual(len(rows), 140)  # A4 两页 × 70 行
                    self.assertEqual(rows[0][0], "原丝锭位记录跟踪表")
                    self.assertEqual(rows[70][0], "原丝锭位记录跟踪表")
                    self.assertIn("机号：A03", rows[1][0])
                    self.assertIn("投丝日期：2026/12/20", rows[1][0])
                    self.assertIn("原丝规格：368dt/288F", rows[1][0])
                    self.assertIn("原丝批号：P4015", rows[1][0])
                    self.assertEqual(rows[4][:3], ["2", "L3-39#-11", "2026/12/20"])
                    self.assertEqual(rows[73][0], "193")
                    if saved.suffix.lower() == ".xlsx":
                        details = read_table_rows(saved, "扫码明细")
                        self.assertEqual(len(details), 385)
                        self.assertIn("落次", details[0])
                        self.assertEqual(details[2][14], "06")
                finally:
                    db.close()
            finally:
                httpd.shutdown()
                httpd.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
