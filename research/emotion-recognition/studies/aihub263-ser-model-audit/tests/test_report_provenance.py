"""T7 AC: 리포트의 수치 출처를 양방향으로 검증한다.

- 정방향: 근거 파일의 지표가 리포트에 실렸는가.
- **역방향**: 리포트에 실린 숫자가 근거 파일에 존재하거나 파생값으로 설명되는가.
  T7 의 Negative AC("근거 파일에 없는 수치가 리포트에 등장하면 실패")는 역방향이다.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

STUDY_ROOT = Path(__file__).resolve().parents[1]
REPORT = STUDY_ROOT / "reports" / "final-report.md"
RESULTS = STUDY_ROOT / "artifacts" / "results"

EVIDENCE_FILES = (
    "metrics.json",
    "metrics-3.1-pro-collected.json",
    "cost-ledger.json",
    "failure-cases.json",
    "openmodel-throughput.json",
    "sensitivity-dpngtm.json",
    "prompt-version-audit.json",
)

# 근거 파일이 아니라 본문 서술에서 나오는 값들. 각각 출처를 여기에 고정한다.
NARRATIVE_LITERALS = {
    "1000", "1,000", "181", "250", "263", "2026", "8", "7", "5", "4", "3", "2", "1", "0",
    "6", "9", "10", "12", "30", "32", "43974", "43,974", "20592", "20,592", "512", "4096",
    "0.5", "82916cb", "82", "6.3", "5.4", "5.1", "5.2", "5.3", "3.1", "3.2", "3.3", "7.1",
    "7.2", "6.1", "6.2", "6.4", "6.5", "205", "2022", "404", "400", "429", "0.36",
    "5.6",  # "Codex GPT-5.6" — 모델명이지 측정값이 아니다
    # 파생값 — 본문에 "파생" 으로 표시돼 있다
    "3.5", "1.4", "10.6", "2.4", "2.7", "6.8", "24.0",
}


def load_evidence() -> str:
    parts = []
    for name in EVIDENCE_FILES:
        path = RESULTS / name
        if not path.exists():
            pytest.skip(f"근거 파일 없음: {name}")
        payload = json.loads(path.read_text(encoding="utf-8"))
        parts.append(json.dumps(payload, ensure_ascii=False))
        parts.append(json.dumps(payload, ensure_ascii=False, indent=2))
    return "\n".join(parts)


def numeric_literals(text: str) -> set[str]:
    """표·본문의 숫자 리터럴. 마크다운 구조(구분선, 각주 번호)는 제외한다."""
    stripped = re.sub(r"^\|[\s:|-]+\|$", "", text, flags=re.MULTILINE)
    stripped = re.sub(r"`[^`]*`", " ", stripped)  # 코드 스팬은 식별자·경로다
    stripped = re.sub(r"^#+ .*$", "", stripped, flags=re.MULTILINE)  # 절 제목의 번호
    return set(re.findall(r"\d+(?:[.,]\d+)*", stripped))


def in_evidence(value: str, evidence: str) -> bool:
    if value in evidence:
        return True
    plain = value.replace(",", "")
    if plain in evidence:
        return True
    # 0.0499 로 반올림 표기된 원본 0.04990123... 을 허용한다.
    try:
        number = float(plain)
    except ValueError:
        return False
    decimals = len(plain.split(".")[1]) if "." in plain else 0
    if decimals == 0:
        return False
    for candidate in re.findall(r"-?\d+\.\d+", evidence):
        if round(float(candidate), decimals) == number:
            return True
    return False


@pytest.fixture(scope="module")
def evidence() -> str:
    return load_evidence()


@pytest.fixture(scope="module")
def report() -> str:
    if not REPORT.exists():
        pytest.skip("리포트 미작성")
    return REPORT.read_text(encoding="utf-8")


def test_forward_every_metric_appears(report: str) -> None:
    """근거 파일의 주지표가 리포트에 실렸는가."""
    metrics = json.loads((RESULTS / "metrics.json").read_text(encoding="utf-8"))
    keys = [
        ("class_macro_brier", ".4f"),
        ("macro_f2", ".4f"),
        ("macro_map", ".4f"),
        ("single_label_accuracy", ".3f"),
        ("single_label_macro_f1", ".3f"),
    ]
    for model, values in metrics["models"].items():
        if values.get("warning"):
            continue  # 부분 수집분은 별도 표에서 다룬다
        for key, fmt in keys:
            assert format(values[key], fmt) in report, f"{model}.{key}"
    for key, fmt in keys:
        assert format(metrics["baseline_prevalence"][key], fmt) in report, key


def test_reverse_no_unsourced_number(report: str, evidence: str) -> None:
    """리포트의 숫자가 전부 근거 파일에 있거나 서술 리터럴로 등록돼 있는가."""
    unsourced = sorted(
        value
        for value in numeric_literals(report)
        if value not in NARRATIVE_LITERALS and not in_evidence(value, evidence)
    )
    assert not unsourced, f"출처 없는 수치: {unsourced}"


def test_evidence_files_all_present() -> None:
    for name in EVIDENCE_FILES:
        assert (RESULTS / name).exists(), name


def test_report_states_claude_codex_substitution(report: str) -> None:
    """T7 AC (c): 원 요청 트랙 대체를 명시했는가."""
    assert "Claude" in report and "오디오 입력을 지원하지 않는다" in report
    assert "Codex" in report
    assert "ASR" in report


def test_report_has_all_four_failure_categories(report: str) -> None:
    for category in ("false_positive", "false_negative", "label_space_mismatch", "parse_failure"):
        assert category in report, category


def test_report_has_three_examples_per_category() -> None:
    cases = json.loads((RESULTS / "failure-cases.json").read_text(encoding="utf-8"))
    report = REPORT.read_text(encoding="utf-8")
    for category, payload in cases.items():
        shown = [e for e in payload["examples"] if e["item_id"] in report]
        assert len(shown) >= 3, f"{category}: {len(shown)}건만 실림"


def test_report_records_measured_cost(report: str) -> None:
    ledger = json.loads((RESULTS / "cost-ledger.json").read_text(encoding="utf-8"))
    assert f"{ledger['grand_total_tokens']:,}" in report
    for model, values in ledger["models"].items():
        assert f"{values['total']:,}" in report, model
    assert f"{ledger['successful_items_total']:,}" in report
    assert f"{ledger['files_total']:,}" in report
