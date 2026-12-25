"""Collect source candidates, checkpoint per school/major and export a review workbook."""
import csv
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

from openpyxl import load_workbook

from .collector import BrowserCollector, LIMIT, build_queries, parse_document, university_url
from .report import export
from .scorer import passages

SHEET = "01_院校专业筛查主表"
SCHEMA = "2.0"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def identify(value):
    return digest(json.dumps(value, ensure_ascii=False, sort_keys=True).encode())


def read_rows(workbook):
    rows = workbook[SHEET].values
    header = next(rows)
    indexes = [header.index(c) for c in ("院校名称", "专业名称")]
    pairs = []
    seen = set()
    for row in rows:
        key = tuple(str(row[i] or "").strip() for i in indexes)
        if not all(key):
            continue
        if key in seen:
            raise ValueError(f"院校与专业重复，请先消歧：{key}")
        seen.add(key)
        pairs.append(key)
    return pairs


def read_manifest(filename, pairs):
    path = Path(filename).resolve()
    index = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream)
        if not {"院校名称", "专业名称", "url", "file"}.issubset(rows.fieldnames or []):
            raise ValueError("清单缺少院校名称、专业名称、url 或 file")
        allowed = set(pairs)
        for row in rows:
            school, major, url, local = [(row[k] or "").strip()
                                         for k in ("院校名称", "专业名称", "url", "file")]
            if (school, major) not in allowed:
                raise ValueError(f"清单第 {rows.line_num} 行未匹配模板")
            item = {"url": url, "file": local, "query": "清单"}
            if local:
                source = (path.parent / local).resolve()
                if not source.is_relative_to(path.parent) or source.suffix.lower() not in {".pdf", ".htm", ".html"}:
                    raise ValueError("本地来源须为清单目录内的 HTML 或 PDF")
                item["path"] = str(source)
                item["hash"] = digest(read_local(source))
            else:
                item["url"] = university_url(url)
            index.setdefault((school, major), []).append(item)
    return index


def read_local(path):
    if path.stat().st_size > LIMIT:
        raise ValueError("本地文件超过 20 MiB")
    return path.read_bytes()


def collect(pair, sources, client, live):
    result = {"pair": pair, "sources": [], "hits": [], "errors": [],
              "utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    queue = list(sources)
    errors = result["errors"]
    if live:
        for query in build_queries(*pair).values():
            try:
                queue.extend({"url": url, "query": query} for url in client.search(query))
            except Exception as exc:
                errors.append(["检索", query, str(exc)])
    seen = set()
    seen_content = set()
    pdfs = set()
    for item in queue:
        requested = item["url"] or item.get("file", "")
        key = (requested, item.get("file"))
        if key in seen:
            continue
        seen.add(key)
        try:
            if "path" in item:
                data = read_local(Path(item["path"]))
                if digest(data) != item["hash"]:
                    raise ValueError("本地文件在读取后发生改变，请重新运行")
                url, kind = requested, ""
            else:
                data, url, kind = client.fetch(requested)
            hashed = digest(data)
            fmt, title, pages, links, notes = parse_document(data, url, kind)
            duplicate = hashed in seen_content
            result["sources"].append([requested, url, item["query"], fmt, title, hashed,
                                      len(pages), "重复内容" if duplicate else "已解析"])
            errors.extend(["解析范围", url, n] for n in notes)
            if live:
                for link in links:
                    if link not in pdfs and len(pdfs) < 10:
                        queue.append({"url": link, "query": url})
                        pdfs.add(link)
                    elif link not in pdfs and len(pdfs) == 10:
                        errors.append(["采集范围", url, "仅追加前 10 个 PDF 链接"])
                        pdfs.add(link)
            if duplicate:
                continue
            seen_content.add(hashed)
            for page, text in pages:
                for hit in passages(text):
                    uid = identify([pair, hashed, page, hit["offset"]])[:20]
                    result["hits"].append([uid, hit["reason"], hit["hit"], hit["context"],
                                           hit["excerpt"], page or "HTML", hit["offset"],
                                           title, url, hashed])
        except Exception as exc:
            errors.append(["读取或解析", requested, f"{type(exc).__name__}: {exc}"])
    if not result["sources"]:
        result["status"] = "采集失败" if errors else "未提供或未检索到来源"
    elif errors:
        result["status"] = "部分完成，查阅异常"
    else:
        result["status"] = "有候选，待复核" if result["hits"] else "所读内容未命中"
    return result


def atomic_write(path, write):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, suffix=path.suffix, delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        write(temp)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def run_pipeline(input_file, output_file, artifacts_dir, start_row=0, batch_size=None, *,
                 manifest=None, live=False, refresh=False, client=None):
    if bool(manifest) == bool(live):
        raise ValueError("请选择且仅选择一种来源方式")
    source, target = Path(input_file).resolve(), Path(output_file).resolve()
    if source == target or target.suffix.lower() != ".xlsx":
        raise ValueError("输出须为另一个 xlsx 文件")
    if start_row < 0 or (batch_size is not None and batch_size < 1):
        raise ValueError("起点不能为负，批量必须大于 0")
    workbook = load_workbook(source)
    pairs = read_rows(workbook)
    index = read_manifest(manifest, pairs) if manifest else {}
    batch = pairs[start_row:][:batch_size]
    if not batch:
        raise ValueError("指定范围没有有效记录")
    mode = "检索" if live else "清单"
    fingerprint = digest(source.read_bytes())
    records = []
    cache = Path(artifacts_dir) / "records"
    own_client = client is None
    if own_client:
        client = BrowserCollector()
    try:
        for pair in batch:
            items = index.get(pair, [])
            key = identify([SCHEMA, fingerprint, mode, pair, items])
            path = cache / f"{key}.json"
            record = None
            if not refresh and path.exists():
                try:
                    saved = json.loads(path.read_text(encoding="utf-8"))
                    if (saved["key"] == key and identify(saved["record"]) == saved["checksum"]
                            and not saved["record"]["errors"]):
                        record = saved["record"]
                except (ValueError, KeyError, TypeError):
                    pass
            if record is None:
                record = collect(pair, items, client, live)
                saved = {"key": key, "record": record, "checksum": identify(record)}
                atomic_write(path, lambda tmp: tmp.write_text(
                    json.dumps(saved, ensure_ascii=False, indent=2), encoding="utf-8"))
            records.append(record)
            print(*pair, record["status"], flush=True)
    finally:
        if own_client:
            client.close()
    export(workbook, records, mode, fingerprint)
    atomic_write(target, workbook.save)
    return records
