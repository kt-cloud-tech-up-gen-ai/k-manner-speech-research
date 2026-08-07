# API 계약

`POST /v1/emotion:analyze`는 `multipart/form-data`의 `audio`와 `X-Owner-ID`를 받는다.
최대 5분·50MB이며 전체 파일을 30초 이하 비중첩 window로 모두 분석한다. 5분·50MB
초과, 빈 파일, decode 실패, 무음은 명시적 4xx다.

응답은 7개 독립 score와 decision, 분석 길이, window 수, 모델·calibration·threshold
version, 원음 삭제 예정 시각을 포함한다. intensity와 timeline은 현재 `null`이고
timeline deferred 사유를 반환한다. 낮은 신뢰도에서 단일 감정을 강제하지 않는다.

원음은 owner별로 암호화 저장되고 30일 TTL을 가진다. `DELETE /v1/audio/{audio_id}`는
같은 owner만 실행할 수 있으며 삭제 후 재조회는 404다. 원음이나 payload는 로그에
남기지 않는다.

