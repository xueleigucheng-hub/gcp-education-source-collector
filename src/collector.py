from urllib.parse import urlparse, quote
import time
from bs4 import BeautifulSoup
import requests
import urllib3

# 禁用由于部分高校网站 SSL 证书过期导致的红色警告刷屏
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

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
        # 彻底抛弃各种笨重的浏览器和第三方搜索库，使用最轻量、最稳定的原生 HTTP 请求
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"
        })

    def close(self):
        self.session.close()

    def search(self, query: str, top_n: int = 8):
        rows = []
        
        # 方案 A：Qwant Lite (针对老式浏览器设计的极简搜索引擎，对云端 IP 绝对友好，无拦截)
        url_qwant = f"https://lite.qwant.com/?q={quote(query)}&t=web"
        try:
            response = self.session.get(url_qwant, timeout=15)
            soup = BeautifulSoup(response.text, "lxml")
            for article in soup.select(".result")[:top_n]:
                a_tag = article.select_one("h2 a")
                if not a_tag: continue
                title = a_tag.get_text(" ", strip=True)
                href = a_tag.get("href", "")
                snippet_box = article.select_one(".result-snippet")
                snippet = snippet_box.get_text(" ", strip=True) if snippet_box else ""
                rows.append({"title": title, "url": href, "snippet": snippet})
            
            if rows:
                time.sleep(1.5)  # 礼貌性延迟
                return rows
        except Exception:
            pass # 如果 A 方案波动，静默切换到 B 方案

        # 方案 B：Yahoo Search (作为坚固的底层防线，数据量大且抗封锁)
        url_yahoo = f"https://search.yahoo.com/search?p={quote(query)}"
        try:
            response = self.session.get(url_yahoo, timeout=15)
            soup = BeautifulSoup(response.text, "lxml")
            for div in soup.select(".algo")[:top_n]:
                h3 = div.find("h3")
                if not h3: continue
                a_tag = h3.find("a")
                if not a_tag: continue
                title = a_tag.get_text(" ", strip=True)
                href = a_tag.get("href", "")
                snippet_box = div.select_one(".compText")
                snippet = snippet_box.get_text(" ", strip=True) if snippet_box else ""
                rows.append({"title": title, "url": href, "snippet": snippet})
            time.sleep(1.5)
        except Exception:
            pass

        return rows

    def fetch_page_text(self, url: str):
        try:
            if url.startswith("//"):
                url = "https:" + url
            
            # 直接直连高校官网抓取，高校官网通常不会拦截 GitHub
            response = self.session.get(url, timeout=15, verify=False)
            response.raise_for_status()
            response.encoding = response.apparent_encoding # 自动修复中文乱码
            
            html = response.text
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
            # 遇到死链或拒绝访问的破旧官网，直接跳过，绝不让程序崩溃
            return "", "", []
