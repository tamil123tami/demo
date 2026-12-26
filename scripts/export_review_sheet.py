"""Export blank side-by-side CSV & JSON human review forms from evaluation predictions."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation.human_review import export_review_csv, export_review_json  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Export Phase 8 Tamil human review forms (CSV + JSON)")
    parser.add_argument("--dataset", default=str(ROOT / "datasets" / "notifications_eval_200.json"))
    parser.add_argument("--predictions", default=str(ROOT / "outputs" / "phase8" / "indictrans2_1b_200.json"))
    parser.add_argument("--out-csv", default=str(ROOT / "outputs" / "reviews" / "sample_human_review_form.csv"))
    parser.add_argument("--out-json", default=str(ROOT / "outputs" / "reviews" / "sample_human_review_form.json"))
    parser.add_argument("--limit", type=int, default=None, help="Optional cap on exported rows")
    args = parser.parse_args()

    items = json.loads(Path(args.dataset).read_text(encoding="utf-8"))
    preds = json.loads(Path(args.predictions).read_text(encoding="utf-8"))
    pred_map = {row["id"]: row["hypothesis_ta"] for row in preds["items"]}
    model_name = preds.get("model_name", "ai4bharat/indictrans2-en-indic-1B")

    if args.limit is not None:
        items = items[: args.limit]
    hypotheses = [pred_map[it["id"]] for it in items]

    csv_path = export_review_csv(items, hypotheses, Path(args.out_csv), model_name=model_name)
    json_path = export_review_json(items, hypotheses, Path(args.out_json), model_name=model_name)
    print(f"Exported {len(items)} items to:\n- {csv_path}\n- {json_path}")


if __name__ == "__main__":
    main()
