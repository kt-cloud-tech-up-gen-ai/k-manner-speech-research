"""평가 입력과 gold를 분리된 JSON으로 준비한다."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from poc.emotion_bench.dataset import (
    label_prototypes,
    load_hikia,
    manifest_payload,
    stratified_panel,
)


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    tmp.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--hikia-root", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    items = load_hikia(args.hikia_root)
    panels = {
        "contract16": stratified_panel(items, 16, args.seed),
        "development64": stratified_panel(items, 64, args.seed),
        "full": items,
    }
    for name, panel in panels.items():
        public = manifest_payload(panel, include_gold=False)
        private = manifest_payload(panel, include_gold=True)
        _write_json(args.out_dir / f"{name}.input.json", public)
        _write_json(args.out_dir / f"{name}.gold.json", private)
        print(
            json.dumps(
                {
                    "panel": name,
                    "n": public["counts"]["n"],
                    "sha256": public["item_set_sha256"],
                },
                ensure_ascii=False,
            )
        )

    dev_ids = {item.opaque_id for item in panels["development64"]}
    dev_train = [item for item in items if item.opaque_id not in dev_ids]
    dev_optimized_public = manifest_payload(
        panels["development64"], include_gold=False
    )
    dev_optimized_public["prompt_context"] = {
        "kind": "label_prototypes",
        "fit_scope": "all non-development items; labels used only for calibration",
        "n_train": len(dev_train),
        "speaker_relative_medians": label_prototypes(dev_train),
    }
    dev_optimized_private = manifest_payload(
        panels["development64"], include_gold=True
    )
    dev_optimized_private["prompt_context"] = dev_optimized_public["prompt_context"]
    _write_json(args.out_dir / "development64-optimized.input.json", dev_optimized_public)
    _write_json(args.out_dir / "development64-optimized.gold.json", dev_optimized_private)

    contract_ids = {item.opaque_id for item in panels["contract16"]}
    contract_train = [item for item in items if item.opaque_id not in contract_ids]
    contract_optimized_public = manifest_payload(
        panels["contract16"], include_gold=False
    )
    contract_optimized_public["prompt_context"] = {
        "kind": "label_prototypes",
        "fit_scope": "all non-contract items; latency calibration panel excluded",
        "n_train": len(contract_train),
        "speaker_relative_medians": label_prototypes(contract_train),
    }
    _write_json(
        args.out_dir / "contract16-optimized.input.json",
        contract_optimized_public,
    )

    folds_dir = args.out_dir / "loso_folds"
    baseline_folds_dir = args.out_dir / "loso_folds_baseline"
    for speaker in sorted({item.speaker for item in items}):
        train = [item for item in items if item.speaker != speaker]
        test = [item for item in items if item.speaker == speaker]
        public = manifest_payload(test, include_gold=False)
        public["prompt_context"] = {
            "kind": "label_prototypes",
            "fit_scope": "seven training speakers; held-out speaker excluded",
            "held_out_speaker": speaker,
            "n_train": len(train),
            "speaker_relative_medians": label_prototypes(train),
        }
        private = manifest_payload(test, include_gold=True)
        private["prompt_context"] = public["prompt_context"]
        _write_json(folds_dir / f"{speaker}.input.json", public)
        _write_json(folds_dir / f"{speaker}.gold.json", private)
        baseline_public = manifest_payload(test, include_gold=False)
        baseline_private = manifest_payload(test, include_gold=True)
        _write_json(
            baseline_folds_dir / f"{speaker}.input.json", baseline_public
        )
        _write_json(
            baseline_folds_dir / f"{speaker}.gold.json", baseline_private
        )


if __name__ == "__main__":
    main()
