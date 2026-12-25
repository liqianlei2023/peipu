"""纸管二维码解析。

样例：P4015-368dt/288F-L3-39#-11-2026/12/20/06
拆解：批号 P4015 | 规格 368dt/288F | 卷绕机锭位号 L3-39#-11 | 日期 2026/12/20 | 落次 06
注意：规格含 "/"，卷绕机锭位号含两个 "-"，不能简单按 "-" split。
"""

import re
from dataclasses import dataclass, asdict

QR_PATTERN = re.compile(r"^([^-]+)-([^-]+)-(.+?)-(\d{4}/\d{1,2}/\d{1,2})/(\d{1,2})$")


@dataclass
class QrData:
    raw: str = ""
    batch: str = ""            # 批号
    spec: str = ""             # 规格
    winder_position: str = ""  # 卷绕机锭位号
    date: str = ""             # 日期，如 2026/12/20
    drop_no: str = ""          # 落次，如 06
    valid: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


def parse_qr(text: str) -> QrData:
    """解析扫码文本；格式不符时返回 valid=False 的对象，保留原文供人工补录。"""
    raw = (text or "").strip()
    match = QR_PATTERN.match(raw)
    if not match:
        return QrData(raw=raw, valid=False)

    batch, spec, position, date, drop_no = (part.strip() for part in match.groups())
    return QrData(
        raw=raw,
        batch=batch,
        spec=spec,
        winder_position=position,
        date=date,
        drop_no=drop_no,
        valid=True,
    )


if __name__ == "__main__":
    sample = "P4015-368dt/288F-L3-39#-11-2026/12/20/06"
    print(parse_qr(sample + "\r\n"))
