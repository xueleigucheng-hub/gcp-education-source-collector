import os
import json
import uuid
import traceback
import pandas as pd

# 适配新版 DuckDuckGo 防封锁引擎
from .collector import BrowserCollector, build_queries
from .pdf_parser import download_pdf, extract_pdf_text
from .scorer import score_evidence

CHECKPOINT_EVERY = 5
MAX_PDFS_PER_SCHOOL = 10

def ensure_dir(path):
    os.makedirs(path, exist_ok=True)

def ensure_columns(df, columns):
    for col in columns:
        if col not in df.columns:
            df[col] = ""
        df[col] = df[col].fillna("").astype(str)
    return df

def load_template(input_file):
    xls = pd.ExcelFile(input_file)
    df01 = pd.read_excel(input_file, sheet_name="01_院校专业筛查主表")
    df02 = pd.read_excel(input_file, sheet_name="02_GCP证据提取表")
    df03 = pd.read_excel(input_file, sheet_name="03_学校专业最终判定表")

    df01 = ensure_columns(df01, [
        "院校ID", "院校名称", "专业名称", "学校官网首页链接", "官网院系/教务处链接",
        "是否官网确认开设", "官网确认依据简述", "是否找到培养方案", "培养方案链接",
        "是否找到课程设置", "课程设置链接", "是否找到课程大纲", "课程大纲链接",
        "是否纳入正式证据提取", "不纳入原因"
    ])

    df02 = ensure_columns(df02, [
        "院校ID", "院校名称", "专业名称", "证据ID", "Evidence_Source_Type", "Search_Query",
        "Evidence_Title", "Evidence_URL", "File_Type", "Page_Text_Snippet", "Matched_Keywords",
        "Predicted_Relevance_Score", "Predicted_GCP_Level", "Manual_Review_Status",
        "Final_Inclusion", "Final_GCP_Level", "备注"
    ])

    df03 = ensure_columns(df03, [
        "院校ID", "院校名称", "专业名称", "是否有任何GCP暴露", "是否有实质性GCP教学",
        "是否有独立课程", "是否有实践教学", "Predicted_GCP_Level", "Final_GCP_Level",
        "主判定依据", "证据条数", "备注"
    ])

    return xls.sheet_names, df01, df02, df03

def make_key(df, school_col="院校名称", major_col="专业名称"):
    return (
        df[school_col].fillna("").astype(str).str.strip()
        + "||"
        + df[major_col].fillna("").astype(str).str.strip()
    )

def slice_batch_tables(df01_full, df03_full, start_row=0, batch_size=None):
    if batch_size is not None:
        df01_batch = df01_full.iloc[start_row:start_row + batch_size].copy()
    elif start_row > 0:
        df01_batch = df01_full.iloc[start_row:].copy()
    else:
        df01_batch = df01_full.copy()

    keys = set(make_key(df01_batch).tolist())
    df03_batch = df03_full[make_key(df03_full).isin(keys)].copy()

    df01_batch = df01_batch.reset_index(drop=True)
    df03_batch = df03_batch.reset_index(drop=True)
    return df01_batch, df03_batch

def update_screening_row(df01, i, page_records):
    if not page_records:
        df01.at[i, "是否官网确认开设"] = "否"
        df01.at[i, "不纳入原因"] = "未检出官网候选页面"
        return

    official_pages = [r for r in page_records if r["source_group"] == "official"]
    docs_pages = [r for r in page_records if r["source_group"] == "docs"]

    if official_pages:
        df01.at[i, "学校官网首页链接"] = official_pages[0]["page_url"]
        df01.at[i, "官网院系/教务处链接"] = official_pages[0]["page_url"]
        df01.at[i, "官网确认依据简述"] = official_pages[0]["search_title"]
        df01.at[i, "是否官网确认开设"] = "是"
    else:
        df01.at[i, "是否官网确认开设"] = "否"

    for r in docs_pages:
        text = f'{r["search_title"]} {r["page_title"]} {r["page_url"]}'
        if any(k in text for k in ["培养方案", "人才培养方案", "本科培养方案"]):
            df01.at[i, "是否找到培养方案"] = "是"
            if not df01.at[i, "培养方案链接"]:
                df01.at[i, "培养方案链接"] = r["page_url"]
        if any(k in text for k in ["课程设置", "教学计划", "课程计划"]):
            df01.at[i, "是否找到课程设置"] = "是"
            if not df01.at[i, "课程设置链接"]:
                df01.at[i, "课程设置链接"] = r["page_url"]
        if any(k in text for k in ["课程大纲", "教学大纲"]):
            df01.at[i, "是否找到课程大纲"] = "是"
            if not df01.at[i, "课程大纲链接"]:
                df01.at[i, "课程大纲链接"] = r["page_url"]

    if (
        df01.at[i, "是否官网确认开设"] == "是"
        and (
            df01.at[i, "是否找到培养方案"] == "是"
            or df01.at[i, "是否找到课程设置"] == "是"
            or df01.at[i, "是否找到课程大纲"] == "是"
        )
    ):
        df01.at[i, "是否纳入正式证据提取"] = "是"
        df01.at[i, "不纳入原因"] = ""
    else:
        df01.at[i, "是否纳入正式证据提取"] = "否"
        if not df01.at[i, "不纳入原因"]:
            df01.at[i, "不纳入原因"] = "官网资料不足"

