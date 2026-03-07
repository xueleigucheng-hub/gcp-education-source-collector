import os
from src.pipeline import run_pipeline

INPUT_FILE = "GCP教育研究_最终数据模板.xlsx"
OUTPUT_FILE = os.getenv("OUTPUT_FILE", "batch_output.xlsx")
ARTIFACTS_DIR = os.getenv("ARTIFACTS_DIR", "artifacts")
START_ROW = int(os.getenv("START_ROW", "0"))
BATCH_SIZE_RAW = os.getenv("BATCH_SIZE", "")
BATCH_SIZE = int(BATCH_SIZE_RAW) if BATCH_SIZE_RAW.strip() else None

run_pipeline(
    input_file=INPUT_FILE,
    output_file=OUTPUT_FILE,
    artifacts_dir=ARTIFACTS_DIR,
    start_row=START_ROW,
    batch_size=BATCH_SIZE
)
