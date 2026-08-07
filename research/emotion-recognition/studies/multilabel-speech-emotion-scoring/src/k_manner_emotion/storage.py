"""서비스 원음의 암호화·30일 TTL·owner-scoped 삭제 adapter."""

from __future__ import annotations

import json
import os
import secrets
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken


@dataclass(frozen=True, slots=True)
class StoredAudio:
    audio_id: str
    owner_id: str
    created_at: str
    delete_at: str


class OwnerMismatchError(PermissionError):
    pass


class EncryptedAudioStore:
    def __init__(self, root: str | Path, key: bytes, *, ttl_days: int = 30) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.cipher = Fernet(key)
        self.ttl = timedelta(days=ttl_days)

    def _paths(self, audio_id: str) -> tuple[Path, Path]:
        if not audio_id or any(char not in "0123456789abcdef" for char in audio_id):
            raise ValueError("잘못된 audio_id")
        return self.root / f"{audio_id}.bin", self.root / f"{audio_id}.json"

    def put(self, owner_id: str, payload: bytes, *, now: datetime | None = None) -> StoredAudio:
        if not owner_id or not payload:
            raise ValueError("owner_id와 payload가 필요합니다")
        current = (now or datetime.now(UTC)).astimezone(UTC)
        audio_id = secrets.token_hex(16)
        record = StoredAudio(
            audio_id=audio_id,
            owner_id=owner_id,
            created_at=current.isoformat(),
            delete_at=(current + self.ttl).isoformat(),
        )
        data_path, metadata_path = self._paths(audio_id)
        # 메타데이터를 먼저 기록하면 중단 시 원음 없는 metadata만 남고,
        # raw ciphertext가 TTL 대상에서 벗어나는 상태는 생기지 않는다.
        metadata_path.write_text(json.dumps(asdict(record), sort_keys=True), encoding="utf-8")
        os.chmod(metadata_path, 0o600)
        try:
            data_path.write_bytes(self.cipher.encrypt(payload))
            os.chmod(data_path, 0o600)
        except BaseException:
            metadata_path.unlink(missing_ok=True)
            data_path.unlink(missing_ok=True)
            raise
        return record

    def _metadata(self, audio_id: str) -> StoredAudio:
        _, metadata_path = self._paths(audio_id)
        if not metadata_path.exists():
            raise FileNotFoundError(audio_id)
        return StoredAudio(**json.loads(metadata_path.read_text(encoding="utf-8")))

    def get(self, owner_id: str, audio_id: str, *, now: datetime | None = None) -> bytes:
        record = self._metadata(audio_id)
        if record.owner_id != owner_id:
            raise OwnerMismatchError(audio_id)
        current = (now or datetime.now(UTC)).astimezone(UTC)
        if current >= datetime.fromisoformat(record.delete_at):
            self.delete(owner_id, audio_id)
            raise FileNotFoundError(audio_id)
        data_path, _ = self._paths(audio_id)
        try:
            return self.cipher.decrypt(data_path.read_bytes())
        except InvalidToken as exc:
            raise ValueError("암호화 원음 무결성 검증 실패") from exc

    def delete(self, owner_id: str, audio_id: str) -> None:
        record = self._metadata(audio_id)
        if record.owner_id != owner_id:
            raise OwnerMismatchError(audio_id)
        for path in self._paths(audio_id):
            path.unlink(missing_ok=True)

    def purge_expired(self, *, now: datetime | None = None) -> int:
        current = (now or datetime.now(UTC)).astimezone(UTC)
        purged = 0
        for metadata_path in sorted(self.root.glob("*.json")):
            try:
                record = StoredAudio(**json.loads(metadata_path.read_text(encoding="utf-8")))
            except (TypeError, ValueError, json.JSONDecodeError):
                metadata_path.with_suffix(".bin").unlink(missing_ok=True)
                metadata_path.unlink(missing_ok=True)
                purged += 1
                continue
            if current >= datetime.fromisoformat(record.delete_at):
                self.delete(record.owner_id, record.audio_id)
                purged += 1
        for data_path in sorted(self.root.glob("*.bin")):
            if not data_path.with_suffix(".json").exists():
                data_path.unlink(missing_ok=True)
                purged += 1
        return purged
