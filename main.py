"""Command line entry point. Network collection requires explicit selection."""
import argparse
import os
from pathlib import Path

from src.pipeline import run_pipeline


def main():
    parser = argparse.ArgumentParser(description="GCP 教学资料候选筛查")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--manifest", help="CSV 清单，可使用本地快照或指定高校链接")
    mode.add_argument("--search", action="store_true", help="联网检索，默认只处理 1 条")
    parser.add_argument("--input", default="GCP教育研究_最终数据模板.xlsx")
    parser.add_argument("--output", default=os.getenv("OUTPUT_FILE", "artifacts/review.xlsx"))
    parser.add_argument("--artifacts", default=os.getenv("ARTIFACTS_DIR", "artifacts"))
    parser.add_argument("--start", type=int, default=os.getenv("START_ROW", "0"))
    parser.add_argument("--limit", type=int, default=os.getenv("BATCH_SIZE"))
    parser.add_argument("--refresh", action="store_true", help="忽略已保存的采集记录")
    parser.add_argument("--overwrite", action="store_true", help="允许替换已有输出，含人工复核内容")
    args = parser.parse_args()
    if Path(args.output).exists() and not args.overwrite:
        parser.error("输出已存在，请换文件名或明确指定 --overwrite")
    records = run_pipeline(args.input, args.output, args.artifacts, args.start,
                           1 if args.search and args.limit is None else args.limit,
                           manifest=args.manifest, live=args.search, refresh=args.refresh)
    print(f"输出 {args.output}，共 {len(records)} 条，异常 {sum(len(r['errors']) for r in records)}")
    return 2 if any(r["errors"] for r in records) else 0


if __name__ == "__main__":
    raise SystemExit(main())
