def parse_csv_ints(raw: str) -> list[int]:
    """将逗号分隔的整数字符串解析为整数列表（故意包含空输入 bug）。"""
    return [int(part.strip()) for part in raw.split(",")]
