# 식약처가 200으로 모양이 다른 응답(`{"body": "SERVICE ERROR"}`)을 주면 처방 확정·상세·돌보미 화면이 500

[트러블슈팅 목차](../../troubleshooting.md)

**식약처가 200으로 모양이 다른 응답(`{"body": "SERVICE ERROR"}`)을 주면 처방 확정·상세·돌보미 화면이 500**
- 원인: 약효 조회의 응답 읽기(`drug_efficacy._items_of`)가 `body`를 dict로만 보고 `.get`을 불러 `AttributeError`가 났다. 실패 처리는 `httpx.HTTPError`·`ValueError`만 잡았다. 확정은 처방을 저장한 뒤라 저장은 됐는데 응답만 실패했다.
- 해결: 응답 모양이 다르면 빈 목록(못 찾음)으로 본다. 세 화면이 같이 쓰는 `prescription_query.efficacies_of`에서 식약처 조회를 `try/except`로 감싸, 예상 못 한 오류에도 그 약 딱지만 빠지고 응답은 나간다. API 명세서 6번 `efficacy.source`에 `insurance_code`·`name_lookup`을 더했다.
- thgPwls98, egod8514-hash → JR1121-oss · #219
