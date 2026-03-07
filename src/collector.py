import os
import re
import time
import random
import requests
from bs4 import BeautifulSoup
from urllib.parse import quote, urljoin

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager


USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)

REQUEST_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}


def clean_text(text):
    return re.sub(r"\s+", " ", str(text)).strip()


def random_sleep(a=1.2, b=2.2):
    time.sleep(random.uniform(a, b))


def init_driver():
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--log-level=3")
    options.add_experimental_option("excludeSwitches", ["enable-logging"])
    options.add_argument(f"user-agent={USER_AGENT}")

    chrome_bin = os.environ.get("CHROME_BIN")
    if chrome_bin:
        options.binary_location = chrome_bin

    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)
    driver.set_page_load_timeout(30)
    return driver


def is_valid_result_url(url):
    if not url:
        return False

    bad_prefixes = [
        "javascript:",
        "mailto:",
        "#",
    ]
    for p in bad_prefixes:
        if url.lower().startswith(p):
            return False

    bad_domains = [
        "bing.com",
        "microsoft.com",
        "baidu.com",
        "so.com",
        "sogou.com",
    ]
    if any(d in url.lower() for d in bad_domains):
        return False

    return True


def parse_bing_html(html, query, top_n=8):
    soup = BeautifulSoup(html, "lxml")
    results = []

    items = soup.select("li.b_algo")
    for rank, item in enumerate(items[:top_n], start=1):
        a = item.select_one("h2 a")
        if not a:
            continue

        title = clean_text(a.get_text())
        link = clean_text(a.get("href", ""))

        snippet_node = item.select_one(".b_caption")
        snippet = clean_text(snippet_node.get_text(" ", strip=True)) if snippet_node else ""

        if not is_valid_result_url(link):
            continue

        results.append({
            "rank": rank,
            "title": title,
            "link": link,
            "snippet": snippet,
            "query": query,
            "engine": "bing",
        })

    return results


def bing_search_requests(query, top_n=8):
    url = f"https://www.bing.com/search?q={quote(query)}&setlang=zh-Hans"
    try:
        r = requests.get(url, headers=REQUEST_HEADERS, timeout=20)
        r.raise_for_status()
        return parse_bing_html(r.text, query, top_n=top_n)
    except Exception as e:
        print(f"[BING_REQUESTS_ERROR] query={query} error={e}")
        return []


def bing_search_selenium(driver, query, top_n=8):
    url = f"https://www.bing.com/search?q={quote(query)}&setlang=zh-Hans"
    results = []

    try:
        driver.get(url)
        random_sleep()

        WebDriverWait(driver, 12).until(
            EC.presence_of_all_elements_located((By.CSS_SELECTOR, "li.b_algo"))
        )
        items = driver.find_elements(By.CSS_SELECTOR, "li.b_algo")[:top_n]

        for rank, item in enumerate(items, start=1):
            try:
                a = item.find_element(By.CSS_SELECTOR, "h2 a")
                title = clean_text(a.text)
                link = clean_text(a.get_attribute("href"))
            except Exception:
                title, link = "", ""

            try:
                snippet = clean_text(item.find_element(By.CSS_SELECTOR, ".b_caption").text)
            except Exception:
                snippet = ""

            if not is_valid_result_url(link):
                continue

            if title or link:
                results.append({
                    "rank": rank,
                    "title": title,
                    "link": link,
                    "snippet": snippet,
                    "query": query,
                    "engine": "bing",
                })

    except Exception as e:
        print(f"[BING_SELENIUM_ERROR] query={query} error={e}")
        return []

    return results


def bing_search(driver, query, top_n=8):
    results = bing_search_selenium(driver, query, top_n=top_n)
    if results:
        print(f"[BING_OK][selenium] query={query} results={len(results)}")
        return results

    results = bing_search_requests(query, top_n=top_n)
    if results:
        print(f"[BING_OK][requests] query={query} results={len(results)}")
        return results

    print(f"[BING_EMPTY] query={query}")
    return []


