import os
import uuid
import pandas as pd

from .collector import init_driver, collect_for_school
from .pdf_parser import download_pdf, extract_pdf_text
from .scorer import score_evidence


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
        text = f"{r['search_title']} {r['page_title']} {r['page_url']}"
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


def build_evidence_rows(df01_row, page_records, pdf_records, pdf_text_records):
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
            "Evidence_Source_Type": f"web_{r['source_group']}",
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
        school = str(df03.at[i, "院校名称"])
        major = str(df03.at[i, "专业名称"])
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


def run_pipeline(input_file, output_file, artifacts_dir):
    ensure_dir(artifacts_dir)
    ensure_dir(os.path.join(artifacts_dir, "pdfs"))
    ensure_dir(os.path.join(artifacts_dir, "tables"))

    sheet_names, df01, df02, df03 = load_template(input_file)

    driver = init_driver()
    new_rows = []
    pdf_text_records_all = []
    page_records_all = []

    try:
        for i in range(len(df01)):
            school = str(df01.at[i, "院校名称"]).strip()
            major = str(df01.at[i, "专业名称"]).strip()
            if not school or not major:
                continue

            search_results, page_records, pdf_records = collect_for_school(driver, school, major, top_n=6)
            page_records_all.extend(page_records)
            update_screening_row(df01, i, page_records)

            pdf_text_records = []
            for p in pdf_records[:10]:
                try:
                    local_pdf = download_pdf(p["pdf_url"], os.path.join(artifacts_dir, "pdfs"))
                    pdf_text = extract_pdf_text(local_pdf)
                    pdf_text_records.append({
                        **p,
                        "local_pdf_path": local_pdf,
                        "pdf_text": pdf_text[:12000],
                    })
                except Exception:
                    continue

            pdf_text_records_all.extend(pdf_text_records)
            if df01.at[i, "是否纳入正式证据提取"] == "是":
                new_rows.extend(build_evidence_rows(df01.loc[i], page_records, pdf_records, pdf_text_records))

            print(f"{i + 1}/{len(df01)} {school} - {major}")
    finally:
        driver.quit()

    if new_rows:
        df02_new = pd.DataFrame(new_rows)
        df02 = pd.concat([df02, df02_new], ignore_index=True)
        df02 = df02.drop_duplicates(subset=["院校名称", "专业名称", "Evidence_Title", "Evidence_URL"]).reset_index(drop=True)

    update_summary(df03, df02)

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

    pd.DataFrame(page_records_all).to_csv(os.path.join(artifacts_dir, "tables", "page_records.csv"), index=False, encoding="utf-8-sig")
    pd.DataFrame(pdf_text_records_all).to_csv(os.path.join(artifacts_dir, "tables", "pdf_records.csv"), index=False, encoding="utf-8-sig")
