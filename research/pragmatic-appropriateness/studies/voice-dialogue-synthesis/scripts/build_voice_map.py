#!/usr/bin/env python3
"""화자별 성별 추정과 gpt-4o-mini-tts 보이스 배정을 담은 speaker_voice_map.csv를 생성한다.

성별 추정 근거 우선순위:
1) 관계 설명의 명시적 단서 (형-동생, 이모-조카, 예비신부-예비신랑 등)
2) 한국어 이름의 전형적 성별 (Claude 추정, 2026-07-28) — 유니섹스 이름은 confidence=low

low confidence 항목은 사용자 검수에서 우선 확인 대상이다.
"""

import csv
import hashlib

import common

FEMALE_VOICES = ["coral", "nova", "sage", "shimmer"]
MALE_VOICES = ["ash", "echo", "onyx", "verse"]

# (성별, 신뢰도, 근거). 근거가 관계 설명에서 온 경우 명시.
GENDER = {
    "도윤": ("남성", "high", "관계 설명 '잘생겼다' 언급"), "영익": ("남성", "high", "남성 이름 전형"),
    "서연": ("여성", "high", ""), "준호": ("남성", "high", ""),
    "민재": ("남성", "high", ""), "하은": ("여성", "high", ""),
    "지우": ("여성", "low", "유니섹스 이름"), "현수": ("남성", "high", ""),
    "수빈": ("여성", "low", "유니섹스 이름"), "예린": ("여성", "high", ""),
    "나연": ("여성", "high", ""), "태호": ("남성", "high", ""),
    "다은": ("여성", "high", ""), "시우": ("남성", "high", ""),
    "건우": ("남성", "high", ""), "유진": ("여성", "low", "유니섹스 이름"),
    "소민": ("여성", "high", ""), "재민": ("남성", "high", ""),
    "도현": ("남성", "high", ""), "은채": ("여성", "high", ""),
    "서아": ("여성", "high", ""), "지훈": ("남성", "high", ""),
    "예준": ("남성", "high", ""), "채원": ("여성", "high", ""),
    "민서": ("여성", "low", "유니섹스 이름"), "하준": ("남성", "high", ""),
    "수아": ("여성", "high", ""), "정우": ("남성", "high", ""),
    "동현": ("남성", "high", ""), "아린": ("여성", "high", ""),
    "성민": ("남성", "high", ""), "유나": ("여성", "high", ""),
    "민규": ("남성", "high", ""), "혜진": ("여성", "high", ""),
    "가은": ("여성", "high", ""), "준서": ("남성", "high", ""),
    "지민": ("여성", "low", "유니섹스 이름"), "태윤": ("남성", "high", ""),
    "미영": ("여성", "high", ""), "주원": ("남성", "low", "유니섹스 이름"),
    "다희": ("여성", "high", ""), "상호": ("남성", "high", ""),
    "세은": ("여성", "high", ""), "윤호": ("남성", "high", ""),
    "보라": ("여성", "high", ""), "승현": ("남성", "high", ""),
    "광수": ("남성", "high", ""), "지연": ("여성", "high", ""),
    "나희": ("여성", "high", ""), "우진": ("남성", "high", ""),
    "소라": ("여성", "high", ""), "찬영": ("남성", "high", ""),
    "도경": ("남성", "low", "유니섹스 이름"), "현아": ("여성", "high", ""),
    "성호": ("남성", "high", ""), "지수": ("여성", "low", "유니섹스 이름"),
    "수경": ("여성", "high", ""), "정민": ("남성", "low", "유니섹스 이름"),
    "라희": ("여성", "high", ""), "은호": ("남성", "high", ""),
    "재영": ("남성", "low", "유니섹스 이름"), "혜원": ("여성", "high", ""),
    "다정": ("여성", "high", ""), "민호": ("남성", "high", ""),
    "기태": ("남성", "high", ""), "선희": ("여성", "high", ""),
    "유림": ("여성", "high", ""), "태경": ("남성", "low", "유니섹스 이름"),
    "준혁": ("남성", "high", ""), "지안": ("여성", "high", ""),
    "정연": ("여성", "low", "유니섹스 이름"), "하린": ("여성", "high", ""),
    "민아": ("여성", "high", ""), "은정": ("여성", "high", ""),
    "서준": ("남성", "high", "관계 설명 '형'"),
    "지혜": ("여성", "low", "이름은 여성 전형이나 관계 표기 '형-동생'과 충돌 — 검수 필요"),
    "민지": ("여성", "high", ""), "소영": ("여성", "high", ""),
    "예진": ("여성", "high", "관계 설명 '예비신부'"), "현우": ("남성", "high", "관계 설명 '예비신랑'"),
    "수현": ("남성", "low", "유니섹스 이름 — 자녀 관계로 성별 단서 없음"),
    "지원": ("여성", "low", "유니섹스 이름 — 자녀 관계로 성별 단서 없음"),
    "다솔": ("여성", "low", "유니섹스 이름"), "윤재": ("남성", "high", ""),
    "진우": ("남성", "high", ""), "채린": ("여성", "high", ""),
    "건희": ("남성", "low", "유니섹스 이름"), "유미": ("여성", "high", ""),
    "영숙": ("여성", "high", "관계 설명 '이모'"), "혜림": ("여성", "high", ""),
    "민경": ("여성", "high", ""), "지환": ("남성", "high", ""),
    "준영": ("남성", "high", ""), "하나": ("여성", "high", ""),
    "수진": ("여성", "high", ""), "철민": ("남성", "high", ""),
    "나경": ("여성", "high", ""), "동욱": ("남성", "high", ""),
    "예지": ("여성", "high", ""), "태성": ("남성", "high", ""),
    "세진": ("여성", "low", "유니섹스 이름"), "아영": ("여성", "high", ""),
    "미라": ("여성", "high", ""), "희준": ("남성", "high", ""),
    "윤서": ("여성", "high", ""), "재호": ("남성", "high", ""),
    "상민": ("남성", "high", ""), "은비": ("여성", "high", ""),
    "주희": ("여성", "high", ""), "혜성": ("남성", "low", "유니섹스 이름"),
    "로하": ("여성", "low", "드문 이름"), "민석": ("남성", "high", ""),
    "수연": ("여성", "high", ""), "재원": ("남성", "low", "유니섹스 이름"),
    "동하": ("남성", "high", ""), "세라": ("여성", "high", ""),
    "규민": ("남성", "low", "유니섹스 이름"), "다인": ("여성", "high", ""),
    "가람": ("여성", "low", "유니섹스 이름"), "윤지": ("여성", "high", ""),
    "보미": ("여성", "high", ""), "정호": ("남성", "high", ""),
    "소희": ("여성", "high", ""), "해준": ("남성", "high", ""),
    "아라": ("여성", "high", ""), "진석": ("남성", "high", ""),
    "미정": ("여성", "high", ""), "현정": ("여성", "high", ""),
    "우성": ("남성", "high", ""), "정아": ("여성", "high", ""),
    "미소": ("여성", "high", ""), "형준": ("남성", "high", ""),
    "승우": ("남성", "high", ""), "예은": ("여성", "high", ""),
    "규리": ("여성", "high", ""), "태민": ("남성", "high", ""),
    "선우": ("남성", "low", "유니섹스 이름"), "은주": ("여성", "high", ""),
    "도희": ("여성", "high", ""), "재석": ("남성", "high", ""),
    "민찬": ("남성", "high", ""), "하영": ("여성", "low", "유니섹스 이름"),
    "석진": ("남성", "high", ""), "윤아": ("여성", "high", ""),
    "주미": ("여성", "high", ""), "현진": ("여성", "low", "유니섹스 이름"),
    "예슬": ("여성", "high", ""), "창수": ("남성", "high", ""),
    "명진": ("남성", "low", "유니섹스 이름"), "시현": ("여성", "low", "유니섹스 이름"),
    "경민": ("남성", "low", "유니섹스 이름"), "수희": ("여성", "high", ""),
    "원준": ("남성", "high", ""), "지영": ("여성", "high", ""),
    "다빈": ("여성", "low", "유니섹스 이름"), "수정": ("여성", "high", ""),
    "병철": ("남성", "high", ""), "연희": ("여성", "high", ""),
    "가현": ("여성", "high", ""), "은성": ("남성", "low", "유니섹스 이름"),
    "민구": ("남성", "high", ""), "혜나": ("여성", "high", ""),
    "소정": ("여성", "high", ""), "진호": ("남성", "high", ""),
    "우람": ("남성", "high", ""), "지선": ("여성", "high", ""),
    "나래": ("여성", "high", ""), "해성": ("남성", "low", "유니섹스 이름"),
    "서현": ("여성", "high", ""), "태일": ("남성", "high", ""),
    "범수": ("남성", "high", ""), "유정": ("여성", "high", ""),
    "민혁": ("남성", "high", ""), "찬미": ("여성", "high", ""),
    "기원": ("남성", "low", "유니섹스 이름"), "승아": ("여성", "high", ""),
    "윤성": ("남성", "high", ""), "재희": ("여성", "low", "유니섹스 이름"),
    "나영": ("여성", "high", ""), "도훈": ("남성", "high", ""),
    "정수": ("남성", "low", "유니섹스 이름"), "해인": ("여성", "low", "유니섹스 이름"),
}

