"""Turn the 50 policy PDFs into chunk files and save a report for each set.

Usage: python -m policylens.ingestion
"""

import argparse
import json
import sys
from pathlib import Path

from .chunks import make_chunks
from .documents import DATA, DocumentError, set1_documents, set2_documents
from .read import read_documents
from .report import ROOT, build_report, chunk_lines


def run(data: Path, chunk_dir: Path, report_dir: Path) -> list[dict]:
    sets = {1: set1_documents(data), 2: set2_documents(data)}
    results = read_documents(sets[1] + sets[2])
    outputs = []
    for number in sets:
        own = [result for result in results if result.document.set == number]
        chunks = [chunk for result in own for chunk in make_chunks(result)]
        outputs.append((number, chunks, build_report(own, chunks)))

    # Nothing is written unless every document worked.
    chunk_dir.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)
    for number, chunks, report in outputs:
        (chunk_dir / f"set{number}.jsonl").write_bytes(chunk_lines(chunks))
        text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
        (report_dir / f"report-set{number}.json").write_text(text, encoding="utf-8")
    return [report for _, _, report in outputs]


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m policylens.ingestion")
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--chunks", type=Path, default=DATA / "chunks")
    parser.add_argument("--reports", type=Path, default=ROOT / "eval/results/001-ingestion")
    args = parser.parse_args()
    try:
        reports = run(args.data, args.chunks, args.reports)
    except DocumentError as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    for report in reports:
        kept = report["metrics"]["text_kept"]
        print(
            f"Set {report['set']}: {report['documents']} documents, {report['pages']} pages, "
            f"{report['chunks']} chunks, longest {report['longest_chunk_words']} words, "
            f"text kept {kept['value']:.2%} (target {kept['target']:.0%})"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
