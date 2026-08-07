#!/usr/bin/env python3
"""Validate source, TTS-candidate, license-ledger, and summary contracts."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import unicodedata
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any


class ValidationError(ValueError):
    pass


SCHEMA_VERSION = "1.0.0"
TRACK = "collected_translated_open_license"
XPERSONA_COMMIT = "1da049a1bbf3b01548f98cc23ba75ef871416e50"
PERSONACHAT_LICENSE_COMMIT = "a29567f7ce76992fd1f03c51ba9e3b155a37ea51"
PINNED_SOURCE_SHA256 = {
    "test": "f7ac6bd2aec7014a28d34bb34dceed653b389ce25d21ca770e77142578dc70a6",
    "validation": "188470f863f639946bc8248a9f6aa1e589b41ec61792b88b81e7a95c72deeae0",
}
PINNED_SOURCE_URLS = {
    "test": (
        f"https://raw.githubusercontent.com/HLTCHKUST/Xpersona/{XPERSONA_COMMIT}/"
        "dataset/Ko_persona_split_test_human_annotated.json"
    ),
    "validation": (
        f"https://raw.githubusercontent.com/HLTCHKUST/Xpersona/{XPERSONA_COMMIT}/"
        "dataset/Ko_persona_split_valid_human_annotated.json"
    ),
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
CRITICAL_FLAGS = {
    "email", "url", "phone", "long_digit_sequence", "high_risk_content",
    "identity_attack", "sensitive_persona", "minor_speaker_context",
}

LEDGER_FIELDS = [
    "script_id", "track", "source_dataset", "source_split", "source_record_index",
    "source_url", "xpersona_license_spdx", "xpersona_license_url", "upstream_dataset",
    "upstream_license_spdx", "upstream_license_url", "attribution_text",
    "transformation_note", "commercial_use_allowed", "derivative_use_allowed",
    "share_alike_required", "retrieved_at", "source_file_sha256",
    "source_record_sha256", "candidate_sha256", "qc_status",
]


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
    raise ValidationError(f"non-standard JSON constant is forbidden: {value}")


def load_json_text(text: str, label: str) -> Any:
    try:
        return json.loads(text, parse_constant=reject_nonstandard_json_constant)
    except json.JSONDecodeError as error:
        raise ValidationError(f"{label}: {error}") from error


def normalize_for_duplicate(text: str) -> str:
    text = unicodedata.normalize("NFC", text).lower()
    return re.sub(r"[^0-9a-z가-힣]+", "", text)


def hangul_ratio(text: str) -> float:
    letters = [char for char in text if char.isalpha()]
    if not letters:
        return 0.0
    hangul = sum("가" <= char <= "힣" or "ㄱ" <= char <= "ㅣ" for char in letters)
    return hangul / len(letters)


def _type_matches(value: Any, expected: str) -> bool:
    if expected == "null":
        return value is None
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return False


def validate_schema_value(
    value: Any,
    schema: Any,
    root_schema: dict[str, Any],
    path: str = "$",
) -> None:
    """Validate the JSON-Schema subset used by this study without dependencies."""
    if schema is True:
        return
    if schema is False:
        raise ValidationError(f"{path}: value forbidden by schema")
    if "$ref" in schema:
        reference = schema["$ref"]
        if not reference.startswith("#/"):
            raise ValidationError(f"{path}: only local schema references are supported")
        resolved: Any = root_schema
        for part in reference[2:].split("/"):
            resolved = resolved[part.replace("~1", "/").replace("~0", "~")]
        validate_schema_value(value, resolved, root_schema, path)
        return
    if "const" in schema and value != schema["const"]:
        raise ValidationError(f"{path}: expected constant {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        raise ValidationError(f"{path}: value {value!r} is not in enum")
    expected_types = schema.get("type")
    if expected_types is not None:
        if isinstance(expected_types, str):
            expected_types = [expected_types]
        if not any(_type_matches(value, item) for item in expected_types):
            raise ValidationError(f"{path}: expected type {expected_types}, got {type(value).__name__}")

    if isinstance(value, dict):
        required = set(schema.get("required", []))
        missing = sorted(required - value.keys())
        if missing:
            raise ValidationError(f"{path}: missing schema keys {missing}")
        properties = schema.get("properties", {})
        for key, item in value.items():
            if key in properties:
                validate_schema_value(item, properties[key], root_schema, f"{path}.{key}")
            elif schema.get("additionalProperties") is False:
                raise ValidationError(f"{path}: unexpected property {key!r}")

    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            raise ValidationError(f"{path}: too few items")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            raise ValidationError(f"{path}: too many items")
        if schema.get("uniqueItems"):
            serialized = [canonical_json(item) for item in value]
            if len(serialized) != len(set(serialized)):
                raise ValidationError(f"{path}: duplicate array item")
        prefix_items = schema.get("prefixItems", [])
        for index, item_schema in enumerate(prefix_items):
            if index < len(value):
                validate_schema_value(value[index], item_schema, root_schema, f"{path}[{index}]")
        item_schema = schema.get("items")
        start = len(prefix_items) if prefix_items else 0
        if item_schema is not None:
            for index in range(start, len(value)):
                validate_schema_value(value[index], item_schema, root_schema, f"{path}[{index}]")

    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            raise ValidationError(f"{path}: string too short")
        if "pattern" in schema and re.search(schema["pattern"], value) is None:
            raise ValidationError(f"{path}: string does not match {schema['pattern']!r}")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if not math.isfinite(value):
            raise ValidationError(f"{path}: number must be finite")
        if "minimum" in schema and value < schema["minimum"]:
            raise ValidationError(f"{path}: value is below minimum")
        if "maximum" in schema and value > schema["maximum"]:
            raise ValidationError(f"{path}: value is above maximum")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                raise ValidationError(f"{path}:{line_number}: blank line")
            row = load_json_text(line, f"{path}:{line_number}")
            if not isinstance(row, dict):
                raise ValidationError(f"{path}:{line_number}: object required")
            rows.append(row)
    return rows


def require_keys(value: dict[str, Any], keys: set[str], label: str) -> None:
    missing = sorted(keys - value.keys())
    if missing:
        raise ValidationError(f"{label}: missing keys {missing}")


def validate_text_layers(turn: dict[str, Any], script_id: str) -> None:
    require_keys(
        turn,
        {"turn_index", "source_turn_index", "speaker_id", "raw", "norm", "tts_input"},
        f"{script_id}: turn",
    )
    for layer_name in ("raw", "norm", "tts_input"):
        layer = turn[layer_name]
        require_keys(layer, {"text", "sha256"}, f"{script_id}: {layer_name}")
        if sha256_text(layer["text"]) != layer["sha256"]:
            raise ValidationError(f"{script_id}: {layer_name} text hash mismatch")
    for layer_name, previous_name in (("norm", "raw"), ("tts_input", "norm")):
        operations = turn[layer_name].get("operations")
        if not isinstance(operations, list):
            raise ValidationError(f"{script_id}: {layer_name} operations must be a list")
        if turn[layer_name]["text"] != turn[previous_name]["text"] and not operations:
            raise ValidationError(f"{script_id}: changed {layer_name} text requires an operation log")


def critical_content_flags(text: str) -> set[str]:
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
    if MINOR_SPEAKER_RE.search(text):
        flags.add("minor_speaker_context")
    return flags


def validate_license(
    license_data: dict[str, Any],
    label: str,
    expected_modification_notice: str,
) -> None:
    require_keys(
        license_data,
        {
            "review_basis", "chain", "attribution_text", "modification_notice",
            "commercial_use_allowed", "derivative_use_allowed", "share_alike_required",
            "legal_review_status",
        },
        f"{label}: license",
    )
    chain = license_data["chain"]
    if not isinstance(chain, list) or len(chain) != 2:
        raise ValidationError(f"{label}: license chain must contain exactly two entries")
    expected_chain = [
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
    ]
    if chain != expected_chain:
        raise ValidationError(f"{label}: pinned license chain mismatch")
    if license_data["attribution_text"] != ATTRIBUTION_TEXT:
        raise ValidationError(f"{label}: pinned attribution text mismatch")
    if license_data["modification_notice"] != expected_modification_notice:
        raise ValidationError(f"{label}: modification notice mismatch")
    if (
        license_data["commercial_use_allowed"] is not True
        or license_data["derivative_use_allowed"] is not True
        or license_data["share_alike_required"] is not False
    ):
        raise ValidationError(f"{label}: license permission booleans mismatch")


def expected_ledger_row(candidate: dict[str, Any]) -> dict[str, str]:
    source = candidate["source"]
    license_data = candidate["license"]
    return {
        "script_id": candidate["script_id"],
        "track": candidate["track"],
        "source_dataset": source["dataset"],
        "source_split": source["split"],
        "source_record_index": str(source["record_index"]),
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
        "candidate_sha256": candidate["candidate_sha256"],
        "qc_status": candidate["qc"]["status"],
    }


def validate_annotations(candidate: dict[str, Any]) -> None:
    script_id = candidate["script_id"]
    annotations = candidate["annotations"]
    turn_annotations = annotations["turns"]
    if len(turn_annotations) != len(candidate["turns"]):
        raise ValidationError(f"{script_id}: turn annotation count mismatch")
    if [item["turn_index"] for item in turn_annotations] != list(range(len(turn_annotations))):
        raise ValidationError(f"{script_id}: turn annotation order mismatch")


def validate_tts_ready(candidates: list[dict[str, Any]]) -> None:
    supported_models = {"gemini-3.1-flash-tts-preview", "gemini-2.5-flash-tts"}
    for candidate in candidates:
        script_id = candidate["script_id"]
        annotations = candidate["annotations"]
        plan = candidate["tts_plan"]
        qc = candidate["qc"]
        if qc["status"] != "pass" or qc["human_approval_required"] is not False:
            raise ValidationError(f"{script_id}: human QC approval is incomplete")
        if annotations["review_status"] != "approved":
            raise ValidationError(f"{script_id}: annotations are not approved")
        for item in annotations["turns"]:
            if (
                item["review_status"] != "approved"
                or item["intended_emotion"] is None
                or item["emotion_intensity_1to5"] is None
                or item["expected_valence"] is None
                or item["expected_arousal"] is None
                or item["expected_dominance"] is None
                or not isinstance(item["delivery_style"], str)
                or not item["delivery_style"].strip()
            ):
                raise ValidationError(f"{script_id}: turn annotations are incomplete")
        context = annotations["context"]
        required_context = {
            "setting", "situation", "relationship", "power", "closeness", "formality",
            "channel", "noise_expected", "communication_distance", "publicness", "urgency",
        }
        if any(context[key] in (None, "", "unreviewed") for key in required_context):
            raise ValidationError(f"{script_id}: context annotations are incomplete")
        if not context["speech_acts"]:
            raise ValidationError(f"{script_id}: speech acts are missing")
        expected_delivery = context["expected_delivery"]
        if any(
            not expected_delivery[key]
            for key in ("required_stances", "allowed_stances", "discouraged_stances")
        ):
            raise ValidationError(f"{script_id}: expected delivery stances are incomplete")
        if plan["model"] not in supported_models:
            raise ValidationError(f"{script_id}: unsupported or pending TTS model")
        voices = plan["voice_map"]
        if (
            set(voices) != {"A", "B"}
            or not all(isinstance(value, str) and value.strip() for value in voices.values())
            or voices["A"] == voices["B"]
        ):
            raise ValidationError(f"{script_id}: two distinct voices must be assigned")
        if not isinstance(plan.get("style_prompt"), str) or not plan["style_prompt"].strip():
            raise ValidationError(f"{script_id}: style prompt is missing")
        if not isinstance(plan.get("prompt_version"), str) or not plan["prompt_version"].strip():
            raise ValidationError(f"{script_id}: prompt version is missing")
        if any(flag in CRITICAL_FLAGS or flag.endswith("_unreviewed") for flag in qc["flags"]):
            raise ValidationError(f"{script_id}: unresolved QC flag remains")


def validate(
    source_path: Path,
    candidate_path: Path,
    ledger_path: Path,
    summary_path: Path,
    require_production_contract: bool = False,
    require_tts_ready: bool = False,
    schema_path: Path | None = None,
) -> dict[str, Any]:
    sources = read_jsonl(source_path)
    candidates = read_jsonl(candidate_path)
    summary = load_json_text(summary_path.read_text(encoding="utf-8"), str(summary_path))
    if not isinstance(summary, dict):
        raise ValidationError("summary must be a JSON object")
    require_keys(
        summary,
        {
            "schema_version", "built_at", "track", "source_dialogue_count",
            "source_utterance_count", "source_by_split", "candidate_count",
            "candidate_utterance_count", "candidate_by_split", "candidate_qc_status",
            "candidate_qc_flags", "candidate_diversity", "selection", "files",
            "source_files", "source_revision",
        },
        "summary",
    )
    if summary["schema_version"] != SCHEMA_VERSION or summary["track"] != TRACK:
        raise ValidationError("summary schema/track mismatch")
    try:
        date.fromisoformat(summary["built_at"])
    except (TypeError, ValueError) as error:
        raise ValidationError("summary built_at must be an ISO date") from error
    if schema_path is None:
        schema_path = Path(__file__).resolve().parent.parent / "schema/dialogue.schema.json"
    candidate_schema = load_json_text(schema_path.read_text(encoding="utf-8"), str(schema_path))
    with ledger_path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        ledger = list(reader)
        if reader.fieldnames != LEDGER_FIELDS:
            raise ValidationError("license ledger columns differ from contract")

    if len(sources) != summary["source_dialogue_count"]:
        raise ValidationError("source count differs from summary")
    if len(candidates) != summary["candidate_count"]:
        raise ValidationError("candidate count differs from summary")
    if len(ledger) != len(candidates):
        raise ValidationError("license ledger must have one row per candidate")

    source_ids: set[str] = set()
    source_lookup: dict[str, dict[str, Any]] = {}
    source_split_counts: Counter[str] = Counter()
    utterance_count = 0
    for source in sources:
        require_keys(
            source,
            {"schema_version", "source_dialogue_id", "track", "source", "license", "personas", "speakers", "turns"},
            "source",
        )
        source_id = source["source_dialogue_id"]
        if source["schema_version"] != SCHEMA_VERSION or source["track"] != TRACK:
            raise ValidationError(f"{source_id}: source schema/track mismatch")
        if source_id in source_ids:
            raise ValidationError(f"duplicate source_dialogue_id: {source_id}")
        metadata = source["source"]
        require_keys(
            metadata,
            {
                "dataset", "language", "split", "record_index", "source_url",
                "repository_url", "paper_url", "retrieved_at", "source_file_sha256",
                "source_record_sha256",
            },
            f"{source_id}: source metadata",
        )
        split = metadata["split"]
        if split not in PINNED_SOURCE_URLS:
            raise ValidationError(f"{source_id}: invalid split")
        expected_source_id = f"xpersona-ko-{split}-{metadata['record_index']:04d}"
        if source_id != expected_source_id:
            raise ValidationError(f"{source_id}: ID does not match split/index")
        if (
            metadata["dataset"] != "XPersona"
            or metadata["language"] != "ko"
            or metadata["source_url"] != PINNED_SOURCE_URLS[split]
            or metadata["repository_url"] != XPERSONA_REPOSITORY
            or metadata["paper_url"] != XPERSONA_PAPER
        ):
            raise ValidationError(f"{source_id}: pinned source metadata mismatch")
        source_ids.add(source_id)
        source_lookup[source_id] = source
        source_split_counts[split] += 1
        if [speaker.get("speaker_id") for speaker in source["speakers"]] != ["A", "B"]:
            raise ValidationError(f"{source_id}: source must have speakers A/B")
        if len(source["turns"]) < 8 or len(source["turns"]) % 2:
            raise ValidationError(f"{source_id}: source must contain complete alternating pairs")
        for expected_index, turn in enumerate(source["turns"]):
            if turn["turn_index"] != expected_index:
                raise ValidationError(f"{source_id}: source turn order mismatch")
            expected_speaker = "A" if expected_index % 2 == 0 else "B"
            if turn["speaker_id"] != expected_speaker:
                raise ValidationError(f"{source_id}: source speaker alternation mismatch")
            if sha256_text(turn["raw_text"]) != turn["raw_text_sha256"]:
                raise ValidationError(f"{source_id}: source turn hash mismatch")
        reconstructed_dialogue = [
            [source["turns"][index]["raw_text"], source["turns"][index + 1]["raw_text"]]
            for index in range(0, len(source["turns"]), 2)
        ]
        expected_source_record_hash = record_hash(
            {"persona": source["personas"], "dialogue": reconstructed_dialogue}
        )
        if source["source"]["source_record_sha256"] != expected_source_record_hash:
            raise ValidationError(f"{source_id}: source record hash mismatch")
        validate_license(source["license"], source_id, SOURCE_MODIFICATION_NOTICE)
        if metadata["source_file_sha256"] != summary["source_files"][split]:
            raise ValidationError(f"{source_id}: source file hash differs from summary")
        if require_production_contract and metadata["source_file_sha256"] != PINNED_SOURCE_SHA256[split]:
            raise ValidationError(f"{source_id}: source file hash differs from pinned production input")
        utterance_count += len(source["turns"])
    if dict(source_split_counts) != summary["source_by_split"]:
        raise ValidationError("source split counts differ from summary")
    if utterance_count != summary["source_utterance_count"]:
        raise ValidationError("source utterance count differs from summary")

    candidate_ids: set[str] = set()
    candidate_fingerprints: set[str] = set()
    candidate_hashes: dict[str, str] = {}
    candidate_split_counts: Counter[str] = Counter()
    candidate_status_counts: Counter[str] = Counter()
    candidate_flag_counts: Counter[str] = Counter()
    candidate_lookup: dict[str, dict[str, Any]] = {}
    selection_ranks: dict[str, set[int]] = {"test": set(), "validation": set()}
    for candidate in candidates:
        validate_schema_value(candidate, candidate_schema, candidate_schema)
        require_keys(
            candidate,
            {
                "schema_version", "script_id", "track", "source", "license", "personas",
                "speakers", "turns", "annotations", "tts_plan", "qc", "candidate_sha256",
            },
            "candidate",
        )
        script_id = candidate["script_id"]
        if candidate["schema_version"] != SCHEMA_VERSION:
            raise ValidationError(f"{script_id}: schema version mismatch")
        if script_id in candidate_ids:
            raise ValidationError(f"duplicate script_id: {script_id}")
        candidate_ids.add(script_id)
        candidate_lookup[script_id] = candidate
        validate_annotations(candidate)
        parent_id = candidate["source"].get("source_dialogue_id")
        if parent_id not in source_lookup:
            raise ValidationError(f"{script_id}: missing parent source")
        if candidate["track"] != TRACK:
            raise ValidationError(f"{script_id}: wrong provenance track")
        if candidate["source"].get("transformation") != "segment_extraction_only":
            raise ValidationError(f"{script_id}: unexpected transformation")
        parent_source = source_lookup[parent_id]
        inherited_source_keys = {
            "dataset", "language", "split", "record_index", "source_url", "repository_url",
            "paper_url", "retrieved_at", "source_file_sha256", "source_record_sha256",
        }
        for key in inherited_source_keys:
            if candidate["source"].get(key) != parent_source["source"].get(key):
                raise ValidationError(f"{script_id}: parent source field {key!r} mismatch")
        if candidate["personas"] != parent_source["personas"]:
            raise ValidationError(f"{script_id}: personas differ from parent source")
        if candidate["speakers"] != parent_source["speakers"]:
            raise ValidationError(f"{script_id}: speakers differ from parent source")
        expected_candidate_license = dict(parent_source["license"])
        expected_candidate_license["modification_notice"] = CANDIDATE_MODIFICATION_NOTICE
        if candidate["license"] != expected_candidate_license:
            raise ValidationError(f"{script_id}: license differs from parent except change notice")
        validate_license(
            candidate["license"], script_id, CANDIDATE_MODIFICATION_NOTICE
        )
        start = candidate["source"]["segment_start_turn"]
        end = candidate["source"]["segment_end_turn_exclusive"]
        if start % 2 or end != start + 8 or end > len(parent_source["turns"]):
            raise ValidationError(f"{script_id}: invalid contiguous segment boundaries")
        expected_script_id = f"{parent_id}-w{start:02d}"
        if script_id != expected_script_id:
            raise ValidationError(f"{script_id}: script ID does not match parent/segment")
        rank = candidate["source"]["selection_rank_within_split"]
        split = candidate["source"]["split"]
        if rank in selection_ranks[split] or not isinstance(rank, int) or rank < 1:
            raise ValidationError(f"{script_id}: duplicate or invalid selection rank")
        selection_ranks[split].add(rank)
        if len(candidate["turns"]) != 8:
            raise ValidationError(f"{script_id}: candidate must have eight turns")
        expected_source_turns = list(range(start, end))
        if [turn["source_turn_index"] for turn in candidate["turns"]] != expected_source_turns:
            raise ValidationError(f"{script_id}: segment boundary mismatch")
        for expected_index, turn in enumerate(candidate["turns"]):
            if turn["turn_index"] != expected_index:
                raise ValidationError(f"{script_id}: candidate turn order mismatch")
            validate_text_layers(turn, script_id)
            source_turn_index = turn["source_turn_index"]
            if source_turn_index >= len(parent_source["turns"]):
                raise ValidationError(f"{script_id}: source turn index out of range")
            source_turn = parent_source["turns"][source_turn_index]
            if turn["raw"]["text"] != source_turn["raw_text"]:
                raise ValidationError(f"{script_id}: candidate text differs from source")
            if turn["speaker_id"] != source_turn["speaker_id"]:
                raise ValidationError(f"{script_id}: candidate speaker differs from source")
        expected_metrics = {
            "turn_count": 8,
            "character_count": sum(len(turn["raw"]["text"]) for turn in candidate["turns"]),
            "mean_hangul_ratio": round(
                sum(hangul_ratio(turn["raw"]["text"]) for turn in candidate["turns"]) / 8,
                4,
            ),
        }
        if candidate["qc"]["metrics"] != expected_metrics:
            raise ValidationError(f"{script_id}: QC metrics mismatch")
        detected_flags: set[str] = set()
        for turn in candidate["turns"]:
            detected_flags.update(critical_content_flags(turn["raw"]["text"]))
        for persona in candidate["personas"]:
            persona_flags = critical_content_flags(persona)
            detected_flags.update(persona_flags)
            if persona_flags:
                detected_flags.add("sensitive_persona")
        if not detected_flags.issubset(set(candidate["qc"]["flags"])):
            missing_flags = sorted(detected_flags - set(candidate["qc"]["flags"]))
            raise ValidationError(f"{script_id}: missing critical QC flags {missing_flags}")
        if detected_flags and candidate["qc"]["status"] != "quarantine":
            raise ValidationError(f"{script_id}: critical content must be quarantined")
        expected_hash = record_hash({key: value for key, value in candidate.items() if key != "candidate_sha256"})
        if candidate["candidate_sha256"] != expected_hash:
            raise ValidationError(f"{script_id}: candidate hash mismatch")
        candidate_hashes[script_id] = expected_hash

        fingerprint_text = "\n".join(turn["raw"]["text"] for turn in candidate["turns"])
        fingerprint = sha256_text(normalize_for_duplicate(fingerprint_text))
        if fingerprint in candidate_fingerprints:
            raise ValidationError(f"{script_id}: duplicate candidate dialogue")
        candidate_fingerprints.add(fingerprint)
        candidate_split_counts[candidate["source"]["split"]] += 1
        candidate_status_counts[candidate["qc"]["status"]] += 1
        candidate_flag_counts.update(candidate["qc"]["flags"])

    ledger_ids = {row["script_id"] for row in ledger}
    if ledger_ids != candidate_ids:
        raise ValidationError("license ledger IDs differ from candidate IDs")
    for row in ledger:
        expected_row = expected_ledger_row(candidate_lookup[row["script_id"]])
        if row != expected_row:
            differing = sorted(key for key in LEDGER_FIELDS if row.get(key) != expected_row.get(key))
            raise ValidationError(f"{row['script_id']}: ledger fields mismatch: {differing}")

    expected_files = summary["files"]
    paths = {
        "inputs/xpersona_ko.source.v1.jsonl": source_path,
        "inputs/xpersona_ko.tts_candidates.v1.jsonl": candidate_path,
        "manifests/xpersona_ko.license-ledger.v1.tsv": ledger_path,
    }
    for relative, path in paths.items():
        if expected_files.get(relative) != sha256_bytes(path.read_bytes()):
            raise ValidationError(f"{relative}: file hash differs from summary")

    if dict(candidate_split_counts) != summary["candidate_by_split"]:
        raise ValidationError("candidate split counts differ from summary")
    if dict(sorted(candidate_status_counts.items())) != summary["candidate_qc_status"]:
        raise ValidationError("candidate QC status counts differ from summary")
    if dict(sorted(candidate_flag_counts.items())) != summary["candidate_qc_flags"]:
        raise ValidationError("candidate QC flag counts differ from summary")
    candidate_utterance_count = sum(len(item["turns"]) for item in candidates)
    if candidate_utterance_count != summary["candidate_utterance_count"]:
        raise ValidationError("candidate utterance count differs from summary")

    candidate_turn_texts = [turn["raw"]["text"] for item in candidates for turn in item["turns"]]
    korean_tokens = [
        token for text in candidate_turn_texts for token in re.findall(r"[가-힣]+", text)
    ]
    script_character_counts = [
        sum(len(turn["raw"]["text"]) for turn in item["turns"]) for item in candidates
    ]
    expected_diversity = {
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
    }
    if summary["candidate_diversity"] != expected_diversity:
        raise ValidationError("candidate diversity metrics differ from summary")
    expected_selection = {
        "per_split": len(candidates) // 2,
        "window_pairs": 4,
        "window_turns": 8,
        "text_modified": False,
    }
    if summary["selection"] != expected_selection:
        raise ValidationError("selection contract differs from summary")
    expected_revision = {
        "xpersona_commit": XPERSONA_COMMIT,
        "personachat_license_commit": PERSONACHAT_LICENSE_COMMIT,
    }
    if summary.get("source_revision") != expected_revision:
        raise ValidationError("source revision differs from pinned contract")

    if require_production_contract:
        expected = {
            "source_dialogues": 599,
            "source_utterances": 9362,
            "candidates": 300,
            "candidate_utterances": 2400,
            "source_by_split": {"test": 300, "validation": 299},
            "candidate_by_split": {"test": 150, "validation": 150},
        }
        actual = {
            "source_dialogues": len(sources),
            "source_utterances": utterance_count,
            "candidates": len(candidates),
            "candidate_utterances": sum(len(item["turns"]) for item in candidates),
            "source_by_split": dict(source_split_counts),
            "candidate_by_split": dict(candidate_split_counts),
        }
        if actual != expected:
            raise ValidationError(f"production contract mismatch: {actual} != {expected}")
        if summary["source_files"] != PINNED_SOURCE_SHA256:
            raise ValidationError("production source hashes differ from pinned inputs")
        if summary["built_at"] != "2026-08-03":
            raise ValidationError("production build date differs from documented snapshot")
        for split, ranks in selection_ranks.items():
            if ranks != set(range(1, 151)):
                raise ValidationError(f"{split}: production selection ranks are incomplete")

    if require_tts_ready:
        validate_tts_ready(candidates)

    return {
        "source_dialogues": len(sources),
        "source_utterances": utterance_count,
        "candidates": len(candidates),
        "candidate_utterances": sum(len(item["turns"]) for item in candidates),
        "candidate_by_split": dict(candidate_split_counts),
        "qc_status": dict(candidate_status_counts),
        "qc_flags": dict(candidate_flag_counts),
    }


def parse_args() -> argparse.Namespace:
    root = Path(__file__).resolve().parent.parent / "artifacts"
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=root / "inputs/xpersona_ko.source.v1.jsonl")
    parser.add_argument("--candidates", type=Path, default=root / "inputs/xpersona_ko.tts_candidates.v1.jsonl")
    parser.add_argument("--ledger", type=Path, default=root / "manifests/xpersona_ko.license-ledger.v1.tsv")
    parser.add_argument("--summary", type=Path, default=root / "manifests/xpersona_ko.summary.v1.json")
    parser.add_argument("--require-production-contract", action="store_true")
    parser.add_argument(
        "--require-tts-ready",
        action="store_true",
        help="Additionally require human approval plus concrete Gemini model, voices, and prompt.",
    )
    parser.add_argument(
        "--schema",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "schema/dialogue.schema.json",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = validate(
        source_path=args.source,
        candidate_path=args.candidates,
        ledger_path=args.ledger,
        summary_path=args.summary,
        require_production_contract=args.require_production_contract,
        require_tts_ready=args.require_tts_ready,
        schema_path=args.schema,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
