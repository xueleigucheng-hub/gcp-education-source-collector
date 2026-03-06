from src.pipeline import run_pipeline

INPUT_FILE = "GCP教育研究_最终数据模板.xlsx"
OUTPUT_FILE = "GCP教育研究_最终数据模板_自动补充版.xlsx"
ARTIFACTS_DIR = "artifacts"


if __name__ == "__main__":
    run_pipeline(INPUT_FILE, OUTPUT_FILE, ARTIFACTS_DIR)
    print(f"完成：{OUTPUT_FILE}")