def build_evidence_rows(df01_row, page_records, pdf_text_records):
    rows = []

    for r in page_records:
        scored = score_evidence(r["page_text"], r["page_title"], r["page_url"])
        if scored["Predicted_Relevance_Score"] <= 0:
            continue

        rows.append({
            "院校ID": str(df01_row.get("院校ID", "")),
            "院校名称": str(df01_row.get("院校名称", "")),
            "专业名称": str(df01_row.get("专业名称", "")),
            "证据ID": str(uuid.uuid4())[:8],
            "Evidence_Source_Type": f'web_{r["source_group"]}',
            "Search_Query": r["query"],
            "Evidence_Title": r["page_title"] or r["search_title"],
            "Evidence_URL": r["page_url"],
            "File_Type": "HTML",
            "Page_Text_Snippet": scored["Evidence_Snippet"],
            "Matched_Keywords": scored["Matched_Keywords"],
            "Predicted_Relevance_Score": str(scored["Predicted_Relevance_Score"]),
            "Predicted_GCP_Level": scored["Predicted_GCP_Level"],
            "Manual_Review_Status": "待复核",
            "Final_Inclusion": "",
            "Final_GCP_Level": "",
            "备注": "",
        })

    for r in pdf_text_records:
        scored = score_evidence(r["pdf_text"], r["pdf_label"], r["pdf_url"])
        if scored["Predicted_Relevance_Score"] <= 0:
            continue

        rows.append({
            "院校ID": str(df01_row.get("院校ID", "")),
            "院校名称": str(df01_row.get("院校名称", "")),
            "专业名称": str(df01_row.get("专业名称", "")),
            "证据ID": str(uuid.uuid4())[:8],
            "Evidence_Source_Type": "pdf",
            "Search_Query": r["source_group"],
            "Evidence_Title": r["pdf_label"],
            "Evidence_URL": r["pdf_url"],
            "File_Type": "PDF",
            "Page_Text_Snippet": scored["Evidence_Snippet"],
            "Matched_Keywords": scored["Matched_Keywords"],
            "Predicted_Relevance_Score": str(scored["Predicted_Relevance_Score"]),
            "Predicted_GCP_Level": scored["Predicted_GCP_Level"],
            "Manual_Review_Status": "待复核",
            "Final_Inclusion": "",
            "Final_GCP_Level": "",
            "备注": r["local_pdf_path"],
        })

    return rows

def update_summary(df03, df02):
    for i in range(len(df03)):
        school = str(df03.at[i, "院校名称"]).strip()
        major = str(df03.at[i, "专业名称"]).strip()
        group = df02[(df02["院校名称"] == school) & (df02["专业名称"] == major)].copy()

        if group.empty:
            df03.at[i, "是否有任何GCP暴露"] = "否"
            df03.at[i, "证据条数"] = "0"
            df03.at[i, "Predicted_GCP_Level"] = ""
            df03.at[i, "主判定依据"] = ""
            continue

        df03.at[i, "是否有任何GCP暴露"] = "是"
        df03.at[i, "证据条数"] = str(len(group))
        df03.at[i, "主判定依据"] = "；".join(
            [x for x in group["Matched_Keywords"].dropna().astype(str).tolist() if x][:5]
        )

        levels = [int(x) for x in group["Predicted_GCP_Level"].astype(str).tolist() if x.isdigit()]
        df03.at[i, "Predicted_GCP_Level"] = str(max(levels)) if levels else ""

def save_checkpoint(output_file, input_file, sheet_names, df01, df02, df03):
    with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
        for sheet in sheet_names:
            if sheet == "01_院校专业筛查主表":
                df01.to_excel(writer, sheet_name=sheet, index=False)
            elif sheet == "02_GCP证据提取表":
                df02.to_excel(writer, sheet_name=sheet, index=False)
            elif sheet == "03_学校专业最终判定表":
                df03.to_excel(writer, sheet_name=sheet, index=False)
            else:
                pd.read_excel(input_file, sheet_name=sheet).to_excel(writer, sheet_name=sheet, index=False)

