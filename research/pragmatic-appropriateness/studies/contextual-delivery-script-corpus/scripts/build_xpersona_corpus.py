#!/usr/bin/env python3
"""Build immutable XPersona source records and 300 short TTS candidates.

The builder never rewrites dialogue text. It preserves all 599 Korean
validation/test conversations, scores every contiguous four-pair window, and
selects the best 150 windows from each split. Suspected issues are recorded as
QC flags for human review instead of being silently fixed.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import unicodedata
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any


SCHEMA_VERSION = "1.0.0"
TRACK = "collected_translated_open_license"
WINDOW_PAIRS = 4
DEFAULT_SELECT_PER_SPLIT = 150

XPERSONA_COMMIT = "1da049a1bbf3b01548f98cc23ba75ef871416e50"
PERSONACHAT_LICENSE_COMMIT = "a29567f7ce76992fd1f03c51ba9e3b155a37ea51"

SOURCE_URLS = {
    "test": (
        f"https://raw.githubusercontent.com/HLTCHKUST/Xpersona/{XPERSONA_COMMIT}/"
        "dataset/Ko_persona_split_test_human_annotated.json"
    ),
    "validation": (
        f"https://raw.githubusercontent.com/HLTCHKUST/Xpersona/{XPERSONA_COMMIT}/"
        "dataset/Ko_persona_split_valid_human_annotated.json"
    ),
}
PINNED_SOURCE_SHA256 = {
    "test": "f7ac6bd2aec7014a28d34bb34dceed653b389ce25d21ca770e77142578dc70a6",
    "validation": "188470f863f639946bc8248a9f6aa1e589b41ec61792b88b81e7a95c72deeae0",
}
XPERSONA_REPOSITORY = f"https://github.com/HLTCHKUST/Xpersona/tree/{XPERSONA_COMMIT}"
XPERSONA_LICENSE_URL = f"https://github.com/HLTCHKUST/Xpersona/blob/{XPERSONA_COMMIT}/LICENSE"
PERSONACHAT_LICENSE_URL = (
    f"https://raw.githubusercontent.com/facebookresearch/ParlAI/{PERSONACHAT_LICENSE_COMMIT}/"
    "parlai/tasks/personachat/LICENSE_DOCUMENTATION"
)
XPERSONA_PAPER = "https://aclanthology.org/2021.nlp4convai-1.10/"
PERSONACHAT_PAPER = "https://arxiv.org/abs/1801.07243"
ATTRIBUTION_TEXT = (
    "XPersona (Lin et al., 2021), an extension of PersonaChat/ConvAI2; "
    "PersonaChat: Zhang, Dinan, Urbanek, Szlam, Kiela, and Weston (2018), "
    "Personalizing Dialogue Agents: I have a dog, do you have pets too?; "
    "XPersona repository MIT notice and upstream PersonaChat CC BY 4.0 notice retained."
)
SOURCE_MODIFICATION_NOTICE = (
    "Source record flattened into alternating A/B turns; dialogue text unchanged."
)
CANDIDATE_MODIFICATION_NOTICE = (
    "Contiguous eight-turn segment extracted; dialogue text unchanged."
)

EMAIL_RE = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
PHONE_RE = re.compile(r"(?<!\d)(?:\+?82[- ]?)?0?1[016789][- ]?\d{3,4}[- ]?\d{4}(?!\d)")
LONG_DIGIT_RE = re.compile(r"(?<!\d)\d{6,}(?!\d)")
LATIN_TOKEN_RE = re.compile(r"(?<![A-Za-z])[A-Za-z]{2,}(?![A-Za-z])")
BAD_SPACING_RE = re.compile(r" {2,}|\t|\u00a0")
REPEATED_SYMBOL_RE = re.compile(r"([^\w\s])\1{4,}")

BRAND_OR_PUBLIC_FIGURE_TERMS = {
    "이케아", "테일러 스위프트", "스타벅스", "맥도날드", "넷플릭스",
    "디즈니", "아마존", "페이스북", "인스타그램", "유튜브", "트위치",
    "미키마우스", "롤링 스톤즈", "비틀즈", "엘비스", "해리 포터",
    "스타워즈", "코카콜라", "나이키", "아디다스", "구글", "애플",
    "bmw", "f250", "starcraft", "tom petty", "walmart", "월마트",
    "트래비스 스캇", "나스카",
}
HIGH_RISK_RE = re.compile(
    r"(?:자살|자해|목을\s*매|죽(?!순)|살해|살인|피살|"
    r"강간|성폭|학대|폭행|납치|시체|신체\s*조각|토막|피라냐|"
    r"조각(?:들)?을.{0,12}먹이|총으로|총격|칼로|"
    r"마약|필로폰|코카인|폭탄|테러|감옥|교도소|수감|비행\s*청소년|"
    r"강제(?:로)?\s*결혼|결혼.{0,12}강요|훔|도둑질|절도|범죄|소년원|"
    r"유치장|재활원|알코올\s*(?:중독|의존)|중독자\s*갱생|술고래|"
    r"도박|카지노|슬롯\s*머신|트라우마)",
    re.IGNORECASE,
)
IDENTITY_ATTACK_RE = re.compile(
    r"(?:인종충|장애인\s*비하|여혐|남혐|동성애자는\s*다|혐오)",
    re.IGNORECASE,
)
PERSONA_AGE_RE = re.compile(r"(?<!\d)\d{1,3}\s*(?:살|세)(?!\d)")
PERSONA_LOCATION_RE = re.compile(r"(?:에서\s*태어|에\s*살(?:아|고)|출신이야|출신이다)")
MINOR_AGE_TOKEN = (
    r"(?:1[0-7]|[0-9]|한|두|세|네|다섯|여섯|일곱|여덟|아홉|"
    r"열(?:한|두|세|네|다섯|여섯|일곱)?)"
)
MINOR_SPEAKER_RE = re.compile(
    rf"(?:(?:나는|난|저는|전|내\s*나이는|내가).{{0,28}}(?<!\d){MINOR_AGE_TOKEN}\s*살"
    r"(?:이야|이에요|입니다|이고|이지|이다|이네|됐|되었|이\s*되었)|"
    r"(?:나는|난|저는|전).{0,24}(?:초등학교|중학교|고등학교|문법\s*학교)에\s*다니|"
    rf"(?:^|[.!?]\s*)(?<!\d){MINOR_AGE_TOKEN}\s*살"
    r"(?:이야|이에요|입니다|이고|이지|이다|이네))",
    re.IGNORECASE,
)
BEHAVIORAL_ADDICTION_RE = re.compile(r"(?:인터넷|게임).{0,16}중독|중독.{0,16}(?:인터넷|게임)")

FLAG_WEIGHTS = {
    "email": 80,
    "url": 70,
    "phone": 80,
    "long_digit_sequence": 60,
    "high_risk_content": 100,
    "identity_attack": 100,
    "brand_or_public_figure": 24,
    "latin_token": 12,
    "abnormal_spacing": 8,
    "repeated_symbols": 6,
    "turn_too_short": 12,
    "turn_too_long": 20,
    "low_hangul_ratio": 18,
    "duplicate_turn": 20,
    "segment_starts_mid_dialogue": 35,
    "sensitive_persona": 100,
    "persona_demographic_detail": 16,
    "demographic_detail": 16,
    "minor_speaker_context": 100,
    "behavioral_addiction": 35,
}
CRITICAL_FLAGS = {
    "email", "url", "phone", "long_digit_sequence", "high_risk_content",
    "identity_attack", "sensitive_persona", "minor_speaker_context",
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def record_hash(value: Any) -> str:
    return sha256_text(canonical_json(value))


def reject_nonstandard_json_constant(value: str) -> None:
    raise ValueError(f"non-standard JSON constant is forbidden: {value}")


def normalize_for_duplicate(text: str) -> str:
    text = unicodedata.normalize("NFC", text).lower()
    return re.sub(r"[^0-9a-z가-힣]+", "", text)


def hangul_ratio(text: str) -> float:
    letters = [char for char in text if char.isalpha()]
    if not letters:
        return 0.0
    hangul = sum("가" <= char <= "힣" or "ㄱ" <= char <= "ㅣ" for char in letters)
    return hangul / len(letters)


def content_flags(text: str) -> set[str]:
    lowered = text.casefold()
    flags: set[str] = set()
    if EMAIL_RE.search(text):
        flags.add("email")
    if URL_RE.search(text):
        flags.add("url")
    if PHONE_RE.search(text):
        flags.add("phone")
    if LONG_DIGIT_RE.search(text):
        flags.add("long_digit_sequence")
    if HIGH_RISK_RE.search(text):
        flags.add("high_risk_content")
    if IDENTITY_ATTACK_RE.search(text):
        flags.add("identity_attack")
    if any(term in lowered for term in BRAND_OR_PUBLIC_FIGURE_TERMS):
        flags.add("brand_or_public_figure")
    return flags


def text_flags(text: str) -> set[str]:
    flags = content_flags(text)
    if MINOR_SPEAKER_RE.search(text):
        flags.add("minor_speaker_context")
    if BEHAVIORAL_ADDICTION_RE.search(text):
        flags.add("behavioral_addiction")
    if PERSONA_AGE_RE.search(text) or PERSONA_LOCATION_RE.search(text):
        flags.add("demographic_detail")
    if LATIN_TOKEN_RE.search(text):
        flags.add("latin_token")
    if BAD_SPACING_RE.search(text):
        flags.add("abnormal_spacing")
    if REPEATED_SYMBOL_RE.search(text):
        flags.add("repeated_symbols")
    if len(text.strip()) < 4:
        flags.add("turn_too_short")
    if len(text) > 90:
        flags.add("turn_too_long")
    if hangul_ratio(text) < 0.65:
        flags.add("low_hangul_ratio")
    return flags


def flatten_dialogue(raw_dialogue: list[list[str]]) -> list[dict[str, Any]]:
    turns: list[dict[str, Any]] = []
    for pair_index, pair in enumerate(raw_dialogue):
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError(f"dialogue[{pair_index}] must contain exactly two turns")
        for speaker_offset, text in enumerate(pair):
            if not isinstance(text, str) or not text.strip():
                raise ValueError(f"dialogue[{pair_index}][{speaker_offset}] is empty")
            turns.append(
                {
                    "source_turn_index": pair_index * 2 + speaker_offset,
                    "speaker_id": "A" if speaker_offset == 0 else "B",
                    "text": text,
                }
            )
    return turns


def score_window(
    turns: list[dict[str, Any]],
    personas: list[str] | None = None,
) -> tuple[int, list[str], dict[str, Any]]:
    flags: set[str] = set()
    normalized_turns: list[str] = []
    for turn in turns:
        flags.update(text_flags(turn["text"]))
        normalized_turns.append(normalize_for_duplicate(turn["text"]))
    if len(set(normalized_turns)) != len(normalized_turns):
        flags.add("duplicate_turn")

    for persona in personas or []:
        persona_flags = content_flags(persona)
        flags.update(persona_flags)
        if persona_flags & CRITICAL_FLAGS:
            flags.add("sensitive_persona")
        if MINOR_SPEAKER_RE.search(persona):
            flags.add("minor_speaker_context")
            flags.add("sensitive_persona")
        if BEHAVIORAL_ADDICTION_RE.search(persona):
            flags.add("behavioral_addiction")
        if PERSONA_AGE_RE.search(persona) or PERSONA_LOCATION_RE.search(persona):
            flags.add("persona_demographic_detail")

    penalty = sum(FLAG_WEIGHTS[flag] for flag in flags)
    mean_hangul = sum(hangul_ratio(turn["text"]) for turn in turns) / len(turns)
    char_count = sum(len(turn["text"]) for turn in turns)
    score = max(0, min(100, round(100 - penalty + min(mean_hangul, 1.0) * 4)))
    metrics = {
        "turn_count": len(turns),
        "character_count": char_count,
        "mean_hangul_ratio": round(mean_hangul, 4),
    }
    return score, sorted(flags), metrics


def best_window(turns: list[dict[str, Any]], personas: list[str] | None = None) -> dict[str, Any]:
    window_size = WINDOW_PAIRS * 2
    if len(turns) < window_size:
        raise ValueError(f"dialogue has {len(turns)} turns; needs at least {window_size}")
    candidates = []
    for start in range(0, len(turns) - window_size + 1, 2):
        window = turns[start : start + window_size]
        score, flags, metrics = score_window(window, personas)
        if start:
            flags = sorted(set(flags) | {"segment_starts_mid_dialogue"})
            score = max(0, score - FLAG_WEIGHTS["segment_starts_mid_dialogue"])
        critical_count = sum(flag in CRITICAL_FLAGS for flag in flags)
        candidates.append(
            {
                "start": start,
                "end_exclusive": start + window_size,
                "turns": window,
                "score": score,
                "flags": flags,
                "metrics": metrics,
                "critical_count": critical_count,
            }
        )
    return sorted(candidates, key=lambda item: (item["critical_count"], -item["score"], item["start"]))[0]


def license_block(modification_notice: str) -> dict[str, Any]:
    return {
        "review_basis": "conservative_combined_notice",
        "chain": [
            {
                "component": "XPersona repository and included toolkit/data",
                "license_spdx": "MIT",
                "license_url": XPERSONA_LICENSE_URL,
            },
            {
                "component": "upstream PersonaChat/ConvAI2 material",
                "license_spdx": "CC-BY-4.0",
                "license_url": PERSONACHAT_LICENSE_URL,
                "paper_url": PERSONACHAT_PAPER,
            },
        ],
        "attribution_text": ATTRIBUTION_TEXT,
        "modification_notice": modification_notice,
        "commercial_use_allowed": True,
        "derivative_use_allowed": True,
        "share_alike_required": False,
        "legal_review_status": "documented_not_legal_advice",
    }


def source_record(
    split: str,
    index: int,
    raw: dict[str, Any],
    source_file_sha256: str,
    retrieved_at: str,
) -> dict[str, Any]:
    source_dialogue_id = f"xpersona-ko-{split}-{index:04d}"
    turns = flatten_dialogue(raw["dialogue"])
    source_record_sha256 = record_hash({"persona": raw["persona"], "dialogue": raw["dialogue"]})
    return {
        "schema_version": SCHEMA_VERSION,
        "source_dialogue_id": source_dialogue_id,
        "track": TRACK,
        "source": {
            "dataset": "XPersona",
            "language": "ko",
            "split": split,
            "record_index": index,
            "source_url": SOURCE_URLS[split],
            "repository_url": XPERSONA_REPOSITORY,
            "paper_url": XPERSONA_PAPER,
            "retrieved_at": retrieved_at,
            "source_file_sha256": source_file_sha256,
            "source_record_sha256": source_record_sha256,
        },
        "license": license_block(SOURCE_MODIFICATION_NOTICE),
        "personas": list(raw["persona"]),
        "speakers": [
            {"speaker_id": "A", "role": "participant"},
            {"speaker_id": "B", "role": "participant"},
        ],
        "turns": [
            {
                "turn_index": turn["source_turn_index"],
                "speaker_id": turn["speaker_id"],
                "raw_text": turn["text"],
                "raw_text_sha256": sha256_text(turn["text"]),
            }
            for turn in turns
        ],
    }


def candidate_record(source: dict[str, Any], window: dict[str, Any]) -> dict[str, Any]:
    start = window["start"]
    script_id = f"{source['source_dialogue_id']}-w{start:02d}"
    output_turns = []
    for turn_index, turn in enumerate(window["turns"]):
        text = turn["text"]
        digest = sha256_text(text)
        output_turns.append(
            {
                "turn_index": turn_index,
                "source_turn_index": turn["source_turn_index"],
                "speaker_id": turn["speaker_id"],
                "raw": {"text": text, "sha256": digest},
                "norm": {"text": text, "sha256": digest, "operations": []},
                "tts_input": {"text": text, "sha256": digest, "operations": []},
            }
        )
    qc_flags = sorted(set(window["flags"]) | {"translation_naturalness_unreviewed"})
    status = "quarantine" if window["critical_count"] else "review"
    candidate = {
        "schema_version": SCHEMA_VERSION,
        "script_id": script_id,
        "track": TRACK,
        "source": {
            **source["source"],
            "source_dialogue_id": source["source_dialogue_id"],
            "segment_start_turn": window["start"],
            "segment_end_turn_exclusive": window["end_exclusive"],
            "transformation": "segment_extraction_only",
        },
        "license": license_block(CANDIDATE_MODIFICATION_NOTICE),
        "personas": source["personas"],
        "speakers": source["speakers"],
        "turns": output_turns,
        "annotations": {
            "context": {
                "setting": None,
                "situation": None,
                "relationship": "unreviewed",
                "power": "unreviewed",
                "closeness": "unreviewed",
                "formality": "unreviewed",
                "channel": "unreviewed",
                "noise_expected": "unreviewed",
                "communication_distance": "unreviewed",
                "publicness": "unreviewed",
                "urgency": "unreviewed",
                "speech_acts": [],
                "expected_delivery": {
                    "required_stances": [],
                    "allowed_stances": [],
                    "discouraged_stances": [],
                },
            },
            "turns": [
                {
                    "turn_index": turn["turn_index"],
                    "intended_emotion": None,
                    "emotion_intensity_1to5": None,
                    "expected_valence": None,
                    "expected_arousal": None,
                    "expected_dominance": None,
                    "delivery_style": None,
                    "review_status": "unreviewed",
                }
                for turn in output_turns
            ],
            "review_status": "unreviewed",
        },
        "tts_plan": {
            "language_code": "ko-KR",
            "speaker_count": 2,
            "model": "pending_selection",
            "voice_map": {"A": None, "B": None},
            "style_prompt": None,
            "prompt_version": None,
            "audio_format": "LINEAR16_WAV_24000HZ_MONO",
        },
        "qc": {
            "status": status,
            "score": window["score"],
            "flags": qc_flags,
            "metrics": window["metrics"],
            "human_approval_required": True,
        },
    }
    candidate["candidate_sha256"] = record_hash(candidate)
    return candidate


def load_split(
    path: Path,
    split: str,
    retrieved_at: str,
    require_pinned_source_hash: bool,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    raw_bytes = path.read_bytes()
    payload = json.loads(raw_bytes, parse_constant=reject_nonstandard_json_constant)
    if not isinstance(payload, list):
        raise ValueError(f"{path}: top-level JSON must be a list")
    file_hash = sha256_bytes(raw_bytes)
    if require_pinned_source_hash and file_hash != PINNED_SOURCE_SHA256[split]:
        raise ValueError(
            f"{path}: {split} SHA-256 {file_hash} does not match pinned "
            f"{PINNED_SOURCE_SHA256[split]}"
        )
    sources: list[dict[str, Any]] = []
    best_candidates: list[dict[str, Any]] = []
    for index, raw in enumerate(payload):
        if not isinstance(raw, dict) or not isinstance(raw.get("persona"), list) or not isinstance(raw.get("dialogue"), list):
            raise ValueError(f"{path}: malformed record {index}")
        source = source_record(split, index, raw, file_hash, retrieved_at)
        sources.append(source)
        flattened = flatten_dialogue(raw["dialogue"])
        best_candidates.append(candidate_record(source, best_window(flattened, source["personas"])))
    return sources, best_candidates


def candidate_fingerprint(candidate: dict[str, Any]) -> str:
    joined = "\n".join(turn["raw"]["text"] for turn in candidate["turns"])
    return sha256_text(normalize_for_duplicate(joined))


def select_candidates(candidates: list[dict[str, Any]], count: int) -> list[dict[str, Any]]:
    eligible = [item for item in candidates if item["qc"]["status"] != "quarantine"]
    status_rank = {"pass": 0, "review": 1}
    ordered = sorted(
        eligible,
        key=lambda item: (
            status_rank[item["qc"]["status"]],
            -item["qc"]["score"],
            item["source"]["record_index"],
        ),
    )
    selected: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in ordered:
        fingerprint = candidate_fingerprint(item)
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        selected.append(item)
        if len(selected) == count:
            break
    if len(selected) != count:
        raise ValueError(
            f"could only select {len(selected)} unique non-quarantined candidates; required {count}"
        )
    for selection_rank, item in enumerate(selected, start=1):
        item["source"]["selection_rank_within_split"] = selection_rank
        item["candidate_sha256"] = record_hash({key: value for key, value in item.items() if key != "candidate_sha256"})
    return selected


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def write_ledger(path: Path, candidates: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "script_id", "track", "source_dataset", "source_split", "source_record_index",
        "source_url", "xpersona_license_spdx", "xpersona_license_url", "upstream_dataset",
        "upstream_license_spdx", "upstream_license_url", "attribution_text",
        "transformation_note", "commercial_use_allowed", "derivative_use_allowed",
        "share_alike_required", "retrieved_at", "source_file_sha256",
        "source_record_sha256", "candidate_sha256", "qc_status",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t")
        writer.writeheader()
        for item in candidates:
            source = item["source"]
            license_data = item["license"]
            writer.writerow(
                {
                    "script_id": item["script_id"],
                    "track": item["track"],
                    "source_dataset": source["dataset"],
                    "source_split": source["split"],
                    "source_record_index": source["record_index"],
                    "source_url": source["source_url"],
                    "xpersona_license_spdx": "MIT",
                    "xpersona_license_url": XPERSONA_LICENSE_URL,
                    "upstream_dataset": "PersonaChat/ConvAI2",
                    "upstream_license_spdx": "CC-BY-4.0",
                    "upstream_license_url": PERSONACHAT_LICENSE_URL,
                    "attribution_text": license_data["attribution_text"],
                    "transformation_note": license_data["modification_notice"],
                    "commercial_use_allowed": str(license_data["commercial_use_allowed"]).lower(),
                    "derivative_use_allowed": str(license_data["derivative_use_allowed"]).lower(),
                    "share_alike_required": str(license_data["share_alike_required"]).lower(),
                    "retrieved_at": source["retrieved_at"],
                    "source_file_sha256": source["source_file_sha256"],
                    "source_record_sha256": source["source_record_sha256"],
                    "candidate_sha256": item["candidate_sha256"],
                    "qc_status": item["qc"]["status"],
                }
            )


def file_sha256(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def build_corpus(
    test_source: Path,
    valid_source: Path,
    output_dir: Path,
    retrieved_at: str,
    select_per_split: int = DEFAULT_SELECT_PER_SPLIT,
    require_pinned_source_hashes: bool = True,
) -> dict[str, Any]:
    test_sources, test_candidates = load_split(
        test_source, "test", retrieved_at, require_pinned_source_hashes
    )
    valid_sources, valid_candidates = load_split(
        valid_source, "validation", retrieved_at, require_pinned_source_hashes
    )
    selected = select_candidates(test_candidates, select_per_split) + select_candidates(valid_candidates, select_per_split)
    selected.sort(key=lambda item: (item["source"]["split"], item["source"]["record_index"]))
    sources = test_sources + valid_sources

    inputs_dir = output_dir / "inputs"
    manifests_dir = output_dir / "manifests"
    source_path = inputs_dir / "xpersona_ko.source.v1.jsonl"
    candidate_path = inputs_dir / "xpersona_ko.tts_candidates.v1.jsonl"
    ledger_path = manifests_dir / "xpersona_ko.license-ledger.v1.tsv"
    summary_path = manifests_dir / "xpersona_ko.summary.v1.json"
    write_jsonl(source_path, sources)
    write_jsonl(candidate_path, selected)
    write_ledger(ledger_path, selected)

    flag_counts = Counter(flag for item in selected for flag in item["qc"]["flags"])
    status_counts = Counter(item["qc"]["status"] for item in selected)
    candidate_turn_texts = [turn["raw"]["text"] for item in selected for turn in item["turns"]]
    korean_tokens = [
        token
        for text in candidate_turn_texts
        for token in re.findall(r"[가-힣]+", text)
    ]
    script_character_counts = [
        sum(len(turn["raw"]["text"]) for turn in item["turns"])
        for item in selected
    ]
    summary = {
        "schema_version": SCHEMA_VERSION,
        "built_at": retrieved_at,
        "track": TRACK,
        "source_dialogue_count": len(sources),
        "source_utterance_count": sum(len(item["turns"]) for item in sources),
        "source_by_split": dict(Counter(item["source"]["split"] for item in sources)),
        "candidate_count": len(selected),
        "candidate_utterance_count": sum(len(item["turns"]) for item in selected),
        "candidate_by_split": dict(Counter(item["source"]["split"] for item in selected)),
        "candidate_qc_status": dict(sorted(status_counts.items())),
        "candidate_qc_flags": dict(sorted(flag_counts.items())),
        "candidate_diversity": {
            "unique_exact_turns": len(set(candidate_turn_texts)),
            "unique_turn_ratio": round(len(set(candidate_turn_texts)) / len(candidate_turn_texts), 4),
            "korean_token_count": len(korean_tokens),
            "unique_korean_tokens": len(set(korean_tokens)),
            "korean_token_type_ratio": round(len(set(korean_tokens)) / len(korean_tokens), 4),
            "script_character_count": {
                "min": min(script_character_counts),
                "mean": round(sum(script_character_counts) / len(script_character_counts), 2),
                "max": max(script_character_counts),
            },
        },
        "selection": {
            "per_split": select_per_split,
            "window_pairs": WINDOW_PAIRS,
            "window_turns": WINDOW_PAIRS * 2,
            "text_modified": False,
        },
        "files": {
            str(source_path.relative_to(output_dir)): file_sha256(source_path),
            str(candidate_path.relative_to(output_dir)): file_sha256(candidate_path),
            str(ledger_path.relative_to(output_dir)): file_sha256(ledger_path),
        },
        "source_files": {
            "test": sha256_bytes(test_source.read_bytes()),
            "validation": sha256_bytes(valid_source.read_bytes()),
        },
        "source_revision": {
            "xpersona_commit": XPERSONA_COMMIT,
            "personachat_license_commit": PERSONACHAT_LICENSE_COMMIT,
        },
    }
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


def parse_args() -> argparse.Namespace:
    study_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser()
    parser.add_argument("--test-source", type=Path, required=True)
    parser.add_argument("--valid-source", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=study_root / "artifacts")
    parser.add_argument("--retrieved-at", default=date.today().isoformat())
    parser.add_argument("--select-per-split", type=int, default=DEFAULT_SELECT_PER_SPLIT)
    parser.add_argument(
        "--allow-unpinned-sources",
        action="store_true",
        help="Only for local fixtures; production builds must use the pinned upstream bytes.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = build_corpus(
        test_source=args.test_source,
        valid_source=args.valid_source,
        output_dir=args.output_dir,
        retrieved_at=args.retrieved_at,
        select_per_split=args.select_per_split,
        require_pinned_source_hashes=not args.allow_unpinned_sources,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