def fetch_page_text(url, timeout=20):
    try:
        r = requests.get(url, headers=REQUEST_HEADERS, timeout=timeout, allow_redirects=True)
        r.raise_for_status()
        r.encoding = r.apparent_encoding
        html = r.text
    except Exception as e:
        print(f"[FETCH_ERROR] url={url} error={e}")
        return {
            "url": url,
            "title": "",
            "text": "",
            "pdf_links": [],
            "all_links": [],
            "status": "failed",
        }

    soup = BeautifulSoup(html, "lxml")
    title = clean_text(soup.title.get_text()) if soup.title else ""
    text = clean_text(soup.get_text(" ", strip=True))

    all_links = []
    pdf_links = []

    for a in soup.find_all("a", href=True):
        href = urljoin(url, a["href"])
        label = clean_text(a.get_text())
        all_links.append({"label": label, "href": href})
        href_lower = href.lower()
        if href_lower.endswith(".pdf") or ".pdf?" in href_lower:
            pdf_links.append({"label": label, "href": href})

    if len(text) < 50:
        status = "weak"
    else:
        status = "ok"

    return {
        "url": url,
        "title": title,
        "text": text,
        "pdf_links": pdf_links,
        "all_links": all_links,
        "status": status,
    }


def build_queries(university_name, major_name):
    return {
        "official": [
            f"{university_name} {major_name} site:edu.cn",
            f"{university_name} 教务处 {major_name} site:edu.cn",
            f"{university_name} 药学院 {major_name} site:edu.cn",
        ],
        "docs": [
            f"{university_name} {major_name} 培养方案 site:edu.cn",
            f"{university_name} {major_name} 课程设置 site:edu.cn",
            f"{university_name} {major_name} 课程大纲 site:edu.cn",
        ],
        "gcp": [
            f"{university_name} {major_name} GCP site:edu.cn",
            f"{university_name} {major_name} 临床试验 site:edu.cn",
            f"{university_name} {major_name} 临床研究 site:edu.cn",
            f"{university_name} {major_name} 临床药理学 site:edu.cn",
        ],
    }


def collect_for_school(driver, university_name, major_name, top_n=6):
    queries = build_queries(university_name, major_name)

    search_results = []
    for group_name, query_list in queries.items():
        for q in query_list:
            rows = bing_search(driver, q, top_n=top_n)
            print(f"[QUERY] school={university_name} major={major_name} group={group_name} query={q} rows={len(rows)}")
            for r in rows:
                r["group"] = group_name
            search_results.extend(rows)
            random_sleep(0.8, 1.5)

    unique_pages = {}
    for r in search_results:
        link = r.get("link", "")
        if not is_valid_result_url(link):
            continue

        if link not in unique_pages:
            unique_pages[link] = {
                "title": r.get("title", ""),
                "query": r.get("query", ""),
                "group": r.get("group", ""),
                "snippet": r.get("snippet", ""),
            }

    print(f"[UNIQUE_PAGES] school={university_name} major={major_name} count={len(unique_pages)}")

    page_records = []
    pdf_records = []

    for link, meta in unique_pages.items():
        page = fetch_page_text(link)

        page_records.append({
            "university_name": university_name,
            "major_name": major_name,
            "source_group": meta["group"],
            "query": meta["query"],
            "search_title": meta["title"],
            "search_snippet": meta["snippet"],
            "page_url": link,
            "page_title": page["title"],
            "page_text": page["text"][:8000],
            "status": page["status"],
        })

        for pdf in page["pdf_links"]:
            pdf_records.append({
                "university_name": university_name,
                "major_name": major_name,
                "source_page_url": link,
                "source_group": meta["group"],
                "pdf_label": pdf["label"],
                "pdf_url": pdf["href"],
            })

        random_sleep(0.6, 1.2)

    print(f"[COLLECT_DONE] school={university_name} major={major_name} pages={len(page_records)} pdfs={len(pdf_records)}")
    return search_results, page_records, pdf_records