def save_csv_checkpoints(artifacts_dir, df01, df02, df03, page_records_all, pdf_text_records_all, error_rows):
    tables_dir = os.path.join(artifacts_dir, "tables")
    ensure_dir(tables_dir)
    df01.to_csv(os.path.join(tables_dir, "df01_checkpoint.csv"), index=False, encoding="utf-8-sig")
    df02.to_csv(os.path.join(tables_dir, "df02_checkpoint.csv"), index=False, encoding="utf-8-sig")
    df03.to_csv(os.path.join(tables_dir, "df03_checkpoint.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(page_records_all).to_csv(os.path.join(tables_dir, "page_records.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(pdf_text_records_all).to_csv(os.path.join(tables_dir, "pdf_records.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(error_rows).to_csv(os.path.join(tables_dir, "error_records.csv"), index=False, encoding="utf-8-sig")

def state_file_path(artifacts_dir):
    return os.path.join(artifacts_dir, "logs", "checkpoint_state.json")

def load_json(path, default):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return default

def save_state(artifacts_dir, state):
    ensure_dir(os.path.join(artifacts_dir, "logs"))
    with open(state_file_path(artifacts_dir), "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

def load_existing_batch_checkpoint(artifacts_dir):
    tables_dir = os.path.join(artifacts_dir, "tables")
    df01_path = os.path.join(tables_dir, "df01_checkpoint.csv")
    df02_path = os.path.join(tables_dir, "df02_checkpoint.csv")
    df03_path = os.path.join(tables_dir, "df03_checkpoint.csv")
    page_path = os.path.join(tables_dir, "page_records.csv")
    pdf_path = os.path.join(tables_dir, "pdf_records.csv")
    err_path = os.path.join(tables_dir, "error_records.csv")

    if not (os.path.exists(df01_path) and os.path.exists(df02_path) and os.path.exists(df03_path)):
        return None

    df01 = pd.read_csv(df01_path, dtype=str).fillna("")
    df02 = pd.read_csv(df02_path, dtype=str).fillna("")
    df03 = pd.read_csv(df03_path, dtype=str).fillna("")

    page_records_all = []
    pdf_text_records_all = []
    error_rows = []

    if os.path.exists(page_path):
        page_records_all = pd.read_csv(page_path, dtype=str).fillna("").to_dict("records")
    if os.path.exists(pdf_path):
        pdf_text_records_all = pd.read_csv(pdf_path, dtype=str).fillna("").to_dict("records")
    if os.path.exists(err_path):
        error_rows = pd.read_csv(err_path, dtype=str).fillna("").to_dict("records")

    state = load_json(state_file_path(artifacts_dir), {})
    return df01, df02, df03, page_records_all, pdf_text_records_all, error_rows, state

# ======== 新增：完美适配原版接口的无头抓取逻辑 ========
def collect_for_school_adapted(driver, school, major, top_n=6):
    queries = build_queries(school, major)
    page_records = []
    pdf_records = []
    
    for q_type, q_str in queries.items():
        results = driver.search(q_str, top_n=top_n)
        
        # 兼容 update_screening_row 的逻辑区分
        group_name = "official" if q_type == "官网链接" else "docs"
        
        for r in results:
            text, title, pdfs = driver.fetch_page_text(r["url"])
            page_records.append({
                "source_group": group_name,
                "query": q_str,
                "search_title": r["title"],
                "page_title": title,
                "page_url": r["url"],
                "page_text": text
            })
            for pdf in pdfs:
                pdf_records.append({
                    "source_group": q_type,
                    "pdf_label": r["title"],
                    "pdf_url": pdf
                })
    return queries, page_records, pdf_records
# ========================================================

def run_pipeline(input_file, output_file, artifacts_dir, start_row=0, batch_size=None):
    ensure_dir(artifacts_dir)
    ensure_dir(os.path.join(artifacts_dir, "pdfs"))
    ensure_dir(os.path.join(artifacts_dir, "tables"))
    ensure_dir(os.path.join(artifacts_dir, "logs"))

    sheet_names, df01_full, df02_full, df03_full = load_template(input_file)
    df01_batch_init, df03_batch_init = slice_batch_tables(df01_full, df03_full, start_row=start_row, batch_size=batch_size)

    existing = load_existing_batch_checkpoint(artifacts_dir)
    if existing is not None:
        df01, df02, df03, page_records_all, pdf_text_records_all, error_rows, state = existing
        df01 = ensure_columns(df01, list(df01_batch_init.columns))
        df02 = ensure_columns(df02, list(df02_full.columns))
        df03 = ensure_columns(df03, list(df03_batch_init.columns))
        next_index = int(state.get("next_index", 0))
    else:
        df01 = df01_batch_init.copy()
        df02 = df02_full.iloc[0:0].copy()
        df03 = df03_batch_init.copy()
        page_records_all = []
        pdf_text_records_all = []
        error_rows = []
        next_index = 0
        state = {
            "status": "running",
            "start_row": int(start_row),
            "batch_size": int(batch_size) if batch_size is not None else None,
            "total_rows": int(len(df01)),
            "next_index": 0,
            "processed_rows": 0,
            "last_completed_school": "",
            "last_completed_major": ""
        }
        save_state(artifacts_dir, state)

    if len(df01) == 0:
        state["status"] = "completed"
        save_state(artifacts_dir, state)
        save_checkpoint(output_file, input_file, sheet_names, df01, df02, df03)
        save_csv_checkpoints(artifacts_dir, df01, df02, df03, page_records_all, pdf_text_records_all, error_rows)
        return

    driver = None

    try:
        # 使用新引擎初始化
        driver = BrowserCollector()

        for i in range(next_index, len(df01)):
            school = str(df01.at[i, "院校名称"]).strip()
            major = str(df01.at[i, "专业名称"]).strip()

            if not school or not major:
                state["next_index"] = i + 1
                state["processed_rows"] = i + 1
                save_state(artifacts_dir, state)
                continue

            try:
                # 调用适配器
                _, page_records, pdf_records = collect_for_school_adapted(driver, school, major, top_n=6)
                print(f"[PIPELINE] school={school} major={major} page_records={len(page_records)} pdf_records={len(pdf_records)}")

                page_records_all.extend(page_records)
                update_screening_row(df01, i, page_records)

                pdf_text_records = []
                for p in pdf_records[:MAX_PDFS_PER_SCHOOL]:
                    try:
                        local_pdf = download_pdf(p["pdf_url"], os.path.join(artifacts_dir, "pdfs"))
                        pdf_text = extract_pdf_text(local_pdf)
                        pdf_text_records.append({
                            **p,
                            "local_pdf_path": local_pdf,
                            "pdf_text": pdf_text[:12000],
                        })
                    except Exception as e:
                        error_rows.append({
                            "院校名称": school,
                            "专业名称": major,
                            "阶段": "pdf_download_or_parse",
                            "链接": p.get("pdf_url", ""),
                            "错误": str(e),
                        })

                pdf_text_records_all.extend(pdf_text_records)

                df02 = df02[
                    ~(
                        (df02["院校名称"] == school) &
                        (df02["专业名称"] == major)
                    )
                ].copy()

                if df01.at[i, "是否纳入正式证据提取"] == "是":
                    school_rows = build_evidence_rows(df01.loc[i], page_records, pdf_text_records)
                    if school_rows:
                        df02_new = pd.DataFrame(school_rows)
                        df02 = pd.concat([df02, df02_new], ignore_index=True)
                        df02 = df02.drop_duplicates(
                            subset=["院校名称", "专业名称", "Evidence_Title", "Evidence_URL"]
                        ).reset_index(drop=True)

                update_summary(df03, df02)

                state["next_index"] = i + 1
                state["processed_rows"] = i + 1
                state["last_completed_school"] = school
                state["last_completed_major"] = major
                state["status"] = "running"

                print(f"{i + 1}/{len(df01)} {school} - {major}")

            except Exception as e:
                error_rows.append({
                    "院校名称": school,
                    "专业名称": major,
                    "阶段": "school_pipeline",
                    "链接": "",
                    "错误": str(e),
                    "traceback": traceback.format_exc(),
                })
                state["next_index"] = i + 1
                state["processed_rows"] = i + 1
                state["last_completed_school"] = school
                state["last_completed_major"] = major
                state["status"] = "running"
                print(f"ERROR {i + 1}/{len(df01)} {school} - {major}: {e}")

            save_state(artifacts_dir, state)

            if (i + 1) % CHECKPOINT_EVERY == 0:
                save_checkpoint(output_file, input_file, sheet_names, df01, df02, df03)
                save_csv_checkpoints(
                    artifacts_dir, df01, df02, df03, page_records_all, pdf_text_records_all, error_rows
                )
                print(f"Checkpoint saved at row {i + 1}")

    finally:
        if driver is not None:
            driver.close()

    update_summary(df03, df02)

    state["status"] = "completed"
    state["next_index"] = len(df01)
    state["processed_rows"] = len(df01)
    save_state(artifacts_dir, state)

    save_checkpoint(output_file, input_file, sheet_names, df01, df02, df03)
    save_csv_checkpoints(
        artifacts_dir, df01, df02, df03, page_records_all, pdf_text_records_all, error_rows
    )
