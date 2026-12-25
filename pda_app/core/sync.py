"""联网自动上传：把未同步任务、绑定明细与导出表格上传到电脑端服务。"""

import json
import urllib.request
import uuid
from pathlib import Path

from exporter import export_table

DEFAULT_TIMEOUT = 15


def upload_task(server_base_url: str, task: dict, bindings: list[dict], file_path: Path) -> dict:
    """以 multipart/form-data 上传任务数据及表格文件。"""
    url = server_base_url.rstrip("/") + "/api/tasks/upload"
    boundary = "----DtuBoundary" + uuid.uuid4().hex
    body = bytearray()

    def add_text(name: str, value: str) -> None:
        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8"))
        body.extend(value.encode("utf-8"))
        body.extend(b"\r\n")

    add_text("task_json", json.dumps(task, ensure_ascii=False))
    add_text("bindings_json", json.dumps(bindings, ensure_ascii=False))

    file_path = Path(file_path)
    body.extend(f"--{boundary}\r\n".encode("utf-8"))
    body.extend(
        f'Content-Disposition: form-data; name="file"; filename="{file_path.name}"\r\n'
        f"Content-Type: application/octet-stream\r\n\r\n".encode("utf-8")
    )
    body.extend(file_path.read_bytes())
    body.extend(b"\r\n")
    body.extend(f"--{boundary}--\r\n".encode("utf-8"))

    req = urllib.request.Request(
        url,
        data=bytes(body),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=DEFAULT_TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


def sync_pending(db, server_base_url: str, export_dir: str | Path) -> dict:
    """上传所有已结束且未同步的任务，返回统计与失败原因。"""
    result = {"success": 0, "failed": 0, "errors": []}
    if not server_base_url:
        result["errors"].append("尚未设置电脑端服务器地址")
        return result

    sql = "SELECT * FROM tasks WHERE sync_status='pending' AND status='finished' ORDER BY created_at"
    for row in db.get_pending_finished_tasks() if hasattr(db, "get_pending_finished_tasks") else [
        dict(r) for r in db.conn.execute(sql).fetchall()
    ]:
        try:
            bindings = db.get_bindings(row["id"])
            file_path = export_table(row, bindings, export_dir)
            upload_task(server_base_url, row, bindings, file_path)
            db.mark_task_uploaded(row["id"])
            result["success"] += 1
        except Exception as exc:  # 网络或服务暂不可用时保留 pending，下次自动重试
            result["failed"] += 1
            result["errors"].append(f"{row['machine_code']} {row['created_at']}: {exc}")
    return result
