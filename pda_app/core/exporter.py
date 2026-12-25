"""单台机挂丝绑定表格导出：按「原丝锭位记录跟踪表」版式输出 .xlsx / .csv。

版式（与车间纸质表单一致）：
  第 1 行：标题「原丝锭位记录跟踪表」（整行合并）
  第 2 行：机号 / 投丝日期 / 投丝班别 / 班次 / 原丝规格 / 原丝批号
  第 3 行：每 64 锭一个区块 → 锭号 | 原丝位号及日期（跨 2 列）
  第 4 行起：64 行数据，区块并列排布；384 锭 = 6 区块，288 锭 = 5 区块，192 锭 = 3 区块
  末    行：第一批落筒日期时间 / 落筒班别/班次 / 第一批落筒重量（按区块重复）

Excel 另附「扫码明细」工作表，保留落次、二维码原文、扫码时间等完整追溯字段。
"""

import csv
from collections import Counter
from datetime import datetime
from pathlib import Path

from rack import build_groups, spindle_info

BLOCK_SIZE = 64  # 每个区块 64 个锭号，与截图 1-64 / 65-128 / 129-192 一致

TITLE = "原丝锭位记录跟踪表"
BLOCK_HEADERS = ["锭号", "原丝位号及日期"]
FOOTER_LABELS = ["第一批落筒日期时间", "落筒班别/班次", "第一批落筒重量"]

# 「扫码明细」工作表字段（按行组扫描顺序，一行一个锭位）
DETAIL_HEADERS = [
    "序号", "机台号", "机型（锭位数）", "挂丝日期", "操作员",
    "行组序号", "内外侧", "列号", "层号", "加弹机锭位号",
    "批号", "规格", "卷绕机锭位号", "日期", "落次", "二维码原文",
    "扫码时间", "绑定状态", "备注",
]


def make_filename(task: dict, ext: str = ".xlsx") -> str:
    date_text = (task.get("created_at") or datetime.now().strftime("%Y-%m-%d %H:%M:%S"))[:10]
    date_compact = date_text.replace("-", "")
    time_compact = (task.get("created_at") or "")[11:16].replace(":", "")
    machine = str(task.get("machine_code", "unknown")).replace("/", "_").replace("\\", "_")
    return f"{machine}_{task.get('spindle_count', 0)}锭_{date_compact}_{time_compact}_原丝锭位记录跟踪表{ext}"


def _pick_common(values: list[str]) -> str:
    """取出现次数最多的非空值；次数相同取先出现者。"""
    cleaned = [str(v).strip() for v in values if v and str(v).strip()]
    if not cleaned:
        return ""
    counts = Counter(cleaned)
    return max(counts, key=lambda v: (counts[v], -cleaned.index(v)))


def info_fields(task: dict, bindings: list[dict]) -> dict[str, str]:
    """表头信息行取值：机号=机台号，投丝日期/规格/批号=二维码解析结果，班别班次留空。"""
    return {
        "机号": str(task.get("machine_code", "")),
        "投丝日期": _pick_common([b.get("date_text", "") for b in bindings]),
        "投丝班别": "",
        "班次": "",
        "原丝规格": _pick_common([b.get("spec", "") for b in bindings]),
        "原丝批号": _pick_common([b.get("batch", "") for b in bindings]),
    }


def info_text(task: dict, bindings: list[dict]) -> str:
    fields = info_fields(task, bindings)
    return "    ".join(
        f"{label}：{value if value else '________'}"
        for label, value in fields.items()
    )


def block_count(spindle_count: int) -> int:
    return (spindle_count + BLOCK_SIZE - 1) // BLOCK_SIZE


