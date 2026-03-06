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


def clean_text(text):
    return re.sub(r"\s+", " ", str(text)).strip()


def random_sleep(a=1.5, b=3.0):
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
    return webdriver.Chrome(service=service, options=options)


def bing_search(driver, query, top_n=8):
    url = f"https://www.bing.com/search?q={quote(query)}"
    driver.get(url)
    random_sleep()

    results = []
    try:
        WebDriverWait(driver, 12).until(
            EC.presence_of_all_elements_located((By.XPATH, '//li[contains(@class,"b_algo")]'))
        )
        items = driver.find_elements(By.XPATH, '//li[contains(@class,"b_algo")]')[:top_n]

        for rank, item in enumerate(items, start=1):
            try:
                a = item.find_element(By.XPATH, './/h2/a')
                title = clean_text(a.text)
                link = clean_text(a.get_attribute("href"))
            except Exception:
                title, link = "", ""

            try:
                snippet = clean_text(
                    item.find_element(By.XPATH, './/div[contains(@class,"b_caption")]').text
                )
            except Exception:
                snippet = ""

            if title or link:
                results.append(
                    {
                        "rank": rank,
                        "title": title,
                        "link": link,
                        "snippet": snippet,
                        "query": query,
                        "engine": "bing",
                    }
                )
    except Exception:
        return []

    return results


def fetch_page_text(url, timeout=20):
    headers = {"User-Agent": USER_AGENT}
    try:
        r = requests.get(url, headers=headers, timeout=timeout)
        r.raise_for_status()
        r.encoding = r.apparent_encoding
        html = r.text
    except Exception:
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
        if href.lower().endswith(".pdf") or ".pdf?" in href.lower():
            pdf_links.append({"label": label, "href": href})

    return {
        "url": url,
        "title": title,
        "text": text,
        "pdf_links": pdf_links,
        "all_links": all_links,
        "status": "ok",
    }


def build_queries(university_name, major_name):
    return {
        "official": [
            f'{university_name} {major_name} site:edu.cn',
            f'{university_name} ("药学院" OR "临床药学院" OR "药学系" OR "教务处") site:edu.cn',
        ],
        "docs": [
            f'{university_name} {major_name} ("培养方案" OR "人才培养方案" OR "本科培养方案") site:edu.cn',
            f'{university_name} {major_name} ("课程设置" OR "教学计划" OR "课程计划") site:edu.cn',
            f'{university_name} {major_name} ("课程大纲" OR "教学大纲") site:edu.cn',
        ],
        "gcp": [
            f'{university_name} {major_name} ("GCP" OR "药物临床试验质量管理规范") site:edu.cn',
            f'{university_name} {major_name} ("临床试验" OR "药物临床试验" OR "临床研究") site:edu.cn',
            f'{university_name} {major_name} ("临床药理学" OR "新药研发" OR "药物评价" OR "药事管理" OR "药品注册") site:edu.cn',
        ],
    }


def collect_for_school(driver, university_name, major_name, top_n=6):
    queries = build_queries(university_name, major_name)

    search_results = []
    for group_name, query_list in queries.items():
        for q in query_list:
            rows = bing_search(driver, q, top_n=top_n)
            for r in rows:
                r["group"] = group_name
            search_results.extend(rows)

    unique_pages = {}
    for r in search_results:
        link = r["link"]
        if not link:
            continue
        if link not in unique_pages:
            unique_pages[link] = {
                "title": r["title"],
                "query": r["query"],
                "group": r["group"],
                "snippet": r["snippet"],
            }

    page_records = []
    pdf_records = []

    for link, meta in unique_pages.items():
        page = fetch_page_text(link)
        page_records.append(
            {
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
            }
        )

        for pdf in page["pdf_links"]:
            pdf_records.append(
                {
                    "university_name": university_name,
                    "major_name": major_name,
                    "source_page_url": link,
                    "source_group": meta["group"],
                    "pdf_label": pdf["label"],
                    "pdf_url": pdf["href"],
                }
            )

        random_sleep(1.0, 2.0)

    return search_results, page_records, pdf_records
