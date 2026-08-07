"""층화 audit manifest(기본 1,000개) 를 gold 에서 결정적으로 추출한다.

알고리즘 명세는 `protocol/sampling-plan.md`. gold/folds 는 읽기 전용이다.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from k_manner_ser_audit.contract import (
    LABELS,
    POSITIVE_VOTE_THRESHOLD,
    ContractError,
    gold_prevalence,
    load_fold_membership,
    load_gold,
    single_label,
    tie_break_order,
)

MANIFEST_FIELDS = (
    "item_id",
    "wav_path",
    "audio_sha256",
    "duration_sec",
    "release",
    "quality_decision",
    "vote_counts",
    "hard_gold",
    "hard_positive",
    "hard_mask",
    "human_mean",
    "valid_raters",
    "single_label",
    "single_label_tied",
    "fold_membership",
)


def sort_key(seed: int, item_id: str) -> str:
    return hashlib.sha256(f"{seed}:{item_id}".encode()).hexdigest()


def allocate(sizes: dict[Any, int], total: int) -> dict[Any, int]:
    """층 크기에 비례한 정수 배분(최대 잔여법). 층 용량을 넘으면 잘라내고 재분배한다."""
    keys = sorted(sizes)
    capped: dict[Any, int] = {}
    remaining_keys = list(keys)
    remaining_total = total
    while True:
        pool = sum(sizes[k] for k in remaining_keys)
        if pool < remaining_total:
            raise ContractError(f"모집단({pool})이 요청 표본({remaining_total})보다 작다")
        exact = {k: remaining_total * sizes[k] / pool for k in remaining_keys}
        alloc = {k: int(exact[k]) for k in remaining_keys}
        leftover = remaining_total - sum(alloc.values())
        order = sorted(remaining_keys, key=lambda k: (-(exact[k] - alloc[k]), k))
        for k in order[:leftover]:
            alloc[k] += 1
        overflow = [k for k in remaining_keys if alloc[k] > sizes[k]]
        if not overflow:
            capped.update(alloc)
            return capped
        for k in overflow:
            capped[k] = sizes[k]
            remaining_total -= sizes[k]
            remaining_keys.remove(k)


def build_rows(
    gold: list[dict[str, Any]],
    membership: dict[str, list[str]],
    seed: int,
) -> list[dict[str, Any]]:
    priority = tie_break_order(gold)
    rows: list[dict[str, Any]] = []
    for item in gold:
        if item.get("quality_decision") == "exclude":
            continue
        item_id = item["item_id"]
        if item_id not in membership:
            raise ContractError(f"folds 에 없는 gold 항목: {item_id}")
        label, tied = single_label(item["vote_counts"], priority)
        rows.append(
            {
                "item_id": item_id,
                "wav_path": item["wav_path"],
                "audio_sha256": item["audio_sha256"],
                "duration_sec": item["duration_sec"],
                "release": item["release"],
                "quality_decision": item["quality_decision"],
                "vote_counts": {k: item["vote_counts"][k] for k in LABELS},
                "hard_gold": {k: item["hard_gold"][k] for k in LABELS},
                "hard_positive": {k: item["hard_positive"][k] for k in LABELS},
                "hard_mask": {k: item["hard_mask"][k] for k in LABELS},
                "human_mean": {k: item["human_mean"][k] for k in LABELS},
                "valid_raters": item["valid_raters"],
                "single_label": label,
                "single_label_tied": tied,
                "fold_membership": membership[item_id],
                "_sort_key": sort_key(seed, item_id),
            }
        )
    return rows


def positive_labels(row: dict[str, Any]) -> set[str]:
    return {
        label
        for label in LABELS
        if row["vote_counts"][label] >= POSITIVE_VOTE_THRESHOLD
    }


def sample(
    rows: list[dict[str, Any]],
    size: int,
    min_positive: int,
    prevalence: dict[str, int],
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    strata: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        strata[(row["release"], row["single_label"])].append(row)
    for bucket in strata.values():
        bucket.sort(key=lambda r: r["_sort_key"])

    quota = allocate({k: len(v) for k, v in strata.items()}, size)
    selected: dict[str, dict[str, Any]] = {}
    stratum_of: dict[str, tuple[str, str]] = {}
    for key, bucket in strata.items():
        for row in bucket[: quota[key]]:
            selected[row["item_id"]] = row
            stratum_of[row["item_id"]] = key

    positive_count = Counter()
    for row in selected.values():
        positive_count.update(positive_labels(row))

    unselected_by_label: dict[str, list[dict[str, Any]]] = {
        label: sorted(
            (
                r
                for r in rows
                if r["item_id"] not in selected and label in positive_labels(r)
            ),
            key=lambda r: r["_sort_key"],
        )
        for label in LABELS
    }

    for label in sorted(LABELS, key=lambda e: (prevalence[e], e)):
        while positive_count[label] < min_positive:
            pool = unselected_by_label[label]
            candidate = None
            while pool:
                nominee = pool.pop(0)
                if nominee["item_id"] not in selected:
                    candidate = nominee
                    break
            if candidate is None:
                raise ContractError(f"{label} 양성 보충 후보가 고갈됐다")

            in_stratum = Counter(stratum_of.values())
            gained = positive_labels(candidate)

            def survives(victim_row: dict[str, Any]) -> bool:
                lost = positive_labels(victim_row)
                if label in lost:
                    return False
                for emotion in lost:
                    after = positive_count[emotion] - 1 + (1 if emotion in gained else 0)
                    if after < min_positive:
                        return False
                return True

            evictable = [r for r in selected.values() if survives(r)]
            if not evictable:
                raise ContractError(f"{label} 보충을 위한 방출 대상이 없다")
            victim = max(
                evictable,
                key=lambda r: (
                    in_stratum[stratum_of[r["item_id"]]]
                    - quota[stratum_of[r["item_id"]]],
                    r["_sort_key"],
                ),
            )
            positive_count.subtract(positive_labels(victim))
            del stratum_of[victim["item_id"]]
            del selected[victim["item_id"]]

            selected[candidate["item_id"]] = candidate
            stratum_of[candidate["item_id"]] = (
                candidate["release"],
                candidate["single_label"],
            )
            positive_count.update(positive_labels(candidate))

    if len(selected) != size:
        raise ContractError(f"표본 수 불일치: {len(selected)} != {size}")
    ordered = sorted(selected.values(), key=lambda r: r["item_id"])
    return ordered, dict(positive_count)


def serialize(rows: list[dict[str, Any]]) -> str:
    lines = []
    for row in rows:
        payload = {field: row[field] for field in MANIFEST_FIELDS}
        lines.append(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return "\n".join(lines) + "\n"


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build(
    gold_path: Path,
    folds_path: Path,
    size: int,
    seed: int,
    min_positive: int,
) -> tuple[str, dict[str, Any]]:
    gold = load_gold(gold_path)
    membership = load_fold_membership(folds_path)
    prevalence = gold_prevalence(gold)
    rows = build_rows(gold, membership, seed)
    picked, positives = sample(rows, size, min_positive, prevalence)
    text = serialize(picked)
    summary = {
        "seed": seed,
        "size": len(picked),
        "min_positive_per_label": min_positive,
        "manifest_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "source_gold_sha256": file_sha256(gold_path),
        "source_folds_sha256": file_sha256(folds_path),
        "gold_items": len(gold),
        "positive_counts": {label: positives.get(label, 0) for label in LABELS},
        "gold_prevalence": prevalence,
        "release_counts": dict(Counter(r["release"] for r in picked)),
        "quality_counts": dict(Counter(r["quality_decision"] for r in picked)),
        "single_label_counts": dict(Counter(r["single_label"] for r in picked)),
        "single_label_tied": sum(1 for r in picked if r["single_label_tied"]),
        "fold_membership_counts": [
            dict(Counter(r["fold_membership"][i] for r in picked)) for i in range(3)
        ],
    }
    return text, summary


def main() -> None:
    here = Path(__file__).resolve().parents[2]
    default_manifests = (
        here.parent / "multilabel-speech-emotion-scoring" / "artifacts" / "manifests"
    )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", type=Path, default=default_manifests / "aihub263-gold.jsonl")
    parser.add_argument("--folds", type=Path, default=default_manifests / "aihub263-folds.json")
    parser.add_argument("--out", type=Path, default=here / "artifacts" / "manifests" / "audit-1k.jsonl")
    parser.add_argument("--size", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--min-positive", type=int, default=20)
    args = parser.parse_args()

    text, summary = build(args.gold, args.folds, args.size, args.seed, args.min_positive)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")
    digest_path = args.out.with_suffix(".digest.json")
    digest_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
