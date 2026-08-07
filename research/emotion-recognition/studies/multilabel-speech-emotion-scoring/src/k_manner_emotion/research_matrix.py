"""공식 조사 matrix schema와 evidence digest 검증."""

from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import yaml

from .gates import disk_headroom_ok

REQUIRED = {
    "id",
    "category",
    "status",
    "source_url",
    "terms_url",
    "evidence_summary",
    "snapshot_sha256",
    "commercial_training_allowed",
    "commercial_evaluation_allowed",
    "redistribution_allowed",
    "intensity_semantics_verified",
    "timeline_eligible",
}


def evidence_digest(entry: dict[str, Any], accessed_at: str) -> str:
    material = "|".join(
        (entry["source_url"], entry["terms_url"], accessed_at, entry["evidence_summary"])
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def validate_research_matrix(path: str | Path) -> dict[str, Any]:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or raw.get("version") != 1:
        raise ValueError("research matrix version 1이 필요합니다")
    accessed_at = str(raw.get("accessed_at", ""))
    date.fromisoformat(accessed_at)
    entries = raw.get("entries")
    if not isinstance(entries, list) or not entries:
        raise ValueError("research matrix entries가 비어 있습니다")
    seen: set[str] = set()
    for entry in entries:
        missing = REQUIRED - set(entry)
        if missing:
            raise ValueError(f"{entry.get('id', '<unknown>')}: 필수 필드 누락 {sorted(missing)}")
        if entry["id"] in seen:
            raise ValueError(f"중복 entry: {entry['id']}")
        seen.add(entry["id"])
        if entry["status"] not in {"commercial-compatible", "research-restricted", "excluded"}:
            raise ValueError(f"{entry['id']}: 잘못된 status")
        for key in ("source_url", "terms_url"):
            parsed = urlparse(entry[key])
            if parsed.scheme != "https" or not parsed.netloc:
                raise ValueError(f"{entry['id']}: 잘못된 {key}")
        if entry["snapshot_sha256"] != evidence_digest(entry, accessed_at):
            raise ValueError(f"{entry['id']}: evidence digest mismatch")
        if entry["category"] == "model" and entry["status"] != "excluded":
            if not disk_headroom_ok(
                required_model_bytes=int(entry["required_model_bytes"]),
                working_set_bytes=int(entry["estimated_working_set_bytes"]),
                available_bytes=int(raw["available_disk_bytes"]),
            ):
                raise ValueError(f"{entry['id']}: disk headroom 부족")
    return {"entries": len(entries), "valid": True, "accessed_at": accessed_at}

