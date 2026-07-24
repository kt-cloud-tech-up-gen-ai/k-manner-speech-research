"""후보 디렉터리의 prediction artifact를 한 번에 비교한다."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from poc.emotion_bench.score import score_artifact


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pred-dir", type=Path, required=True)
    parser.add_argument("--gold", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--n-boot", type=int, default=200)
    args = parser.parse_args()

    results = []
    for path in sorted(args.pred_dir.glob("*.json")):
        if path.name.endswith(".score.json") or path == args.out:
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        if "batches" not in payload:
            continue
        score = score_artifact(path, args.gold, n_boot=args.n_boot)
        score["prediction_path"] = str(path)
        results.append(score)
    results.sort(
        key=lambda row: (
            -row["metrics"]["macro_f1"],
            -row["metrics"]["accuracy"],
            row["latency_per_request"]["mean_sec"],
        )
    )
    payload = {"ranking_rule": "macro_f1 desc, accuracy desc, mean latency asc", "results": results}
    args.out.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    for rank, row in enumerate(results, 1):
        candidate = row["candidate"]
        print(
            "\t".join(
                (
                    str(rank),
                    candidate["provider"],
                    candidate["model"],
                    candidate["effort"],
                    f'{row["metrics"]["accuracy"]:.4f}',
                    f'{row["metrics"]["macro_f1"]:.4f}',
                    f'{row["latency_per_request"]["mean_sec"]:.3f}',
                    f'{row["usage"]["reported_cost_usd"]:.4f}',
                )
            )
        )


if __name__ == "__main__":
    main()
