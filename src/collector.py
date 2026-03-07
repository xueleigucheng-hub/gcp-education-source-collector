from urllib.parse import urlparse
import time
from bs4 import BeautifulSoup
from duckduckgo_search import DDGS
import requests
import urllib3

# 禁用由于高校网站证书过期导致的警告刷屏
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
        # 抛弃笨重的无头浏览器，改用轻量级 requests 直连高校官网
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"
        })

    def close(self):
        self.session.close()

    def search(self, query: str, top_n: int = 8):
        rows = []
        # 增加重试机制对抗网络波动
        for attempt in range(3):
            try:
                # 使用 DDGS 底层接口直接提取搜索结果，100% 免疫网页版反爬虫拦截
                with DDGS() as ddgs:
                    results = ddgs.text(query, max_results=top_n)
                    if results:
                        for r in results:
                            rows.append({
                                "title": r.get("title", ""),
                                "url": r.get("href", ""),
                                "snippet": r.get("body", "")
                            })
                time.sleep(1.5)  # 礼貌性延迟
                break  # 成功获取，跳出重试循环
            except Exception as e:
                print(f"搜索发生异常 [{query}] (尝试 {attempt+1}/3): {e}")
                time.sleep(3)
        return rows

    def fetch_page_text(self, url: str):
        try:
            if url.startswith("//"):
                url = "https:" + url
            
            # 直接去目标高校官网抓取内容（高校官网通常不拦截 GitHub IP）
            response = self.session.get(url, timeout=15, verify=False)
            response.raise_for_status()
            response.encoding = response.apparent_encoding  # 自动处理中文乱码
            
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
        except Exception as e:
            # 即使某个破损链接抓不到，也绝对不会导致整个程序崩溃
            print(f"高校官网页面抓取失败 [{url}]: {e}")
            return "", "", []
