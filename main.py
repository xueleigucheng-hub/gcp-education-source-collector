import os
from src.pipeline import run_pipeline

if __name__ == "__main__":
    # 读取 GitHub Actions 传进来的环境变量
    input_file = "GCP教育研究_最终数据模板.xlsx"
    start_row = int(os.getenv("START_ROW", "0"))
    batch_size = int(os.getenv("BATCH_SIZE", "999999"))
    output_file = os.getenv("OUTPUT_FILE", "GCP教育研究_最终数据模板_自动补充版.xlsx")
    artifacts_dir = os.getenv("ARTIFACTS_DIR", "artifacts")

    print(f"开始处理: 从第 {start_row} 行开始，处理 {batch_size} 条记录。")

    # 直接将任务托付给 pipeline
    run_pipeline(
        input_file=input_file,
        output_file=output_file,
        artifacts_dir=artifacts_dir,
        start_row=start_row,
        batch_size=batch_size
    )
