import os
from src.pipeline import run_pipeline

INPUT_FILE = "GCP教育研究_最终数据模板.xlsx"
OUTPUT_FILE = os.environ.get("OUTPUT_FILE", "GCP教育研究_最终数据模板_自动补充版.xlsx")
ARTIFACTS_DIR = os.environ.get("ARTIFACTS_DIR", "artifacts")

START_ROW = int(os.environ.get("START_ROW", "0"))
BATCH_SIZE = int(os.environ.get("BATCH_SIZE", "30"))

if __name__ == "__main__":
    run_pipeline(
        INPUT_FILE,
        OUTPUT_FILE,
        ARTIFACTS_DIR,
        start_row=START_ROW,
        batch_size=BATCH_SIZE,
    )
    print(f"完成：{OUTPUT_FILE}")
