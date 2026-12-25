"""Create a fictional template for the offline demo."""
from pathlib import Path

from openpyxl import Workbook

book = Workbook()
sheet = book.active
sheet.title = "01_院校专业筛查主表"
sheet.append(["院校名称", "专业名称", "是否官网确认开设"])
for school in ("示例甲校", "示例乙校", "示例丙校"):
    sheet.append([school, "药学", "待查"])
Path("artifacts").mkdir(exist_ok=True)
book.save("artifacts/demo-input.xlsx")