def build_form_rows(task: dict, bindings: list[dict], include_unbound: bool = True) -> list[list[str]]:
    """生成与截图一致的二维表格（合并单元格以首格文字 + 其余空格表示）。"""
    bound = {b["spindle_no"]: b for b in bindings}
    total = int(task["spindle_count"])
    blocks = block_count(total)
    cols = blocks * 3

    rows: list[list[str]] = []
    title_row = [TITLE] + [""] * (cols - 1)
    info_row = [info_text(task, bindings)] + [""] * (cols - 1)
    head_row: list[str] = []
    for _ in range(blocks):
        head_row.extend(["锭号", "原丝位号及日期", ""])
    rows.extend([title_row, info_row, head_row])

    for row_no in range(BLOCK_SIZE):
        data_row: list[str] = []
        for block_idx in range(blocks):
            spindle_no = block_idx * BLOCK_SIZE + row_no + 1
            # 超过总锭数的格子（如 288 锭会多出 289~320）不写锭号，避免统计员误判为漏扫
            if spindle_no > total:
                data_row.extend(["", "", ""])
                continue
            b = bound.get(spindle_no)
            if b is None and not include_unbound:
                data_row.extend([str(spindle_no), "", ""])
            else:
                data_row.extend([
                    str(spindle_no),
                    b.get("winder_position", "") if b else "",
                    b.get("date_text", "") if b else "",
                ])
        rows.append(data_row)

    # 末行落筒信息：每个区块都重复 3 个标签（第一批落筒日期时间 / 落筒班别班次 / 第一批落筒重量），
    # 每个标签占一行、跨所有区块，与纸质表单一致，便于后续手填。
    for label in FOOTER_LABELS:
        footer_row = [label] + [""] * (cols - 1)
        rows.append(footer_row)
    return rows


def build_detail_rows(task: dict, bindings: list[dict], include_unbound: bool = True) -> list[list]:
    """按行组扫描顺序的追溯明细，一行一个锭位。"""
    bound = {b["spindle_no"]: b for b in bindings}
    groups = build_groups(task["spindle_count"])
    rows: list[list] = []
    seq = 0

    for group_index, group in enumerate(groups, start=1):
        for spindle_no in group:
            b = bound.get(spindle_no)
            if b is None and not include_unbound:
                continue
            seq += 1
            side, column_no, layer_no = spindle_info(spindle_no)
            rows.append([
                seq,
                task["machine_code"],
                f"{task['spindle_count']}锭",
                (task.get("created_at") or "")[:10],
                task.get("operator", ""),
                group_index,
                side,
                column_no,
                layer_no,
                spindle_no,
                b.get("batch", "") if b else "",
                b.get("spec", "") if b else "",
                b.get("winder_position", "") if b else "",
                b.get("date_text", "") if b else "",
                b.get("drop_no", "") if b else "",
                b.get("qr_raw", "") if b else "",
                b.get("scanned_at", "") if b else "",
                "已绑定" if b else "未绑定",
                b.get("remark", "") if b else "",
            ])
    return rows


def build_rows(task: dict, bindings: list[dict], include_unbound: bool = True) -> list[list]:
    """兼容旧调用：返回与截图一致的二维表格。"""
    return build_form_rows(task, bindings, include_unbound)


def export_csv(task: dict, bindings: list[dict], output_dir: str | Path,
               include_unbound: bool = True) -> Path:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / make_filename(task, ".csv")
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows(build_form_rows(task, bindings, include_unbound))
    return path


