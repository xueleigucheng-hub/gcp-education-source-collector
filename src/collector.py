"""Bounded requests to public university sites, or replay of local files."""
import re
import time
from urllib.parse import unquote, urldefrag, urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

from .pdf_parser import read_pages

LIMIT = 20 * 1024 * 1024
SEARCH = (
    ("https://lite.qwant.com/?q=", ".result h2 a[href]"),
    ("https://search.yahoo.com/search?p=", ".algo h3 a[href]"),
)


def university_url(href, base=""):
    url = urldefrag(urljoin(base, href.strip()))[0]
    parsed = urlsplit(url)
    if (parsed.scheme not in ("http", "https") or parsed.username is not None
            or not re.fullmatch(r"(?:[a-zA-Z0-9-]+\.)+edu\.cn", parsed.netloc, re.I)):
        raise ValueError("仅允许高校 edu.cn 域名")
    return url


def parse_document(data, url, content_type=""):
    if data.startswith(b"%PDF-") or "application/pdf" in content_type or urlsplit(url).path.lower().endswith(".pdf"):
        pages, notes = read_pages(data)
        return "PDF", "", pages, [], notes
    if content_type and not any(x in content_type for x in ("text/html", "application/xhtml")):
        raise ValueError(f"不支持的文件类型 {content_type}")
    soup = BeautifulSoup(data, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    for tag in soup.select("head, script, style, nav, footer, noscript"):
        tag.decompose()
    links = []
    for anchor in soup.select("a[href]"):
        href = anchor["href"]
        if ".pdf" not in href.lower():
            continue
        try:
            link = university_url(href, url)
        except ValueError:
            continue
        if link not in links:
            links.append(link)
    text = soup.get_text(" ", strip=True)
    if not text:
        raise ValueError("HTML 无正文")
    return "HTML", title, [(None, text)], links, []


class BrowserCollector:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "GCP-Education-Source-Collector/2.0"})
        self.last_request = 0.0

    def close(self):
        self.session.close()

    def _get(self, url, search=False):
        """Check every redirect before sending a new request."""
        for _ in range(5):
            time.sleep(max(0, self.last_request + 1.5 - time.monotonic()))
            self.last_request = time.monotonic()
            with self.session.get(url, timeout=(5, 20), stream=True, allow_redirects=False) as r:
                if r.is_redirect:
                    if search:
                        raise ValueError("搜索端点发生跳转")
                    url = university_url(r.headers["Location"], url)
                    continue
                r.raise_for_status()
                content = bytearray()
                for part in r.iter_content(65536):
                    content.extend(part)
                    if len(content) > LIMIT:
                        raise ValueError("文件超过 20 MiB")
                return bytes(content), url, r.headers.get("Content-Type", "").lower()
        raise ValueError("重定向次数过多")

    def fetch(self, url):
        return self._get(university_url(url))

    def search(self, query, top_n=6):
        from urllib.parse import quote_plus

        errors = []
        for endpoint, selector in SEARCH:
            try:
                data, _, _ = self._get(endpoint + quote_plus(query), search=True)
                urls = []
                for link in BeautifulSoup(data, "html.parser").select(selector):
                    href = link["href"]
                    redirect = re.search(r"/RU=([^/]+)/", href)
                    if redirect:
                        href = unquote(redirect.group(1))
                    try:
                        target = university_url(href, "https://search.yahoo.com/")
                    except ValueError:
                        continue
                    if target not in urls:
                        urls.append(target)
                if urls:
                    return urls[:top_n]
                errors.append("未返回可解析的高校链接")
            except (requests.RequestException, ValueError) as exc:
                errors.append(str(exc))
        raise ValueError(" / ".join(errors))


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
