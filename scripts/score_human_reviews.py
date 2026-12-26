"""Score completed human review sheets and optionally promote verified references."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation.human_review import (  # noqa: E402
    load_reviews_csv,
    load_reviews_json,
    promote_verified_references,
    summarize_human_reviews,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Score completed Phase 8 human reviews")
    parser.add_argument("--reviews", required=True, nargs="+", help="One or more completed .csv or .json review files")
    parser.add_argument("--dataset", default=str(ROOT / "datasets" / "notifications_eval_200.json"))
    parser.add_argument("--out-summary", default=None, help="Optional JSON summary output path")
    parser.add_argument("--promote-out", default=None, help="Optional output dataset JSON with promoted human-reviewed items")
    args = parser.parse_args()

    dataset = json.loads(Path(args.dataset).read_text(encoding="utf-8"))
    all_reviews = []
    for raw_path in args.reviews:
        p = Path(raw_path)
        if p.suffix.lower() == ".csv":
            all_reviews.extend(load_reviews_csv(p))
        elif p.suffix.lower() == ".json":
            all_reviews.extend(load_reviews_json(p))
        else:
            raise ValueError(f"Unsupported review file extension: {p}")

    summary = summarize_human_reviews(all_reviews, dataset_items=dataset)
    text = json.dumps(summary, ensure_ascii=False, indent=2)
    print(text)
    if args.out_summary:
        Path(args.out_summary).write_text(text + "\n", encoding="utf-8")
    if args.promote_out:
        promoted = promote_verified_references(dataset, all_reviews)
        Path(args.promote_out).write_text(
            json.dumps(promoted, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
