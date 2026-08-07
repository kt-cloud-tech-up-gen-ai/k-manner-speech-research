"""공개 SER 체크포인트 5종의 로컬 제로샷 추론 (MPS/CPU).

입력은 리샘플된 원시 파형뿐이다. 전사·정답·식별자를 모델에 주지 않는다.
라벨 매핑은 `label_mapping.py`(문서: `protocol/label-mapping.md`)를 따르며,
테이블에 없는 소스 라벨이 나오면 예외를 던진다.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

import numpy as np

from k_manner_ser_audit.contract import LABELS
from k_manner_ser_audit.label_mapping import check_source_labels, coverage, project

STUDY_ROOT = Path(__file__).resolve().parents[2]


def pick_device(requested: str) -> str:
    import torch

    if requested != "auto":
        return requested
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def load_audio(path: Path, target_sr: int) -> np.ndarray:
    import soundfile as sf

    data, sample_rate = sf.read(str(path), dtype="float32", always_2d=True)
    mono = data.mean(axis=1)
    if sample_rate != target_sr:
        # 선형 보간 리샘플. SER 체크포인트는 모두 16 kHz 를 기대한다.
        duration = len(mono) / sample_rate
        target_length = int(round(duration * target_sr))
        mono = np.interp(
            np.linspace(0.0, len(mono) - 1, target_length, dtype=np.float64),
            np.arange(len(mono), dtype=np.float64),
            mono.astype(np.float64),
        ).astype(np.float32)
    return mono


def softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - logits.max()
    exponentials = np.exp(shifted)
    return exponentials / exponentials.sum()


class TransformersBackend:
    """표준 `AutoModelForAudioClassification` + `AutoFeatureExtractor` 체크포인트."""

    def __init__(self, repo_id: str, device: str, target_sr: int) -> None:
        import torch
        from transformers import AutoConfig, AutoFeatureExtractor, AutoModelForAudioClassification

        self.repo_id = repo_id
        self.device = device
        self.target_sr = target_sr
        self.torch = torch
        config = AutoConfig.from_pretrained(repo_id)
        self.source_labels = [config.id2label[i] for i in sorted(config.id2label)]
        check_source_labels(repo_id, self.source_labels)
        self.model = AutoModelForAudioClassification.from_pretrained(repo_id).to(device)
        self.model.eval()
        self.extractor = AutoFeatureExtractor.from_pretrained(repo_id)

    def predict(self, waveform: np.ndarray) -> dict[str, float]:
        inputs = self.extractor(
            waveform, sampling_rate=self.target_sr, return_tensors="pt"
        )
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        with self.torch.no_grad():
            logits = self.model(**inputs).logits[0].float().cpu().numpy()
        return dict(zip(self.source_labels, map(float, softmax(logits)), strict=True))


class SEROdysseyBackend:
    """3loi/SER-Odyssey — 커스텀 `SERModel`.

    feature extractor 가 없다. 모델 카드가 지정한 전처리를 그대로 따른다:
    `config.mean`/`config.std` 로 파형을 정규화하고 `forward(x, mask)` 로 호출한다.
    일반 `AutoFeatureExtractor` 를 추측해서 쓰면 예외 없이 조용히 틀린 점수가 나온다.
    """

    def __init__(self, repo_id: str, device: str, target_sr: int) -> None:
        import torch
        from transformers import AutoModelForAudioClassification

        self.repo_id = repo_id
        self.device = device
        self.torch = torch
        self.model = AutoModelForAudioClassification.from_pretrained(
            repo_id, trust_remote_code=True
        ).to(device)
        self.model.eval()
        config = self.model.config
        self.mean = float(config.mean)
        self.std = float(config.std)
        self.target_sr = int(config.sampling_rate)
        if self.target_sr != target_sr:
            raise ValueError(f"{repo_id} 는 {self.target_sr}Hz 를 기대한다 (설정: {target_sr})")
        self.source_labels = [config.id2label[i] for i in sorted(config.id2label)]
        check_source_labels(repo_id, self.source_labels)

    def predict(self, waveform: np.ndarray) -> dict[str, float]:
        normalised = (waveform - self.mean) / (self.std + 1e-6)
        wavs = self.torch.tensor(normalised).unsqueeze(0).to(self.device)
        mask = self.torch.ones(1, len(normalised)).to(self.device)
        with self.torch.no_grad():
            logits = self.model(wavs, mask)[0].float().cpu().numpy()
        return dict(zip(self.source_labels, map(float, softmax(logits)), strict=True))


class FunasrBackend:
    """emotion2vec 계열 (`model.pt` + `config.yaml`)."""

    def __init__(self, repo_id: str, device: str, target_sr: int) -> None:
        from funasr import AutoModel

        self.repo_id = repo_id
        self.target_sr = target_sr
        # funasr 는 mps 를 지원하지 않는다. cpu 로 고정한다.
        self.model = AutoModel(model=repo_id, hub="hf", device="cpu", disable_update=True)
        self.source_labels: list[str] | None = None

    def predict(self, waveform: np.ndarray) -> dict[str, float]:
        result = self.model.generate(
            waveform, granularity="utterance", extract_embedding=False
        )[0]
        labels = list(result["labels"])
        if self.source_labels is None:
            check_source_labels(self.repo_id, labels)
            self.source_labels = labels
        return dict(zip(labels, map(float, result["scores"]), strict=True))


BACKENDS = {
    "transformers": TransformersBackend,
    "ser_odyssey": SEROdysseyBackend,
    "funasr": FunasrBackend,
}


def build_backend(spec: dict[str, Any], device: str, target_sr: int):
    loader = spec["loader"]
    if loader not in BACKENDS:
        raise ValueError(f"알 수 없는 loader: {loader}")
    return BACKENDS[loader](spec["repo_id"], device, target_sr)


def run_model(
    spec: dict[str, Any],
    rows: list[dict[str, Any]],
    audio_root: Path,
    raw_dir: Path,
    device: str,
    target_sr: int,
) -> dict[str, Any]:
    repo_id = spec["repo_id"]
    out_dir = raw_dir / repo_id
    out_dir.mkdir(parents=True, exist_ok=True)
    backend = build_backend(spec, device, target_sr)
    failures = 0
    durations: list[float] = []
    started = time.monotonic()
    for index, row in enumerate(rows, start=1):
        target = out_dir / f"{row['item_id']}.json"
        if target.exists():
            continue
        record: dict[str, Any] = {"model": repo_id, "item_id": row["item_id"]}
        try:
            began = time.monotonic()
            waveform = load_audio(audio_root / row["wav_path"], target_sr)
            probabilities = backend.predict(waveform)
            elapsed = time.monotonic() - began
            durations.append(elapsed)
            scores, unmapped_mass = project(repo_id, probabilities)
            record.update(
                {
                    "scores": scores,
                    "native_probabilities": probabilities,
                    "unmapped_mass": unmapped_mass,
                    "latency_sec": elapsed,
                    "parse_failure": None,
                }
            )
        except Exception as error:
            record.update(
                {"scores": None, "parse_failure": f"{type(error).__name__}: {error}"}
            )
            failures += 1
        target.write_text(
            json.dumps(record, ensure_ascii=False, sort_keys=True), encoding="utf-8"
        )
        if index % 100 == 0:
            print(f"  {repo_id}: {index}/{len(rows)} (실패 {failures})", flush=True)
    wall = time.monotonic() - started
    return {
        "repo_id": repo_id,
        "device": "cpu" if spec["loader"] == "funasr" else device,
        "items": len(rows),
        "failures": failures,
        "wall_sec": round(wall, 2),
        "sec_per_item": round(float(np.mean(durations)), 4) if durations else None,
        "items_per_sec": round(len(durations) / wall, 4) if durations and wall else None,
        **coverage(repo_id),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=STUDY_ROOT / "configs" / "default.yaml")
    parser.add_argument("--manifest", type=Path, default=None)
    parser.add_argument("--raw-dir", type=Path, default=None)
    parser.add_argument("--models", nargs="*", default=None, help="repo_id 부분집합")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--device", default=None)
    args = parser.parse_args()

    import yaml

    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    track = config["openmodel_track"]
    manifest = args.manifest or (STUDY_ROOT / config["manifest"]["out"])
    audio_root = (STUDY_ROOT / config["audio_root"]).resolve()
    raw_dir = args.raw_dir or (STUDY_ROOT / track["raw_dir"])
    device = pick_device(args.device or track["device"])
    target_sr = int(track["target_sample_rate"])

    rows = [json.loads(line) for line in manifest.read_text(encoding="utf-8").splitlines()]
    if args.limit:
        rows = rows[: args.limit]

    specs = [s for s in track["models"] if not args.models or s["repo_id"] in args.models]
    summaries = []
    for spec in specs:
        print(f"[{spec['repo_id']}] {len(rows)}건 device={device}", flush=True)
        summary = run_model(spec, rows, audio_root, raw_dir, device, target_sr)
        summaries.append(summary)
        print(f"  -> {json.dumps(summary, ensure_ascii=False)}", flush=True)

    out = STUDY_ROOT / "artifacts" / "results" / "openmodel-throughput.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(summaries, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summaries, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
