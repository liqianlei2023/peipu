"""单台机挂丝绑定表格导出：按「原丝锭位记录跟踪表」A4 标准打印版式输出 .xlsx / .csv。

打印版式（A4 纵向，每页 3 个 64 锭区块 = 192 锭，一页一张 A4）：
  第 1 页：锭号   1-192（区块   1-64 /   65-128 /  129-192）
  第 2 页：锭号 193-384（区块 193-256 /  257-320 /  321-384）
  288 锭 = 2 页（第 2 页仅 193-288，超出锭位留空）；192 锭 = 1 页。

  每页固定 70 行 × 9 列：
    第 1 行：标题「原丝锭位记录跟踪表」（整行合并居中）
    第 2 行：机号 / 投丝日期 / 投丝班别 / 班次 / 原丝规格 / 原丝批号（整行合并）
    第 3 行：每 64 锭区块「锭号 | 原丝位号及日期（跨 2 列合并）」
    第 4-67 行：64 行数据，每锭对应「卷绕机锭位号」与「日期」两格
    第 68-70 行：第一批落筒日期时间 / 落筒班别班次 / 第一批落筒重量（每行整行合并，留空手填）

Excel 设置了 A4 纵向、1 页宽自动高、页间手动分页符、打印区域与页脚页码，
导出后直接打印即得两张 A4 表单；另附「扫码明细」工作表保留完整追溯字段。
"""

import csv
from collections import Counter
from datetime import datetime
from pathlib import Path

from rack import build_groups, spindle_info

BLOCK_SIZE = 64           # 每个区块 64 个锭号
BLOCKS_PER_PAGE = 3       # 每页 3 个区块 = 192 锭
SPINDLES_PER_PAGE = BLOCK_SIZE * BLOCKS_PER_PAGE
FOOTER_LABELS = ["第一批落筒日期时间", "落筒班别/班次", "第一批落筒重量"]
ROWS_PER_PAGE = 3 + BLOCK_SIZE + len(FOOTER_LABELS)  # 标题+信息+表头 + 64 行 + 3 行落筒 = 70

TITLE = "原丝锭位记录跟踪表"
BLOCK_HEADERS = ["锭号", "原丝位号及日期"]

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


def page_block_groups(spindle_count: int) -> list[list[int]]:
    """把 64 锭区块按每页 3 组分页，返回每页的区块索引列表。

    384 锭 → [[0, 1, 2], [3, 4, 5]]；288 锭 → [[0, 1, 2], [3, 4]]。
    """
    total_blocks = block_count(int(spindle_count))
    return [
        list(range(start, min(start + BLOCKS_PER_PAGE, total_blocks)))
        for start in range(0, total_blocks, BLOCKS_PER_PAGE)
    ]


def page_count(spindle_count: int) -> int:
    return len(page_block_groups(spindle_count))


