from urllib.parse import unquote, urlparse, quote
from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup
import time

def build_queries(university_name: str, major_name: str):
    return {
        "官网链接": f'{university_name} ({major_name} OR "药学院" OR "临床药学院" OR "药学系" OR "教务处") site:edu.cn',
        "培养方案": f'{university_name} {major_name} ("培养方案" OR "人才培养方案" OR "本科培养方案") site:edu.cn',
        "课程设置": f'{university_name} {major_name} ("课程设置" OR "教学计划" OR "课程计划") site:edu.cn',
        "课程大纲": f'{university_name} {major_name} ("课程大纲" OR "教学大纲") site:edu.cn',
        "GCP线索1": f'{university_name} {major_name} ("GCP" OR "药物临床试验质量管理规范") ("课程" OR "培养方案" OR "教学大纲") site:edu.cn',
        "GCP线索2": f'{university_name} {major_name} ("临床试验" OR "药物临床试验" OR "临床研究") ("课程" OR "培养方案" OR "教学大纲") site:edu.cn',
        "GCP线索3": f'{university_name} {major_name} ("临床药理学" OR "新药研发" OR "药物评价" OR "药事管理" OR "药品注册") ("课程" OR "教学大纲") site:edu.cn',
    }

class BrowserCollector:
    def __init__(self):
        self.playwright = sync_playwright().start()
        # 增加极其严格的防崩溃和伪装参数
        self.browser = self.playwright.chromium.launch(
            headless=True,
            args=[
                '--no-sandbox', 
                '--disable-dev-shm-usage', 
                '--disable-blink-features=AutomationControlled',
                '--disable-gpu'
            ]
        )
        self.context = self.browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        self.page = self.context.new_page()

    def close(self):
        self.context.close()
        self.browser.close()
        self.playwright.stop()

    def search(self, query: str, top_n: int = 8):
        # 直接拼接查询网址，绕过主页的输入框寻找环节
        url = f"https://html.duckduckgo.com/html/?q={quote(query)}"
        try:
            self.page.goto(url, wait_until="domcontentloaded", timeout=30000)
            
            # 等待结果框出现（增加容错：如果没找到结果框，不直接崩溃，而是继续往下走）
            try:
                self.page.wait_for_selector(".result__body", timeout=10000)
            except Exception:
                pass # 忽略没搜到结果的超时，让 BS4 自己去解析空页面
            
            html = self.page.content()
            soup = BeautifulSoup(html, "lxml")
            rows = []
            for result in soup.select(".result__body")[:top_n]:
                a_tag = result.select_one(".result__title a")
                snippet_box = result.select_one(".result__snippet")
                if not a_tag:
                    continue
                title = a_tag.get_text(" ", strip=True)
                href = a_tag.get("href", "")
                
                # 穿透提取真实的高校 URL
                if "uddg=" in href:
                    try:
                        href = unquote(href.split("uddg=")[1].split("&")[0])
                    except:
                        pass
                
                snippet = snippet_box.get_text(" ", strip=True) if snippet_box else ""
                rows.append({
                    "title": title,
                    "url": href,
                    "snippet": snippet,
                })
            time.sleep(1.5)  # 礼貌延迟
            return rows
        except Exception as e:
            print(f"搜索拦截或超时 [{query}]: {e}")
            return []

    def fetch_page_text(self, url: str):
        try:
            if url.startswith("//"):
                url = "https:" + url
            self.page.goto(url, wait_until="domcontentloaded", timeout=20000)
            html = self.page.content()
            soup = BeautifulSoup(html, "lxml")
            text = soup.get_text(" ", strip=True)
            title = soup.title.get_text(strip=True) if soup.title else ""
            
            pdf_links = []
            for a in soup.select("a[href]"):
                href = a.get("href")
                if href and (".pdf" in href.lower()):
                    if href.startswith("/"):
                        parsed = urlparse(url)
                        href = f"{parsed.scheme}://{parsed.netloc}{href}"
                    elif not href.startswith("http"):
                        href = url.rstrip("/") + "/" + href
                    pdf_links.append(href)
            return text, title, list(set(pdf_links))
        except Exception:
            return "", "", []
