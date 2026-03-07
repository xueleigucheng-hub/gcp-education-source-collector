import os
import json
import pandas as pd
from src.pipeline import run_pipeline

if __name__ == "__main__":
    # 1. 读取 GitHub Actions 传进来的环境变量
    input_file = "GCP教育研究_最终数据模板.xlsx"
    start_row = int(os.getenv("START_ROW", "0"))
    batch_size = int(os.getenv("BATCH_SIZE", "999999"))
    output_file = os.getenv("OUTPUT_FILE", "GCP教育研究_最终数据模板_自动补充版.xlsx")
    artifacts_dir = os.getenv("ARTIFACTS_DIR", "artifacts")

    print(f"开始处理: 从第 {start_row} 行开始，处理 {batch_size} 条记录。")

    # 2. 对原始 Excel 进行临时切片，确保本机器只处理属于自己的那一批任务
    df_all = pd.read_excel(input_file, sheet_name=None)
    df01 = df_all.get("01_院校专业筛查主表")
    
    if df01 is not None:
        end_row = start_row + batch_size
        df_all["01_院校专业筛查主表"] = df01.iloc[start_row:end_row]
    
    # 将切片后的小表格存为临时文件供 pipeline 读取
    temp_input = f"temp_input_batch.xlsx"
    with pd.ExcelWriter(temp_input) as writer:
        for sheet_name, sheet_df in df_all.items():
            sheet_df.to_excel(writer, sheet_name=sheet_name, index=False)

    # 3. 开始执行流水线
    try:
        run_pipeline(
            input_file=temp_input,
            output_file=output_file,
            download_dir=f"{artifacts_dir}/pdfs",
            html_dir=f"{artifacts_dir}/html",
            log_file=f"{artifacts_dir}/run_log.csv",
        )
        
        # 4. 运行成功后，必须写入 checkpiont 状态，告诉 Merge 环节本批次已完成
        logs_dir = f"{artifacts_dir}/logs"
        os.makedirs(logs_dir, exist_ok=True)
        with open(f"{logs_dir}/checkpoint_state.json", "w", encoding="utf-8") as f:
            json.dump({"status": "completed"}, f)
            
        print("本批次处理完成，已生成状态标识！")
        
    finally:
        # 清理临时切片文件
        if os.path.exists(temp_input):
            os.remove(temp_input)
