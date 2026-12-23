# Safari에서 기록 지우기나 공유 멈추기가 성공해도 '서버에 연결하지 못했어요'가 나옴

[트러블슈팅 목차](../../troubleshooting.md)

**Safari에서 기록 지우기나 공유 멈추기가 성공해도 '서버에 연결하지 못했어요'가 나옴**
- 원인: 본문이 없는 204 응답을 `json()`으로 읽을 때의 오류가 Safari에서는 `DOMException`이라, `instanceof SyntaxError`로 가려내지 못하고 연결 실패로 처리했다(`medicationAlarms.request`).
- 해결: 204는 본문을 읽지 않고, 오류는 `error.name`으로 비교한다. 복약 체크 조회·저장은 본문이 꼭 있으므로 오류 이름과 상관없이 응답을 못 받은 것으로 본다. Safari는 본문을 받다가 끊겨도 `SyntaxError`를 낼 수 있기 때문이다.
- 결과: Playwright WebKit에서 필요시 약 기록·건강기록·집에서 쓰는 약 지우기와 투약의뢰서 공유 멈추기의 잘못된 실패 안내 4/4 → 0/4.
- JR1121-oss → egod8514-hash · #257
