"""Add review queues without overwriting the original research sheets."""
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


def table(book, name, headings, widths, rows, color):
    if name in book.sheetnames:
        raise ValueError(f"输入已包含 {name}，请使用原始模板以保留既有复核")
    sheet = book.create_sheet(name)
    sheet.freeze_panes = "C2"
    sheet.sheet_view.showGridLines = False
    for column, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(column)].width = width
    for idx, values in enumerate([headings, *rows], 1):
        sheet.row_dimensions[idx].height = 30 if idx == 1 else (116 if name == "候选摘录" else 54)
        for col, value in enumerate(values, 1):
            cell = sheet.cell(idx, col)
            if isinstance(value, str):
                cell.value = ILLEGAL_CHARACTERS_RE.sub("", value)[:32767]
                cell.data_type = "s"
            else:
                cell.value = value
            cell.alignment = Alignment(wrap_text=True, vertical="center")
            cell.font = Font(name="Microsoft YaHei", size=10, bold=idx == 1,
                             color="FFFFFF" if idx == 1 else "183B50")
            cell.fill = PatternFill("solid", fgColor=color if idx == 1 else
                                    ("EEF5F7" if idx % 2 == 0 else "FFFFFF"))
    sheet.auto_filter.ref = sheet.dimensions
    return sheet


def export(book, records, mode, fingerprint):
    prefix = ["院校名称", "专业名称"]
    overview, hits, sources, errors = [], [], [], []
    for record in records:
        pair = list(record["pair"])
        overview.append(pair + [record["status"], len(record["sources"]), len(record["hits"]),
                                len(record["errors"]), mode, record["utc"], fingerprint])
        hits.extend(pair + hit + ["待复核", ""] for hit in record["hits"])
        sources.extend(pair + src + [record["utc"]] for src in record["sources"])
        errors.extend(pair + error for error in record["errors"])
    active = table(book, "采集概览", prefix + ["采集状态（不代表教学结论）", "来源数", "候选数",
                   "异常数", "模式", "采集时间 UTC", "模板 SHA-256"],
                   [22, 16, 32, 11, 11, 11, 10, 26, 40], overview, "164663")
    table(book, "候选摘录", prefix + ["候选ID", "线索类型", "命中词", "邻近词", "原文（合并空白）",
          "页码或载体", "摘录起点（页内字符）", "标题", "来源", "来源 SHA-256", "复核状态", "复核备注"],
          [22, 16, 21, 23, 16, 12, 62, 13, 16, 26, 44, 34, 14, 32], hits, "08685F")
    table(book, "来源清单", prefix + ["请求来源", "最终来源", "检索词或父页", "格式", "标题", "SHA-256",
          "读取页数", "处理状态", "采集时间 UTC"],
          [22, 16, 40, 40, 44, 10, 25, 40, 12, 14, 26], sources, "245B86")
    table(book, "采集异常", prefix + ["阶段", "来源或查询", "说明"],
          [22, 16, 20, 50, 62], errors, "95431C")
    book.active = active
