#!/usr/bin/env python3
"""발화 마스터를 시나리오별 대화 wav로 병합한다. 턴 간 무음 600ms.

발화가 하나라도 누락/무효인 시나리오는 병합하지 않고 보고한다.
"""

import sys

import numpy as np
import soundfile as sf

import common
from synthesize import wav_is_valid

GAP_SECONDS = 0.6


def main():
    rows = common.load_dataset()
    scenarios = common.group_by_scenario(rows)
    common.DIALOGUE_DIR.mkdir(parents=True, exist_ok=True)

    skipped = {}
    merged = 0
    for source_file, turns in sorted(scenarios.items()):
        paths = [common.MASTER_DIR / f"{t['data_id']}.wav" for t in turns]
        missing = [t["data_id"] for t, p in zip(turns, paths) if not wav_is_valid(p)]
        if missing:
            skipped[source_file] = missing
            continue

        segments = []
        samplerate = None
        for path in paths:
            data, current_rate = sf.read(path, dtype="float32")
            if data.ndim > 1:
                data = data.mean(axis=1)
            if samplerate is None:
                samplerate = current_rate
            elif current_rate != samplerate:
                raise ValueError(f"{path.name}: 샘플레이트 불일치 {current_rate} != {samplerate}")
            segments.append(data)

        gap = np.zeros(int(samplerate * GAP_SECONDS), dtype="float32")
        pieces = []
        for index, segment in enumerate(segments):
            if index:
                pieces.append(gap)
            pieces.append(segment)
        dialogue = np.concatenate(pieces)

        expected = sum(len(s) for s in segments) + len(gap) * (len(segments) - 1)
        if abs(len(dialogue) - expected) > samplerate * 0.1:
            raise ValueError(f"{source_file}: 병합 길이 검증 실패")

        out_path = common.DIALOGUE_DIR / f"{source_file.removesuffix('.json')}.wav"
        sf.write(out_path, dialogue, samplerate)
        merged += 1

    print(f"병합 완료 {merged}/{len(scenarios)}")
    if skipped:
        print(f"누락 발화로 건너뛴 시나리오 {len(skipped)}건:", file=sys.stderr)
        for source_file, missing in skipped.items():
            print(f"  {source_file}: {len(missing)}개 누락", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
