#!/usr/bin/env python3
"""발화별 TTS 연기 지시문(tone_instructions.jsonl)을 생성한다.

- 잘된 문장(778): 화자 페르소나 + 관계 기반의 정중한 자연 대화 톤 템플릿.
- 잘못된 문장(160): gold_error_type(34종)별 연기 노트(Claude 작성, 2026-07-28)를
  페르소나와 결합. 복합 유형("A; B")은 첫 유형의 노트를 사용한다.
- 물음표를 포함한 발화(208): 톤과 무관하게 의문 억양 지시를 덧붙인다(source에 +question).

결정적(비확률적) 생성이므로 재실행 시 항상 같은 출력이 나온다.
"""

import csv
import json

import common

# 잘못된 문장 오류 유형 → 연기 노트 (Claude 세션 작성)
BAD_TONE = {
    "명령적·강압적 표현": "짜증이 밴 고압적인 명령조로, 다그치듯 강하게",
    "호칭 및 높임말 오류": "예의 없이 툭 던지는 무람없는 말투로",
    "성별 고정관념": "단정하듯 훈계하는 말투로, 은근히 깔보는 뉘앙스를 담아",
    "사생활 침해": "거리낌 없이 캐묻는 무례한 호기심의 톤으로",
    "과도한 친밀감": "선을 넘는 들뜬 친근함으로, 부담스럽게 살갑게",
    "비꼬기·조롱": "비꼬는 냉소가 배어나는 가짜 칭찬 톤으로",
    "공개 망신": "주변에 들으라는 듯 언성을 높여 창피를 주는 톤으로",
    "책임 회피형 사과": "성의 없이 건성으로, 변명이 섞인 마지못한 사과 톤으로",
    "위계 남용": "지위를 과시하며 내리누르는 권위적인 톤으로",
    "말투·억양 조롱": "상대 말투를 흉내 내며 비웃는 조롱조로",
    "상대 배려 부족 및 당연시": "당연하다는 듯 뻔뻔하고 무심한 톤으로",
    "과도한 재촉": "숨 돌릴 틈 없이 몰아붙이는 조급한 재촉 톤으로",
    "성과 가로채기": "남의 공을 제 것인 양 태연하게 자랑하는 톤으로",
    "능력 폄하": "상대 능력을 깔아내리는 얕보는 톤으로",
    "시간 경계 침해": "상대 사정은 아랑곳없이 밀어붙이는 막무가내 톤으로",
    "집단 배제": "은근히 따돌리며 선을 긋는 차가운 톤으로",
    "개인정보 공유 강요": "집요하게 조르며 압박하는 톤으로",
    "말 끊기": "상대 말을 자르고 끼어드는 성급하고 무례한 톤으로",
    "일방적 결정": "상의 없이 통보하는 단정적인 톤으로",
    "책임 전가": "잘못을 떠넘기며 억울한 척하는 방어적인 톤으로",
    "위협·불이익 암시": "낮게 깔린 목소리로 은근히 겁주는 위협적인 톤으로",
    "연령 고정관념": "나이를 들먹이며 가르치려 드는 훈계조로",
    "감정 무시": "상대 감정을 대수롭지 않게 치부하는 심드렁한 톤으로",
    "금전 압박": "부담을 주며 조르는 낯 두꺼운 톤으로",
    "출신 지역 편견": "편견을 아무렇지 않게 내뱉는 경솔한 톤으로",
    "외모 평가": "외모를 훑어보며 평가하는 무례한 톤으로",
    "건강 정보 추궁": "꼬치꼬치 캐묻는 집요하고 무신경한 톤으로",
    "경제적 지위 이용한 압박": "돈을 앞세워 으스대며 압박하는 거만한 톤으로",
    "관계를 이용한 압박": "친분을 빌미로 부담을 지우는 은근한 압박 톤으로",
    "신체 특성 배려 부족": "상대 사정을 아랑곳 않는 무신경한 톤으로",
    # 이 유형 4건은 전부 영익→도윤(따르는 선배에게 어리광 부리는 후배)이라
    # 냉랭한 뻔뻔함이 아니라 개구진 어리광 쪽이 맞다. 다른 관계가 추가되면 재검토.
    "상대 배려 부족 및 부당한 요구": (
        "장난기 어린 개구진 말투로, 어미를 한껏 늘여 빼며 "
        "당연히 그래도 된다는 듯 능청스럽게 조르는 톤으로"
    ),
    "단정적·무시하는 표현": "상대를 무시하며 단정 짓는 냉담한 톤으로",
    "예절 및 화용 오류": "예의 없고 배려 없는 무례한 톤으로",
}

GOOD_TONE = "자연스럽고 예의 바른 일상 대화 톤으로, 편안한 존댓말로"

# 물음표가 있어도 평서문처럼 읽히는 사례가 파일럿에서 확인되어 억양을 명시한다.
QUESTION_NOTE = "물음표로 끝나는 문장은 질문임이 드러나도록 문장 끝 억양을 올려 말한다."


def load_voice_map():
    with open(common.VOICE_MAP_CSV, encoding="utf-8-sig", newline="") as handle:
        return {
            (row["source_file"], row["speaker"]): row
            for row in csv.DictReader(handle)
        }


def context_field(row, prefix):
    for line in row["context"].splitlines():
        if line.startswith(prefix):
            return line[len(prefix):].strip()
    return ""


def bad_tone_note(error_type):
    primary = error_type.split(";")[0].strip()
    return BAD_TONE.get(primary, BAD_TONE["예절 및 화용 오류"])


def build_instruction(row, persona):
    listener = context_field(row, "청자:")
    relation = context_field(row, "관계:")[:60]
    prefix = (
        f"{persona['age_group']} 한국어 {persona['gender']} 화자. "
        f"{listener}에게 말하는 상황이며 관계는 다음과 같다: {relation} "
    )
    if row["gold_label"] == "잘못된 문장":
        note = bad_tone_note(row["gold_error_type"])
        instruction, source = prefix + f"이번 발화는 {note} 말한다.", "type_map"
    else:
        instruction, source = prefix + f"{GOOD_TONE} 말한다.", "template"
    if "?" in row["text"]:
        instruction += " " + QUESTION_NOTE
        source += "+question"
    return instruction, source


def main():
    rows = common.load_dataset()
    voice_map = load_voice_map()
    bad_types = {
        t.split(";")[0].strip()
        for r in rows if r["gold_label"] == "잘못된 문장"
        for t in [r["gold_error_type"]]
    }
    unmapped = bad_types - set(BAD_TONE)
    if unmapped:
        raise ValueError(f"연기 노트 누락 유형: {unmapped}")

    with open(common.TONE_JSONL, "w", encoding="utf-8") as handle:
        count = 0
        for row in rows:
            persona = voice_map[(row["source_file"], row["speaker"])]
            instruction, source = build_instruction(row, persona)
            handle.write(json.dumps({
                "data_id": row["data_id"],
                "source_file": row["source_file"],
                "source_index": row["source_index"],
                "gold_label": row["gold_label"],
                "gold_error_type": row["gold_error_type"],
                "voice": persona["voice"],
                "instructions": instruction,
                "source": source,
            }, ensure_ascii=False) + "\n")
            count += 1
    print(f"{count}건 생성 → {common.TONE_JSONL}")


if __name__ == "__main__":
    main()