# 역할 기반 연령대 (톤 지시문 참고용). 기본값은 '20~30대'.
MIDDLE_AGED_ROLES = ["학부모", "이모", "보호자", "통장", "민원인"]


def age_group(relation_text):
    for marker in MIDDLE_AGED_ROLES:
        if marker in relation_text:
            return "40~50대"
    return "20~30대"


def base_voice(name, gender):
    pool = FEMALE_VOICES if gender == "여성" else MALE_VOICES
    index = int(hashlib.sha1(name.encode("utf-8")).hexdigest(), 16) % len(pool)
    return pool, index


def relation_of(rows, source_file, speaker):
    for row in rows:
        if row["source_file"] == source_file and row["speaker"] == speaker:
            for line in row["context"].splitlines():
                if line.startswith("관계:"):
                    return line[3:].strip()
    return ""


def main():
    rows = common.load_dataset()
    pairs = common.speaker_pairs(rows)
    missing = sorted({s for _, s in pairs} - set(GENDER))
    if missing:
        raise ValueError(f"성별 추정 누락 화자: {missing}")

    by_scenario = {}
    for source_file, speaker in pairs:
        by_scenario.setdefault(source_file, []).append(speaker)

    entries = []
    for source_file, speakers in sorted(by_scenario.items()):
        used = set()
        for speaker in speakers:
            gender, confidence, rationale = GENDER[speaker]
            pool, index = base_voice(speaker, gender)
            voice = pool[index]
            while voice in used:  # 시나리오 내 보이스 중복 방지
                index = (index + 1) % len(pool)
                voice = pool[index]
            used.add(voice)
            relation = relation_of(rows, source_file, speaker)
            entries.append({
                "source_file": source_file,
                "speaker": speaker,
                "gender": gender,
                "age_group": age_group(relation),
                "voice": voice,
                "confidence": confidence,
                "rationale": rationale or "이름 전형성",
            })

    # AC 검증: 전량 매핑 + 시나리오 내 중복 0
    assert len(entries) == len(pairs), "매핑 누락"
    for source_file, speakers in by_scenario.items():
        voices = [e["voice"] for e in entries if e["source_file"] == source_file]
        assert len(voices) == len(set(voices)), f"{source_file}: 보이스 중복"

    with open(common.VOICE_MAP_CSV, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(entries[0]))
        writer.writeheader()
        writer.writerows(entries)
    low = [e for e in entries if e["confidence"] == "low"]
    print(f"매핑 {len(entries)}건 생성 → {common.VOICE_MAP_CSV}")
    print(f"저신뢰(검수 필요) {len(low)}건:")
    for e in low:
        print(f"  {e['source_file']} {e['speaker']} → {e['gender']}/{e['voice']} ({e['rationale']})")


if __name__ == "__main__":
    main()
