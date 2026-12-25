"""PDA 本地 SQLite 数据库：机台配置、任务快照、绑定明细、登录账号、同步状态。"""

import hashlib
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def hash_password(password: str, salt: str = "dtu_pda_v1") -> str:
    """临时方案用的本地口令摘要；正式长期系统应改用 PBKDF2/bcrypt。"""
    return hashlib.sha256((salt + password).encode("utf-8")).hexdigest()


class Database:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()
        self._ensure_default_user()

    def _create_tables(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS users (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                username      TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS machines (
                code          TEXT PRIMARY KEY,
                spindle_count INTEGER NOT NULL,
                note          TEXT NOT NULL DEFAULT '',
                active        INTEGER NOT NULL DEFAULT 1,
                created_at    TEXT NOT NULL,
                updated_at    TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tasks (
                id            TEXT PRIMARY KEY,
                machine_code  TEXT NOT NULL,
                spindle_count INTEGER NOT NULL,
                operator      TEXT NOT NULL DEFAULT '',
                status        TEXT NOT NULL DEFAULT 'in_progress',
                sync_status   TEXT NOT NULL DEFAULT 'pending',
                last_spindle_no INTEGER NOT NULL DEFAULT 0,
                created_at    TEXT NOT NULL,
                finished_at   TEXT,
                uploaded_at   TEXT
            );
            CREATE TABLE IF NOT EXISTS bindings (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id         TEXT NOT NULL,
                spindle_no      INTEGER NOT NULL,
                group_index     INTEGER NOT NULL,
                side            TEXT NOT NULL,
                column_no       INTEGER NOT NULL,
                layer_no        INTEGER NOT NULL,
                qr_raw          TEXT NOT NULL DEFAULT '',
                batch           TEXT NOT NULL DEFAULT '',
                spec            TEXT NOT NULL DEFAULT '',
                winder_position TEXT NOT NULL DEFAULT '',
                date_text       TEXT NOT NULL DEFAULT '',
                drop_no         TEXT NOT NULL DEFAULT '',
                scanned_at      TEXT NOT NULL,
                remark          TEXT NOT NULL DEFAULT '',
                UNIQUE(task_id, spindle_no)
            );
            CREATE INDEX IF NOT EXISTS idx_bindings_task ON bindings(task_id);
            CREATE INDEX IF NOT EXISTS idx_tasks_sync ON tasks(sync_status);
            """
        )
        # 兼容旧版数据库：补齐落次列与断点列
        bcols = {r["name"] for r in self.conn.execute("PRAGMA table_info(bindings)").fetchall()}
        if "drop_no" not in bcols:
            self.conn.execute("ALTER TABLE bindings ADD COLUMN drop_no TEXT NOT NULL DEFAULT ''")
        tcols = {r["name"] for r in self.conn.execute("PRAGMA table_info(tasks)").fetchall()}
        if "last_spindle_no" not in tcols:
            self.conn.execute("ALTER TABLE tasks ADD COLUMN last_spindle_no INTEGER NOT NULL DEFAULT 0")
            # 旧任务按已有绑定明细补齐断点
            self.conn.execute(
                "UPDATE tasks SET last_spindle_no = COALESCE("
                "(SELECT MAX(b.spindle_no) FROM bindings b WHERE b.task_id = tasks.id), 0)"
            )
        self.conn.commit()

    def _ensure_default_user(self) -> None:
        if not self.conn.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            self.conn.execute(
                "INSERT INTO users(username, password_hash) VALUES (?, ?)",
                ("admin", hash_password("123456")),
            )
            self.conn.commit()

    # ---------- 设置 ----------
    def get_setting(self, key: str, default: str = "") -> str:
        row = self.conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO settings(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        self.conn.commit()

    # ---------- 登录与账号管理 ----------
    def verify_user(self, username: str, password: str) -> bool:
        row = self.conn.execute(
            "SELECT password_hash FROM users WHERE username=?", (username.strip(),)
        ).fetchone()
        return bool(row and row["password_hash"] == hash_password(password))

    def list_users(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT id, username FROM users ORDER BY id"
        ).fetchall()]

    def add_user(self, username: str, password: str) -> None:
        username = username.strip()
        if not username:
            raise ValueError("账号不能为空")
        if len(password) < 4:
            raise ValueError("密码至少 4 位")
        if self.conn.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
            raise ValueError("账号已存在")
        self.conn.execute(
            "INSERT INTO users(username, password_hash) VALUES (?, ?)",
            (username, hash_password(password)),
        )
        self.conn.commit()

    def delete_user(self, username: str) -> None:
        count = self.conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if count <= 1:
            raise ValueError("至少保留一个账号")
        self.conn.execute("DELETE FROM users WHERE username=?", (username.strip(),))
        self.conn.commit()

    def change_password(self, username: str, new_password: str) -> None:
        if len(new_password) < 4:
            raise ValueError("密码至少 4 位")
        cur = self.conn.execute(
            "UPDATE users SET password_hash=? WHERE username=?",
            (hash_password(new_password), username.strip()),
        )
        if cur.rowcount == 0:
            raise ValueError("账号不存在")
        self.conn.commit()

    # ---------- 机台基础配置 ----------
    def list_machines(self, only_active: bool = False) -> list[dict]:
        sql = "SELECT * FROM machines"
        if only_active:
            sql += " WHERE active=1"
        sql += " ORDER BY code"
        return [dict(r) for r in self.conn.execute(sql).fetchall()]

    def save_machine(self, code: str, spindle_count: int, note: str = "") -> None:
        code = code.strip()
        if not code:
            raise ValueError("机台号不能为空")
        if spindle_count <= 0 or spindle_count % 8 != 0:
            raise ValueError("锭位数必须是 8 的正倍数")
        ts = now_text()
        self.conn.execute(
            "INSERT INTO machines(code, spindle_count, note, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(code) DO UPDATE SET spindle_count=excluded.spindle_count, "
            "note=excluded.note, active=1, updated_at=excluded.updated_at",
            (code, spindle_count, note.strip(), ts, ts),
        )
        self.conn.commit()

    def set_machine_active(self, code: str, active: bool) -> None:
        self.conn.execute(
            "UPDATE machines SET active=?, updated_at=? WHERE code=?",
            (1 if active else 0, now_text(), code),
        )
        self.conn.commit()

    def machine_is_used(self, code: str) -> bool:
        return bool(
            self.conn.execute("SELECT 1 FROM tasks WHERE machine_code=? LIMIT 1", (code,)).fetchone()
        )

    # ---------- 任务 ----------
    def create_task(self, machine_code: str, spindle_count: int, operator: str = "") -> dict:
        task = {
            "id": uuid.uuid4().hex,
            "machine_code": machine_code,
            "spindle_count": spindle_count,  # 任务快照，之后改机台配置不影响本任务
            "operator": operator.strip(),
            "status": "in_progress",
            "sync_status": "pending",
            "last_spindle_no": 0,
            "created_at": now_text(),
            "finished_at": None,
            "uploaded_at": None,
        }
        self.conn.execute(
            "INSERT INTO tasks(id, machine_code, spindle_count, operator, status, sync_status, created_at) "
            "VALUES (:id, :machine_code, :spindle_count, :operator, :status, :sync_status, :created_at)",
            task,
        )
        self.conn.commit()
        return task

    def get_task(self, task_id: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        return dict(row) if row else None

    def list_tasks(self, status: str | None = None) -> list[dict]:
        sql = "SELECT * FROM tasks"
        if status:
            sql += " WHERE status=?"
        sql += " ORDER BY created_at DESC"
        return [dict(r) for r in self.conn.execute(sql).fetchall()]

    def finish_task(self, task_id: str) -> None:
        self.conn.execute(
            "UPDATE tasks SET status='finished', finished_at=? WHERE id=?",
            (now_text(), task_id),
        )
        self.conn.commit()

    def mark_task_uploaded(self, task_id: str) -> None:
        self.conn.execute(
            "UPDATE tasks SET sync_status='uploaded', uploaded_at=? WHERE id=?",
            (now_text(), task_id),
        )
        self.conn.commit()

    # ---------- 绑定明细 ----------
    def save_binding(self, task_id: str, spindle_no: int, group_index: int,
                     side: str, column_no: int, layer_no: int, qr_data: dict,
                     remark: str = "") -> None:
        self.conn.execute(
            "INSERT INTO bindings(task_id, spindle_no, group_index, side, column_no, layer_no, "
            "qr_raw, batch, spec, winder_position, date_text, drop_no, scanned_at, remark) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(task_id, spindle_no) DO UPDATE SET "
            "group_index=excluded.group_index, side=excluded.side, column_no=excluded.column_no, "
            "layer_no=excluded.layer_no, qr_raw=excluded.qr_raw, batch=excluded.batch, "
            "spec=excluded.spec, winder_position=excluded.winder_position, "
            "date_text=excluded.date_text, drop_no=excluded.drop_no, "
            "scanned_at=excluded.scanned_at, remark=excluded.remark",
            (
                task_id, spindle_no, group_index, side, column_no, layer_no,
                qr_data.get("raw", ""), qr_data.get("batch", ""),
                qr_data.get("spec", ""), qr_data.get("winder_position", ""),
                qr_data.get("date", ""), qr_data.get("drop_no", ""),
                now_text(), remark,
            ),
        )
        # 记录断点（只前进不回退，补扫/重扫低号位不会把进度拉回开头）
        self.conn.execute(
            "UPDATE tasks SET last_spindle_no = MAX(last_spindle_no, ?) WHERE id=?",
            (spindle_no, task_id),
        )
        self.conn.commit()

    def delete_binding(self, task_id: str, spindle_no: int) -> None:
        self.conn.execute(
            "DELETE FROM bindings WHERE task_id=? AND spindle_no=?", (task_id, spindle_no)
        )
        self.conn.commit()

    def get_bindings(self, task_id: str) -> list[dict]:
        return [
            dict(r) for r in self.conn.execute(
                "SELECT * FROM bindings WHERE task_id=? ORDER BY spindle_no", (task_id,)
            ).fetchall()
        ]

    def find_binding_by_qr(self, task_id: str, qr_raw: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM bindings WHERE task_id=? AND qr_raw=? LIMIT 1",
            (task_id, qr_raw),
        ).fetchone()
        return dict(row) if row else None

    def close(self) -> None:
        self.conn.close()
