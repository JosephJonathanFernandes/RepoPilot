"""Adds empty ground-truth entries for corpus repos that are missing them."""

from __future__ import annotations

import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    corpus_file = PROJECT_ROOT / "research" / "corpus.json"
    if not corpus_file.exists():
        print("corpus.json not found")
        return

    corpus = json.loads(corpus_file.read_text(encoding="utf-8"))
    gt_file = PROJECT_ROOT / "research" / "ground_truth.json"
    if gt_file.exists():
        ground_truth = json.loads(gt_file.read_text(encoding="utf-8"))
    else:
        ground_truth = []

    existing_repos = {item["repository"] for item in ground_truth}
    for repo in corpus:
        name = repo["owner_name"]
        if name not in existing_repos:
            ground_truth.append(
                {
                    "repository": name,
                    "entry_point": {"answer": None, "evidence": None},
                    "run_command": None,
                    "framework": None,
                    "architecture": None,
                }
            )

    gt_file.write_text(json.dumps(ground_truth, indent=2), encoding="utf-8")
    print(f"Generated ground truth template for {len(ground_truth)} repos")


if __name__ == "__main__":
    main()
