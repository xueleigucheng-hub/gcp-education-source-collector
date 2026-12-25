# GCP Education Source Collector

[![Offline regression tests](https://github.com/xueleigucheng-hub/gcp-education-source-collector/actions/workflows/tests.yml/badge.svg)](https://github.com/xueleigucheng-hub/gcp-education-source-collector/actions/workflows/tests.yml)

Find candidate passages about Good Clinical Practice (GCP) in Chinese university curricula.
Replay local HTML and PDF snapshots, supply specific university URLs, or try a limited web search.
Every candidate carries a source fingerprint and a page or text offset. A reviewer decides eligibility and the curriculum level.

这个工具帮助药学教育研究者回到原文核查线索。例如，一个网页只出现“药事管理课程含实训模块”，工具不会据此填写 GCP 教学等级。若 PDF 第 12 页有“药物临床试验质量管理规范”与“课程”相邻，工具保留摘录、页码和文件摘要，供人复核。

## 先做一次离线演示

在仓库根目录使用 Python 3.11 或 3.12，建议使用虚拟环境。安装依赖后，下面的示例无需网络、浏览器或 API 密钥。

~~~sh
python -m pip install -r requirements.txt
python examples/demo.py
python main.py --input artifacts/demo-input.xlsx --manifest examples/sources.csv --output artifacts/demo-review.xlsx
~~~

打开 `artifacts/demo-review.xlsx`。三个虚构学校分别演示以下情形。

| 学校 | 采集概览 | 下一步 |
| --- | --- | --- |
| 示例甲校 | 1 条候选 | 在“候选摘录”中核对原文 |
| 示例乙校 | 所读内容未命中 | 核查其他教学材料 |
| 示例丙校 | 未提供或未检索到来源 | 补充可访问的原始资料 |

## 使用自己的材料

1. 复制原始模板或自建 xlsx。在 `01_院校专业筛查主表` 中提供“院校名称”“专业名称”，每一对只能出现一次。空行跳过。请勿在一个输入文件中混用同一专业的多个年级。
2. 在本地创建 `local-sources.csv`（UTF-8），与模板中的名称准确匹配。每行指定一个来源。以下两行仅示意格式，请替换文件和网址。

~~~csv
院校名称,专业名称,url,file
示例甲校,药学,https://example.edu.cn/plan,archive/plan.pdf
示例甲校,药学,https://example.edu.cn/syllabus,
~~~

3. 运行下列命令。提供 file 时只读清单目录下的本地文件，url 作为出处保留。file 留空时访问该行指定的 edu.cn 网址。清单模式不递归下载附件。请留存有权使用的原始快照，避免把含个人信息、未授权或未发表的资料提交至公开仓库。

~~~sh
python main.py --input my-input.xlsx --manifest local-sources.csv --output artifacts/round1.xlsx
~~~

4. 先读“采集概览”和“采集异常”，再核对“来源清单”和“候选摘录”。原始工作表保留，自动流程不会代填人工结论。需人工确认学校、专业、年级、课程性质、适用年份及正文语境。GCP 可能有其他含义。候选条数不能用作授课次数或院校覆盖率。

### 复现、断点与局限

- 读取 HTML 正文及 PDF 前 80 页可提取文本。单文件上限 20 MiB。空白页、扫描件、超页数和解析错误会留下记录。无 OCR 或 JavaScript 渲染。页码按 PDF 文件顺序从 1 开始，偏移量按合并空白后的页内字符从 1 开始。
- 每处关键词前后各截取最多 100 字符，同一窗口内的命中合并。GCP 直指词单独出现也送审。仅有临床研究相关词时还须有相邻教学词。规则未做灵敏度验证，人工需回查上下文和漏检。
- 同一学校和专业内，按文件字节的 SHA-256 合并重复摘录，保留不同来源。ID 取决于学校、专业、文件、页码和位置。不同版本的页面可能产生不同 ID。
- `artifacts/records` 按行原子保存 JSON。重跑相同输入会复用无异常记录，重新尝试有异常的行。修改模板、本地来源或检索模式会产生新缓存。远程内容更新须使用 `--refresh`。换输出文件名以保护手工复核，`--overwrite` 会覆盖旧输出。退出码 2 表示参数错误或有采集异常，请读控制台和异常表。
- 旧版 5 行一次的 CSV 断点与新版不兼容。新版不再向原表写入推断等级，也不再自动将采集结果推送至公开 Git 历史。如需汇总多批次，请在同一目录用相同清单扩大范围重跑，已完成的行会复用。

### 可选的联网检索

~~~sh
python main.py --search --start 0 --limit 1 --output artifacts/search.xlsx
~~~

仅在符合网站访问规则时使用。此模式把学校和专业检索词发送给 Qwant 或 Yahoo。搜索页结构、地区和服务可用性会影响结果。默认一条有效记录，每条最多 7 组检索，每组最多 6 个结果，另跟随最多 10 个高校 PDF 链接。高校域名无法证明材料属于目标学校。对确定的资料优先用清单。

GitHub Actions 的采集任务仅手动触发，单次 1–10 条。结果作为运行附件保留 7 天，公开项目的附件可能被他人下载。未授权资料请只在本地处理。推送和拉取请求仅运行离线测试与演示。

## Development

~~~sh
python -m unittest discover -s tests -v
~~~

See [CONTRIBUTING.md](CONTRIBUTING.md) for a reproducible bug report. Code is distributed under the [MIT license](LICENSE.txt). Third-party source documents remain subject to their own terms.