def export_excel(task: dict, bindings: list[dict], output_dir: str | Path,
                 include_unbound: bool = True) -> Path:
    """需要 openpyxl；未安装时抛 ImportError，调用方可降级到 CSV。"""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.properties import PageSetupProperties

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / make_filename(task, ".xlsx")

    wb = Workbook()
    ws = wb.active
    ws.title = "原丝锭位记录跟踪表"

    thin = Side(style="thin", color="000000")
    grid = Border(left=thin, right=thin, top=thin, bottom=thin)
    bottom_line = Border(bottom=thin)
    song = "宋体"
    font_title = Font(name=song, size=16, bold=True)
    font_body = Font(name=song, size=10)
    font_bold = Font(name=song, size=10, bold=True)
    center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    left = Alignment(horizontal="left", vertical="center", indent=1)

    blocks = block_count(int(task["spindle_count"]))
    cols = blocks * 3
    last_col = get_column_letter(cols)
    footer_rows = len(FOOTER_LABELS)  # 末尾落筒信息占 3 行
    last_row = 3 + BLOCK_SIZE + footer_rows  # 标题/信息/表头 + 64 行数据 + 末尾落筒信息

    for r, row in enumerate(build_form_rows(task, bindings, include_unbound), start=1):
        ws.append(row)

    # 合并单元格：标题、信息行、各区块「原丝位号及日期」表头、末尾每行落筒信息
    ws.merge_cells(f"A1:{last_col}1")
    ws.merge_cells(f"A2:{last_col}2")
    for block_idx in range(blocks):
        c1 = get_column_letter(block_idx * 3 + 2)
        c2 = get_column_letter(block_idx * 3 + 3)
        ws.merge_cells(f"{c1}3:{c2}3")
        # 末尾每个落筒标签行也按区块合并「原丝位号及日期」两列
        for i in range(footer_rows):
            r = last_row - footer_rows + 1 + i
            ws.merge_cells(f"{c1}{r}:{c2}{r}")

    def apply_border(min_row, max_row, min_col, max_col, border):
        for r in range(min_row, max_row + 1):
            for c in range(min_col, max_col + 1):
                ws.cell(row=r, column=c).border = border

    # 标题与信息行仅保留下边框（与截图一致），其余区域全框线
    apply_border(1, 1, 1, cols, bottom_line)
    apply_border(2, 2, 1, cols, bottom_line)
    apply_border(3, last_row, 1, cols, grid)

    ws["A1"].font = font_title
    ws["A1"].alignment = center
    ws.row_dimensions[1].height = 32

    ws["A2"].font = font_body
    ws["A2"].alignment = left
    ws.row_dimensions[2].height = 22

    for c in range(1, cols + 1):
        cell = ws.cell(row=3, column=c)
        cell.font = font_bold
        cell.alignment = center
        cell.border = grid
    ws.row_dimensions[3].height = 22

    for r in range(4, last_row + 1):
        ws.row_dimensions[r].height = 17
        for c in range(1, cols + 1):
            cell = ws.cell(row=r, column=c)
            # 末尾落筒信息行（3 行）加粗
            cell.font = font_bold if r > last_row - footer_rows else font_body
            cell.alignment = center
            cell.border = grid

    for block_idx in range(blocks):
        base = block_idx * 3
        ws.column_dimensions[get_column_letter(base + 1)].width = 8
        ws.column_dimensions[get_column_letter(base + 2)].width = 22
        ws.column_dimensions[get_column_letter(base + 3)].width = 15

    ws.freeze_panes = "A4"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 1
    ws.print_options.horizontalCentered = True

    # 附完整追溯明细（含落次、二维码原文、扫码时间）
    detail = wb.create_sheet("扫码明细")
    detail.append(DETAIL_HEADERS)
    for cell in detail[1]:
        cell.font = font_bold
        cell.alignment = center
        cell.fill = PatternFill("solid", fgColor="DCE6F1")
    for row in build_detail_rows(task, bindings, include_unbound):
        detail.append(row)
    widths = [6, 10, 14, 12, 10, 10, 8, 6, 6, 14, 10, 14, 16, 14, 8, 46, 20, 10, 12]
    for i, width in enumerate(widths, start=1):
        detail.column_dimensions[get_column_letter(i)].width = width
    detail.freeze_panes = "A2"

    wb.save(path)
    return path


def export_table(task: dict, bindings: list[dict], output_dir: str | Path,
                 prefer_excel: bool = True, include_unbound: bool = True) -> Path:
    """优先导出 Excel，openpyxl 不可用时自动降级 CSV。"""
    if prefer_excel:
        try:
            return export_excel(task, bindings, output_dir, include_unbound)
        except ImportError:
            pass
    return export_csv(task, bindings, output_dir, include_unbound)
