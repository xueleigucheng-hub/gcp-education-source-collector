KEYWORDS_GCP = [
    "GCP", "药物临床试验质量管理规范", "临床试验", "药物临床试验", "临床研究"
]

KEYWORDS_EXTENDED = [
    "临床药理学", "新药研发", "药物评价", "药事管理", "药品注册"
]

KEYWORDS_PRACTICE = [
    "实践", "案例", "见习", "实训", "轮转", "情景模拟"
]

KEYWORDS_MODULE = [
    "专题", "章节", "模块"
]


def find_keywords(text):
    hits = []
    for k in KEYWORDS_GCP + KEYWORDS_EXTENDED:
        if k in text:
            hits.append(k)
    return list(dict.fromkeys(hits))


def get_snippet(text, keywords, window=120):
    if not text:
        return ""
    for k in keywords:
        pos = text.find(k)
        if pos >= 0:
            start = max(0, pos - window)
            end = min(len(text), pos + window)
            return text[start:end]
    return text[:240]


def score_evidence(text, title="", url=""):
    text_all = f"{title} {text} {url}"

    hits = find_keywords(text_all)
    score = 0

    if hits:
        score += 3
    if any(k in text_all for k in KEYWORDS_GCP):
        score += 4
    if any(k in text_all for k in KEYWORDS_MODULE):
        score += 2
    if any(k in text_all for k in KEYWORDS_PRACTICE):
        score += 2
    if "pdf" in url.lower():
        score += 1

    predicted_level = ""
    if any(k in text_all for k in KEYWORDS_GCP + KEYWORDS_EXTENDED):
        predicted_level = "1"
    if any(k in text_all for k in KEYWORDS_MODULE):
        predicted_level = "2"
    if "课程" in text_all and any(k in text_all for k in KEYWORDS_GCP + KEYWORDS_EXTENDED):
        predicted_level = "3"
    if predicted_level == "3" and any(k in text_all for k in KEYWORDS_PRACTICE):
        predicted_level = "4"

    snippet = get_snippet(text_all, hits)

    return {
        "Predicted_Relevance_Score": score,
        "Matched_Keywords": "；".join(hits),
        "Evidence_Snippet": snippet,
        "Predicted_GCP_Level": predicted_level,
    }
