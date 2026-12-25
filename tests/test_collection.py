import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from openpyxl import Workbook, load_workbook
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from src.collector import BrowserCollector, parse_document, university_url
from src.pdf_parser import read_pages
from src.pipeline import SHEET, collect, read_rows, run_pipeline
from src.scorer import passages

URL = "https://test.edu.cn/plan/index.html"
PAIR = ("示例学校", "药学")
HTML = '<html><head><meta charset="utf-8"><title>=1+1</title></head><body>课程 GCP</body></html>'.encode()


def pdf():
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=200)
    page = writer.add_blank_page(width=300, height=200)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                             NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page["/Resources"][NameObject("/Font")] = DictionaryObject({NameObject("/F1"): font})
    content = DecodedStreamObject()
    content.set_data(b"BT /F1 12 Tf 20 90 Td (GCP course) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(content)
    stream = io.BytesIO()
    writer.write(stream)
    return stream.getvalue()


class Documents(unittest.TestCase):
    def test_context(self):
        self.assertFalse(list(passages("临床药理学 课程 专题 实习")))
        self.assertFalse(list(passages("药物临床试验招募志愿者")))
        self.assertFalse(list(passages("XGCP1")))
        self.assertIn("仅临床", next(passages("临床试验课程"))["reason"])
        self.assertIn("邻近", next(passages("good clinical practice syllabus"))["reason"])

    def test_relative_links(self):
        body = b'<p>text</p><a href="../a.PDF?x=1#page=1">A</a><a href="/a.PDF?x=1">B</a>'
        self.assertEqual(parse_document(body, URL)[3], ["https://test.edu.cn/a.PDF?x=1"])

    def test_untrusted_url(self):
        for value in ("https://a.edu.cn.other.org", "file:///x", "https://a@b.edu.cn", "http://127.0.0.1"):
            with self.assertRaises(ValueError):
                university_url(value)

    def test_redirect_is_checked(self):
        client = BrowserCollector()
        with patch.object(client.session, "get") as get:
            response = get.return_value.__enter__.return_value
            response.is_redirect = True
            response.headers = {"Location": "https://example.org/"}
            with self.assertRaises(ValueError):
                client.fetch(URL)
            get.assert_called_once()
        client.close()

    def test_pdf_and_blank_page(self):
        data = pdf()
        pages, notes = read_pages(data)
        self.assertIn("GCP", pages[1][1])
        self.assertTrue(notes)
        with self.assertRaises(ValueError):
            read_pages(data, limit=1)
        with self.assertRaises(ValueError):
            parse_document(b"<html>denied</html>", URL + ".pdf")

    def test_search_failure(self):
        client = Mock()
        client.search.side_effect = TimeoutError("offline")
        record = collect(PAIR, [], client, True)
        self.assertEqual(record["status"], "采集失败")
        self.assertEqual(len(record["errors"]), 7)
        self.assertFalse(record["hits"])

    def test_online_path_with_mocks(self):
        client = Mock()
        client.search.return_value = [URL]
        client.fetch.side_effect = [
            (HTML + b'<a href="../plan.pdf">PDF</a>', URL, "text/html"),
            (pdf(), "https://test.edu.cn/plan.pdf", "application/pdf"),
        ]
        record = collect(PAIR, [], client, True)
        self.assertEqual(client.fetch.call_count, 2)
        self.assertEqual(record["hits"][1][5], 2)
        self.assertEqual(len(record["sources"]), 2)
        self.assertIn("部分完成", record["status"])

    def test_provider_fallback(self):
        client = BrowserCollector()
        with patch.object(client, "_get") as get:
            get.side_effect = [(b"unavailable", "", ""),
                               (b'<div class="algo"><h3><a href="https://x.edu.cn/a">X</a></h3></div>', "", "")]
            self.assertEqual(client.search("test"), ["https://x.edu.cn/a"])
        client.close()


class WorkbookTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "input.xlsx"
        self.out = self.root / "out.xlsx"
        self.csv = self.root / "items.csv"
        self.page = self.root / "course.html"
        self.page.write_bytes(HTML)
        book = Workbook()
        book.active.title = SHEET
        book.active.append(["院校名称", "专业名称", "复核"])
        book.active.append([" ", None])
        book.active.append([*PAIR, "保留意见"])
        book.active.append(["另一所", "药学"])
        book.save(self.source)
        self.manifest("示例学校,药学,,course.html")

    def manifest(self, rows):
        self.csv.write_text("院校名称,专业名称,url,file\n" + rows, encoding="utf-8")

    def collect(self, **kwargs):
        return run_pipeline(self.source, self.out, self.root, manifest=self.csv, **kwargs)

    def test_preserve_manual(self):
        records = self.collect()
        self.assertEqual(len(records), 2)
        self.assertIn("未提供", records[1]["status"])
        out = load_workbook(self.out)
        self.assertEqual(out[SHEET]["C3"].value, "保留意见")
        self.assertEqual(out["候选摘录"]["J2"].data_type, "s")
        self.assertEqual(out["候选摘录"]["J2"].value, "=1+1")
        self.assertEqual(out["候选摘录"]["M2"].value, "待复核")

    def test_duplicate_contents(self):
        self.manifest("示例学校,药学,a,course.html\n示例学校,药学,b,course.html")
        record = self.collect()[0]
        self.assertEqual((len(record["sources"]), len(record["hits"])), (2, 1))

    def test_cache_and_invalidation(self):
        uid = self.collect(batch_size=1)[0]["hits"][0][0]
        with patch("src.pipeline.collect", side_effect=AssertionError("cache miss")):
            self.assertEqual(self.collect(batch_size=1)[0]["hits"][0][0], uid)
        self.page.write_bytes(b"<p>Different</p>")
        self.assertFalse(self.collect()[0]["hits"])

    def test_broken_checkpoint(self):
        data = self.collect(batch_size=1)[0]["hits"]
        next((self.root / "records").glob("*.json")).write_text("{", encoding="utf-8")
        self.assertEqual(self.collect(batch_size=1)[0]["hits"], data)

    def test_retry(self):
        self.manifest(f"示例学校,药学,{URL},")
        client = Mock()
        client.fetch.side_effect = [TimeoutError("failed"), (HTML, URL, "text/html")]
        self.assertEqual(self.collect(client=client)[0]["status"], "采集失败")
        self.assertEqual(len(self.collect(client=client)[0]["hits"]), 1)

    def test_bounds(self):
        self.assertEqual(self.collect(start_row=1)[0]["pair"][0], "另一所")
        for args in ({"start_row": -1}, {"batch_size": 0}, {"start_row": 2}):
            with self.assertRaises(ValueError):
                self.collect(**args)

    def test_reject_path_and_wrong_school(self):
        for row in ("示例学校,药学,,../other.html", "未知学校,药学,,course.html"):
            self.manifest(row)
            with self.assertRaises(ValueError):
                self.collect()

    def test_no_input_overwrite(self):
        self.out = self.source
        with self.assertRaises(ValueError):
            self.collect()

    def test_original_template(self):
        src = Path("GCP教育研究_最终数据模板.xlsx")
        book = load_workbook(src)
        count = len(read_rows(book))
        self.manifest("")
        with patch("builtins.print"):
            records = run_pipeline(src, self.out, self.root, manifest=self.csv)
        out = load_workbook(self.out)
        self.assertEqual(len(records), count)
        self.assertEqual(out["采集概览"].max_row, count + 1)
        for sheet in book:
            copy = out[sheet.title]
            self.assertEqual(list(sheet.values), list(copy.values))
            self.assertEqual(list(sheet.tables), list(copy.tables))
            self.assertEqual(len(sheet.data_validations.dataValidation),
                             len(copy.data_validations.dataValidation))
