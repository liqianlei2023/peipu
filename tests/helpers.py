"""测试辅助：统一读取 CSV / XLSX 表格内容，避免依赖是否安装 openpyxl。"""

import csv
import posixpath
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "p": "http://schemas.openxmlformats.org/package/2006/relationships",
}


def _sheet_path(z: zipfile.ZipFile, sheet_name: str | None) -> str:
    if not sheet_name:
        return "xl/worksheets/sheet1.xml"
    root = ET.fromstring(z.read("xl/workbook.xml"))
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    rid_map = {
        rel.get("Id"): rel.get("Target")
        for rel in rels.findall("p:Relationship", NS)
    }
    for sheet in root.findall(".//m:sheets/m:sheet", NS):
        if sheet.get("name") == sheet_name:
            target = rid_map[sheet.get(f"{{{NS['r']}}}id")]
            return target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("xl", target))
    raise KeyError(f"工作表不存在：{sheet_name}")


def read_table_rows(path: str | Path, sheet_name: str | None = None) -> list[list[str]]:
    """返回二维字符串表格（含表头），自动识别 .csv 与 .xlsx。"""
    path = Path(path)
    if path.suffix.lower() == ".csv":
        if sheet_name and sheet_name != "原丝锭位记录跟踪表":
            raise KeyError("CSV 仅包含主表，无附加工作表")
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            return list(csv.reader(f))

    with zipfile.ZipFile(path) as z:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            shared = [
                "".join(t.text or "" for t in si.findall(".//m:t", NS))
                for si in root.findall("m:si", NS)
            ]
        root = ET.fromstring(z.read(_sheet_path(z, sheet_name)))
        rows: list[list[str]] = []
        for row in root.findall(".//m:sheetData/m:row", NS):
            values: list[str] = []
            for cell in row.findall("m:c", NS):
                ctype = cell.get("t")
                v = cell.find("m:v", NS)
                inline = cell.find("m:is", NS)
                if ctype == "s" and v is not None:
                    val = shared[int(v.text)]
                elif ctype == "inlineStr" and inline is not None:
                    val = "".join(x.text or "" for x in inline.findall(".//m:t", NS))
                else:
                    val = v.text if v is not None and v.text is not None else ""
                values.append(val)
            rows.append(values)
        return rows
