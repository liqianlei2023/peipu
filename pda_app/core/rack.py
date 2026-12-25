"""挂丝架绕圈行组序列生成与锭位坐标换算。

编号规则：
- 第 k 列：内侧 8(k-1)+1 ~ +4，外侧 8(k-1)+5 ~ +8（均从下往上）
- 扫描顺序：内侧第 1 列到末列，末列原地拐到外侧，外侧末列倒回第 1 列
- 例如 384 锭：1-4 → 9-12 → ... → 377-380 → 381-384 → 373-376 → ... → 5-8
"""


def build_groups(spindle_count: int) -> list[list[int]]:
    """生成完整的绕圈行组序列，每组 4 个连续锭位号。"""
    if not isinstance(spindle_count, int) or spindle_count <= 0 or spindle_count % 8 != 0:
        raise ValueError("锭位数必须是 8 的正倍数（例如 288、384）")

    columns = spindle_count // 8
    groups: list[list[int]] = []

    # 内侧：第 1 列 → 末列
    for k in range(1, columns + 1):
        base = 8 * (k - 1)
        groups.append([base + 1, base + 2, base + 3, base + 4])

    # 外侧：末列 → 第 1 列（末列原地拐弯，不走回头路）
    for k in range(columns, 0, -1):
        base = 8 * (k - 1)
        groups.append([base + 5, base + 6, base + 7, base + 8])

    return groups


def spindle_info(spindle_no: int) -> tuple[str, int, int]:
    """由锭位号反推 (内外侧, 列号, 层号)，层号从下往上为 1~4。"""
    if not isinstance(spindle_no, int) or spindle_no < 1:
        raise ValueError("锭位号必须为正整数")
    column_no = (spindle_no - 1) // 8 + 1
    offset = (spindle_no - 1) % 8
    if offset < 4:
        return "内侧", column_no, offset + 1
    return "外侧", column_no, offset - 3


def resume_position(groups: list[list[int]], last_spindle_no: int,
                    bound: set[int]) -> tuple[int, int, int | None]:
    """按上次断点计算恢复位置，返回 (group_index, slot_index, next_spindle_no)。

    规则：从上一次绑定的锭位之后沿绕圈顺序找第一个未绑定锭位；
    若后面都已绑定，再全局找第一个未绑定；全部绑定则返回 None。
    """
    flat = [n for group in groups for n in group]
    start = 0
    if last_spindle_no:
        try:
            start = flat.index(last_spindle_no) + 1
        except ValueError:
            start = 0
    for idx in range(start, len(flat)):
        if flat[idx] not in bound:
            group_index, slot_index = divmod(idx, 4)
            return group_index, slot_index, flat[idx]
    for idx, spindle in enumerate(flat):
        if spindle not in bound:
            group_index, slot_index = divmod(idx, 4)
            return group_index, slot_index, spindle
    return len(groups) - 1, 3, None


def group_label(group_index: int, spindle_count: int) -> str:
    """生成当前行组的可读提示，例如「内侧第 17 列 · 17-20」。"""
    groups = build_groups(spindle_count)
    if group_index < 0 or group_index >= len(groups):
        raise ValueError("行组序号超出范围")
    group = groups[group_index]
    side, column_no, _ = spindle_info(group[0])
    turn_tip = "（内侧已到头，下一组原地转外侧）" if (
        side == "内侧" and column_no == spindle_count // 8
    ) else ""
    return f"{side}第 {column_no} 列 · {group[0]}-{group[-1]}{turn_tip}"


if __name__ == "__main__":
    for total in (288, 384):
        gs = build_groups(total)
        flat = [n for g in gs for n in g]
        assert flat == list(range(1, total + 1)), "行组序列必须完整覆盖 1~N 且不重复"
        print(f"{total} 锭：{len(gs)} 组；首组 {gs[0]}；拐弯处 {gs[len(gs)//2 - 1]} → {gs[len(gs)//2]}；末组 {gs[-1]}")