def build_form_rows(task: dict, bindings: list[dict], include_unbound: bool = True) -> list[list[str]]:
    """生成 A4 分页面向打印的二维表格（每页 70 行 × 9 列，合并格以首格文字 + 其余空格表示）。"""
    bound = {b["spindle_no"]: b for b in bindings}
    total = int(task["spindle_count"])
    pages = page_block_groups(total)
    slots = min(BLOCKS_PER_PAGE, max((len(p) for p in pages), default=1))
    cols = slots * 3
    info = info_text(task, bindings)

    rows: list[list[str]] = []
    for page in pages:
        rows.append([TITLE] + [""] * (cols - 1))
        rows.append([info] + [""] * (cols - 1))

        head_row: list[str] = []
        for slot in range(slots):
            head_row.extend(BLOCK_HEADERS + [""] if slot < len(page) else ["", "", ""])
        rows.append(head_row)

        for row_no in range(BLOCK_SIZE):
            data_row: list[str] = []
            for slot in range(slots):
                if slot >= len(page):
                    data_row.extend(["", "", ""])
                    continue
                # 超过总锭数的格子（如 288 锭会多出 289~320）不写锭号，避免误判为漏扫
                spindle_no = page[slot] * BLOCK_SIZE + row_no + 1
                if spindle_no > total:
                    data_row.extend(["", "", ""])
                    continue
                b = bound.get(spindle_no) if include_unbound else None
                data_row.extend([
                    str(spindle_no),
                    b.get("winder_position", "") if b else "",
                    b.get("date_text", "") if b else "",
                ])
            rows.append(data_row)

        # 末尾 3 行落筒信息：每行一个标签，整行合并留空手填
        for label in FOOTER_LABELS:
            rows.append([f"{label}：________________________________"] + [""] * (cols - 1))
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
    """兼容旧调用：返回 A4 分页面向打印的二维表格。"""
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
    from openpyxl.worksheet.page import PageMargins
    from openpyxl.worksheet.pagebreak import Break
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
    font_body = Font(name=song, size=9)
    font_bold = Font(name=song, size=9, bold=True)
    center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    left = Alignment(horizontal="left", vertical="center", indent=1)

    rows = build_form_rows(task, bindings, include_unbound)
    for row in rows:
        ws.append(row)

    cols = len(rows[0])
    last_col = get_column_letter(cols)
    last_row = len(rows)
    pages = page_block_groups(int(task["spindle_count"]))
    slots = cols // 3
    footer_rows = len(FOOTER_LABELS)

    def apply_border(min_row, max_row, border):
        for r in range(min_row, max_row + 1):
            for c in range(1, cols + 1):
                ws.cell(row=r, column=c).border = border

    # 逐页设置合并单元格、边框、行高；每页独立拥有完整标题、信息行、表头与 3 行落筒信息
    for page_idx, page in enumerate(pages):
        start = page_idx * ROWS_PER_PAGE + 1
        title_r, info_r, head_r = start, start + 1, start + 2
        first_data, last_data = start + 3, start + 2 + BLOCK_SIZE
        footer_start = last_data + 1
        footer_end = footer_start + footer_rows - 1

        ws.merge_cells(f"A{title_r}:{last_col}{title_r}")
        ws.merge_cells(f"A{info_r}:{last_col}{info_r}")
        for r in range(footer_start, footer_end + 1):
            ws.merge_cells(f"A{r}:{last_col}{r}")

        # 每个区块的「原丝位号及日期」跨 2 列合并
        for slot in range(min(len(page), slots)):
            c1 = get_column_letter(slot * 3 + 2)
            c2 = get_column_letter(slot * 3 + 3)
            ws.merge_cells(f"{c1}{head_r}:{c2}{head_r}")

        apply_border(title_r, info_r, bottom_line)
        apply_border(head_r, footer_end, grid)

        ws.cell(row=title_r, column=1).font = font_title
        ws.cell(row=title_r, column=1).alignment = center
        ws.row_dimensions[title_r].height = 24

        ws.cell(row=info_r, column=1).font = font_body
        ws.cell(row=info_r, column=1).alignment = left
        ws.row_dimensions[info_r].height = 19

        for c in range(1, cols + 1):
            cell = ws.cell(row=head_r, column=c)
            cell.font = font_bold
            cell.alignment = center
        ws.row_dimensions[head_r].height = 20

        for r in range(first_data, last_data + 1):
            ws.row_dimensions[r].height = 10
            for c in range(1, cols + 1):
                cell = ws.cell(row=r, column=c)
                cell.font = font_body
                cell.alignment = center

        for r in range(footer_start, footer_end + 1):
            ws.cell(row=r, column=1).font = font_bold
            ws.cell(row=r, column=1).alignment = left
            ws.row_dimensions[r].height = 15

    # 列宽按 A4 纵向 9 列（约 183mm）排布，保证一页宽内不缩放也清晰
    for slot in range(slots):
        base = slot * 3 + 1
        ws.column_dimensions[get_column_letter(base)].width = 6
        ws.column_dimensions[get_column_letter(base + 1)].width = 15
        ws.column_dimensions[get_column_letter(base + 2)].width = 12

    # A4 纵向标准打印：1 页宽、自动高，手动分页符保证每页恰好一组 192 锭
    ws.page_setup.orientation = "portrait"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True, autoPageBreaks=False)
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_options.horizontalCentered = True
    ws.page_margins = PageMargins(left=0.25, right=0.25, top=0.3, bottom=0.3,
                                  header=0.1, footer=0.15)
    ws.print_area = f"A1:{last_col}{last_row}"
    ws.oddFooter.center.text = "第 &P 页"
    ws.oddFooter.center.size = 9
    for page_idx in range(1, len(pages)):
        ws.row_breaks.append(Break(id=page_idx * ROWS_PER_PAGE))

    # 附完整追溯明细（含落次、二维码原文、扫码时间）；横向 A4 打印
    detail = wb.create_sheet("扫码明细")
    detail.append(DETAIL_HEADERS)
    for cell in detail[1]:
        cell.font = Font(name=song, size=10, bold=True)
        cell.alignment = center
        cell.fill = PatternFill("solid", fgColor="DCE6F1")
    for row in build_detail_rows(task, bindings, include_unbound):
        detail.append(row)
    widths = [6, 10, 14, 12, 10, 10, 8, 6, 6, 14, 10, 14, 16, 14, 8, 46, 20, 10, 12]
    for i, width in enumerate(widths, start=1):
        detail.column_dimensions[get_column_letter(i)].width = width
    detail.freeze_panes = "A2"
    detail.page_setup.orientation = "landscape"
    detail.page_setup.paperSize = detail.PAPERSIZE_A4
    detail.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    detail.page_setup.fitToWidth = 1
    detail.page_setup.fitToHeight = 0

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
