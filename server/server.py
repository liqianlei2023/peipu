"""电脑端服务与网页（零第三方依赖，仅用 Python 标准库）。

接收 PDA 上传的挂丝绑定表格，提供列表查询、明细预览与文件下载。
启动：python server.py  或双击上层目录的「启动电脑端网页服务.bat」
访问：http://本机IP:8000
"""

import json
import mimetypes
import sqlite3
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
STATIC_DIR = BASE_DIR / "static"
DB_PATH = DATA_DIR / "server.db"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS tasks (
            id            TEXT PRIMARY KEY,
            machine_code  TEXT NOT NULL,
            spindle_count INTEGER NOT NULL,
            operator      TEXT NOT NULL DEFAULT '',
            status        TEXT NOT NULL DEFAULT 'finished',
            created_at    TEXT NOT NULL,
            finished_at   TEXT,
            uploaded_at   TEXT NOT NULL,
            scanned_count INTEGER NOT NULL DEFAULT 0,
            file_name     TEXT NOT NULL,
            file_path     TEXT NOT NULL,
            bindings_json TEXT NOT NULL DEFAULT '[]'
        )
        """
    )
    conn.commit()
    return conn


def parse_multipart(content_type: str, body: bytes) -> dict[str, tuple[str, bytes]]:
    """解析 multipart/form-data，返回 {字段名: (文件名, 内容)}。"""
    result: dict[str, tuple[str, bytes]] = {}
    marker = "boundary="
    if marker not in content_type:
        return result
    boundary = content_type.split(marker, 1)[1].split(";")[0].strip().strip('"')
    delimiter = ("--" + boundary).encode("utf-8")
    for part in body.split(delimiter):
        part = part.strip(b"\r\n")
        if not part or part == b"--":
            continue
        if b"\r\n\r\n" not in part:
            continue
        head, data = part.split(b"\r\n\r\n", 1)
        head_text = head.decode("utf-8", errors="ignore")
        name = ""
        filename = ""
        for line in head_text.splitlines():
            if "Content-Disposition" in line and 'name="' in line:
                name = line.split('name="', 1)[1].split('"', 1)[0]
                if 'filename="' in line:
                    filename = line.split('filename="', 1)[1].split('"', 1)[0]
        if name:
            result[name] = (filename, data.rstrip(b"\r\n"))
    return result


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {self.address_string()} {fmt % args}")

    def _send_json(self, obj, status=HTTPStatus.OK):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_file(self, path: Path, filename: str | None = None):
        if not path.exists():
            return self._send_json({"detail": "文件不存在"}, HTTPStatus.NOT_FOUND)
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        if filename:
            from urllib.parse import quote
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(filename)}")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        query = parse_qs(parsed.query)

        if path == "/":
            return self._send_file(STATIC_DIR / "index.html")
        if path.startswith("/static/"):
            rel = path[len("/static/"):].replace("..", "")
            return self._send_file(STATIC_DIR / rel)

        if path == "/api/tasks":
            conn = get_conn()
            try:
                sql = ("SELECT id, machine_code, spindle_count, operator, status, created_at, "
                       "finished_at, uploaded_at, scanned_count, file_name FROM tasks WHERE 1=1")
                params: list = []
                for key, col in [("machine_code", "machine_code"), ("date_from", "substr(created_at,1,10)"),
                                 ("date_to", "substr(created_at,1,10)")]:
                    if query.get(key, [""])[0]:
                        op = ">=" if key == "date_from" else "<=" if key == "date_to" else "="
                        sql += f" AND {col}{op}?"
                        params.append(query[key][0])
                if query.get("spindle_count", [""])[0]:
                    sql += " AND spindle_count=?"
                    params.append(int(query["spindle_count"][0]))
                if query.get("operator", [""])[0]:
                    sql += " AND operator LIKE ?"
                    params.append(f"%{query['operator'][0]}%")
                sql += " ORDER BY uploaded_at DESC"
                rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
                for r in rows:
                    total = r["spindle_count"] or 0
                    r["complete_rate"] = f"{r['scanned_count'] / total * 100:.1f}%" if total else "0%"
                return self._send_json({"items": rows})
            finally:
                conn.close()

        if path.startswith("/api/tasks/") and path.endswith("/download"):
            task_id = path.split("/")[3]
            conn = get_conn()
            try:
                row = conn.execute("SELECT file_name, file_path FROM tasks WHERE id=?", (task_id,)).fetchone()
                if not row:
                    return self._send_json({"detail": "任务不存在"}, HTTPStatus.NOT_FOUND)
                return self._send_file(Path(row["file_path"]), row["file_name"])
            finally:
                conn.close()

        if path.startswith("/api/tasks/"):
            task_id = path.split("/")[3]
            conn = get_conn()
            try:
                row = conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
                if not row:
                    return self._send_json({"detail": "任务不存在"}, HTTPStatus.NOT_FOUND)
                data = dict(row)
                data["bindings"] = json.loads(data.pop("bindings_json"))
                return self._send_json(data)
            finally:
                conn.close()

        return self._send_json({"detail": "接口不存在"}, HTTPStatus.NOT_FOUND)

    def do_POST(self):
        if unquote(urlparse(self.path).path) != "/api/tasks/upload":
            return self._send_json({"detail": "接口不存在"}, HTTPStatus.NOT_FOUND)
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        parts = parse_multipart(self.headers.get("Content-Type", ""), body)
        if "task_json" not in parts or "bindings_json" not in parts:
            return self._send_json({"detail": "缺少任务数据"}, HTTPStatus.BAD_REQUEST)
        try:
            task = json.loads(parts["task_json"][1].decode("utf-8"))
            bindings = json.loads(parts["bindings_json"][1].decode("utf-8"))
        except json.JSONDecodeError as exc:
            return self._send_json({"detail": f"JSON 格式错误: {exc}"}, HTTPStatus.BAD_REQUEST)

        task_id = str(task.get("id") or "").strip()
        if not task_id:
            return self._send_json({"detail": "缺少任务 ID"}, HTTPStatus.BAD_REQUEST)

        filename, content = parts.get("file", ("table.xlsx", b""))
        safe_name = Path(filename or "table.xlsx").name
        dest = UPLOAD_DIR / f"{task_id}_{safe_name}"
        dest.write_bytes(content)

        conn = get_conn()
        try:
            conn.execute(
                "INSERT INTO tasks(id, machine_code, spindle_count, operator, status, created_at, "
                "finished_at, uploaded_at, scanned_count, file_name, file_path, bindings_json) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET "
                "machine_code=excluded.machine_code, spindle_count=excluded.spindle_count, "
                "operator=excluded.operator, status=excluded.status, created_at=excluded.created_at, "
                "finished_at=excluded.finished_at, uploaded_at=excluded.uploaded_at, "
                "scanned_count=excluded.scanned_count, file_name=excluded.file_name, "
                "file_path=excluded.file_path, bindings_json=excluded.bindings_json",
                (
                    task_id,
                    str(task.get("machine_code", "")),
                    int(task.get("spindle_count", 0)),
                    str(task.get("operator", "")),
                    str(task.get("status", "finished")),
                    str(task.get("created_at", "")),
                    task.get("finished_at"),
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    len(bindings),
                    safe_name,
                    str(dest),
                    json.dumps(bindings, ensure_ascii=False),
                ),
            )
            conn.commit()
        finally:
            conn.close()
        return self._send_json({"ok": True, "task_id": task_id})


def main():
    import os
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"加弹挂丝扫码绑定表格服务已启动：http://127.0.0.1:{port}")
    print("PDA 请连接同一局域网，在「同步状态」填入 http://本电脑IP:8000")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
