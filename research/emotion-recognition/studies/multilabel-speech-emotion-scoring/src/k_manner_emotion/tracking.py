"""커밋 가능한 run summary와 20만원 비용 원장."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable

BUDGET_KRW = 200_000


@dataclass(frozen=True, slots=True)
class CostEntry:
    category: str
    amount_krw: int
    description: str
    metered_at: str


def budget_status(entries: Iterable[CostEntry]) -> dict[str, int | float | str]:
    values = list(entries)
    spent = sum(entry.amount_krw for entry in values)
    if any(entry.amount_krw < 0 for entry in values):
        raise ValueError("비용은 음수일 수 없습니다")
    ratio = spent / BUDGET_KRW
    state = "hard-stop" if ratio >= 1 else "locked-evaluation-only" if ratio >= 0.9 else "final-runs-only" if ratio >= 0.8 else "open"
    return {
        "budget_krw": BUDGET_KRW,
        "spent_krw": spent,
        "remaining_krw": max(0, BUDGET_KRW - spent),
        "usage_ratio": ratio,
        "state": state,
    }


def atomic_write_json(path: str | Path, payload: dict[str, Any]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, target)

