# XPersona 한국어 인간 주석 대화

이 저장소에서는 XPersona의 한국어 validation/test split을 공개 라이선스 대화
수집원으로 사용한다. 2026-08-03에 공식 저장소의 원문 JSON을 직접 집계한 수치는
다음과 같다.

| split | 대화 | 발화 | 원본 SHA-256 |
|---|---:|---:|---|
| test | 300 | 4,678 | `f7ac6bd2aec7014a28d34bb34dceed653b389ce25d21ca770e77142578dc70a6` |
| validation | 299 | 4,684 | `188470f863f639946bc8248a9f6aa1e589b41ec61792b88b81e7a95c72deeae0` |

원문:

- [XPersona 고정 커밋](https://github.com/HLTCHKUST/Xpersona/tree/1da049a1bbf3b01548f98cc23ba75ef871416e50)
- [한국어 test JSON](https://raw.githubusercontent.com/HLTCHKUST/Xpersona/1da049a1bbf3b01548f98cc23ba75ef871416e50/dataset/Ko_persona_split_test_human_annotated.json)
- [한국어 validation JSON](https://raw.githubusercontent.com/HLTCHKUST/Xpersona/1da049a1bbf3b01548f98cc23ba75ef871416e50/dataset/Ko_persona_split_valid_human_annotated.json)
- [XPersona 논문](https://aclanthology.org/2021.nlp4convai-1.10/)

논문에 따르면 XPersona는 Persona-Chat/ConvAI2를 한국어 등 여섯 언어로 확장했다.
학습·검증·시험 자료를 먼저 기계번역했고, 검증·시험 자료는 목표 언어 원어민
주석자가 영어 원문을 참고해 기계번역된 대화와 페르소나 문장을 수정했다. 주석자는
목표 언어의 일관성과 유창성을 위해 직역에 얽매이지 않고 내용을 조정할 수 있었다.
따라서 번역·문화 맥락의 자연성을 보장하는 자료는 아니며, 한국어 TTS 최종 입력으로
승인하기 전 사람의 문장 검수가 필요하다.

## 라이선스와 표시

- XPersona 저장소는 [MIT License](https://github.com/HLTCHKUST/Xpersona/blob/1da049a1bbf3b01548f98cc23ba75ef871416e50/LICENSE)를 제공한다.
- 상위 PersonaChat 자료는 [고정 커밋의 CC BY 4.0 전문](https://raw.githubusercontent.com/facebookresearch/ParlAI/a29567f7ce76992fd1f03c51ba9e3b155a37ea51/parlai/tasks/personachat/LICENSE_DOCUMENTATION)을 제공한다.
- 이 프로젝트는 보수적으로 두 고지를 모두 유지하고 XPersona·PersonaChat 논문,
  원문 URL, 추출 구간과 수정 내역을 후보 대본마다 기록한다.

PersonaChat 논문은 Zhang, Dinan, Urbanek, Szlam, Kiela, Weston (2018),
[Personalizing Dialogue Agents: I have a dog, do you have pets too?](https://arxiv.org/abs/1801.07243)다.

CC BY 4.0은 출처·라이선스·변경 여부 표시를 요구한다. 이 문서는 법률 자문이
아니며, 공개 배포나 상업 사용 전 최종 사용 형태에 맞춘 권리 검토가 필요하다.

## 프로젝트 사용 방식

원문의 대화 문구·순서는 바꾸지 않고 A/B 턴으로 구조화한 source 계층에 보존하며,
TTS 후보는 연속 8턴을 추출한 파생 계층으로 분리한다. 자동 변환은 문장을 고치지
않으며, 번역투·실존 브랜드·
개인정보처럼 보이는 표현은 QC 플래그만 붙인다. 정규화나 문장 수정은 원문 해시와
변경 로그를 남기는 별도 단계에서만 수행한다.

실제 599개 source 레코드와 선정된 300개 TTS 후보, 행 단위 라이선스 원장은
`research/pragmatic-appropriateness/studies/contextual-delivery-script-corpus/`
아래에 생성한다.
