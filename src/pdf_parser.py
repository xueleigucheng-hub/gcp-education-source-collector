import os
import re
import fitz
import hashlib
import requests

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)


def clean_text(text):
    return re.sub(r"\s+", " ", str(text)).strip()


def safe_filename(url):
    h = hashlib.md5(url.encode("utf-8")).hexdigest()[:12]
    return f"{h}.pdf"


def download_pdf(pdf_url, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    filepath = os.path.join(out_dir, safe_filename(pdf_url))

    headers = {"User-Agent": USER_AGENT}
    r = requests.get(pdf_url, headers=headers, timeout=30)
    r.raise_for_status()

    with open(filepath, "wb") as f:
        f.write(r.content)

    return filepath


def extract_pdf_text(filepath, max_pages=80):
    doc = fitz.open(filepath)
    parts = []
    page_count = min(len(doc), max_pages)
    for i in range(page_count):
        page = doc[i]
        parts.append(page.get_text())
    return clean_text("\n".join(parts))
